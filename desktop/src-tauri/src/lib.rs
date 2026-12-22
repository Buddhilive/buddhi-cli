pub mod sidecar;

use std::sync::Mutex;

use serde::Serialize;
use tauri::{AppHandle, Emitter, Manager, RunEvent};

use sidecar::{SidecarManager, SidecarStatus, DEFAULT_DAEMON_URL};

struct AppState(Mutex<SidecarManager>);

#[derive(Debug, Clone, Serialize)]
struct DaemonSessionInfo {
    daemon_url: String,
    ticket: Option<String>,
    state: sidecar::SidecarState,
}

fn emit_state(app: &AppHandle, status: &SidecarStatus) {
    let _ = app.emit("sidecar://state-changed", status);
}

#[tauri::command]
fn sidecar_status(state: tauri::State<'_, AppState>) -> SidecarStatus {
    state.0.lock().expect("state lock").status()
}

#[tauri::command]
fn sidecar_restart(app: AppHandle, state: tauri::State<'_, AppState>) -> SidecarStatus {
    let mut mgr = state.0.lock().expect("state lock");
    mgr.shutdown_graceful();
    let status = mgr.ensure_started();
    emit_state(&app, &status);
    status
}

#[tauri::command]
fn get_daemon_session(state: tauri::State<'_, AppState>) -> DaemonSessionInfo {
    let mgr = state.0.lock().expect("state lock");
    let status = mgr.status();
    let ticket = if status.state == sidecar::SidecarState::Ready {
        mgr.request_session_ticket().ok()
    } else {
        None
    };
    DaemonSessionInfo {
        daemon_url: status.daemon_url,
        ticket,
        state: status.state,
    }
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    let app = tauri::Builder::default()
        .manage(AppState(Mutex::new(SidecarManager::new(DEFAULT_DAEMON_URL))))
        .invoke_handler(tauri::generate_handler![
            sidecar_status,
            sidecar_restart,
            get_daemon_session,
        ])
        .setup(|app| {
            let handle = app.handle().clone();
            std::thread::spawn(move || {
                let state = handle.state::<AppState>();
                let status = state.0.lock().expect("state lock").ensure_started();
                emit_state(&handle, &status);
            });
            Ok(())
        })
        .build(tauri::generate_context!())
        .expect("error while building Buddhi desktop application");

    app.run(|app_handle, event| {
        if let RunEvent::ExitRequested { .. } = event {
            if let Some(state) = app_handle.try_state::<AppState>() {
                state.0.lock().expect("state lock").shutdown_graceful();
            }
        }
    });
}
