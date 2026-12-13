use serde::{Deserialize, Serialize};

use crate::error::{Error, Result};

#[derive(Clone, Copy, Debug, Serialize, Deserialize, PartialEq, Eq)]
#[serde(rename_all = "snake_case")]
pub enum Scenario {
    EmergentNaming,
    CompositionalLanguage,
    MultimodalGrounding,
    SpatialLanguage,
    EmergentSyntax,
    CulturalTransmission,
    IndependentCivilizations,
}

impl Scenario {
    pub fn parse(name: &str) -> Result<Self> {
        match name {
            "emergent_naming" | "e01" => Ok(Self::EmergentNaming),
            "compositional_language" | "e02" => Ok(Self::CompositionalLanguage),
            "multimodal_grounding" | "e03" => Ok(Self::MultimodalGrounding),
            "spatial_language" | "e04" => Ok(Self::SpatialLanguage),
            "emergent_syntax" | "e05" => Ok(Self::EmergentSyntax),
            "cultural_transmission" | "e06" => Ok(Self::CulturalTransmission),
            "independent_civilizations" | "e07" => Ok(Self::IndependentCivilizations),
            other => Err(Error::Config(format!("unknown scenario {other}"))),
        }
    }

    pub fn as_str(&self) -> &'static str {
        match self {
            Self::EmergentNaming => "emergent_naming",
            Self::CompositionalLanguage => "compositional_language",
            Self::MultimodalGrounding => "multimodal_grounding",
            Self::SpatialLanguage => "spatial_language",
            Self::EmergentSyntax => "emergent_syntax",
            Self::CulturalTransmission => "cultural_transmission",
            Self::IndependentCivilizations => "independent_civilizations",
        }
    }
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct ExperimentConfig {
    #[serde(default)]
    pub experiment: ExperimentSection,
    #[serde(default)]
    pub world: WorldSection,
    #[serde(default)]
    pub agents: AgentsSection,
    #[serde(default)]
    pub vision: VisionSection,
    #[serde(default)]
    pub hearing: HearingSection,
    #[serde(default)]
    pub touch: TouchSection,
    #[serde(default)]
    pub brain: BrainSection,
    #[serde(default)]
    pub communication: CommunicationSection,
    #[serde(default)]
    pub training: TrainingSection,
    #[serde(default)]
    pub runtime: RuntimeSection,
    #[serde(default)]
    pub server: ServerSection,
    #[serde(default)]
    pub sensors: SensorToggles,
}

impl Default for ExperimentConfig {
    fn default() -> Self {
        Self {
            experiment: ExperimentSection::default(),
            world: WorldSection::default(),
            agents: AgentsSection::default(),
            vision: VisionSection::default(),
            hearing: HearingSection::default(),
            touch: TouchSection::default(),
            brain: BrainSection::default(),
            communication: CommunicationSection::default(),
            training: TrainingSection::default(),
            runtime: RuntimeSection::default(),
            server: ServerSection::default(),
            sensors: SensorToggles::default(),
        }
    }
}

impl ExperimentConfig {
    pub fn from_toml(text: &str) -> Result<Self> {
        let mut base = toml::Value::try_from(Self::default()).map_err(|e| Error::Config(e.to_string()))?;
        let overlay: toml::Value = toml::from_str(text).map_err(|e| Error::Config(e.to_string()))?;
        merge_toml(&mut base, overlay);
        let mut cfg: Self = base.try_into().map_err(|e: toml::de::Error| Error::Config(e.to_string()))?;
        cfg.normalize()?;
        Ok(cfg)
    }

    pub fn load(path: &std::path::Path) -> Result<Self> {
        let text = std::fs::read_to_string(path)?;
        Self::from_toml(&text)
    }

    pub fn to_toml(&self) -> Result<String> {
        toml::to_string_pretty(self).map_err(|e| Error::Config(e.to_string()))
    }

    pub fn normalize(&mut self) -> Result<()> {
        let _ = Scenario::parse(&self.experiment.scenario)?;
        if self.vision.width == 0 || self.vision.height == 0 {
            return Err(Error::Config("vision size must be positive".into()));
        }
        if self.communication.alphabet_size < 2 {
            return Err(Error::Config("alphabet_size must be at least 2".into()));
        }
        if self.training.batch_size == 0 {
            return Err(Error::Config("batch_size must be positive".into()));
        }
        if self.runtime.threads == 0 {
            self.runtime.threads = 1;
        }
        if self.agents.count == 0 {
            self.agents.count = 2;
        }
        if self.experiment.eval_every == 0 {
            self.experiment.eval_every = 2000;
        }
        if self.experiment.eval_episodes == 0 {
            self.experiment.eval_episodes = 256;
        }
        if self.experiment.name.is_empty() {
            self.experiment.name = "first_language".into();
        }
        if self.experiment.scenario.is_empty() {
            self.experiment.scenario = "emergent_naming".into();
        }
        Ok(())
    }

