use serde::Serialize;
use std::io::{Read, Write};
use std::net::{SocketAddr, TcpStream};
use std::process::{Child, Command, Stdio};
use std::sync::atomic::{AtomicU64, Ordering};
use std::sync::Mutex;
use std::thread;
use std::time::{Duration, Instant};
use tauri::{AppHandle, Emitter};

pub const DEFAULT_DAEMON_PORT: u16 = 7420;
pub const STARTUP_TIMEOUT: Duration = Duration::from_secs(45);
pub const POLL_INTERVAL: Duration = Duration::from_millis(250);
pub const SHUTDOWN_GRACE: Duration = Duration::from_secs(5);
pub const HTTP_TIMEOUT: Duration = Duration::from_secs(1);

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize)]
#[serde(rename_all = "lowercase")]
pub enum SidecarPhase {
    Stopped,
    Starting,
    Ready,
    Stopping,
    Crashed,
}

#[derive(Debug, Clone, Serialize)]
pub struct SidecarStatusPayload {
    pub phase: SidecarPhase,
    pub port: u16,
    pub spawned_by_desktop: bool,
    pub generation: u64,
    pub detail: Option<String>,
}

struct SidecarInner {
    phase: SidecarPhase,
    child: Option<Child>,
    spawned_by_desktop: bool,
    port: u16,
    last_error: Option<String>,
}

pub struct SidecarManager {
    generation: AtomicU64,
    inner: Mutex<SidecarInner>,
}

impl Default for SidecarManager {
    fn default() -> Self {
        Self::new(DEFAULT_DAEMON_PORT)
    }
}

impl SidecarManager {
    pub fn new(port: u16) -> Self {
        Self {
            generation: AtomicU64::new(0),
            inner: Mutex::new(SidecarInner {
                phase: SidecarPhase::Stopped,
                child: None,
                spawned_by_desktop: false,
                port,
                last_error: None,
            }),
        }
    }

    pub fn status(&self) -> SidecarStatusPayload {
        let guard = self.inner.lock().expect("sidecar mutex poisoned");
        SidecarStatusPayload {
            phase: guard.phase,
            port: guard.port,
            spawned_by_desktop: guard.spawned_by_desktop,
            generation: self.generation.load(Ordering::SeqCst),
            detail: guard.last_error.clone(),
        }
    }

    fn is_current_gen(&self, expected: u64) -> bool {
        self.generation.load(Ordering::SeqCst) == expected
    }

