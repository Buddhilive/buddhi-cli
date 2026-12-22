use std::process::{Child, Command, Stdio};
use std::sync::atomic::{AtomicU64, Ordering};
use std::time::{Duration, Instant};

use serde::{Deserialize, Serialize};

pub const DEFAULT_DAEMON_URL: &str = "http://127.0.0.1:7420";
pub const DEFAULT_DAEMON_HOST: &str = "127.0.0.1";
pub const DEFAULT_DAEMON_PORT: u16 = 7420;
pub const STARTUP_TIMEOUT: Duration = Duration::from_secs(45);
pub const SHUTDOWN_EXIT_GRACE: Duration = Duration::from_secs(35);

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum SidecarState {
    Stopped,
    Starting,
    Ready,
    Stopping,
    Crashed,
}

#[derive(Debug, Clone, Serialize)]
pub struct SidecarStatus {
    pub state: SidecarState,
    pub generation: u64,
    pub daemon_url: String,
    pub attached: bool,
    pub pid: Option<u32>,
    pub last_error: Option<String>,
}

pub struct SidecarManager {
    state: SidecarState,
    generation: AtomicU64,
    daemon_url: String,
    attached: bool,
    child: Option<Child>,
    last_error: Option<String>,
}

impl SidecarManager {
    pub fn new(daemon_url: impl Into<String>) -> Self {
        Self {
            state: SidecarState::Stopped,
            generation: AtomicU64::new(0),
            daemon_url: daemon_url.into(),
            attached: false,
            child: None,
            last_error: None,
        }
    }

    pub fn daemon_url(&self) -> &str {
        &self.daemon_url
    }

    pub fn begin_start(&mut self, attached: bool) -> u64 {
        let gen = self.generation.fetch_add(1, Ordering::SeqCst) + 1;
        self.state = SidecarState::Starting;
        self.attached = attached;
        self.last_error = None;
        gen
    }

    pub fn mark_ready(&mut self, gen: u64) -> bool {
        if self.generation.load(Ordering::SeqCst) != gen {
            return false;
        }
        self.state = SidecarState::Ready;
        true
    }

    pub fn mark_crashed(&mut self, gen: u64) -> bool {
        if self.generation.load(Ordering::SeqCst) != gen {
            return false;
        }
        self.state = SidecarState::Crashed;
        true
    }

    pub fn mark_crashed_with_error(&mut self, gen: u64, err: impl Into<String>) -> bool {
        if self.generation.load(Ordering::SeqCst) != gen {
            return false;
        }
        self.state = SidecarState::Crashed;
        self.last_error = Some(err.into());
        true
    }

    pub fn mark_stopped(&mut self) {
        self.generation.fetch_add(1, Ordering::SeqCst);
        self.state = SidecarState::Stopped;
        self.attached = false;
        self.child = None;
    }

    pub fn is_healthy(&self) -> bool {
        let url = format!("{}/health", self.daemon_url.trim_end_matches('/'));
        let Ok(client) = reqwest::blocking::Client::builder()
            .timeout(Duration::from_millis(800))
            .build()
        else {
            return false;
        };
        matches!(client.get(&url).send(), Ok(resp) if resp.status().is_success())
    }

    /// Attach to an existing healthy daemon, or spawn `buddhi serve` and wait for readiness.
    pub fn ensure_started(&mut self) -> SidecarStatus {
        if self.is_healthy() {
            let gen = self.begin_start(true);
            self.mark_ready(gen);
            return self.status();
        }

        let gen = self.begin_start(false);
        let child = Command::new("buddhi")
            .args([
                "serve",
                "--host",
                DEFAULT_DAEMON_HOST,
                "--port",
                &DEFAULT_DAEMON_PORT.to_string(),
            ])
            .stdin(Stdio::null())
            .stdout(Stdio::null())
            .stderr(Stdio::null())
            .spawn();

        match child {
            Ok(proc) => {
                self.child = Some(proc);
                let deadline = Instant::now() + STARTUP_TIMEOUT;
                while Instant::now() < deadline {
                    if self.is_healthy() {
                        self.mark_ready(gen);
                        return self.status();
                    }
                    std::thread::sleep(Duration::from_millis(250));
                }
                self.stop_child();
                self.mark_crashed_with_error(gen, "Daemon startup timed out after 45s");
            }
            Err(err) => {
                self.mark_crashed_with_error(gen, format!("Failed to spawn buddhi serve: {err}"));
            }
        }
        self.status()
    }

    pub fn shutdown_graceful(&mut self) {
        self.state = SidecarState::Stopping;
        if self.child.is_some() {
            let _ = self.send_rpc_shutdown();
            let deadline = Instant::now() + SHUTDOWN_EXIT_GRACE;
            while Instant::now() < deadline {
                if let Some(child) = self.child.as_mut() {
                    if matches!(child.try_wait(), Ok(Some(_))) {
                        break;
                    }
                } else {
                    break;
                }
                std::thread::sleep(Duration::from_millis(200));
            }
            self.stop_child();
        }
        self.mark_stopped();
    }

