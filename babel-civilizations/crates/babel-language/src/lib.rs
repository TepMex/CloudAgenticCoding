use babel_core::Rng;
use serde::{Deserialize, Serialize};

const SYLLABLES: [&str; 32] = [
    "ka", "lo", "mi", "tu", "ne", "sa", "ri", "vo", "pe", "du", "ha", "qi", "zo", "fe", "wu", "ya",
    "bo", "ci", "ge", "ju", "ko", "li", "mu", "na", "po", "re", "su", "ta", "vi", "we", "xo", "zu",
];

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct Message {
    pub symbols: Vec<u16>,
    pub sender: u32,
    pub receiver: Option<u32>,
    pub silent: bool,
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct ChannelConfig {
    pub alphabet_size: usize,
    pub max_len: usize,
    pub noise_probability: f32,
    pub cost: f32,
    pub bandwidth: usize,
    pub delay_steps: usize,
}

pub fn transmit(message: &Message, cfg: &ChannelConfig, rng: &mut Rng, distance: f32, range: f32) -> Message {
    if distance > range {
        return Message {
            symbols: Vec::new(),
            sender: message.sender,
            receiver: message.receiver,
            silent: true,
        };
    }
    let mut symbols = message.symbols.clone();
    if cfg.bandwidth > 0 && symbols.len() > cfg.bandwidth {
        symbols.truncate(cfg.bandwidth);
    }
    if symbols.len() > cfg.max_len {
        symbols.truncate(cfg.max_len);
    }
    for symbol in &mut symbols {
        if cfg.noise_probability > 0.0 && rng.gen_bool(cfg.noise_probability) {
            *symbol = rng.gen_range(cfg.alphabet_size) as u16;
        }
    }
    Message {
        silent: symbols.is_empty(),
        symbols,
        sender: message.sender,
        receiver: message.receiver,
    }
}

pub fn pseudowords(symbols: &[u16]) -> String {
    if symbols.is_empty() {
        return "∅".into();
    }
    symbols
        .iter()
        .map(|s| SYLLABLES[(*s as usize) % SYLLABLES.len()])
        .collect::<Vec<_>>()
        .join("")
}

pub fn permute_symbols(symbols: &[u16], rng: &mut Rng) -> Vec<u16> {
    let mut out = symbols.to_vec();
    rng.shuffle(&mut out);
    out
}

pub fn random_symbols(len: usize, alphabet: usize, rng: &mut Rng) -> Vec<u16> {
    (0..len.max(1)).map(|_| rng.gen_range(alphabet) as u16).collect()
}

#[derive(Clone, Debug, Default, Serialize, Deserialize)]
pub struct DelayQueue {
    pub pending: Vec<(usize, Message)>,
}

impl DelayQueue {
    pub fn push(&mut self, delay: usize, message: Message) -> Option<Message> {
        if delay == 0 {
            return Some(message);
        }
        self.pending.push((delay, message));
        None
    }

    pub fn tick(&mut self) -> Vec<Message> {
        let mut ready = Vec::new();
        for item in &mut self.pending {
            if item.0 > 0 {
                item.0 -= 1;
            }
        }
        self.pending.retain(|item| {
            if item.0 == 0 {
                ready.push(item.1.clone());
                false
            } else {
                true
            }
        });
        ready
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn noise_can_change_symbols() {
        let mut rng = Rng::new(3);
        let msg = Message {
            symbols: vec![1, 2, 3],
            sender: 1,
            receiver: Some(2),
            silent: false,
        };
        let cfg = ChannelConfig {
            alphabet_size: 8,
            max_len: 4,
            noise_probability: 1.0,
            cost: 0.0,
            bandwidth: 8,
            delay_steps: 0,
        };
        let out = transmit(&msg, &cfg, &mut rng, 1.0, 10.0);
        assert_eq!(out.symbols.len(), 3);
    }

    #[test]
    fn out_of_range_is_silent() {
        let mut rng = Rng::new(1);
        let msg = Message {
            symbols: vec![1],
            sender: 1,
            receiver: None,
            silent: false,
        };
        let cfg = ChannelConfig {
            alphabet_size: 8,
            max_len: 2,
            noise_probability: 0.0,
            cost: 0.0,
            bandwidth: 4,
            delay_steps: 0,
        };
        let out = transmit(&msg, &cfg, &mut rng, 50.0, 10.0);
        assert!(out.silent);
    }
}
