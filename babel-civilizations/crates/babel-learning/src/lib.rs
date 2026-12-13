use serde::{Deserialize, Serialize};

#[derive(Clone, Copy, Debug, Serialize, Deserialize, PartialEq, Eq)]
pub enum Algorithm {
    Reinforce,
    ActorCritic,
    Ppo,
    GumbelSoftmax,
}

impl Algorithm {
    pub fn parse(name: &str) -> Self {
        match name {
            "actor_critic" | "actor-critic" => Self::ActorCritic,
            "ppo" => Self::Ppo,
            "gumbel" | "gumbel_softmax" | "gumbel-softmax" => Self::GumbelSoftmax,
            _ => Self::Reinforce,
        }
    }
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct Transition {
    pub reward: f32,
    pub value: f32,
    pub log_prob: f32,
    pub done: bool,
}

pub fn discounted_returns(rewards: &[f32], gamma: f32) -> Vec<f32> {
    let mut out = vec![0.0; rewards.len()];
    let mut acc = 0.0;
    for i in (0..rewards.len()).rev() {
        acc = rewards[i] + gamma * acc;
        out[i] = acc;
    }
    out
}

pub fn advantages(returns: &[f32], values: &[f32]) -> Vec<f32> {
    returns.iter().zip(values.iter()).map(|(r, v)| r - v).collect()
}

pub fn normalize(values: &mut [f32]) {
    if values.is_empty() {
        return;
    }
    let mean = values.iter().sum::<f32>() / values.len() as f32;
    let var = values.iter().map(|v| (v - mean) * (v - mean)).sum::<f32>() / values.len() as f32;
    let std = var.sqrt().max(1e-6);
    for v in values.iter_mut() {
        *v = (*v - mean) / std;
    }
}

/// PPO clipped surrogate. Returns the clipped advantage used as the policy weight.
pub fn ppo_weight(new_log_prob: f32, old_log_prob: f32, advantage: f32, clip: f32) -> f32 {
    let ratio = (new_log_prob - old_log_prob).exp();
    let unclipped = ratio * advantage;
    let clipped = ratio.clamp(1.0 - clip, 1.0 + clip) * advantage;
    if advantage >= 0.0 {
        unclipped.min(clipped) / ratio.max(1e-6)
    } else {
        unclipped.max(clipped) / ratio.max(1e-6)
    }
}

pub fn gumbel(u: f32) -> f32 {
    let u = u.clamp(1e-6, 1.0 - 1e-6);
    -(-u.ln()).ln()
}

pub fn gumbel_softmax(logits: &[f32], temperature: f32, noise: &[f32]) -> Vec<f32> {
    let mut scores: Vec<f32> = logits
        .iter()
        .zip(noise.iter())
        .map(|(l, n)| (l + gumbel(*n)) / temperature.max(1e-3))
        .collect();
    let max = scores.iter().copied().fold(f32::NEG_INFINITY, f32::max);
    let mut sum = 0.0;
    for s in &mut scores {
        *s = (*s - max).exp();
        sum += *s;
    }
    for s in &mut scores {
        *s /= sum.max(1e-8);
    }
    scores
}

pub fn task_reward(success: bool, message_len: usize, message_cost: f32) -> f32 {
    let base = if success { 1.0 } else { 0.0 };
    base - message_cost * message_len as f32
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn returns_accumulate() {
        let r = discounted_returns(&[1.0, 1.0], 0.5);
        assert!((r[0] - 1.5).abs() < 1e-5);
        assert!((r[1] - 1.0).abs() < 1e-5);
    }

    #[test]
    fn reward_depends_on_success_not_labels() {
        assert!(task_reward(true, 1, 0.0) > task_reward(false, 1, 0.0));
        assert!(task_reward(true, 2, 0.1) < task_reward(true, 1, 0.1));
    }
}