    fn send_rpc_shutdown(&self) -> Result<(), String> {
        let state_path = dirs_buddhi_state();
        let Ok(raw) = std::fs::read_to_string(state_path) else {
            return Err("SIDECAR_STOPPED".to_string());
        };
        let Ok(json) = serde_json::from_str::<serde_json::Value>(&raw) else {
            return Err("Invalid daemon state".to_string());
        };
        let Some(token) = json.get("local_token").and_then(|v| v.as_str()) else {
            return Err("Missing local_token".to_string());
        };
        let url = format!("{}/rpc", self.daemon_url.trim_end_matches('/'));
        let client = reqwest::blocking::Client::builder()
            .timeout(Duration::from_secs(2))
            .build()
            .map_err(|e| e.to_string())?;
        let payload = serde_json::json!({
            "jsonrpc": "2.0",
            "id": 1,
            "method": "shutdown",
            "params": {}
        });
        let _ = client.post(&url).bearer_auth(token).json(&payload).send();
        Ok(())
    }

    fn stop_child(&mut self) {
        if let Some(mut child) = self.child.take() {
            let pid = child.id();
            #[cfg(target_os = "windows")]
            {
                let _ = Command::new("taskkill")
                    .args(["/PID", &pid.to_string(), "/T", "/F"])
                    .stdin(Stdio::null())
                    .stdout(Stdio::null())
                    .stderr(Stdio::null())
                    .status();
            }
            #[cfg(not(target_os = "windows"))]
            {
                let _ = pid;
                let _ = child.kill();
            }
            let _ = child.wait();
        }
    }

    pub fn request_session_ticket(&self) -> Result<String, String> {
        let state_path = dirs_buddhi_state();
        let raw = std::fs::read_to_string(&state_path)
            .map_err(|e| format!("Daemon state unavailable: {e}"))?;
        let json: serde_json::Value =
            serde_json::from_str(&raw).map_err(|e| format!("Invalid daemon state: {e}"))?;
        let token = json
            .get("local_token")
            .and_then(|v| v.as_str())
            .ok_or_else(|| "Missing local_token".to_string())?;
        let url = format!("{}/auth/ticket", self.daemon_url.trim_end_matches('/'));
        let client = reqwest::blocking::Client::builder()
            .timeout(Duration::from_secs(2))
            .build()
            .map_err(|e| e.to_string())?;
        let resp = client
            .post(&url)
            .bearer_auth(token)
            .send()
            .map_err(|e| e.to_string())?;
        if !resp.status().is_success() {
            return Err(format!("Ticket request failed: {}", resp.status()));
        }
        let body: serde_json::Value = resp.json().map_err(|e| e.to_string())?;
        body.get("ticket")
            .and_then(|v| v.as_str())
            .map(|s| s.to_string())
            .ok_or_else(|| "Missing ticket in response".to_string())
    }

    pub fn status(&self) -> SidecarStatus {
        SidecarStatus {
            state: self.state,
            generation: self.generation.load(Ordering::SeqCst),
            daemon_url: self.daemon_url.clone(),
            attached: self.attached,
            pid: self.child.as_ref().map(|c| c.id()),
            last_error: self.last_error.clone(),
        }
    }
}

fn dirs_buddhi_state() -> std::path::PathBuf {
    if let Ok(home) = std::env::var("BUDDHI_HOME") {
        return std::path::PathBuf::from(home).join("daemon.state.json");
    }
    let home = std::env::var("USERPROFILE")
        .or_else(|_| std::env::var("HOME"))
        .unwrap_or_else(|_| ".".to_string());
    std::path::PathBuf::from(home)
        .join(".buddhi")
        .join("daemon.state.json")
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn generation_guard_ignores_stale_callbacks() {
        let mut mgr = SidecarManager::new(DEFAULT_DAEMON_URL);
        let gen1 = mgr.begin_start(false);
        let gen2 = mgr.begin_start(true);
        assert!(!mgr.mark_crashed(gen1));
        assert_eq!(mgr.status().state, SidecarState::Starting);
        assert!(mgr.mark_ready(gen2));
        assert_eq!(mgr.status().state, SidecarState::Ready);
        assert!(mgr.status().attached);
        mgr.mark_stopped();
        assert_eq!(mgr.status().state, SidecarState::Stopped);
    }

    #[test]
    fn crashed_with_error_records_reason() {
        let mut mgr = SidecarManager::new(DEFAULT_DAEMON_URL);
        let gen = mgr.begin_start(false);
        assert!(mgr.mark_crashed_with_error(gen, "timeout"));
        let status = mgr.status();
        assert_eq!(status.state, SidecarState::Crashed);
        assert_eq!(status.last_error.as_deref(), Some("timeout"));
    }
}
