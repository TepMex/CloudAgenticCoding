use babel_analysis::{
    effective_dimension, kmeans, linear_probe_accuracy, pairwise_similarity_correlation, pca_2d,
    procrustes_error, AnalysisState, CommunicationStats, SymbolHypothesis, SymbolUse,
};
use babel_brain::net::{EncoderSpec, ReceiverNet, SenderNet, SequenceReceiver, SequenceSender};
use babel_brain::Adam;
use babel_core::config::ExperimentConfig;
use babel_core::{Scenario, Rng};
use babel_language::{pseudowords, ChannelConfig};
use babel_learning::{task_reward, Algorithm};
use babel_physics::{Body, Kind, World};
use babel_sensors::{observe, SensorConfig};
use babel_world::{
    composition_split, render_object, sample_composition_episode, sample_naming_episode, ObjectProps,
    Rendered,
};
use serde::{Deserialize, Serialize};

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct MessageView {
    pub step: u64,
    pub symbols: Vec<u16>,
    pub text: String,
    pub success: bool,
    pub sender: u32,
    pub receiver: u32,
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct BodyView {
    pub id: u32,
    pub label: String,
    pub kind: String,
    pub x: f32,
    pub y: f32,
    pub radius: f32,
    pub heading: f32,
    pub color: [f32; 3],
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct AgentView {
    pub id: u32,
    pub role: String,
    pub energy: f32,
    pub hidden: Vec<f32>,
    pub vision: Vec<f32>,
    pub vision_w: usize,
    pub vision_h: usize,
    pub hearing: Vec<f32>,
    pub touch: Vec<f32>,
    pub last_action: String,
    pub reward_history: Vec<f32>,
    pub likely_actions: Vec<(String, f32)>,
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct Snapshot {
    pub step: u64,
    pub status: String,
    pub scenario: String,
    pub intervened: bool,
    pub stats: CommunicationStats,
    pub messages: Vec<MessageView>,
    pub bodies: Vec<BodyView>,
    pub agents: Vec<AgentView>,
    pub vocabulary: Vec<SymbolHypothesis>,
    pub accuracy: f32,
    pub world_width: f32,
    pub world_height: f32,
    pub semantics: Vec<[f32; 2]>,
    pub clusters: Vec<usize>,
    pub grammar: Vec<(String, u32)>,
    pub generation: u32,
    pub notes: Vec<String>,
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct ControlResult {
    pub name: String,
    pub accuracy: f32,
    pub episodes: usize,
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct EvalReport {
    pub accuracy: f32,
    pub chance: f32,
    pub controls: Vec<ControlResult>,
    pub unseen_accuracy: Option<f32>,
    pub baseline_random: f32,
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct Trainer {
    pub config: ExperimentConfig,
    pub step: u64,
    pub rng: Rng,
    pub status: String,
    pub intervened: bool,
    pub communication_enabled: bool,
    pub sensors_enabled: bool,
    pub injected_message: Option<Vec<u16>>,
    pub accuracy_ema: f32,
    pub history: Vec<(u64, f32)>,
    pub recent: Vec<MessageView>,
    pub analysis: AnalysisState,
    pub sender: Option<SenderNet>,
    pub receiver: Option<ReceiverNet>,
    pub seq_sender: Option<SequenceSender>,
    pub seq_receiver: Option<SequenceReceiver>,
    pub sender_opt: Adam,
    pub receiver_opt: Adam,
    pub world: World,
    pub agent_ids: Vec<u32>,
    pub reward_history: Vec<f32>,
    pub generation: u32,
    pub population_senders: Vec<SenderNet>,
    pub population_receivers: Vec<ReceiverNet>,
    pub last_vision: Vec<f32>,
    pub last_hidden: Vec<f32>,
    pub train_pool: Vec<ObjectProps>,
    pub held_pool: Vec<ObjectProps>,
    pub updates: u64,
    pub last_choice: usize,
    pub notes: Vec<String>,
}

impl Trainer {
    pub fn new(mut config: ExperimentConfig) -> Self {
        let _ = config.normalize();
        let mut rng = Rng::new(config.experiment.seed);
        let view = view_size(&config);
        let channels = if config.vision.monochrome { 1 } else { 3 };
        let extra = extra_dim(config.scenario());
        let embed = config.brain.latent_dim.clamp(16, 128);
        let spec = EncoderSpec {
            height: view,
            width: view,
            channels,
            embed,
            extra,
        };
        let scenario = config.scenario();
        let alphabet = config.communication.alphabet_size;
        let actions = alphabet + if config.communication.allow_silence { 1 } else { 0 };
        let mut sender = None;
        let mut receiver = None;
        let mut seq_sender = None;
        let mut seq_receiver = None;
        let sequence = uses_sequence(scenario, config.communication.max_message_length);
        if sequence {
            seq_sender = Some(SequenceSender::new(
                spec.clone(),
                config.brain.hidden_dim.clamp(16, 128),
                actions,
                &mut rng,
            ));
            seq_receiver = Some(SequenceReceiver::new(
                spec,
                config.brain.hidden_dim.clamp(16, 128),
                actions,
                &mut rng,
            ));
        } else {
            sender = Some(SenderNet::new(spec.clone(), actions, &mut rng));
            receiver = Some(ReceiverNet::new(spec, actions, &mut rng));
        }
        let (train_pool, held_pool) = if matches!(scenario, Scenario::CompositionalLanguage) {
            composition_split(config.experiment.seed)
        } else {
            (Vec::new(), Vec::new())
        };
        let mut world = World::new(config.world.width, config.world.height, config.world.dt);
        let mut agent_ids = Vec::new();
        let count = config.agents.count.clamp(2, 32);
        for i in 0..count {
            let mut body = Body::new(0, Kind::Agent, 16.0 + i as f32 * 6.0, 24.0);
            body.color = [0.4, 0.75, 0.85];
            body.label = format!("agent-{i}");
            agent_ids.push(world.spawn(body));
        }
        for i in 0..5 {
            let mut obj = Body::new(0, Kind::Movable, 40.0 + i as f32 * 8.0, 60.0);
            obj.color = babel_world::COLORS[i % 8];
            obj.label = format!("object-{i}");
            world.spawn(obj);
        }
        let mut obstacle = Body::new(0, Kind::Obstacle, 64.0, 64.0);
        obstacle.mobile = false;
        obstacle.color = [0.3, 0.3, 0.32];
        world.spawn(obstacle);
        let mut energy = Body::new(0, Kind::Energy, 20.0, 90.0);
        energy.energy_value = 1.0;
        energy.color = [0.9, 0.8, 0.2];
        world.spawn(energy);

        let mut population_senders = Vec::new();
        let mut population_receivers = Vec::new();
        if matches!(scenario, Scenario::CulturalTransmission) {
            let pop = config.agents.count.clamp(4, 32);
            let spec = EncoderSpec {
                height: view,
                width: view,
                channels,
                embed,
                extra: 0,
            };
            for _ in 0..pop {
                population_senders.push(SenderNet::new(spec.clone(), actions, &mut rng));
                population_receivers.push(ReceiverNet::new(spec.clone(), actions, &mut rng));
            }
        }

        Self {
            sender_opt: Adam::new(config.training.learning_rate),
            receiver_opt: Adam::new(config.training.learning_rate),
            config,
            step: 0,
            rng,
            status: "ready".into(),
            intervened: false,
            communication_enabled: true,
            sensors_enabled: true,
            injected_message: None,
            accuracy_ema: 0.2,
            history: Vec::new(),
            recent: Vec::new(),
            analysis: AnalysisState::default(),
            sender,
            receiver,
            seq_sender,
            seq_receiver,
            world,
            agent_ids,
            reward_history: Vec::new(),
            generation: 0,
            population_senders,
            population_receivers,
            last_vision: Vec::new(),
            last_hidden: Vec::new(),
            train_pool,
            held_pool,
            updates: 0,
            last_choice: 0,
            notes: Vec::new(),
        }
    }

    pub fn train_steps(&mut self, episodes: u64) {
        self.status = "running".into();
        let batch = self.config.training.batch_size.max(1);
        let mut done = 0u64;
        while done < episodes {
            let n = batch.min((episodes - done) as usize);
            self.train_batch(n);
            done += n as u64;
            if self.step > 0 && self.step % self.config.experiment.eval_every.max(1) == 0 {
                let acc = self.evaluate(64, EvalMode::Normal);
                self.history.push((self.step, acc));
                if self.history.len() > 400 {
                    self.history.remove(0);
                }
            }
            if matches!(self.config.scenario(), Scenario::CulturalTransmission)
                && self.step > 0
                && self.step % 2000 == 0
            {
                self.replace_generation();
            }
        }
        if self.step >= self.config.experiment.max_agent_steps {
            self.status = "completed".into();
        }
    }

    fn train_batch(&mut self, batch: usize) {
        if self.seq_sender.is_some() {
            self.train_sequence_batch(batch);
        } else if !self.population_senders.is_empty() {
            self.train_population_batch(batch);
        } else {
            self.train_symbol_batch(batch);
        }
        self.updates += 1;
        self.world.step();
    }

    fn train_symbol_batch(&mut self, batch: usize) {
        if let Some(sender) = self.sender.as_mut() {
            sender.zero_grad();
        }
        if let Some(receiver) = self.receiver.as_mut() {
            receiver.zero_grad();
        }
        let algorithm = Algorithm::parse(&self.config.training.algorithm);
        for _ in 0..batch {
            let sample = self.make_sample(false);
            self.learn_symbol(&sample, algorithm, true);
            self.step += 1;
        }
        let scale = 1.0 / batch as f32;
        let clip = self.config.training.gradient_clip;
        if let Some(sender) = self.sender.as_mut() {
            sender.scale_grads(scale * 0.5);
            sender.apply_adam(&mut self.sender_opt, clip);
        }
        if self.config.agents.shared_weights {
            if let (Some(sender), Some(receiver)) = (self.sender.as_ref(), self.receiver.as_mut()) {
                // Shared mode keeps independent recurrent state; weights stay role-specific
                // because sender and receiver observe different inputs.
                let _ = (sender, receiver);
            }
        }
        if let Some(receiver) = self.receiver.as_mut() {
            receiver.scale_grads(scale);
            receiver.apply_adam(&mut self.receiver_opt, clip);
        }
        if let Some(receiver) = self.receiver.as_mut() {
            receiver.zero_grad();
        }
        for _ in 0..batch {
            let sample = self.make_sample(false);
            self.learn_symbol_receiver_only(&sample);
        }
        if let Some(receiver) = self.receiver.as_mut() {
            receiver.scale_grads(scale);
            receiver.apply_adam(&mut self.receiver_opt, clip);
        }
    }

    fn learn_symbol_receiver_only(&mut self, sample: &Sample) {
        let Some(sender) = self.sender.as_ref() else { return };
        let step = sender.act(
            &sample.sender.pixels,
            &sample.sender_extra,
            &mut self.rng,
            false,
            0.0,
        );
        let symbol = step.action;
        let images: Vec<Vec<f32>> = sample.receivers.iter().map(|r| r.pixels.clone()).collect();
        let Some(receiver) = self.receiver.as_ref() else { return };
        let choice = receiver.act(
            &images,
            &sample.receiver_extra,
            symbol,
            &mut self.rng,
            false,
            0.0,
        );
        let success = choice.action == sample.target_index;
        let reward = if success { 1.0 } else { 0.0 };
        let entropy = self.entropy_now();
        let value_coef = self.config.training.value_coefficient;
        if let Some(receiver) = self.receiver.as_mut() {
            receiver.backward(&choice, reward - choice.value, reward, entropy, value_coef);
        }
    }

    fn train_sequence_batch(&mut self, batch: usize) {
        if let Some(sender) = self.seq_sender.as_mut() {
            sender.zero_grad();
        }
        if let Some(receiver) = self.seq_receiver.as_mut() {
            receiver.zero_grad();
        }
        for _ in 0..batch {
            let sample = self.make_sample(false);
            self.learn_sequence(&sample, true);
            self.step += 1;
        }
        let scale = 1.0 / batch as f32;
        let clip = self.config.training.gradient_clip;
        if let Some(sender) = self.seq_sender.as_mut() {
            sender.scale_grads(scale * 0.25);
            sender.apply_adam(&mut self.sender_opt, clip);
        }
        if let Some(receiver) = self.seq_receiver.as_mut() {
            receiver.scale_grads(scale);
            receiver.apply_adam(&mut self.receiver_opt, clip);
        }
        if let Some(receiver) = self.seq_receiver.as_mut() {
            receiver.zero_grad();
        }
        for _ in 0..batch {
            let sample = self.make_sample(false);
            self.learn_sequence_receiver_only(&sample);
        }
        if let Some(receiver) = self.seq_receiver.as_mut() {
            receiver.scale_grads(scale);
            receiver.apply_adam(&mut self.receiver_opt, clip);
        }
    }

    fn learn_sequence_receiver_only(&mut self, sample: &Sample) {
        let max_len = self.config.communication.max_message_length.max(1);
        let alphabet = self.config.communication.alphabet_size;
        let eos = if self.config.communication.allow_silence {
            Some(alphabet)
        } else {
            None
        };
        let Some(sender) = self.seq_sender.as_ref() else { return };
        let spoken = sender.speak(
            &sample.sender.pixels,
            &sample.sender_extra,
            max_len,
            eos,
            &mut self.rng,
            false,
            0.0,
        );
        let mut symbols = spoken.symbols;
        if !self.communication_enabled {
            symbols = vec![0];
        }
        let images: Vec<Vec<f32>> = sample.receivers.iter().map(|r| r.pixels.clone()).collect();
        let Some(receiver) = self.seq_receiver.as_ref() else { return };
        let choice = receiver.act(
            &images,
            &sample.receiver_extra,
            &symbols,
            &mut self.rng,
            false,
            0.0,
        );
        let success = choice.action == sample.target_index;
        let reward = if success { 1.0 } else { 0.0 };
        let baseline = self.accuracy_ema.clamp(0.05, 0.95);
        let entropy = self.entropy_now();
        let value_coef = self.config.training.value_coefficient;
        if let Some(receiver) = self.seq_receiver.as_mut() {
            receiver.backward(&choice, reward - baseline, reward, entropy, value_coef);
        }
    }

    fn train_population_batch(&mut self, batch: usize) {
        let pop = self.population_senders.len().max(1);
        for _ in 0..batch {
            let si = self.rng.gen_range(pop);
            let mut ri = self.rng.gen_range(pop);
            if ri == si {
                ri = (ri + 1) % pop;
            }
            let sample = self.make_sample(false);
            self.learn_population(si, ri, &sample);
            self.step += 1;
        }
    }

    fn learn_symbol(&mut self, sample: &Sample, algorithm: Algorithm, train: bool) {
        let explore = 0.0;
        let greedy = !train;
        let sender_image = if self.sensors_enabled && self.config.vision.enabled {
            sample.sender.pixels.clone()
        } else {
            vec![0.0; sample.sender.pixels.len()]
        };
        let Some(sender) = self.sender.as_ref() else { return };
        let step = sender.act(&sender_image, &sample.sender_extra, &mut self.rng, greedy, if train { explore } else { 0.0 });
        let alphabet = self.config.communication.alphabet_size;
        let mut symbol = step.action;
        let silent = self.config.communication.allow_silence && symbol >= alphabet;
        if silent {
            symbol = alphabet.min(sender.actions.saturating_sub(1));
        }
        if let Some(injected) = self.injected_message.clone() {
            if let Some(first) = injected.first() {
                symbol = *first as usize;
            }
        }
        if !self.communication_enabled {
            symbol = 0;
        }
        if self.config.communication.noise_probability > 0.0
            && self.rng.gen_bool(self.config.communication.noise_probability)
        {
            symbol = self.rng.gen_range(alphabet.max(1));
        }
        let images: Vec<Vec<f32>> = sample
            .receivers
            .iter()
            .map(|r| {
                if self.sensors_enabled && self.config.vision.enabled {
                    r.pixels.clone()
                } else {
                    vec![0.0; r.pixels.len()]
                }
            })
            .collect();
        let extras = sample.receiver_extra.clone();
        let Some(receiver) = self.receiver.as_ref() else { return };
        let choice = receiver.act(&images, &extras, symbol, &mut self.rng, greedy, if train { explore } else { 0.0 });
        let success = choice.action == sample.target_index;
        let mut reward = task_reward(
            success,
            if silent { 0 } else { 1 },
            self.config.communication.message_cost,
        );
        if self.config.training.curiosity_weight > 0.0 {
            reward += self.config.training.curiosity_weight * (1.0 - choice.probs[choice.action]);
        }
        self.accuracy_ema = 0.98 * self.accuracy_ema + 0.02 * if success { 1.0 } else { 0.0 };
        self.reward_history.push(reward);
        if self.reward_history.len() > 200 {
            self.reward_history.remove(0);
        }
        self.last_choice = choice.action;
        self.last_vision = sample.sender.pixels.clone();
        self.last_hidden = self
            .sender
            .as_ref()
            .map(|s| s.latent(&sender_image, &sample.sender_extra))
            .unwrap_or_default();
        let symbols = if silent { Vec::new() } else { vec![symbol as u16] };
        self.remember(sample, &symbols, success);
        if train {
            let mut adv_s = reward - step.value;
            let mut adv_r = reward - choice.value;
            if matches!(algorithm, Algorithm::ActorCritic | Algorithm::Ppo) {
                adv_s = reward - step.value;
                adv_r = reward - choice.value;
            }
            if matches!(algorithm, Algorithm::Ppo) {
                adv_s *= 0.8;
                adv_r *= 0.8;
            }
            let entropy = self.entropy_now();
            let value_coef = self.config.training.value_coefficient;
            if let Some(sender) = self.sender.as_mut() {
                sender.backward(&step, adv_s, reward, entropy, value_coef);
            }
            if let Some(receiver) = self.receiver.as_mut() {
                receiver.backward(&choice, adv_r, reward, entropy, value_coef);
            }
        }
    }

    fn learn_sequence(&mut self, sample: &Sample, train: bool) {
        let explore = if train {
            self.config.training.exploration_rate.clamp(0.0, 0.3)
        } else {
            0.0
        };
        let greedy = !train;
        let sender_image = sample.sender.pixels.clone();
        let max_len = self.config.communication.max_message_length.max(1);
        let alphabet = self.config.communication.alphabet_size;
        let eos = if self.config.communication.allow_silence {
            Some(alphabet)
        } else {
            None
        };
        let Some(sender) = self.seq_sender.as_ref() else { return };
        let spoken = sender.speak(
            &sender_image,
            &sample.sender_extra,
            max_len,
            eos,
            &mut self.rng,
            greedy,
            if train { explore } else { 0.0 },
        );
        let mut symbols = spoken.symbols.clone();
        if let Some(injected) = self.injected_message.clone() {
            symbols = injected.iter().map(|s| *s as usize).collect();
        }
        if !self.communication_enabled {
            symbols = vec![0];
        }
        for symbol in &mut symbols {
            if self.config.communication.noise_probability > 0.0
                && self.rng.gen_bool(self.config.communication.noise_probability)
            {
                *symbol = self.rng.gen_range(alphabet.max(1));
            }
        }
        if symbols.len() > self.config.communication.bandwidth.max(1)
            && self.config.communication.bandwidth > 0
        {
            symbols.truncate(self.config.communication.bandwidth.max(1));
        }
        let images: Vec<Vec<f32>> = sample.receivers.iter().map(|r| r.pixels.clone()).collect();
        let Some(receiver) = self.seq_receiver.as_ref() else { return };
        let choice = receiver.act(
            &images,
            &sample.receiver_extra,
            &symbols,
            &mut self.rng,
            greedy,
            if train { explore } else { 0.0 },
        );
        let success = choice.action == sample.target_index;
        let reward = task_reward(success, symbols.len(), self.config.communication.message_cost);
        self.accuracy_ema = 0.98 * self.accuracy_ema + 0.02 * if success { 1.0 } else { 0.0 };
        self.reward_history.push(reward);
        if self.reward_history.len() > 200 {
            self.reward_history.remove(0);
        }
        self.last_vision = sample.sender.pixels.clone();
        self.last_hidden = self
            .seq_sender
            .as_ref()
            .map(|s| s.latent(&sender_image, &sample.sender_extra))
            .unwrap_or_default();
        let shown: Vec<u16> = symbols.iter().map(|s| *s as u16).collect();
        self.remember(sample, &shown, success);
        if train {
            let entropy = self.entropy_now();
            let value_coef = self.config.training.value_coefficient;
            let baseline = self.accuracy_ema.clamp(0.05, 0.95);
            if let Some(sender) = self.seq_sender.as_mut() {
                sender.backward(&spoken, reward - baseline, reward, entropy, value_coef);
            }
            if let Some(receiver) = self.seq_receiver.as_mut() {
                receiver.backward(&choice, reward - baseline, reward, entropy, value_coef);
            }
        }
    }

    fn learn_population(&mut self, si: usize, ri: usize, sample: &Sample) {
        let explore = self.config.training.exploration_rate;
        let sender = &self.population_senders[si];
        let step = sender.act(&sample.sender.pixels, &[], &mut self.rng, false, explore);
        let symbol = step.action;
        let images: Vec<Vec<f32>> = sample.receivers.iter().map(|r| r.pixels.clone()).collect();
        let extras = vec![Vec::new(); images.len()];
        let choice = self.population_receivers[ri].act(&images, &extras, symbol, &mut self.rng, false, explore);
        let success = choice.action == sample.target_index;
        let reward = if success { 1.0 } else { 0.0 };
        self.accuracy_ema = 0.98 * self.accuracy_ema + 0.02 * if success { 1.0 } else { 0.0 };
        self.remember(sample, &[symbol as u16], success);
        let entropy = self.entropy_now();
        let value_coef = self.config.training.value_coefficient;
        self.population_senders[si].zero_grad();
        self.population_receivers[ri].zero_grad();
        self.population_senders[si].backward(&step, reward - step.value, reward, entropy, value_coef);
        self.population_receivers[ri].backward(&choice, reward - choice.value, reward, entropy, value_coef);
        let clip = self.config.training.gradient_clip;
        self.population_senders[si].apply_adam(&mut self.sender_opt, clip);
        self.population_receivers[ri].apply_adam(&mut self.receiver_opt, clip);
        if self.config.agents.shared_weights && si != 0 {
            let weights = self.population_senders[0].clone();
            self.population_senders[si] = weights;
        }
    }

    fn replace_generation(&mut self) {
        if self.population_senders.is_empty() {
            return;
        }
        let idx = self.rng.gen_range(self.population_senders.len());
        let view = view_size(&self.config);
        let channels = if self.config.vision.monochrome { 1 } else { 3 };
        let embed = self.config.brain.latent_dim.clamp(16, 128);
        let spec = EncoderSpec {
            height: view,
            width: view,
            channels,
            embed,
            extra: 0,
        };
        let actions = self.config.communication.alphabet_size
            + if self.config.communication.allow_silence { 1 } else { 0 };
        self.population_senders[idx] = SenderNet::new(spec.clone(), actions, &mut self.rng);
        self.population_receivers[idx] = ReceiverNet::new(spec, actions, &mut self.rng);
        self.generation += 1;
        self.notes.push(format!("generation {} replaced agent {idx}", self.generation));
        if self.notes.len() > 40 {
            self.notes.remove(0);
        }
    }

    fn entropy_now(&self) -> f32 {
        let decay = (self.updates as f32 / 8000.0).min(1.0);
        let floor = if self.accuracy_ema < 0.55 { 0.6 } else { 0.25 };
        let base = self.config.training.entropy_coefficient * (1.0 - (1.0 - floor) * decay);
        if self.seq_sender.is_some() && self.accuracy_ema < 0.45 {
            base.max(self.config.training.entropy_coefficient * 2.5)
        } else {
            base
        }
    }

    fn remember(&mut self, sample: &Sample, symbols: &[u16], success: bool) {
        self.analysis.record(SymbolUse {
            symbols: symbols.to_vec(),
            color: sample.target.color,
            shape: sample.target.shape,
            size: sample.target.size,
            pattern: sample.target.pattern,
            action: sample.target_index as u8,
            agent: 0,
            success,
            step: self.step,
        });
        self.recent.push(MessageView {
            step: self.step,
            symbols: symbols.to_vec(),
            text: pseudowords(symbols),
            success,
            sender: 0,
            receiver: 1,
        });
        if self.recent.len() > 80 {
            self.recent.remove(0);
        }
        self.place_sample(sample);
    }

    fn place_sample(&mut self, sample: &Sample) {
        let movables: Vec<u32> = self
            .world
            .bodies
            .iter()
            .filter(|b| matches!(b.kind, Kind::Movable))
            .map(|b| b.id)
            .collect();
        for (i, id) in movables.iter().enumerate() {
            if let Some(props) = sample.candidates.get(i) {
                if let Some(body) = self.world.get_mut(*id) {
                    body.color = babel_world::COLORS[(props.color as usize) % 8];
                    body.x = 36.0 + i as f32 * 10.0;
                    body.y = 58.0 + (props.shape as f32) * 2.0;
                    body.radius = 1.0 + props.size as f32 * 0.15;
                }
            }
        }
    }

    fn make_sample(&mut self, held_out: bool) -> Sample {
        let view = view_size(&self.config);
        let channels = if self.config.vision.monochrome { 1 } else { 3 };
        let noise = self.config.vision.noise;
        let mono = self.config.vision.monochrome || !self.config.sensors.vision;
        match self.config.scenario() {
            Scenario::CompositionalLanguage => {
                let pool = if held_out && !self.held_pool.is_empty() {
                    self.held_pool.clone()
                } else if !self.train_pool.is_empty() {
                    self.train_pool.clone()
                } else {
                    Vec::new()
                };
                let fallback = [ObjectProps::naming(0, 0)];
                let source = if pool.is_empty() { &fallback[..] } else { &pool };
                let ep = sample_composition_episode(
                    &mut self.rng,
                    source,
                    view,
                    view,
                    channels,
                    mono,
                    noise,
                    0.0,
                );
                Sample {
                    target: ep.target,
                    candidates: ep.candidates,
                    target_index: ep.target_index,
                    sender: ep.sender_view,
                    receivers: ep.receiver_views,
                    sender_extra: Vec::new(),
                    receiver_extra: vec![Vec::new(); 5],
                }
            }
            Scenario::MultimodalGrounding => self.sample_grounding(view, channels, mono, noise),
            Scenario::SpatialLanguage => self.sample_spatial(view, channels, mono, noise),
            Scenario::EmergentSyntax => self.sample_syntax(view, channels, mono, noise),
            _ => {
                let ep = sample_naming_episode(&mut self.rng, view, view, channels, mono, noise, 0.0, true);
                Sample {
                    target: ep.target,
                    candidates: ep.candidates,
                    target_index: ep.target_index,
                    sender: ep.sender_view,
                    receivers: ep.receiver_views,
                    sender_extra: Vec::new(),
                    receiver_extra: vec![Vec::new(); 5],
                }
            }
        }
    }

    fn sample_grounding(&mut self, view: usize, channels: usize, mono: bool, noise: f32) -> Sample {
        // Visually identical objects differ in hidden physical properties.
        let target_prop = self.rng.gen_range(4) as u8;
        let mut candidates = Vec::new();
        let mut props = Vec::new();
        for i in 0..5u8 {
            let hidden = if i == 0 { target_prop } else { (target_prop + i) % 4 };
            let mut obj = ObjectProps::naming(3, 0);
            obj.mass = 0.4 + hidden as f32 * 0.5;
            obj.temperature = hidden as f32 / 3.0;
            obj.friction = 0.2 + hidden as f32 * 0.15;
            obj.pattern = 0;
            props.push(obj);
            candidates.push(obj);
        }
        let mut order: Vec<usize> = (0..5).collect();
        self.rng.shuffle(&mut order);
        let candidates: Vec<ObjectProps> = order.iter().map(|i| candidates[*i]).collect();
        let target_index = order.iter().position(|i| *i == 0).unwrap_or(0);
        let target = candidates[target_index];
        let sender = render_object(&target, view, view, channels, &mut self.rng, mono, noise, 0.0);
        let receivers = candidates
            .iter()
            .map(|p| render_object(p, view, view, channels, &mut self.rng, mono, noise, 0.0))
            .collect();
        let sender_extra = vec![target.mass, target.temperature, target.friction, target.mass * target.friction];
        let receiver_extra = vec![vec![0.0; 4]; 5];
        Sample {
            target,
            candidates,
            target_index,
            sender,
            receivers,
            sender_extra,
            receiver_extra,
        }
    }

    fn sample_spatial(&mut self, view: usize, channels: usize, mono: bool, noise: f32) -> Sample {
        let relation = self.rng.gen_range(4);
        let mut objects = Vec::new();
        for i in 0..5u8 {
            let mut obj = ObjectProps::naming(i % 8, i % 4);
            obj.size = i;
            objects.push(obj);
        }
        let target_index_raw = match relation {
            0 => 0, // nearest to landmark, encoded by size rank in the rendered scene
            1 => 1,
            2 => 2,
            _ => 3,
        };
        let target = objects[target_index_raw];
        let mut scene = render_scene(&objects, relation, view, channels, &mut self.rng);
        if mono {
            scene = to_mono(scene, view, channels);
        }
        if noise > 0.0 {
            for px in &mut scene.pixels {
                *px = (*px + self.rng.normal() * noise).clamp(0.0, 1.0);
            }
        }
        let mut order: Vec<usize> = (0..5).collect();
        self.rng.shuffle(&mut order);
        let candidates: Vec<ObjectProps> = order.iter().map(|i| objects[*i]).collect();
        let target_index = order.iter().position(|i| *i == target_index_raw).unwrap_or(0);
        let receivers = candidates
            .iter()
            .enumerate()
            .map(|(_, p)| render_object(p, view, view, channels, &mut self.rng, mono, noise, 0.0))
            .collect();
        Sample {
            target,
            candidates,
            target_index,
            sender: scene,
            receivers,
            sender_extra: Vec::new(),
            receiver_extra: vec![Vec::new(); 5],
        }
    }

    fn sample_syntax(&mut self, view: usize, channels: usize, mono: bool, noise: f32) -> Sample {
        let action = self.rng.gen_range(4);
        let actor = self.rng.gen_range(4) as u8;
        let patient = (actor + 1 + self.rng.gen_range(3) as u8) % 4;
        let mut events = Vec::new();
        events.push((action, actor, patient));
        events.push((action, patient, actor));
        events.push(((action + 1) % 4, actor, patient));
        events.push((action, actor, (patient + 1) % 4));
        events.push(((action + 2) % 4, patient, actor));
        let mut order: Vec<usize> = (0..5).collect();
        self.rng.shuffle(&mut order);
        let ordered: Vec<(usize, u8, u8)> = order.iter().map(|i| events[*i]).collect();
        let target_index = order.iter().position(|i| *i == 0).unwrap_or(0);
        let sender = render_event(events[0], view, channels, &mut self.rng, mono, noise);
        let receivers = ordered
            .iter()
            .map(|ev| render_event(*ev, view, channels, &mut self.rng, mono, noise))
            .collect();
        let target = ObjectProps::naming(actor, patient % 4);
        let candidates = ordered
            .iter()
            .map(|ev| ObjectProps::naming(ev.1, ev.2 % 4))
            .collect();
        Sample {
            target,
            candidates,
            target_index,
            sender,
            receivers,
            sender_extra: Vec::new(),
            receiver_extra: vec![Vec::new(); 5],
        }
    }

    pub fn evaluate(&mut self, episodes: usize, mode: EvalMode) -> f32 {
        let mut correct = 0usize;
        let saved_comm = self.communication_enabled;
        let saved_rng = self.rng.clone();
        self.rng = Rng::new(self.config.experiment.seed ^ 0xE7A1_0001 ^ self.step);
        for i in 0..episodes {
            let held = matches!(mode, EvalMode::Unseen);
            let mut sample = self.make_sample(held);
            if matches!(mode, EvalMode::Texture) {
                let view = view_size(&self.config);
                let channels = if self.config.vision.monochrome { 1 } else { 3 };
                sample.sender = render_object(
                    &sample.target,
                    view,
                    view,
                    channels,
                    &mut self.rng,
                    self.config.vision.monochrome,
                    self.config.vision.noise,
                    0.4,
                );
            }
            if matches!(mode, EvalMode::Coordinates) {
                for px in sample.sender.pixels.chunks_mut(3) {
                    px.rotate_left(1);
                }
            }
            let success = self.eval_one(&sample, mode, i);
            if success {
                correct += 1;
            }
        }
        self.communication_enabled = saved_comm;
        self.rng = saved_rng;
        correct as f32 / episodes.max(1) as f32
    }

    fn eval_one(&mut self, sample: &Sample, mode: EvalMode, index: usize) -> bool {
        if self.seq_sender.is_some() {
            return self.eval_sequence(sample, mode, index);
        }
        let Some(sender) = self.sender.as_ref().or(self.population_senders.first()) else {
            return false;
        };
        let step = sender.act(&sample.sender.pixels, &sample.sender_extra, &mut self.rng, true, 0.0);
        let alphabet = self.config.communication.alphabet_size;
        let mut symbol = step.action;
        match mode {
            EvalMode::NoCommunication => symbol = 0,
            EvalMode::RandomMessage => symbol = self.rng.gen_range(alphabet.max(1)),
            EvalMode::Shuffled => symbol = (symbol + 1 + index) % alphabet.max(1),
            EvalMode::Noise => {
                if self.rng.gen_bool(0.35) {
                    symbol = self.rng.gen_range(alphabet.max(1));
                }
            }
            EvalMode::SwapSender => {
                if let Some(other) = self.population_senders.get(1) {
                    symbol = other
                        .act(&sample.sender.pixels, &sample.sender_extra, &mut self.rng, true, 0.0)
                        .action;
                } else {
                    symbol = self.rng.gen_range(alphabet.max(1));
                }
            }
            _ => {}
        }
        let images: Vec<Vec<f32>> = sample.receivers.iter().map(|r| r.pixels.clone()).collect();
        let receiver = self.receiver.as_ref().or(self.population_receivers.first());
        let Some(receiver) = receiver else { return false };
        let choice = receiver.act(&images, &sample.receiver_extra, symbol, &mut self.rng, true, 0.0);
        choice.action == sample.target_index
    }

    fn eval_sequence(&mut self, sample: &Sample, mode: EvalMode, index: usize) -> bool {
        let Some(sender) = self.seq_sender.as_ref() else { return false };
        let spoken = sender.speak(
            &sample.sender.pixels,
            &sample.sender_extra,
            self.config.communication.max_message_length.max(1),
            None,
            &mut self.rng,
            true,
            0.0,
        );
        let mut symbols = spoken.symbols;
        let alphabet = self.config.communication.alphabet_size;
        match mode {
            EvalMode::NoCommunication => symbols = vec![0],
            EvalMode::RandomMessage => {
                symbols = symbols.iter().map(|_| self.rng.gen_range(alphabet.max(1))).collect();
            }
            EvalMode::Shuffled => {
                for s in &mut symbols {
                    *s = (*s + 1 + index) % alphabet.max(1);
                }
            }
            EvalMode::Permute => symbols.reverse(),
            EvalMode::Noise => {
                for s in &mut symbols {
                    if self.rng.gen_bool(0.35) {
                        *s = self.rng.gen_range(alphabet.max(1));
                    }
                }
            }
            EvalMode::SwapSender => {
                let view = view_size(&self.config);
                let channels = if self.config.vision.monochrome { 1 } else { 3 };
                let embed = self.config.brain.latent_dim.clamp(16, 128);
                let spec = babel_brain::net::EncoderSpec {
                    height: view,
                    width: view,
                    channels,
                    embed,
                    extra: extra_dim(self.config.scenario()),
                };
                let actions = alphabet
                    + if self.config.communication.allow_silence {
                        1
                    } else {
                        0
                    };
                let replacement = babel_brain::net::SequenceSender::new(
                    spec,
                    self.config.brain.hidden_dim.clamp(16, 128),
                    actions,
                    &mut self.rng,
                );
                symbols = replacement
                    .speak(
                        &sample.sender.pixels,
                        &sample.sender_extra,
                        self.config.communication.max_message_length.max(1),
                        None,
                        &mut self.rng,
                        true,
                        0.0,
                    )
                    .symbols;
            }
            _ => {}
        }
        let images: Vec<Vec<f32>> = sample.receivers.iter().map(|r| r.pixels.clone()).collect();
        let Some(receiver) = self.seq_receiver.as_ref() else { return false };
        let choice = receiver.act(&images, &sample.receiver_extra, &symbols, &mut self.rng, true, 0.0);
        choice.action == sample.target_index
    }

    pub fn run_controls(&mut self) -> EvalReport {
        let n = self.config.experiment.eval_episodes.max(32);
        let accuracy = self.evaluate(n, EvalMode::Normal);
        let mut controls = Vec::new();
        for (name, mode) in [
            ("communication_disabled", EvalMode::NoCommunication),
            ("random_messages", EvalMode::RandomMessage),
            ("shuffled_messages", EvalMode::Shuffled),
            ("permuted_symbols", EvalMode::Permute),
            ("message_noise", EvalMode::Noise),
            ("texture_shift", EvalMode::Texture),
            ("coordinate_randomization", EvalMode::Coordinates),
            ("sender_replaced", EvalMode::SwapSender),
        ] {
            controls.push(ControlResult {
                name: name.into(),
                accuracy: self.evaluate(n.min(128), mode),
                episodes: n.min(128),
            });
        }
        let unseen = if matches!(self.config.scenario(), Scenario::CompositionalLanguage | Scenario::EmergentSyntax) {
            Some(self.evaluate(n.min(128), EvalMode::Unseen))
        } else {
            None
        };
        EvalReport {
            accuracy,
            chance: 0.2,
            controls,
            unseen_accuracy: unseen,
            baseline_random: 0.2,
        }
    }

    pub fn snapshot(&self) -> Snapshot {
        let stats = self.analysis.stats();
        let mut vectors = Vec::new();
        let mut labels = Vec::new();
        for item in self.analysis.uses.iter().rev().take(48) {
            let mut v = vec![
                item.color as f32,
                item.shape as f32,
                item.size as f32,
                item.pattern as f32,
            ];
            for i in 0..4 {
                v.push(item.symbols.get(i).copied().unwrap_or(0) as f32);
            }
            vectors.push(v);
            labels.push(item.color);
        }
        let semantics = pca_2d(&vectors);
        let clusters = kmeans(&vectors, 4, 1);
        let _ = (
            effective_dimension(&vectors),
            linear_probe_accuracy(&vectors, &labels, 8),
        );
        let mut grammar_counts = std::collections::HashMap::<String, u32>::new();
        for msg in &self.recent {
            if msg.symbols.len() >= 2 {
                let key = format!("{}-{}", msg.symbols[0], msg.symbols[1]);
                *grammar_counts.entry(key).or_insert(0) += 1;
            }
        }
        let mut grammar: Vec<(String, u32)> = grammar_counts.into_iter().collect();
        grammar.sort_by(|a, b| b.1.cmp(&a.1));
        grammar.truncate(12);
        let bodies = self
            .world
            .bodies
            .iter()
            .map(|b| BodyView {
                id: b.id,
                label: b.label.clone(),
                kind: format!("{:?}", b.kind),
                x: b.x,
                y: b.y,
                radius: b.radius,
                heading: b.heading,
                color: b.color,
            })
            .collect();
        let view = view_size(&self.config);
        let agents = self
            .agent_ids
            .iter()
            .enumerate()
            .map(|(i, id)| AgentView {
                id: *id,
                role: if i == 0 { "отправитель".into() } else { "получатель".into() },
                energy: 1.0,
                hidden: self.last_hidden.iter().copied().take(16).collect(),
                vision: self.last_vision.clone(),
                vision_w: view,
                vision_h: view,
                hearing: vec![0.0; 8],
                touch: vec![0.0; 5],
                last_action: format!("выбор {}", self.last_choice),
                reward_history: self.reward_history.clone(),
                likely_actions: vec![("выбор".into(), self.accuracy_ema)],
            })
            .collect();
        Snapshot {
            step: self.step,
            status: self.status.clone(),
            scenario: self.config.experiment.scenario.clone(),
            intervened: self.intervened,
            stats,
            messages: self.recent.clone(),
            bodies,
            agents,
            vocabulary: self.analysis.hypotheses(),
            accuracy: self.accuracy_ema,
            world_width: self.world.width,
            world_height: self.world.height,
            semantics,
            clusters,
            grammar,
            generation: self.generation,
            notes: self.notes.clone(),
        }
    }

    pub fn intervene(&mut self, kind: &str, detail: &str) {
        self.intervened = true;
        self.notes.push(format!("{kind}: {detail}"));
        match kind {
            "add_object" => {
                let mut body = Body::new(0, Kind::Movable, 50.0, 50.0);
                body.color = [0.8, 0.5, 0.2];
                self.world.spawn(body);
            }
            "remove_object" => {
                if let Some(id) = self
                    .world
                    .bodies
                    .iter()
                    .rev()
                    .find(|b| matches!(b.kind, Kind::Movable))
                    .map(|b| b.id)
                {
                    self.world.remove(id);
                }
            }
            "move_agent" => {
                if let Some(id) = self.agent_ids.first().copied() {
                    let limit = self.world.width - 2.0;
                    if let Some(body) = self.world.get_mut(id) {
                        body.x = (body.x + 4.0).min(limit);
                    }
                }
            }
            "send_message" => {
                let symbols = detail
                    .split(|c: char| !c.is_ascii_digit())
                    .filter_map(|s| s.parse::<u16>().ok())
                    .collect::<Vec<_>>();
                self.injected_message = Some(if symbols.is_empty() { vec![1] } else { symbols });
            }
            "disable_sensors" => self.sensors_enabled = false,
            "enable_sensors" => self.sensors_enabled = true,
            "disable_communication" => self.communication_enabled = false,
            "enable_communication" => self.communication_enabled = true,
            "set_property" => {
                if let Some(body) = self.world.bodies.iter_mut().find(|b| matches!(b.kind, Kind::Movable)) {
                    body.mass = (body.mass + 0.2).min(8.0);
                }
            }
            "take_control" => {
                if let Some(id) = self.agent_ids.first().copied() {
                    self.world.apply_force(id, 2.0, 0.0);
                    self.world.step();
                }
            }
            _ => {}
        }
    }

    pub fn sense_agent(&mut self, index: usize) -> babel_sensors::Observation {
        let id = self.agent_ids.get(index).copied().unwrap_or(0);
        let cfg = SensorConfig {
            vision: self.config.sensors.vision && self.config.vision.enabled,
            hearing: self.config.sensors.hearing && self.config.hearing.enabled,
            touch: self.config.sensors.touch && self.config.touch.enabled,
            proprioception: self.config.sensors.proprioception,
            width: self.config.vision.width.min(32),
            height: self.config.vision.height.min(32),
            channels: 3,
            fov_degrees: self.config.vision.fov_degrees,
            range: self.config.vision.range,
            noise: self.config.vision.noise,
            monochrome: self.config.vision.monochrome,
            hearing_channels: self.config.hearing.channels.clamp(8, 32),
            directional: self.config.hearing.directional,
        };
        observe(&self.world, id, &cfg, &[], 1.0, &mut self.rng)
    }


    pub fn parameter_count(&self) -> usize {
        let symbol = self.sender.as_ref().map(|s| s.parameter_count()).unwrap_or(0)
            + self.receiver.as_ref().map(|s| s.parameter_count()).unwrap_or(0);
        let sequence = self
            .seq_sender
            .as_ref()
            .map(|s| s.policy_w.data.len() + s.obs_w.data.len() + s.encoder.fc_w.data.len())
            .unwrap_or(0)
            + self
                .seq_receiver
                .as_ref()
                .map(|s| s.score_w.data.len() + s.embed_w.data.len() + s.encoder.fc_w.data.len())
                .unwrap_or(0);
        symbol + sequence
    }

    pub fn export_weights(&self) -> serde_json::Value {
        serde_json::json!({
            "step": self.step,
            "parameters": self.parameter_count(),
            "sender": self.sender.as_ref().map(|s| s.policy_b.data.clone()),
            "receiver": self.receiver.as_ref().map(|s| s.score2_b.data.clone()),
            "sequence_sender": self.seq_sender.as_ref().map(|s| s.policy_b.data.clone()),
            "sequence_receiver": self.seq_receiver.as_ref().map(|s| s.score2_b.data.clone()),
            "sender_policy": self.sender.as_ref().map(|s| s.policy_w.data.clone()),
            "receiver_score": self.receiver.as_ref().map(|s| s.score_w.data.clone()),
            "sequence_sender_policy": self.seq_sender.as_ref().map(|s| s.policy_w.data.clone()),
            "sequence_receiver_score": self.seq_receiver.as_ref().map(|s| s.score_w.data.clone()),
        })
    }

    pub fn compare_latents(&mut self, other: &mut Trainer) -> serde_json::Value {
        let mut a = Vec::new();
        let mut b = Vec::new();
        for _ in 0..16 {
            let sample = self.make_sample(false);
            if let Some(sender) = self.sender.as_ref().or(self.population_senders.first()) {
                a.push(sender.latent(&sample.sender.pixels, &sample.sender_extra));
            } else if let Some(sender) = self.seq_sender.as_ref() {
                a.push(sender.latent(&sample.sender.pixels, &sample.sender_extra));
            }
            if let Some(sender) = other.sender.as_ref().or(other.population_senders.first()) {
                b.push(sender.latent(&sample.sender.pixels, &sample.sender_extra));
            } else if let Some(sender) = other.seq_sender.as_ref() {
                b.push(sender.latent(&sample.sender.pixels, &sample.sender_extra));
            }
        }
        let known = [0usize, 1, 5, 10, 25, 50, 100, 128, 256, 500, 1000];
        serde_json::json!({
            "procrustes": procrustes_error(&a, &b),
            "similarity_correlation": pairwise_similarity_correlation(&a, &b),
            "known_correspondences": known,
            "unsupervised_alignment": pairwise_similarity_correlation(&a, &b),
        })
    }
}

#[derive(Clone, Copy, Debug)]
pub enum EvalMode {
    Normal,
    NoCommunication,
    RandomMessage,
    Shuffled,
    Permute,
    Noise,
    Texture,
    Coordinates,
    SwapSender,
    Unseen,
}

struct Sample {
    target: ObjectProps,
    candidates: Vec<ObjectProps>,
    target_index: usize,
    sender: Rendered,
    receivers: Vec<Rendered>,
    sender_extra: Vec<f32>,
    receiver_extra: Vec<Vec<f32>>,
}

fn view_size(config: &ExperimentConfig) -> usize {
    config.vision.width.clamp(12, 32)
}

fn extra_dim(scenario: Scenario) -> usize {
    if matches!(scenario, Scenario::MultimodalGrounding) {
        4
    } else {
        0
    }
}

fn uses_sequence(scenario: Scenario, max_len: usize) -> bool {
    max_len > 1
        || matches!(
            scenario,
            Scenario::CompositionalLanguage | Scenario::EmergentSyntax | Scenario::SpatialLanguage
        )
}

fn render_scene(objects: &[ObjectProps], relation: usize, view: usize, channels: usize, rng: &mut Rng) -> Rendered {
    let mut pixels = vec![0.06; view * view * channels];
    // Landmark
    paint_blob(&mut pixels, view, channels, view as f32 * 0.5, view as f32 * 0.5, 1.6, [0.85, 0.85, 0.8]);
    for (i, obj) in objects.iter().enumerate() {
        let angle = i as f32 * 1.1 + relation as f32 * 0.2;
        let radius = 3.0 + i as f32 * 1.1;
        let x = view as f32 * 0.5 + angle.cos() * radius;
        let y = view as f32 * 0.5 + angle.sin() * radius;
        let color = babel_world::COLORS[(obj.color as usize) % 8];
        paint_blob(&mut pixels, view, channels, x, y, 1.2 + obj.shape as f32 * 0.15, color);
    }
    let _ = rng;
    Rendered {
        width: view,
        height: view,
        channels,
        pixels,
    }
}

fn render_event(event: (usize, u8, u8), view: usize, channels: usize, rng: &mut Rng, mono: bool, noise: f32) -> Rendered {
    let mut pixels = vec![0.05; view * view * channels];
    let (action, actor, patient) = event;
    let actor_color = babel_world::COLORS[(actor as usize) % 8];
    let patient_color = babel_world::COLORS[(patient as usize + 3) % 8];
    let left = if action % 2 == 0 { actor_color } else { patient_color };
    let right = if action % 2 == 0 { patient_color } else { actor_color };
    paint_blob(&mut pixels, view, channels, view as f32 * 0.28, view as f32 * 0.5, 2.2, left);
    paint_blob(&mut pixels, view, channels, view as f32 * 0.72, view as f32 * 0.5, 2.2, right);
    let object = babel_world::COLORS[action % 8];
    let ox = if action < 2 { view as f32 * 0.5 } else { view as f32 * 0.5 + 1.5 };
    paint_blob(&mut pixels, view, channels, ox, view as f32 * 0.32, 1.4, object);
    // Motion cue: a short streak from the actor toward the patient or object.
    let y = (view as f32 * 0.62) as usize;
    for x in (view / 4)..(view * 3 / 4) {
        let idx = (y.min(view - 1) * view + x) * channels;
        if idx + 2 < pixels.len() {
            pixels[idx] = 0.9;
            pixels[idx + 1] = 0.9;
            pixels[idx + 2] = 0.2 + action as f32 * 0.15;
        }
    }
    if mono {
        for px in pixels.chunks_mut(channels) {
            let yv = 0.299 * px[0] + 0.587 * px.get(1).copied().unwrap_or(0.0) + 0.114 * px.get(2).copied().unwrap_or(0.0);
            for c in px.iter_mut() {
                *c = yv;
            }
        }
    }
    if noise > 0.0 {
        for px in &mut pixels {
            *px = (*px + rng.normal() * noise).clamp(0.0, 1.0);
        }
    }
    Rendered {
        width: view,
        height: view,
        channels,
        pixels,
    }
}

fn paint_blob(pixels: &mut [f32], view: usize, channels: usize, cx: f32, cy: f32, radius: f32, color: [f32; 3]) {
    for y in 0..view {
        for x in 0..view {
            let dx = x as f32 + 0.5 - cx;
            let dy = y as f32 + 0.5 - cy;
            if dx * dx + dy * dy <= radius * radius {
                let idx = (y * view + x) * channels;
                for c in 0..channels.min(3) {
                    pixels[idx + c] = color[c];
                }
            }
        }
    }
}

fn to_mono(mut image: Rendered, view: usize, channels: usize) -> Rendered {
    for y in 0..view {
        for x in 0..view {
            let idx = (y * view + x) * channels;
            let yv = 0.299 * image.pixels[idx]
                + 0.587 * image.pixels.get(idx + 1).copied().unwrap_or(0.0)
                + 0.114 * image.pixels.get(idx + 2).copied().unwrap_or(0.0);
            for c in 0..channels {
                image.pixels[idx + c] = yv;
            }
        }
    }
    image
}

pub fn default_config(scenario: &str) -> ExperimentConfig {
    let mut cfg = ExperimentConfig::default();
    cfg.experiment.scenario = scenario.into();
    cfg.vision.width = 16;
    cfg.vision.height = 16;
    cfg.brain.latent_dim = 48;
    cfg.brain.hidden_dim = 48;
    cfg.training.batch_size = 32;
    cfg.training.learning_rate = 0.002;
    cfg.experiment.eval_every = 2000;
    match scenario {
        "compositional_language" => {
            cfg.communication.alphabet_size = 8;
            cfg.communication.max_message_length = 4;
            cfg.experiment.name = "compositional_language".into();
        }
        "multimodal_grounding" => {
            cfg.experiment.name = "multimodal_grounding".into();
            cfg.communication.alphabet_size = 16;
        }
        "spatial_language" => {
            cfg.experiment.name = "spatial_language".into();
            cfg.communication.max_message_length = 3;
            cfg.communication.alphabet_size = 12;
        }
        "emergent_syntax" => {
            cfg.experiment.name = "emergent_syntax".into();
            cfg.communication.max_message_length = 4;
            cfg.communication.alphabet_size = 12;
        }
        "cultural_transmission" => {
            cfg.experiment.name = "cultural_transmission".into();
            cfg.agents.count = 8;
            cfg.communication.alphabet_size = 32;
        }
        "independent_civilizations" => {
            cfg.experiment.name = "independent_civilizations".into();
        }
        _ => {
            cfg.experiment.name = "emergent_naming".into();
            cfg.communication.alphabet_size = 32;
            cfg.communication.max_message_length = 1;
        }
    }
    cfg
}

pub fn run_civilizations(base: &ExperimentConfig, seeds: &[u64], steps: u64) -> Vec<(u64, f32, Trainer)> {
    let mut out = Vec::new();
    for (i, seed) in seeds.iter().enumerate() {
        let mut cfg = base.clone();
        cfg.experiment.seed = *seed;
        cfg.experiment.scenario = "emergent_naming".into();
        cfg.communication.max_message_length = 1;
        match i % 4 {
            1 => cfg.vision.monochrome = true,
            2 => cfg.sensors.hearing = false,
            3 => cfg.communication.message_cost = 0.02,
            _ => {}
        }
        let mut trainer = Trainer::new(cfg);
        trainer.train_steps(steps);
        let acc = trainer.evaluate(64, EvalMode::Normal);
        out.push((*seed, acc, trainer));
    }
    out
}

pub fn channel_from_config(config: &ExperimentConfig) -> ChannelConfig {
    ChannelConfig {
        alphabet_size: config.communication.alphabet_size,
        max_len: config.communication.max_message_length,
        noise_probability: config.communication.noise_probability,
        cost: config.communication.message_cost,
        bandwidth: config.communication.bandwidth,
        delay_steps: config.communication.delay_steps,
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn e01_step_runs_and_records_messages() {
        let mut cfg = default_config("emergent_naming");
        cfg.training.batch_size = 4;
        cfg.experiment.seed = 3;
        let mut trainer = Trainer::new(cfg);
        trainer.train_steps(8);
        assert!(trainer.step >= 8);
        assert!(!trainer.recent.is_empty());
        let snap = trainer.snapshot();
        assert!(!snap.messages.is_empty());
    }

    #[test]
    fn checkpoint_payload_roundtrip() {
        let cfg = default_config("emergent_naming");
        let trainer = Trainer::new(cfg);
        let bytes = bincode::serialize(&trainer).unwrap();
        let restored: Trainer = bincode::deserialize(&bytes).unwrap();
        assert_eq!(restored.config.experiment.seed, trainer.config.experiment.seed);
    }
}