    pub fn start_async(self: &std::sync::Arc<Self>, app_handle: AppHandle) {
        let my_gen = self.generation.fetch_add(1, Ordering::SeqCst) + 1;
        let port = {
            let mut guard = self.inner.lock().expect("sidecar mutex poisoned");
            guard.phase = SidecarPhase::Starting;
            guard.last_error = None;
            guard.port
        };
        let _ = app_handle.emit("sidecar:starting", "Starting local Buddhi daemon...");

        let manager = std::sync::Arc::clone(self);
        thread::spawn(move || {
            if !manager.is_current_gen(my_gen) {
                return;
            }
            if probe_daemon_health(port, HTTP_TIMEOUT) {
                if !manager.is_current_gen(my_gen) {
                    return;
                }
                {
                    let mut guard = manager.inner.lock().expect("sidecar mutex poisoned");
                    guard.phase = SidecarPhase::Ready;
                    guard.spawned_by_desktop = false;
                }
                let _ = app_handle.emit("sidecar:ready", "Attached to running daemon");
                return;
            }

            let child_res = spawn_daemon_process(port);
            let child = match child_res {
                Ok(c) => c,
                Err(err) => {
                    if !manager.is_current_gen(my_gen) {
                        return;
                    }
                    let msg = format!("Failed to spawn buddhi daemon: {err}");
                    {
                        let mut guard = manager.inner.lock().expect("sidecar mutex poisoned");
                        guard.phase = SidecarPhase::Crashed;
                        guard.last_error = Some(msg.clone());
                    }
                    let _ = app_handle.emit("sidecar:error", msg);
                    return;
                }
            };

            {
                let mut guard = manager.inner.lock().expect("sidecar mutex poisoned");
                guard.child = Some(child);
                guard.spawned_by_desktop = true;
            }

            let deadline = Instant::now() + STARTUP_TIMEOUT;
            while Instant::now() < deadline {
                if !manager.is_current_gen(my_gen) {
                    return;
                }
                if probe_daemon_health(port, HTTP_TIMEOUT) {
                    if !manager.is_current_gen(my_gen) {
                        return;
                    }
                    {
                        let mut guard = manager.inner.lock().expect("sidecar mutex poisoned");
                        guard.phase = SidecarPhase::Ready;
                    }
                    let _ = app_handle.emit("sidecar:ready", "Local daemon ready");
                    return;
                }

                let exited_early = {
                    let mut guard = manager.inner.lock().expect("sidecar mutex poisoned");
                    if let Some(ref mut c) = guard.child {
                        matches!(c.try_wait(), Ok(Some(_)))
                    } else {
                        true
                    }
                };
                if exited_early {
                    if !manager.is_current_gen(my_gen) {
                        return;
                    }
                    let msg = "Daemon process exited before becoming healthy.".to_string();
                    {
                        let mut guard = manager.inner.lock().expect("sidecar mutex poisoned");
                        guard.child = None;
                        guard.phase = SidecarPhase::Crashed;
                        guard.last_error = Some(msg.clone());
                    }
                    let _ = app_handle.emit("sidecar:error", msg);
                    return;
                }

                thread::sleep(POLL_INTERVAL);
            }

            if !manager.is_current_gen(my_gen) {
                return;
            }
            let msg = format!(
                "Daemon failed to become healthy within {}s.",
                STARTUP_TIMEOUT.as_secs()
            );
            {
                let mut guard = manager.inner.lock().expect("sidecar mutex poisoned");
                if let Some(mut c) = guard.child.take() {
                    let _ = c.kill();
                    let _ = c.wait();
                }
                guard.phase = SidecarPhase::Crashed;
                guard.last_error = Some(msg.clone());
            }
            let _ = app_handle.emit("sidecar:error", msg);
        });
    }

    pub fn stop(&self) {
        self.generation.fetch_add(1, Ordering::SeqCst);
        let (port, spawned, child_opt) = {
            let mut guard = self.inner.lock().expect("sidecar mutex poisoned");
            guard.phase = SidecarPhase::Stopping;
            (guard.port, guard.spawned_by_desktop, guard.child.take())
        };

        if !spawned {
            let mut guard = self.inner.lock().expect("sidecar mutex poisoned");
            guard.phase = SidecarPhase::Stopped;
            return;
        }

        let _ = send_rpc_shutdown(port, Duration::from_secs(3));

        if let Some(mut child) = child_opt {
            let deadline = Instant::now() + SHUTDOWN_GRACE;
            while Instant::now() < deadline {
                if matches!(child.try_wait(), Ok(Some(_))) {
                    let mut guard = self.inner.lock().expect("sidecar mutex poisoned");
                    guard.phase = SidecarPhase::Stopped;
                    return;
                }
                thread::sleep(Duration::from_millis(100));
            }
            let _ = child.kill();
            let _ = child.wait();
        }

        let mut guard = self.inner.lock().expect("sidecar mutex poisoned");
        guard.phase = SidecarPhase::Stopped;
    }
}

fn spawn_daemon_process(port: u16) -> std::io::Result<Child> {
    let mut cmd = Command::new("buddhi");
    cmd.args([
        "daemon",
        "start",
        "--host",
        "127.0.0.1",
        "--port",
        &port.to_string(),
    ])
    .stdin(Stdio::null())
    .stdout(Stdio::piped())
    .stderr(Stdio::piped());

    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        const CREATE_NO_WINDOW: u32 = 0x0800_0000;
        cmd.creation_flags(CREATE_NO_WINDOW);
    }

    let mut child = cmd.spawn()?;
    if let Some(mut out) = child.stdout.take() {
        thread::spawn(move || {
            let mut buf = [0u8; 4096];
            while let Ok(n) = out.read(&mut buf) {
                if n == 0 {
                    break;
                }
            }
        });
    }
    if let Some(mut err) = child.stderr.take() {
        thread::spawn(move || {
            let mut buf = [0u8; 4096];
            while let Ok(n) = err.read(&mut buf) {
                if n == 0 {
                    break;
                }
            }
        });
    }
    Ok(child)
}

