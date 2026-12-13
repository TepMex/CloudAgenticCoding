pub mod config;
pub mod error;
pub mod rng;

pub use config::{ExperimentConfig, Scenario};
pub use error::{Error, Result};
pub use rng::Rng;

pub const ENGINE_VERSION: &str = env!("CARGO_PKG_VERSION");

pub fn commit_hash() -> &'static str {
    option_env!("BABEL_COMMIT").unwrap_or("unknown")
}

pub fn now_rfc3339() -> String {
    chrono::Utc::now().to_rfc3339()
}

pub fn new_id() -> String {
    uuid::Uuid::new_v4().to_string()
}
