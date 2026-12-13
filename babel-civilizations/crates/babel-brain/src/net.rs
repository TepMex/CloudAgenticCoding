use babel_core::Rng;
use serde::{Deserialize, Serialize};

use crate::layers::{
    argmax, conv_backward, conv_forward, hwc_to_chw, linear_backward, linear_forward, policy_grad,
    relu, sample_categorical, sigmoid, softmax, ConvCache, Param,
};
use crate::optim::Adam;

fn scale_param(param: &mut Param, scale: f32) {
    for g in &mut param.grad {
        *g *= scale;
    }
}

fn apply_ptrs(ptrs: Vec<*mut Param>, opt: &mut Adam, clip: f32) {
    unsafe {
        let mut params: Vec<Param> = ptrs.iter().map(|p| (**p).clone()).collect();
        opt.update(&mut params, clip);
        for (ptr, updated) in ptrs.into_iter().zip(params.into_iter()) {
            *ptr = updated;
        }
    }
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct EncoderSpec {
    pub height: usize,
    pub width: usize,
    pub channels: usize,
    pub embed: usize,
    pub extra: usize,
}

impl EncoderSpec {
    fn flat(&self) -> usize {
        let h1 = (self.height.saturating_sub(3)) / 2 + 1;
        let w1 = (self.width.saturating_sub(3)) / 2 + 1;
        let h2 = (h1.saturating_sub(3)) / 2 + 1;
        let w2 = (w1.saturating_sub(3)) / 2 + 1;
        16 * h2.max(1) * w2.max(1)
    }
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct VisionEncoder {
    pub spec: EncoderSpec,
    pub conv1_w: Param,
    pub conv1_b: Param,
    pub conv2_w: Param,
    pub conv2_b: Param,
    pub fc_w: Param,
    pub fc_b: Param,
}

#[derive(Clone, Debug)]
struct EncCache {
    chw: Vec<f32>,
    c1: ConvCache,
    c2: ConvCache,
    flat: Vec<f32>,
    pre: Vec<f32>,
    embed: Vec<f32>,
}

impl VisionEncoder {
    pub fn new(spec: EncoderSpec, rng: &mut Rng) -> Self {
        let flat = spec.flat();
        let inn = flat + spec.extra + spec.channels * 2;
        Self {
            conv1_w: Param::random(
                8 * spec.channels * 9,
                (2.0 / (spec.channels * 9) as f32).sqrt(),
                rng,
            ),
            conv1_b: Param::zeros(8),
            conv2_w: Param::random(16 * 8 * 9, (2.0 / 72.0f32).sqrt(), rng),
            conv2_b: Param::zeros(16),
            fc_w: Param::random(inn * spec.embed, (2.0 / inn as f32).sqrt(), rng),
            fc_b: Param::zeros(spec.embed),
            spec,
        }
    }

    pub fn params_mut(&mut self) -> Vec<&mut Param> {
        vec![
            &mut self.conv1_w,
            &mut self.conv1_b,
            &mut self.conv2_w,
            &mut self.conv2_b,
            &mut self.fc_w,
            &mut self.fc_b,
        ]
    }

    fn forward(&self, image_hwc: &[f32], extra: &[f32]) -> EncCache {
        let spec = &self.spec;
        let expected = spec.height * spec.width * spec.channels;
        let mut image = vec![0.0; expected];
        for i in 0..expected {
            image[i] = image_hwc.get(i).copied().unwrap_or(0.0);
        }
        let chw = hwc_to_chw(&image, spec.height, spec.width, spec.channels);
        let c1 = conv_forward(
            &chw,
            &self.conv1_w.data,
            &self.conv1_b.data,
            spec.channels,
            8,
            spec.height,
            spec.width,
            3,
            2,
        );
        let c2 = conv_forward(
            &c1.out,
            &self.conv2_w.data,
            &self.conv2_b.data,
            8,
            16,
            c1.oh,
            c1.ow,
            3,
            2,
        );
        let mut flat = c2.out.clone();
        let flat_needed = spec.flat();
        if flat.len() < flat_needed {
            flat.resize(flat_needed, 0.0);
        } else if flat.len() > flat_needed {
            flat.truncate(flat_needed);
        }
        for i in 0..spec.extra {
            flat.push(extra.get(i).copied().unwrap_or(0.0));
        }
        let pixels = (spec.height * spec.width).max(1) as f32;
        for c in 0..spec.channels {
            let mut sum = 0.0;
            let mut sumsq = 0.0;
            for y in 0..spec.height {
                for x in 0..spec.width {
                    let v = chw[(c * spec.height + y) * spec.width + x];
                    sum += v;
                    sumsq += v * v;
                }
            }
            let mean = sum / pixels;
            flat.push(mean);
            flat.push((sumsq / pixels - mean * mean).max(0.0).sqrt());
        }
        let pre = linear_forward(
            &flat,
            &self.fc_w.data,
            &self.fc_b.data,
            flat.len(),
            spec.embed,
        );
        let embed: Vec<f32> = pre.iter().map(|v| relu(*v)).collect();
        EncCache {
            chw,
            c1,
            c2,
            flat,
            pre,
            embed,
        }
    }

    fn backward(&mut self, cache: &EncCache, dembed: &[f32]) {
        let spec = self.spec.clone();
        let mut dpre = vec![0.0; spec.embed];
        for i in 0..spec.embed {
            dpre[i] = if cache.pre[i] > 0.0 { dembed[i] } else { 0.0 };
        }
        let mut dflat = vec![0.0; cache.flat.len()];
        linear_backward(
            &cache.flat,
            &self.fc_w.data,
            &dpre,
            &mut dflat,
            &mut self.fc_w.grad,
            &mut self.fc_b.grad,
            cache.flat.len(),
            spec.embed,
        );
        let conv_len = cache.c2.out.len().min(dflat.len());
        let mut dc2 = vec![0.0; cache.c2.out.len()];
        dc2[..conv_len].copy_from_slice(&dflat[..conv_len]);
        let mut dc1 = vec![0.0; cache.c1.out.len()];
        let mut dchw = vec![0.0; cache.chw.len()];
        conv_backward(
            &cache.c2,
            &self.conv2_w.data,
            &dc2,
            &mut self.conv2_w.grad,
            &mut self.conv2_b.grad,
            &mut dc1,
        );
        conv_backward(
            &cache.c1,
            &self.conv1_w.data,
            &dc1,
            &mut self.conv1_w.grad,
            &mut self.conv1_b.grad,
            &mut dchw,
        );
    }

    fn scale_grads(&mut self, scale: f32) {
        for p in self.params_mut() {
            scale_param(p, scale);
        }
    }
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct SenderNet {
    pub encoder: VisionEncoder,
    pub policy_w: Param,
    pub policy_b: Param,
    pub value_w: Param,
    pub value_b: Param,
    pub actions: usize,
}

#[derive(Clone, Debug)]
pub struct SenderStep {
    pub action: usize,
    pub log_prob: f32,
    pub probs: Vec<f32>,
    pub value: f32,
    cache: EncCache,
}

impl SenderNet {
    pub fn new(spec: EncoderSpec, actions: usize, rng: &mut Rng) -> Self {
        let embed = spec.embed;
        Self {
            encoder: VisionEncoder::new(spec, rng),
            policy_w: Param::random(embed * actions, (1.0 / embed as f32).sqrt(), rng),
            policy_b: Param::zeros(actions),
            value_w: Param::random(embed, (1.0 / embed as f32).sqrt(), rng),
            value_b: Param::zeros(1),
            actions,
        }
    }

    pub fn act(
        &self,
        image: &[f32],
        extra: &[f32],
        rng: &mut Rng,
        greedy: bool,
        explore: f32,
    ) -> SenderStep {
        let cache = self.encoder.forward(image, extra);
        let embed = cache.embed.clone();
        let logits = linear_forward(
            &embed,
            &self.policy_w.data,
            &self.policy_b.data,
            embed.len(),
            self.actions,
        );
        let mut probs = softmax(&logits);
        if explore > 0.0 && !greedy {
            let uni = 1.0 / self.actions as f32;
            for p in &mut probs {
                *p = (1.0 - explore) * *p + explore * uni;
            }
        }
        let action = if greedy {
            argmax(&probs)
        } else {
            sample_categorical(&probs, rng)
        };
        let log_prob = probs[action].max(1e-12).ln();
        let value = linear_forward(&embed, &self.value_w.data, &self.value_b.data, embed.len(), 1)[0];
        SenderStep {
            action,
            log_prob,
            probs,
            value,
            cache,
        }
    }

    pub fn backward(
        &mut self,
        step: &SenderStep,
        advantage: f32,
        reward: f32,
        entropy: f32,
        value_coef: f32,
    ) {
        let embed = step.cache.embed.clone();
        let dlogits = policy_grad(&step.probs, step.action, advantage, entropy);
        let mut dembed = vec![0.0; embed.len()];
        linear_backward(
            &embed,
            &self.policy_w.data,
            &dlogits,
            &mut dembed,
            &mut self.policy_w.grad,
            &mut self.policy_b.grad,
            embed.len(),
            self.actions,
        );
        let dv = value_coef * (step.value - reward);
        linear_backward(
            &embed,
            &self.value_w.data,
            &[dv],
            &mut dembed,
            &mut self.value_w.grad,
            &mut self.value_b.grad,
            embed.len(),
            1,
        );
        self.encoder.backward(&step.cache, &dembed);
    }

    fn param_ptrs(&mut self) -> Vec<*mut Param> {
        let mut out = Vec::new();
        for p in self.encoder.params_mut() {
            out.push(p as *mut Param);
        }
        out.push(&mut self.policy_w as *mut Param);
        out.push(&mut self.policy_b as *mut Param);
        out.push(&mut self.value_w as *mut Param);
        out.push(&mut self.value_b as *mut Param);
        out
    }

    pub fn apply_adam(&mut self, opt: &mut Adam, clip: f32) {
        let ptrs = self.param_ptrs();
        apply_ptrs(ptrs, opt, clip);
    }

    pub fn scale_grads(&mut self, scale: f32) {
        self.encoder.scale_grads(scale);
        scale_param(&mut self.policy_w, scale);
        scale_param(&mut self.policy_b, scale);
        scale_param(&mut self.value_w, scale);
        scale_param(&mut self.value_b, scale);
    }

    pub fn zero_grad(&mut self) {
        for p in self.encoder.params_mut() {
            p.zero_grad();
        }
        self.policy_w.zero_grad();
        self.policy_b.zero_grad();
        self.value_w.zero_grad();
        self.value_b.zero_grad();
    }

    pub fn parameter_count(&self) -> usize {
        self.encoder.conv1_w.data.len()
            + self.encoder.conv1_b.data.len()
            + self.encoder.conv2_w.data.len()
            + self.encoder.conv2_b.data.len()
            + self.encoder.fc_w.data.len()
            + self.encoder.fc_b.data.len()
            + self.policy_w.data.len()
            + self.policy_b.data.len()
            + self.value_w.data.len()
            + self.value_b.data.len()
    }

    pub fn latent(&self, image: &[f32], extra: &[f32]) -> Vec<f32> {
        self.encoder.forward(image, extra).embed
    }
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct ReceiverNet {
    pub encoder: VisionEncoder,
    pub msg_w: Param,
    pub score_w: Param,
    pub score_b: Param,
    pub score2_w: Param,
    pub score2_b: Param,
    pub value_w: Param,
    pub value_b: Param,
    pub alphabet: usize,
    pub embed: usize,
    pub hidden: usize,
}

#[derive(Clone, Debug)]
pub struct ReceiverStep {
    pub action: usize,
    pub log_prob: f32,
    pub probs: Vec<f32>,
    pub value: f32,
    caches: Vec<EncCache>,
    embeds: Vec<Vec<f32>>,
    msg: Vec<f32>,
    hidden_acts: Vec<Vec<f32>>,
    hidden_pre: Vec<Vec<f32>>,
    symbol: usize,
    pooled: Vec<f32>,
}

impl ReceiverNet {
    pub fn new(spec: EncoderSpec, alphabet: usize, rng: &mut Rng) -> Self {
        let embed = spec.embed;
        let hidden = embed;
        Self {
            encoder: VisionEncoder::new(spec, rng),
            msg_w: Param::random(alphabet * embed, 0.2, rng),
            score_w: Param::random(
                (embed * 2) * hidden,
                (1.0 / (embed * 2) as f32).sqrt(),
                rng,
            ),
            score_b: Param::zeros(hidden),
            score2_w: Param::random(hidden, (1.0 / hidden as f32).sqrt(), rng),
            score2_b: Param::zeros(1),
            value_w: Param::random(embed, (1.0 / embed as f32).sqrt(), rng),
            value_b: Param::zeros(1),
            alphabet,
            embed,
            hidden,
        }
    }

    fn message_vec(&self, symbol: usize) -> Vec<f32> {
        let idx = symbol.min(self.alphabet.saturating_sub(1));
        self.msg_w.data[idx * self.embed..(idx + 1) * self.embed].to_vec()
    }

    pub fn act(
        &self,
        images: &[Vec<f32>],
        extras: &[Vec<f32>],
        symbol: usize,
        rng: &mut Rng,
        greedy: bool,
        explore: f32,
    ) -> ReceiverStep {
        let mut caches = Vec::new();
        let mut embeds = Vec::new();
        for (i, image) in images.iter().enumerate() {
            let extra = extras.get(i).map(|v| v.as_slice()).unwrap_or(&[]);
            let cache = self.encoder.forward(image, extra);
            embeds.push(cache.embed.clone());
            caches.push(cache);
        }
        let msg = self.message_vec(symbol);
        let mut scores = Vec::new();
        let mut hidden_acts = Vec::new();
        let mut hidden_pre = Vec::new();
        for emb in &embeds {
            let mut joined = emb.clone();
            joined.extend_from_slice(&msg);
            let pre = linear_forward(
                &joined,
                &self.score_w.data,
                &self.score_b.data,
                joined.len(),
                self.hidden,
            );
            let act: Vec<f32> = pre.iter().map(|v| relu(*v)).collect();
            let mut score =
                linear_forward(&act, &self.score2_w.data, &self.score2_b.data, self.hidden, 1)[0];
            let mut dot = 0.0;
            for k in 0..self.embed.min(emb.len()).min(msg.len()) {
                dot += emb[k] * msg[k];
            }
            score += dot;
            scores.push(score);
            hidden_acts.push(act);
            hidden_pre.push(pre);
        }
        let mut probs = softmax(&scores);
        if explore > 0.0 && !greedy {
            let uni = 1.0 / probs.len().max(1) as f32;
            for p in &mut probs {
                *p = (1.0 - explore) * *p + explore * uni;
            }
        }
        let action = if greedy {
            argmax(&probs)
        } else {
            sample_categorical(&probs, rng)
        };
        let log_prob = probs.get(action).copied().unwrap_or(1e-12).max(1e-12).ln();
        let mut pooled = vec![0.0; self.embed];
        for emb in &embeds {
            for i in 0..self.embed {
                pooled[i] += emb[i];
            }
        }
        let n = embeds.len().max(1) as f32;
        for v in &mut pooled {
            *v /= n;
        }
        let value =
            linear_forward(&pooled, &self.value_w.data, &self.value_b.data, self.embed, 1)[0];
        ReceiverStep {
            action,
            log_prob,
            probs,
            value,
            caches,
            embeds,
            msg,
            hidden_acts,
            hidden_pre,
            symbol,
            pooled,
        }
    }

    pub fn backward(
        &mut self,
        step: &ReceiverStep,
        advantage: f32,
        reward: f32,
        entropy: f32,
        value_coef: f32,
    ) {
        let dscores = policy_grad(&step.probs, step.action, advantage, entropy);
        let mut dmsg = vec![0.0; self.embed];
        for (i, emb) in step.embeds.iter().enumerate() {
            let mut dact = vec![0.0; self.hidden];
            linear_backward(
                &step.hidden_acts[i],
                &self.score2_w.data,
                &[dscores[i]],
                &mut dact,
                &mut self.score2_w.grad,
                &mut self.score2_b.grad,
                self.hidden,
                1,
            );
            let mut dpre = vec![0.0; self.hidden];
            for h in 0..self.hidden {
                dpre[h] = if step.hidden_pre[i][h] > 0.0 {
                    dact[h]
                } else {
                    0.0
                };
            }
            let mut joined = emb.clone();
            joined.extend_from_slice(&step.msg);
            let mut djoined = vec![0.0; joined.len()];
            linear_backward(
                &joined,
                &self.score_w.data,
                &dpre,
                &mut djoined,
                &mut self.score_w.grad,
                &mut self.score_b.grad,
                joined.len(),
                self.hidden,
            );
            let mut dembed = djoined[..self.embed].to_vec();
            for k in 0..self.embed {
                dmsg[k] += djoined[self.embed + k];
                dembed[k] += dscores[i] * step.msg[k];
                dmsg[k] += dscores[i] * emb[k];
            }
            self.encoder.backward(&step.caches[i], &dembed);
        }
        let dv = value_coef * (step.value - reward);
        let mut dpooled = vec![0.0; self.embed];
        linear_backward(
            &step.pooled,
            &self.value_w.data,
            &[dv],
            &mut dpooled,
            &mut self.value_w.grad,
            &mut self.value_b.grad,
            self.embed,
            1,
        );
        let share = 1.0 / step.embeds.len().max(1) as f32;
        for cache in &step.caches {
            let dembed: Vec<f32> = dpooled.iter().map(|v| v * share).collect();
            self.encoder.backward(cache, &dembed);
        }
        let idx = step.symbol.min(self.alphabet.saturating_sub(1));
        for k in 0..self.embed {
            self.msg_w.grad[idx * self.embed + k] += dmsg[k];
        }
    }

    fn param_ptrs(&mut self) -> Vec<*mut Param> {
        let mut out = Vec::new();
        for p in self.encoder.params_mut() {
            out.push(p as *mut Param);
        }
        out.push(&mut self.msg_w as *mut Param);
        out.push(&mut self.score_w as *mut Param);
        out.push(&mut self.score_b as *mut Param);
        out.push(&mut self.score2_w as *mut Param);
        out.push(&mut self.score2_b as *mut Param);
        out.push(&mut self.value_w as *mut Param);
        out.push(&mut self.value_b as *mut Param);
        out
    }

    pub fn apply_adam(&mut self, opt: &mut Adam, clip: f32) {
        let ptrs = self.param_ptrs();
        apply_ptrs(ptrs, opt, clip);
    }

    pub fn scale_grads(&mut self, scale: f32) {
        self.encoder.scale_grads(scale);
        scale_param(&mut self.msg_w, scale);
        scale_param(&mut self.score_w, scale);
        scale_param(&mut self.score_b, scale);
        scale_param(&mut self.score2_w, scale);
        scale_param(&mut self.score2_b, scale);
        scale_param(&mut self.value_w, scale);
        scale_param(&mut self.value_b, scale);
    }

    pub fn zero_grad(&mut self) {
        for p in self.encoder.params_mut() {
            p.zero_grad();
        }
        self.msg_w.zero_grad();
        self.score_w.zero_grad();
        self.score_b.zero_grad();
        self.score2_w.zero_grad();
        self.score2_b.zero_grad();
        self.value_w.zero_grad();
        self.value_b.zero_grad();
    }

    pub fn parameter_count(&self) -> usize {
        self.encoder.fc_w.data.len()
            + self.msg_w.data.len()
            + self.score_w.data.len()
            + self.score2_w.data.len()
            + self.encoder.conv1_w.data.len()
            + self.encoder.conv2_w.data.len()
    }

    pub fn latent(&self, image: &[f32], extra: &[f32]) -> Vec<f32> {
        self.encoder.forward(image, extra).embed
    }
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct SequenceSender {
    pub encoder: VisionEncoder,
    pub init_w: Param,
    pub init_b: Param,
    pub w_ih: Param,
    pub w_hh: Param,
    pub bias: Param,
    pub policy_w: Param,
    pub policy_b: Param,
    pub obs_w: Param,
    pub embed_w: Param,
    pub pos_w: Param,
    pub value_w: Param,
    pub value_b: Param,
    pub hidden: usize,
    pub actions: usize,
    pub embed: usize,
}

#[derive(Clone, Debug)]
pub struct SeqSenderStep {
    pub symbols: Vec<usize>,
    pub log_prob: f32,
    pub value: f32,
    caches: Vec<SeqCache>,
    enc: EncCache,
    h0: Vec<f32>,
}

#[derive(Clone, Debug)]
struct SeqCache {
    h_prev: Vec<f32>,
    x: Vec<f32>,
    gates: Vec<f32>,
    h: Vec<f32>,
    probs: Vec<f32>,
    action: usize,
}

impl SequenceSender {
    pub fn new(spec: EncoderSpec, hidden: usize, actions: usize, rng: &mut Rng) -> Self {
        let embed = spec.embed;
        Self {
            encoder: VisionEncoder::new(spec.clone(), rng),
            init_w: Param::random(embed * hidden, (1.0 / embed as f32).sqrt(), rng),
            init_b: Param::zeros(hidden),
            w_ih: Param::random(embed * 3 * hidden, (1.0 / embed as f32).sqrt(), rng),
            w_hh: Param::random(hidden * 3 * hidden, (1.0 / hidden as f32).sqrt(), rng),
            bias: Param::zeros(3 * hidden),
            policy_w: Param::random(hidden * actions, (1.0 / hidden as f32).sqrt(), rng),
            policy_b: Param::zeros(actions),
            obs_w: Param::random(embed * actions, (1.0 / embed as f32).sqrt(), rng),
            embed_w: Param::random(actions * embed, 0.2, rng),
            pos_w: Param::random(16 * embed, 0.05, rng),
            value_w: Param::random(embed, (1.0 / embed as f32).sqrt(), rng),
            value_b: Param::zeros(1),
            hidden,
            actions,
            embed,
        }
    }

    fn gru_forward(&self, x: &[f32], h: &[f32]) -> (Vec<f32>, Vec<f32>) {
        let hid = self.hidden;
        let mut gates = vec![0.0; 3 * hid];
        for g in 0..3 * hid {
            let mut acc = self.bias.data[g];
            for i in 0..x.len().min(self.embed) {
                acc += x[i] * self.w_ih.data[i * 3 * hid + g];
            }
            for i in 0..hid {
                acc += h[i] * self.w_hh.data[i * 3 * hid + g];
            }
            gates[g] = acc;
        }
        let mut next = vec![0.0; hid];
        let mut stored = vec![0.0; 3 * hid];
        for i in 0..hid {
            let z = sigmoid(gates[i]);
            let r = sigmoid(gates[hid + i]);
            let mut n_pre = self.bias.data[2 * hid + i];
            for k in 0..x.len().min(self.embed) {
                n_pre += x[k] * self.w_ih.data[k * 3 * hid + 2 * hid + i];
            }
            let mut rec = 0.0;
            for k in 0..hid {
                rec += h[k] * self.w_hh.data[k * 3 * hid + 2 * hid + i];
            }
            n_pre += r * rec;
            let n = n_pre.tanh();
            next[i] = (1.0 - z) * n + z * h[i];
            stored[i] = z;
            stored[hid + i] = r;
            stored[2 * hid + i] = n;
        }
        (next, stored)
    }

    pub fn speak(
        &self,
        image: &[f32],
        extra: &[f32],
        max_len: usize,
        eos: Option<usize>,
        rng: &mut Rng,
        greedy: bool,
        explore: f32,
    ) -> SeqSenderStep {
        let enc = self.encoder.forward(image, extra);
        let h0_pre = linear_forward(
            &enc.embed,
            &self.init_w.data,
            &self.init_b.data,
            enc.embed.len(),
            self.hidden,
        );
        let mut h: Vec<f32> = h0_pre.iter().map(|v| v.tanh()).collect();
        let h0 = h.clone();
        let mut x = enc.embed.clone();
        x.resize(self.embed, 0.0);
        let mut caches = Vec::new();
        let mut symbols = Vec::new();
        let mut log_prob = 0.0;
        for t in 0..max_len.max(1) {
            let mut step_x = x.clone();
            let pos = t.min(15);
            for i in 0..self.embed {
                step_x[i] += self.pos_w.data[pos * self.embed + i];
            }
            let (next, gates) = self.gru_forward(&step_x, &h);
            let logits = linear_forward(
                &next,
                &self.policy_w.data,
                &self.policy_b.data,
                self.hidden,
                self.actions,
            );
            let mut logits = logits;
            let obs_logits = linear_forward(
                &enc.embed,
                &self.obs_w.data,
                &vec![0.0; self.actions],
                enc.embed.len(),
                self.actions,
            );
            for i in 0..self.actions {
                logits[i] += obs_logits.get(i).copied().unwrap_or(0.0);
            }
            let mut probs = softmax(&logits);
            if explore > 0.0 && !greedy {
                let uni = 1.0 / self.actions as f32;
                for p in &mut probs {
                    *p = (1.0 - explore) * *p + explore * uni;
                }
            }
            let action = if greedy {
                argmax(&probs)
            } else {
                sample_categorical(&probs, rng)
            };
            log_prob += probs[action].max(1e-12).ln();
            symbols.push(action);
            let idx = action.min(self.actions.saturating_sub(1));
            let mut emb = vec![0.0; self.embed];
            if (idx + 1) * self.embed <= self.embed_w.data.len() {
                emb.copy_from_slice(&self.embed_w.data[idx * self.embed..(idx + 1) * self.embed]);
            }
            caches.push(SeqCache {
                h_prev: h.clone(),
                x: step_x.clone(),
                gates,
                h: next.clone(),
                probs,
                action,
            });
            h = next;
            x = emb;
            for i in 0..self.embed {
                x[i] += enc.embed.get(i).copied().unwrap_or(0.0);
            }
            if eos == Some(action) {
                break;
            }
        }
        let value =
            linear_forward(&enc.embed, &self.value_w.data, &self.value_b.data, enc.embed.len(), 1)[0];
        SeqSenderStep {
            symbols,
            log_prob,
            value,
            caches,
            enc,
            h0,
        }
    }

    fn gru_backward(&mut self, cache: &SeqCache, dh: &[f32]) -> (Vec<f32>, Vec<f32>) {
        let hid = self.hidden;
        let mut dz = vec![0.0; hid];
        let mut dr = vec![0.0; hid];
        let mut dn_pre = vec![0.0; hid];
        let mut dh_prev = vec![0.0; hid];
        for i in 0..hid {
            let z = cache.gates[i];
            let n = cache.gates[2 * hid + i];
            let dn = dh[i] * (1.0 - z);
            dz[i] = dh[i] * (cache.h_prev[i] - n);
            dh_prev[i] += dh[i] * z;
            dn_pre[i] = dn * (1.0 - n * n);
        }
        let mut drec = vec![0.0; hid];
        for i in 0..hid {
            let r = cache.gates[hid + i];
            let mut rec = 0.0;
            for k in 0..hid {
                rec += cache.h_prev[k] * self.w_hh.data[k * 3 * hid + 2 * hid + i];
            }
            dr[i] += dn_pre[i] * rec;
            drec[i] = dn_pre[i] * r;
            self.bias.grad[2 * hid + i] += dn_pre[i];
        }
        let mut dx = vec![0.0; self.embed];
        for i in 0..hid {
            let z = cache.gates[i];
            let r = cache.gates[hid + i];
            let dz_pre = dz[i] * z * (1.0 - z);
            let dr_pre = dr[i] * r * (1.0 - r);
            self.bias.grad[i] += dz_pre;
            self.bias.grad[hid + i] += dr_pre;
            for k in 0..self.embed {
                let xk = cache.x.get(k).copied().unwrap_or(0.0);
                self.w_ih.grad[k * 3 * hid + i] += xk * dz_pre;
                self.w_ih.grad[k * 3 * hid + hid + i] += xk * dr_pre;
                self.w_ih.grad[k * 3 * hid + 2 * hid + i] += xk * dn_pre[i];
                dx[k] += self.w_ih.data[k * 3 * hid + i] * dz_pre
                    + self.w_ih.data[k * 3 * hid + hid + i] * dr_pre
                    + self.w_ih.data[k * 3 * hid + 2 * hid + i] * dn_pre[i];
            }
            for k in 0..hid {
                self.w_hh.grad[k * 3 * hid + i] += cache.h_prev[k] * dz_pre;
                self.w_hh.grad[k * 3 * hid + hid + i] += cache.h_prev[k] * dr_pre;
                self.w_hh.grad[k * 3 * hid + 2 * hid + i] += cache.h_prev[k] * drec[i];
                dh_prev[k] += self.w_hh.data[k * 3 * hid + i] * dz_pre
                    + self.w_hh.data[k * 3 * hid + hid + i] * dr_pre
                    + self.w_hh.data[k * 3 * hid + 2 * hid + i] * drec[i];
            }
        }
        (dh_prev, dx)
    }

    pub fn backward(
        &mut self,
        step: &SeqSenderStep,
        advantage: f32,
        reward: f32,
        entropy: f32,
        value_coef: f32,
    ) {
        let mut dh_next = vec![0.0; self.hidden];
        let mut dembed = vec![0.0; step.enc.embed.len()];
        for (t, cache) in step.caches.iter().enumerate().rev() {
            let pos = t.min(15);
            let dlogits = policy_grad(&cache.probs, cache.action, advantage, entropy);
            let mut dh = dh_next.clone();
            linear_backward(
                &cache.h,
                &self.policy_w.data,
                &dlogits,
                &mut dh,
                &mut self.policy_w.grad,
                &mut self.policy_b.grad,
                self.hidden,
                self.actions,
            );
            let mut dobs = vec![0.0; step.enc.embed.len()];
            let mut obs_b = vec![0.0; self.actions];
            linear_backward(
                &step.enc.embed,
                &self.obs_w.data,
                &dlogits,
                &mut dobs,
                &mut self.obs_w.grad,
                &mut obs_b,
                step.enc.embed.len(),
                self.actions,
            );
            for i in 0..dembed.len().min(dobs.len()) {
                dembed[i] += dobs[i];
            }
            let (dh_prev, dx) = self.gru_backward(cache, &dh);
            for i in 0..self.embed.min(dx.len()) {
                self.pos_w.grad[pos * self.embed + i] += dx[i];
            }
            if t == 0 {
                for i in 0..dembed.len().min(dx.len()) {
                    dembed[i] += dx[i];
                }
            } else {
                let prev = step.caches[t - 1].action.min(self.actions.saturating_sub(1));
                for i in 0..self.embed.min(dx.len()) {
                    self.embed_w.grad[prev * self.embed + i] += dx[i];
                    if i < dembed.len() {
                        dembed[i] += dx[i];
                    }
                }
            }
            dh_next = dh_prev;
        }
        for i in 0..self.hidden {
            let th = step.h0[i];
            let dh0 = dh_next[i] * (1.0 - th * th);
            for e in 0..step.enc.embed.len() {
                dembed[e] += dh0 * self.init_w.data[e * self.hidden + i];
                self.init_w.grad[e * self.hidden + i] += step.enc.embed[e] * dh0;
            }
            self.init_b.grad[i] += dh0;
        }
        let dv = value_coef * (step.value - reward);
        linear_backward(
            &step.enc.embed,
            &self.value_w.data,
            &[dv],
            &mut dembed,
            &mut self.value_w.grad,
            &mut self.value_b.grad,
            step.enc.embed.len(),
            1,
        );
        self.encoder.backward(&step.enc, &dembed);
    }

    fn param_ptrs(&mut self) -> Vec<*mut Param> {
        let mut out = Vec::new();
        for p in self.encoder.params_mut() {
            out.push(p as *mut Param);
        }
        out.push(&mut self.init_w as *mut Param);
        out.push(&mut self.init_b as *mut Param);
        out.push(&mut self.w_ih as *mut Param);
        out.push(&mut self.w_hh as *mut Param);
        out.push(&mut self.bias as *mut Param);
        out.push(&mut self.policy_w as *mut Param);
        out.push(&mut self.policy_b as *mut Param);
        out.push(&mut self.obs_w as *mut Param);
        out.push(&mut self.embed_w as *mut Param);
        out.push(&mut self.pos_w as *mut Param);
        out.push(&mut self.value_w as *mut Param);
        out.push(&mut self.value_b as *mut Param);
        out
    }

    pub fn apply_adam(&mut self, opt: &mut Adam, clip: f32) {
        let ptrs = self.param_ptrs();
        apply_ptrs(ptrs, opt, clip);
    }

    pub fn scale_grads(&mut self, scale: f32) {
        self.encoder.scale_grads(scale);
        for p in [
            &mut self.init_w,
            &mut self.init_b,
            &mut self.w_ih,
            &mut self.w_hh,
            &mut self.bias,
            &mut self.policy_w,
            &mut self.policy_b,
            &mut self.obs_w,
            &mut self.embed_w,
            &mut self.pos_w,
            &mut self.value_w,
            &mut self.value_b,
        ] {
            scale_param(p, scale);
        }
    }

    pub fn zero_grad(&mut self) {
        for p in self.encoder.params_mut() {
            p.zero_grad();
        }
        self.init_w.zero_grad();
        self.init_b.zero_grad();
        self.w_ih.zero_grad();
        self.w_hh.zero_grad();
        self.bias.zero_grad();
        self.policy_w.zero_grad();
        self.policy_b.zero_grad();
        self.obs_w.zero_grad();
        self.embed_w.zero_grad();
        self.pos_w.zero_grad();
        self.value_w.zero_grad();
        self.value_b.zero_grad();
    }

    pub fn latent(&self, image: &[f32], extra: &[f32]) -> Vec<f32> {
        self.encoder.forward(image, extra).embed
    }
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct SequenceReceiver {
    pub encoder: VisionEncoder,
    pub embed_w: Param,
    pub pos_w: Param,
    pub w_ih: Param,
    pub w_hh: Param,
    pub bias: Param,
    pub score_w: Param,
    pub score_b: Param,
    pub score2_w: Param,
    pub score2_b: Param,
    pub msg_proj_w: Param,
    pub msg_proj_b: Param,
    pub value_w: Param,
    pub value_b: Param,
    pub hidden: usize,
    pub embed: usize,
    pub alphabet: usize,
}

#[derive(Clone, Debug)]
pub struct SeqReceiverStep {
    pub action: usize,
    pub log_prob: f32,
    pub probs: Vec<f32>,
    pub value: f32,
    caches: Vec<EncCache>,
    embeds: Vec<Vec<f32>>,
    hidden_acts: Vec<Vec<f32>>,
    hidden_pre: Vec<Vec<f32>>,
    joined: Vec<Vec<f32>>,
    msg_state: Vec<f32>,
    projected: Vec<f32>,
    proj_pre: Vec<f32>,
    pooled: Vec<f32>,
    gru_trace: Vec<(Vec<f32>, Vec<f32>, Vec<f32>, usize, usize)>,
}

impl SequenceReceiver {
    pub fn new(spec: EncoderSpec, hidden: usize, alphabet: usize, rng: &mut Rng) -> Self {
        let embed = spec.embed;
        Self {
            encoder: VisionEncoder::new(spec, rng),
            embed_w: Param::random((alphabet + 1) * embed, 0.2, rng),
            pos_w: Param::random(16 * embed, 0.05, rng),
            w_ih: Param::random(embed * 3 * hidden, (1.0 / embed as f32).sqrt(), rng),
            w_hh: Param::random(hidden * 3 * hidden, (1.0 / hidden as f32).sqrt(), rng),
            bias: Param::zeros(3 * hidden),
            score_w: Param::random(
                (embed * 3) * hidden,
                (1.0 / (embed * 3) as f32).sqrt(),
                rng,
            ),
            score_b: Param::zeros(hidden),
            score2_w: Param::random(hidden, (1.0 / hidden as f32).sqrt(), rng),
            score2_b: Param::zeros(1),
            msg_proj_w: Param::random(hidden * embed, (1.0 / hidden as f32).sqrt(), rng),
            msg_proj_b: Param::zeros(embed),
            value_w: Param::random(embed, (1.0 / embed as f32).sqrt(), rng),
            value_b: Param::zeros(1),
            hidden,
            embed,
            alphabet: alphabet + 1,
        }
    }

    fn gru(&self, x: &[f32], h: &[f32]) -> (Vec<f32>, Vec<f32>) {
        let hid = self.hidden;
        let mut gates = vec![0.0; 3 * hid];
        for g in 0..3 * hid {
            let mut acc = self.bias.data[g];
            for i in 0..self.embed {
                acc += x.get(i).copied().unwrap_or(0.0) * self.w_ih.data[i * 3 * hid + g];
            }
            for i in 0..hid {
                acc += h[i] * self.w_hh.data[i * 3 * hid + g];
            }
            gates[g] = acc;
        }
        let mut next = vec![0.0; hid];
        let mut stored = vec![0.0; 3 * hid];
        for i in 0..hid {
            let z = sigmoid(gates[i]);
            let r = sigmoid(gates[hid + i]);
            let mut n_pre = self.bias.data[2 * hid + i];
            for k in 0..self.embed {
                n_pre += x.get(k).copied().unwrap_or(0.0) * self.w_ih.data[k * 3 * hid + 2 * hid + i];
            }
            let mut rec = 0.0;
            for k in 0..hid {
                rec += h[k] * self.w_hh.data[k * 3 * hid + 2 * hid + i];
            }
            n_pre += r * rec;
            let n = n_pre.tanh();
            next[i] = (1.0 - z) * n + z * h[i];
            stored[i] = z;
            stored[hid + i] = r;
            stored[2 * hid + i] = n;
        }
        (next, stored)
    }

    pub fn act(
        &self,
        images: &[Vec<f32>],
        extras: &[Vec<f32>],
        symbols: &[usize],
        rng: &mut Rng,
        greedy: bool,
        explore: f32,
    ) -> SeqReceiverStep {
        let mut caches = Vec::new();
        let mut embeds = Vec::new();
        for (i, image) in images.iter().enumerate() {
            let extra = extras.get(i).map(|v| v.as_slice()).unwrap_or(&[]);
            let cache = self.encoder.forward(image, extra);
            embeds.push(cache.embed.clone());
            caches.push(cache);
        }
        let mut h = vec![0.0; self.hidden];
        let mut trace = Vec::new();
        let tokens = if symbols.is_empty() {
            vec![0]
        } else {
            symbols.to_vec()
        };
        for (t, sym) in tokens.iter().enumerate() {
            let idx = (*sym).min(self.alphabet.saturating_sub(1));
            let start = idx * self.embed;
            let mut x = if start + self.embed <= self.embed_w.data.len() {
                self.embed_w.data[start..start + self.embed].to_vec()
            } else {
                vec![0.0; self.embed]
            };
            let pos = t.min(15);
            for i in 0..self.embed {
                x[i] += self.pos_w.data[pos * self.embed + i];
            }
            let prev = h.clone();
            let (next, gates) = self.gru(&x, &h);
            trace.push((prev, x, gates, idx, pos));
            h = next;
        }
        let msg_state = h;
        let proj_pre = linear_forward(
            &msg_state,
            &self.msg_proj_w.data,
            &self.msg_proj_b.data,
            self.hidden,
            self.embed,
        );
        let projected: Vec<f32> = proj_pre.iter().map(|v| v.tanh()).collect();
        let mut scores = Vec::new();
        let mut hidden_acts = Vec::new();
        let mut hidden_pre = Vec::new();
        let mut joined_all = Vec::new();
        for emb in &embeds {
            let mut joined = emb.clone();
            joined.extend_from_slice(&projected);
            for k in 0..self.embed {
                let left = emb.get(k).copied().unwrap_or(0.0);
                let right = projected.get(k).copied().unwrap_or(0.0);
                joined.push(left * right);
            }
            let pre = linear_forward(
                &joined,
                &self.score_w.data,
                &self.score_b.data,
                joined.len(),
                self.hidden,
            );
            let act: Vec<f32> = pre.iter().map(|v| relu(*v)).collect();
            let mut score =
                linear_forward(&act, &self.score2_w.data, &self.score2_b.data, self.hidden, 1)[0];
            for k in 0..self.embed {
                score += emb.get(k).copied().unwrap_or(0.0) * projected.get(k).copied().unwrap_or(0.0);
            }
            scores.push(score);
            hidden_acts.push(act);
            hidden_pre.push(pre);
            joined_all.push(joined);
        }
        let mut probs = softmax(&scores);
        if explore > 0.0 && !greedy {
            let uni = 1.0 / probs.len().max(1) as f32;
            for p in &mut probs {
                *p = (1.0 - explore) * *p + explore * uni;
            }
        }
        let action = if greedy {
            argmax(&probs)
        } else {
            sample_categorical(&probs, rng)
        };
        let log_prob = probs.get(action).copied().unwrap_or(1e-12).max(1e-12).ln();
        let mut pooled = vec![0.0; self.embed];
        for emb in &embeds {
            for i in 0..self.embed {
                pooled[i] += emb[i];
            }
        }
        let n = embeds.len().max(1) as f32;
        for v in &mut pooled {
            *v /= n;
        }
        let value =
            linear_forward(&pooled, &self.value_w.data, &self.value_b.data, self.embed, 1)[0];
        SeqReceiverStep {
            action,
            log_prob,
            probs,
            value,
            caches,
            embeds,
            hidden_acts,
            hidden_pre,
            joined: joined_all,
            msg_state,
            projected,
            proj_pre,
            pooled,
            gru_trace: trace,
        }
    }

    pub fn backward(
        &mut self,
        step: &SeqReceiverStep,
        advantage: f32,
        reward: f32,
        entropy: f32,
        value_coef: f32,
    ) {
        let dscores = policy_grad(&step.probs, step.action, advantage, entropy);
        let mut dprojected = vec![0.0; self.embed];
        for (i, emb) in step.embeds.iter().enumerate() {
            let mut dact = vec![0.0; self.hidden];
            linear_backward(
                &step.hidden_acts[i],
                &self.score2_w.data,
                &[dscores[i]],
                &mut dact,
                &mut self.score2_w.grad,
                &mut self.score2_b.grad,
                self.hidden,
                1,
            );
            let mut dpre = vec![0.0; self.hidden];
            for h in 0..self.hidden {
                dpre[h] = if step.hidden_pre[i][h] > 0.0 {
                    dact[h]
                } else {
                    0.0
                };
            }
            let joined = &step.joined[i];
            let mut djoined = vec![0.0; joined.len()];
            linear_backward(
                joined,
                &self.score_w.data,
                &dpre,
                &mut djoined,
                &mut self.score_w.grad,
                &mut self.score_b.grad,
                joined.len(),
                self.hidden,
            );
            let mut dembed = vec![0.0; self.embed];
            for k in 0..self.embed {
                let left = emb.get(k).copied().unwrap_or(0.0);
                let right = step.projected.get(k).copied().unwrap_or(0.0);
                dembed[k] += djoined.get(k).copied().unwrap_or(0.0);
                dembed[k] += djoined.get(2 * self.embed + k).copied().unwrap_or(0.0) * right;
                dembed[k] += dscores[i] * right;
                dprojected[k] += djoined.get(self.embed + k).copied().unwrap_or(0.0);
                dprojected[k] += djoined.get(2 * self.embed + k).copied().unwrap_or(0.0) * left;
                dprojected[k] += dscores[i] * left;
            }
            self.encoder.backward(&step.caches[i], &dembed);
        }
        let mut dproj_pre = vec![0.0; self.embed];
        for k in 0..self.embed {
            let y = step.projected.get(k).copied().unwrap_or(0.0);
            dproj_pre[k] = dprojected[k] * (1.0 - y * y);
        }
        let mut dmsg = vec![0.0; self.hidden];
        linear_backward(
            &step.msg_state,
            &self.msg_proj_w.data,
            &dproj_pre,
            &mut dmsg,
            &mut self.msg_proj_w.grad,
            &mut self.msg_proj_b.grad,
            self.hidden,
            self.embed,
        );
        let _ = step.proj_pre;
        let mut dh = dmsg;
        for (prev, x, gates, idx, pos) in step.gru_trace.iter().rev() {
            let hid = self.hidden;
            let mut dz = vec![0.0; hid];
            let mut dr = vec![0.0; hid];
            let mut dn_pre = vec![0.0; hid];
            let mut dh_prev = vec![0.0; hid];
            for i in 0..hid {
                let z = gates[i];
                let n = gates[2 * hid + i];
                let dn = dh[i] * (1.0 - z);
                dz[i] = dh[i] * (prev[i] - n);
                dh_prev[i] += dh[i] * z;
                dn_pre[i] = dn * (1.0 - n * n);
            }
            let mut drec = vec![0.0; hid];
            for i in 0..hid {
                let r = gates[hid + i];
                let mut rec = 0.0;
                for k in 0..hid {
                    rec += prev[k] * self.w_hh.data[k * 3 * hid + 2 * hid + i];
                }
                dr[i] += dn_pre[i] * rec;
                drec[i] = dn_pre[i] * r;
                self.bias.grad[2 * hid + i] += dn_pre[i];
            }
            let mut dx = vec![0.0; self.embed];
            for i in 0..hid {
                let z = gates[i];
                let r = gates[hid + i];
                let dz_pre = dz[i] * z * (1.0 - z);
                let dr_pre = dr[i] * r * (1.0 - r);
                self.bias.grad[i] += dz_pre;
                self.bias.grad[hid + i] += dr_pre;
                for k in 0..self.embed {
                    self.w_ih.grad[k * 3 * hid + i] += x[k] * dz_pre;
                    self.w_ih.grad[k * 3 * hid + hid + i] += x[k] * dr_pre;
                    self.w_ih.grad[k * 3 * hid + 2 * hid + i] += x[k] * dn_pre[i];
                    dx[k] += self.w_ih.data[k * 3 * hid + i] * dz_pre
                        + self.w_ih.data[k * 3 * hid + hid + i] * dr_pre
                        + self.w_ih.data[k * 3 * hid + 2 * hid + i] * dn_pre[i];
                }
                for k in 0..hid {
                    self.w_hh.grad[k * 3 * hid + i] += prev[k] * dz_pre;
                    self.w_hh.grad[k * 3 * hid + hid + i] += prev[k] * dr_pre;
                    self.w_hh.grad[k * 3 * hid + 2 * hid + i] += prev[k] * drec[i];
                    dh_prev[k] += self.w_hh.data[k * 3 * hid + i] * dz_pre
                        + self.w_hh.data[k * 3 * hid + hid + i] * dr_pre
                        + self.w_hh.data[k * 3 * hid + 2 * hid + i] * drec[i];
                }
            }
            for k in 0..self.embed {
                if idx * self.embed + k < self.embed_w.grad.len() {
                    self.embed_w.grad[idx * self.embed + k] += dx[k];
                }
                if pos * self.embed + k < self.pos_w.grad.len() {
                    self.pos_w.grad[pos * self.embed + k] += dx[k];
                }
            }
            dh = dh_prev;
        }
        let dv = value_coef * (step.value - reward);
        let mut dpooled = vec![0.0; self.embed];
        linear_backward(
            &step.pooled,
            &self.value_w.data,
            &[dv],
            &mut dpooled,
            &mut self.value_w.grad,
            &mut self.value_b.grad,
            self.embed,
            1,
        );
        let share = 1.0 / step.embeds.len().max(1) as f32;
        for cache in &step.caches {
            let dembed: Vec<f32> = dpooled.iter().map(|v| v * share).collect();
            self.encoder.backward(cache, &dembed);
        }
    }

    fn param_ptrs(&mut self) -> Vec<*mut Param> {
        let mut out = Vec::new();
        for p in self.encoder.params_mut() {
            out.push(p as *mut Param);
        }
        out.push(&mut self.embed_w as *mut Param);
        out.push(&mut self.pos_w as *mut Param);
        out.push(&mut self.w_ih as *mut Param);
        out.push(&mut self.w_hh as *mut Param);
        out.push(&mut self.bias as *mut Param);
        out.push(&mut self.score_w as *mut Param);
        out.push(&mut self.score_b as *mut Param);
        out.push(&mut self.score2_w as *mut Param);
        out.push(&mut self.score2_b as *mut Param);
        out.push(&mut self.msg_proj_w as *mut Param);
        out.push(&mut self.msg_proj_b as *mut Param);
        out.push(&mut self.value_w as *mut Param);
        out.push(&mut self.value_b as *mut Param);
        out
    }

    pub fn apply_adam(&mut self, opt: &mut Adam, clip: f32) {
        let ptrs = self.param_ptrs();
        apply_ptrs(ptrs, opt, clip);
    }

    pub fn scale_grads(&mut self, scale: f32) {
        self.encoder.scale_grads(scale);
        for p in [
            &mut self.embed_w,
            &mut self.pos_w,
            &mut self.w_ih,
            &mut self.w_hh,
            &mut self.bias,
            &mut self.score_w,
            &mut self.score_b,
            &mut self.score2_w,
            &mut self.score2_b,
            &mut self.msg_proj_w,
            &mut self.msg_proj_b,
            &mut self.value_w,
            &mut self.value_b,
        ] {
            scale_param(p, scale);
        }
    }

    pub fn zero_grad(&mut self) {
        for p in self.encoder.params_mut() {
            p.zero_grad();
        }
        self.embed_w.zero_grad();
        self.pos_w.zero_grad();
        self.w_ih.zero_grad();
        self.w_hh.zero_grad();
        self.bias.zero_grad();
        self.score_w.zero_grad();
        self.score_b.zero_grad();
        self.score2_w.zero_grad();
        self.score2_b.zero_grad();
        self.msg_proj_w.zero_grad();
        self.msg_proj_b.zero_grad();
        self.value_w.zero_grad();
        self.value_b.zero_grad();
    }

    pub fn latent(&self, image: &[f32], extra: &[f32]) -> Vec<f32> {
        self.encoder.forward(image, extra).embed
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::layers::linear_forward;

    #[test]
    fn linear_gradient_matches_finite_difference() {
        let mut rng = Rng::new(7);
        let inn = 4;
        let out = 3;
        let x: Vec<f32> = (0..inn).map(|_| rng.uniform(-1.0, 1.0)).collect();
        let mut w: Vec<f32> = (0..inn * out).map(|_| rng.uniform(-0.5, 0.5)).collect();
        let b: Vec<f32> = (0..out).map(|_| rng.uniform(-0.2, 0.2)).collect();
        let y = linear_forward(&x, &w, &b, inn, out);
        let dy = y.clone();
        let mut dx = vec![0.0; inn];
        let mut dw = vec![0.0; w.len()];
        let mut db = vec![0.0; out];
        linear_backward(&x, &w, &dy, &mut dx, &mut dw, &mut db, inn, out);
        let eps = 1e-3;
        for i in 0..w.len() {
            let orig = w[i];
            w[i] = orig + eps;
            let yp = linear_forward(&x, &w, &b, inn, out);
            w[i] = orig - eps;
            let ym = linear_forward(&x, &w, &b, inn, out);
            w[i] = orig;
            let mut num = 0.0;
            for o in 0..out {
                num += (yp[o] * yp[o] - ym[o] * ym[o]) * 0.5 / (2.0 * eps);
            }
            assert!((num - dw[i]).abs() < 2e-2, "grad mismatch {num} vs {}", dw[i]);
        }
    }

    #[test]
    fn sender_parameter_count_is_positive() {
        let mut rng = Rng::new(1);
        let spec = EncoderSpec {
            height: 16,
            width: 16,
            channels: 3,
            embed: 32,
            extra: 0,
        };
        let net = SenderNet::new(spec, 8, &mut rng);
        assert!(net.parameter_count() > 1000);
    }
}