pub fn parse_health_response(raw: &str) -> bool {
    let Some((head, body)) = raw.split_once("\r\n\r\n") else {
        return false;
    };
    let status_line = head.lines().next().unwrap_or("");
    if !status_line.contains(" 200 ") && !status_line.ends_with(" 200") {
        return false;
    }
    serde_json::from_str::<serde_json::Value>(body.trim())
        .ok()
        .and_then(|v| v.get("status").and_then(|s| s.as_str()).map(|s| s == "ok"))
        .unwrap_or(false)
}

pub fn probe_daemon_health(port: u16, timeout: Duration) -> bool {
    let addr: SocketAddr = ([127, 0, 0, 1], port).into();
    let Ok(mut stream) = TcpStream::connect_timeout(&addr, timeout) else {
        return false;
    };
    let _ = stream.set_read_timeout(Some(timeout));
    let _ = stream.set_write_timeout(Some(timeout));
    let req = format!(
        "GET /health HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nConnection: close\r\n\r\n"
    );
    if stream.write_all(req.as_bytes()).is_err() {
        return false;
    }
    let mut buf = String::new();
    if stream.read_to_string(&mut buf).is_err() {
        return false;
    }
    parse_health_response(&buf)
}

pub fn send_rpc_shutdown(port: u16, timeout: Duration) -> bool {
    let addr: SocketAddr = ([127, 0, 0, 1], port).into();
    let Ok(mut stream) = TcpStream::connect_timeout(&addr, timeout) else {
        return false;
    };
    let _ = stream.set_read_timeout(Some(timeout));
    let _ = stream.set_write_timeout(Some(timeout));
    let body = r#"{"jsonrpc":"2.0","id":1,"method":"shutdown","params":{}}"#;
    let req = format!(
        "POST /rpc HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nContent-Type: application/json\r\nContent-Length: {}\r\nConnection: close\r\n\r\n{body}",
        body.len()
    );
    stream.write_all(req.as_bytes()).is_ok()
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::net::TcpListener;

    #[test]
    fn parses_valid_and_invalid_health_responses() {
        assert!(parse_health_response(
            "HTTP/1.1 200 OK\r\nContent-Type: application/json\r\n\r\n{\"status\":\"ok\"}"
        ));
        assert!(!parse_health_response(
            "HTTP/1.1 503 Service Unavailable\r\n\r\n{\"status\":\"draining\"}"
        ));
        assert!(!parse_health_response("HTTP/1.1 200 OK\r\n\r\nnot-json"));
        assert!(!parse_health_response("garbage"));
    }

    #[test]
    fn probes_ephemeral_loopback_health_endpoint() {
        let listener = TcpListener::bind("127.0.0.1:0").expect("bind ephemeral");
        let port = listener.local_addr().unwrap().port();
        let handle = thread::spawn(move || {
            if let Ok((mut stream, _)) = listener.accept() {
                let mut req_buf = [0u8; 512];
                let _ = stream.read(&mut req_buf);
                let resp = "HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nConnection: close\r\n\r\n{\"status\":\"ok\"}";
                let _ = stream.write_all(resp.as_bytes());
            }
        });
        assert!(probe_daemon_health(port, Duration::from_secs(2)));
        handle.join().unwrap();
    }

    #[test]
    fn stop_is_noop_when_not_spawned_by_desktop() {
        let mgr = SidecarManager::new(DEFAULT_DAEMON_PORT);
        mgr.stop();
        let st = mgr.status();
        assert_eq!(st.phase, SidecarPhase::Stopped);
        assert!(!st.spawned_by_desktop);
    }

    #[test]
    fn generation_guard_invalidates_older_generations() {
        let mgr = SidecarManager::new(DEFAULT_DAEMON_PORT);
        let gen1 = mgr.generation.fetch_add(1, Ordering::SeqCst) + 1;
        assert!(mgr.is_current_gen(gen1));
        mgr.stop();
        assert!(!mgr.is_current_gen(gen1));
    }
}
