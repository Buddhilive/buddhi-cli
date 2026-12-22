pub mod sidecar;

use std::sync::Mutex;

use sidecar::{SidecarManager, SidecarStatus, DEFAULT_DAEMON_URL};

struct AppState(Mutex<SidecarManager>);

#[tauri::command]
fn sidecar_status(state: tauri::State<'_, AppState>) -> SidecarStatus {
    state.0.lock().expect("state lock").status()
}

#[tauri::command]
fn sidecar_restart(state: tauri::State<'_, AppState>) -> SidecarStatus {
    let mut mgr = state.0.lock().expect("state lock");
    let gen = mgr.begin_start(false);
    mgr.mark_ready(gen);
    mgr.status()
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    tauri::Builder::default()
        .manage(AppState(Mutex::new(SidecarManager::new(DEFAULT_DAEMON_URL))))
        .invoke_handler(tauri::generate_handler![sidecar_status, sidecar_restart])
        .run(tauri::generate_context!())
        .expect("error while running Buddhi desktop application");
}
