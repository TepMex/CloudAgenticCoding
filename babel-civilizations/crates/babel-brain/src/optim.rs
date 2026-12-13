use serde::{Deserialize, Serialize};

use crate::layers::Param;

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct Adam {
    pub lr: f32,
    pub beta1: f32,
    pub beta2: f32,
    pub eps: f32,
    pub step: u64,
}

impl Adam {
    pub fn new(lr: f32) -> Self {
        Self {
            lr,
            beta1: 0.9,
            beta2: 0.999,
            eps: 1e-8,
            step: 0,
        }
    }

    pub fn update(&mut self, params: &mut [Param], clip: f32) {
        self.step += 1;
        if clip > 0.0 {
            let mut norm = 0.0f32;
            for p in params.iter() {
                for g in &p.grad {
                    norm += g * g;
                }
            }
            norm = norm.sqrt();
            if norm > clip {
                let scale = clip / (norm + 1e-8);
                for p in params.iter_mut() {
                    for g in &mut p.grad {
                        *g *= scale;
                    }
                }
            }
        }
        let b1 = self.beta1;
        let b2 = self.beta2;
        let t = self.step as i32;
        let lr_t = self.lr * (1.0 - b2.powi(t)).sqrt() / (1.0 - b1.powi(t));
        for p in params.iter_mut() {
            for i in 0..p.data.len() {
                let g = p.grad[i];
                p.m[i] = b1 * p.m[i] + (1.0 - b1) * g;
                p.v[i] = b2 * p.v[i] + (1.0 - b2) * g * g;
                p.data[i] -= lr_t * p.m[i] / (p.v[i].sqrt() + self.eps);
                p.grad[i] = 0.0;
            }
        }
    }
}
