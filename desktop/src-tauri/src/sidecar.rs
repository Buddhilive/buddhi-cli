use std::sync::atomic::{AtomicU64, Ordering};
use std::time::Duration;

use serde::{Deserialize, Serialize};

pub const DEFAULT_DAEMON_URL: &str = "http://127.0.0.1:7420";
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
}

pub struct SidecarManager {
    state: SidecarState,
    generation: AtomicU64,
    daemon_url: String,
    attached: bool,
}

impl SidecarManager {
    pub fn new(daemon_url: impl Into<String>) -> Self {
        Self {
            state: SidecarState::Stopped,
            generation: AtomicU64::new(0),
            daemon_url: daemon_url.into(),
            attached: false,
        }
    }

    pub fn begin_start(&mut self, attached: bool) -> u64 {
        let gen = self.generation.fetch_add(1, Ordering::SeqCst) + 1;
        self.state = SidecarState::Starting;
        self.attached = attached;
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

    pub fn mark_stopped(&mut self) {
        self.generation.fetch_add(1, Ordering::SeqCst);
        self.state = SidecarState::Stopped;
        self.attached = false;
    }

    pub fn status(&self) -> SidecarStatus {
        SidecarStatus {
            state: self.state,
            generation: self.generation.load(Ordering::SeqCst),
            daemon_url: self.daemon_url.clone(),
            attached: self.attached,
        }
    }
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
}
