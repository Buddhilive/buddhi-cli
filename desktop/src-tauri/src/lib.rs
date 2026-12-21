mod sidecar;

use sidecar::{SidecarManager, SidecarStatusPayload};
use std::sync::Arc;
use tauri::{Manager, RunEvent};

#[tauri::command]
fn sidecar_status(state: tauri::State<'_, Arc<SidecarManager>>) -> SidecarStatusPayload {
    state.status()
}

#[tauri::command]
fn sidecar_restart(
    app: tauri::AppHandle,
    state: tauri::State<'_, Arc<SidecarManager>>,
) -> SidecarStatusPayload {
    state.stop();
    state.start_async(app);
    state.status()
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    let manager = Arc::new(SidecarManager::default());
    let setup_mgr = Arc::clone(&manager);

    let app = tauri::Builder::default()
        .manage(manager)
        .invoke_handler(tauri::generate_handler![sidecar_status, sidecar_restart])
        .setup(move |app| {
            setup_mgr.start_async(app.handle().clone());
            Ok(())
        })
        .build(tauri::generate_context!())
        .expect("error while building BuddhiAI desktop application");

    app.run(|app_handle, event| {
        if matches!(event, RunEvent::Exit) {
            app_handle.state::<Arc<SidecarManager>>().stop();
        }
    });
}