    pub fn scenario(&self) -> Scenario {
        Scenario::parse(&self.experiment.scenario).unwrap_or(Scenario::EmergentNaming)
    }
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct ExperimentSection {
    #[serde(default)]
    pub name: String,
    #[serde(default)]
    pub scenario: String,
    #[serde(default)]
    pub seed: u64,
    #[serde(default)]
    pub max_agent_steps: u64,
    #[serde(default)]
    pub eval_every: u64,
    #[serde(default)]
    pub eval_episodes: usize,
}

impl Default for ExperimentSection {
    fn default() -> Self {
        Self {
            name: "first_language".into(),
            scenario: "emergent_naming".into(),
            seed: 42,
            max_agent_steps: 10_000_000,
            eval_every: 2_000,
            eval_episodes: 256,
        }
    }
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct WorldSection {
    #[serde(default)]
    pub width: f32,
    #[serde(default)]
    pub height: f32,
    #[serde(default)]
    pub deterministic: bool,
    #[serde(default)]
    pub dt: f32,
}

impl Default for WorldSection {
    fn default() -> Self {
        Self {
            width: 128.0,
            height: 128.0,
            deterministic: true,
            dt: 0.05,
        }
    }
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct AgentsSection {
    #[serde(default)]
    pub count: usize,
    #[serde(default)]
    pub shared_weights: bool,
}

impl Default for AgentsSection {
    fn default() -> Self {
        Self {
            count: 2,
            shared_weights: false,
        }
    }
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct VisionSection {
    #[serde(default)]
    pub enabled: bool,
    #[serde(default)]
    pub width: usize,
    #[serde(default)]
    pub height: usize,
    #[serde(default)]
    pub channels: usize,
    #[serde(default)]
    pub fov_degrees: f32,
    #[serde(default)]
    pub range: f32,
    #[serde(default)]
    pub noise: f32,
    #[serde(default)]
    pub monochrome: bool,
}

impl Default for VisionSection {
    fn default() -> Self {
        Self {
            enabled: true,
            width: 32,
            height: 32,
            channels: 3,
            fov_degrees: 90.0,
            range: 48.0,
            noise: 0.0,
            monochrome: false,
        }
    }
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct HearingSection {
    #[serde(default)]
    pub enabled: bool,
    #[serde(default)]
    pub channels: usize,
    #[serde(default)]
    pub directional: bool,
}

impl Default for HearingSection {
    fn default() -> Self {
        Self {
            enabled: true,
            channels: 16,
            directional: true,
        }
    }
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct TouchSection {
    #[serde(default)]
    pub enabled: bool,
}

impl Default for TouchSection {
    fn default() -> Self {
        Self { enabled: true }
    }
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct SensorToggles {
    #[serde(default)]
    pub vision: bool,
    #[serde(default)]
    pub hearing: bool,
    #[serde(default)]
    pub touch: bool,
    #[serde(default)]
    pub proprioception: bool,
}

impl Default for SensorToggles {
    fn default() -> Self {
        Self {
            vision: true,
            hearing: true,
            touch: true,
            proprioception: true,
        }
    }
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct BrainSection {
    #[serde(default)]
    pub latent_dim: usize,
    #[serde(default)]
    pub hidden_dim: usize,
    #[serde(default)]
    pub message_embedding: usize,
    #[serde(default)]
    pub precision: String,
}

impl Default for BrainSection {
    fn default() -> Self {
        Self {
            latent_dim: 128,
            hidden_dim: 128,
            message_embedding: 32,
            precision: "fp32".into(),
        }
    }
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct CommunicationSection {
    #[serde(default)]
    pub alphabet_size: usize,
    #[serde(default)]
    pub max_message_length: usize,
    #[serde(default)]
    pub message_cost: f32,
    #[serde(default)]
    pub noise_probability: f32,
    #[serde(default)]
    pub range: f32,
    #[serde(default)]
    pub delay_steps: usize,
    #[serde(default)]
    pub bandwidth: usize,
    #[serde(default)]
    pub allow_silence: bool,
}

impl Default for CommunicationSection {
    fn default() -> Self {
        Self {
            alphabet_size: 32,
            max_message_length: 1,
            message_cost: 0.0,
            noise_probability: 0.0,
            range: 64.0,
            delay_steps: 0,
            bandwidth: 8,
            allow_silence: true,
        }
    }
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct TrainingSection {
    #[serde(default)]
    pub algorithm: String,
    #[serde(default)]
    pub learning_rate: f32,
    #[serde(default)]
    pub batch_size: usize,
    #[serde(default)]
    pub discount_factor: f32,
    #[serde(default)]
    pub entropy_coefficient: f32,
    #[serde(default)]
    pub gradient_clip: f32,
    #[serde(default)]
    pub rollout_length: usize,
    #[serde(default)]
    pub exploration_rate: f32,
    #[serde(default)]
    pub auxiliary_weight: f32,
    #[serde(default)]
    pub curiosity_weight: f32,
    #[serde(default)]
    pub value_coefficient: f32,
}

impl Default for TrainingSection {
    fn default() -> Self {
        Self {
            algorithm: "reinforce".into(),
            learning_rate: 0.001,
            batch_size: 64,
            discount_factor: 0.99,
            entropy_coefficient: 0.012,
            gradient_clip: 1.0,
            rollout_length: 16,
            exploration_rate: 0.05,
            auxiliary_weight: 0.0,
            curiosity_weight: 0.0,
            value_coefficient: 0.5,
        }
    }
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct RuntimeSection {
    #[serde(default)]
    pub backend: String,
    #[serde(default)]
    pub threads: usize,
    #[serde(default)]
    pub memory_limit_mb: usize,
    #[serde(default)]
    pub checkpoint_interval_seconds: u64,
    #[serde(default)]
    pub checkpoint_keep: usize,
    #[serde(default)]
    pub disk_limit_mb: usize,
    #[serde(default)]
    pub mode: String,
    #[serde(default)]
    pub background_steps_per_second: f32,
}

impl Default for RuntimeSection {
    fn default() -> Self {
        Self {
            backend: "cpu".into(),
            threads: 4,
            memory_limit_mb: 8192,
            checkpoint_interval_seconds: 600,
            checkpoint_keep: 5,
            disk_limit_mb: 4096,
            mode: "max".into(),
            background_steps_per_second: 200.0,
        }
    }
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct ServerSection {
    #[serde(default)]
    pub host: String,
    #[serde(default)]
    pub port: u16,
    #[serde(default)]
    pub lan_only: bool,
    #[serde(default)]
    pub auth_enabled: bool,
    #[serde(default)]
    pub observer_mode: bool,
}

impl Default for ServerSection {
    fn default() -> Self {
        Self {
            host: "0.0.0.0".into(),
            port: 8787,
            lan_only: true,
            auth_enabled: true,
            observer_mode: true,
        }
    }
}

fn merge_toml(base: &mut toml::Value, overlay: toml::Value) {
    match (base, overlay) {
        (toml::Value::Table(base_table), toml::Value::Table(overlay_table)) => {
            for (key, value) in overlay_table {
                if let Some(existing) = base_table.get_mut(&key) {
                    merge_toml(existing, value);
                } else {
                    base_table.insert(key, value);
                }
            }
        }
        (slot, value) => *slot = value,
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn parses_example_config() {
        let text = r#"
[experiment]
name = "first_language"
scenario = "emergent_naming"
seed = 42
max_agent_steps = 10000000

[world]
width = 128
height = 128
deterministic = true

[agents]
count = 2
shared_weights = false

[vision]
enabled = true
width = 32
height = 32
channels = 3

[brain]
latent_dim = 128
hidden_dim = 128
precision = "fp32"

[communication]
alphabet_size = 32
max_message_length = 1
message_cost = 0.0
noise_probability = 0.0

[training]
algorithm = "reinforce"
learning_rate = 0.0003
batch_size = 128
entropy_coefficient = 0.01

[runtime]
backend = "cpu"
threads = 4
memory_limit_mb = 8192
checkpoint_interval_seconds = 600

[server]
host = "0.0.0.0"
port = 8787
lan_only = true
auth_enabled = true
"#;
        let cfg = ExperimentConfig::from_toml(text).unwrap();
        assert_eq!(cfg.experiment.seed, 42);
        assert_eq!(cfg.communication.alphabet_size, 32);
        assert_eq!(cfg.training.batch_size, 128);
        assert_eq!(cfg.server.port, 8787);
        assert!(cfg.sensors.vision);
        assert!(cfg.communication.allow_silence);
        assert!(cfg.training.value_coefficient > 0.0);
        assert!(cfg.training.gradient_clip > 0.0);
    }
}
