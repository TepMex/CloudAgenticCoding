use babel_core::Rng;
use serde::{Deserialize, Serialize};

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct Param {
    pub data: Vec<f32>,
    pub grad: Vec<f32>,
    pub m: Vec<f32>,
    pub v: Vec<f32>,
}

impl Param {
    pub fn zeros(n: usize) -> Self {
        Self {
            data: vec![0.0; n],
            grad: vec![0.0; n],
            m: vec![0.0; n],
            v: vec![0.0; n],
        }
    }

    pub fn random(n: usize, scale: f32, rng: &mut Rng) -> Self {
        let mut p = Self::zeros(n);
        for value in &mut p.data {
            *value = rng.normal() * scale;
        }
        p
    }

    pub fn zero_grad(&mut self) {
        self.grad.fill(0.0);
    }
}

pub fn relu(x: f32) -> f32 {
    if x > 0.0 {
        x
    } else {
        0.0
    }
}

pub fn sigmoid(x: f32) -> f32 {
    if x >= 0.0 {
        let z = (-x).exp();
        1.0 / (1.0 + z)
    } else {
        let z = x.exp();
        z / (1.0 + z)
    }
}

pub fn softmax(logits: &[f32]) -> Vec<f32> {
    let max = logits.iter().copied().fold(f32::NEG_INFINITY, f32::max);
    let mut exps: Vec<f32> = logits.iter().map(|v| (v - max).exp()).collect();
    let sum: f32 = exps.iter().sum::<f32>().max(1e-12);
    for v in &mut exps {
        *v /= sum;
    }
    exps
}

pub fn entropy(probs: &[f32]) -> f32 {
    let mut h = 0.0;
    for p in probs {
        if *p > 1e-12 {
            h -= p * p.ln();
        }
    }
    h
}

pub fn sample_categorical(probs: &[f32], rng: &mut Rng) -> usize {
    let mut draw = rng.next_f32();
    for (i, p) in probs.iter().enumerate() {
        draw -= *p;
        if draw <= 0.0 {
            return i;
        }
    }
    probs.len().saturating_sub(1)
}

pub fn argmax(values: &[f32]) -> usize {
    let mut best = 0;
    let mut best_v = f32::NEG_INFINITY;
    for (i, v) in values.iter().enumerate() {
        if *v > best_v {
            best_v = *v;
            best = i;
        }
    }
    best
}

/// y = x W + b, W stored as [in, out] row-major.
pub fn linear_forward(x: &[f32], w: &[f32], b: &[f32], inn: usize, out: usize) -> Vec<f32> {
    let mut y = b.to_vec();
    for i in 0..inn {
        let xi = x[i];
        let row = i * out;
        for o in 0..out {
            y[o] += xi * w[row + o];
        }
    }
    y
}

pub fn linear_backward(
    x: &[f32],
    w: &[f32],
    dy: &[f32],
    dx: &mut [f32],
    dw: &mut [f32],
    db: &mut [f32],
    inn: usize,
    out: usize,
) {
    for o in 0..out {
        db[o] += dy[o];
    }
    for i in 0..inn {
        let mut acc = 0.0;
        let row = i * out;
        let xi = x[i];
        for o in 0..out {
            dw[row + o] += xi * dy[o];
            acc += w[row + o] * dy[o];
        }
        dx[i] += acc;
    }
}

pub fn add_entropy_grad(logits_grad: &mut [f32], probs: &[f32], coef: f32) {
    let h = entropy(probs);
    for i in 0..probs.len() {
        let p = probs[i];
        let logp = if p > 1e-12 { p.ln() } else { -20.0 };
        // loss includes -coef * H, so gradient adds -coef * dH/dlogit
        let dh = -p * (logp + h);
        logits_grad[i] += -coef * dh;
    }
}

pub fn policy_grad(probs: &[f32], action: usize, advantage: f32, entropy_coef: f32) -> Vec<f32> {
    let mut grad = vec![0.0; probs.len()];
    for i in 0..probs.len() {
        let indicator = if i == action { 1.0 } else { 0.0 };
        // d(-log pi * advantage) / dlogit = advantage * (pi - onehot)
        grad[i] = advantage * (probs[i] - indicator);
    }
    add_entropy_grad(&mut grad, probs, entropy_coef);
    grad
}

#[derive(Clone, Debug)]
pub struct ConvCache {
    pub input: Vec<f32>,
    pub pre: Vec<f32>,
    pub out: Vec<f32>,
    pub in_c: usize,
    pub out_c: usize,
    pub h: usize,
    pub w: usize,
    pub oh: usize,
    pub ow: usize,
    pub k: usize,
    pub stride: usize,
}

pub fn conv_forward(
    input: &[f32],
    weight: &[f32],
    bias: &[f32],
    in_c: usize,
    out_c: usize,
    h: usize,
    w: usize,
    k: usize,
    stride: usize,
) -> ConvCache {
    let oh = (h - k) / stride + 1;
    let ow = (w - k) / stride + 1;
    let mut pre = vec![0.0; out_c * oh * ow];
    for oc in 0..out_c {
        for oy in 0..oh {
            for ox in 0..ow {
                let mut acc = bias[oc];
                for ic in 0..in_c {
                    for ky in 0..k {
                        for kx in 0..k {
                            let iy = oy * stride + ky;
                            let ix = ox * stride + kx;
                            let iv = input[(ic * h + iy) * w + ix];
                            let wv = weight[((oc * in_c + ic) * k + ky) * k + kx];
                            acc += iv * wv;
                        }
                    }
                }
                pre[(oc * oh + oy) * ow + ox] = acc;
            }
        }
    }
    let out: Vec<f32> = pre.iter().map(|v| relu(*v)).collect();
    ConvCache {
        input: input.to_vec(),
        pre,
        out,
        in_c,
        out_c,
        h,
        w,
        oh,
        ow,
        k,
        stride,
    }
}

pub fn conv_backward(
    cache: &ConvCache,
    weight: &[f32],
    dout: &[f32],
    dweight: &mut [f32],
    dbias: &mut [f32],
    dinput: &mut [f32],
) {
    let ConvCache {
        input,
        pre,
        in_c,
        out_c,
        h,
        w,
        oh,
        ow,
        k,
        stride,
        ..
    } = cache;
    let (in_c, out_c, h, w, oh, ow, k, stride) = (*in_c, *out_c, *h, *w, *oh, *ow, *k, *stride);
    let mut dpre = vec![0.0; dout.len()];
    for i in 0..dout.len() {
        dpre[i] = if pre[i] > 0.0 { dout[i] } else { 0.0 };
    }
    for oc in 0..out_c {
        for oy in 0..oh {
            for ox in 0..ow {
                let g = dpre[(oc * oh + oy) * ow + ox];
                dbias[oc] += g;
                for ic in 0..in_c {
                    for ky in 0..k {
                        for kx in 0..k {
                            let iy = oy * stride + ky;
                            let ix = ox * stride + kx;
                            let iv = input[(ic * h + iy) * w + ix];
                            let wi = ((oc * in_c + ic) * k + ky) * k + kx;
                            dweight[wi] += iv * g;
                            dinput[(ic * h + iy) * w + ix] += weight[wi] * g;
                        }
                    }
                }
            }
        }
    }
}

pub fn hwc_to_chw(image: &[f32], h: usize, w: usize, c: usize) -> Vec<f32> {
    let mut out = vec![0.0; h * w * c];
    for y in 0..h {
        for x in 0..w {
            for ch in 0..c {
                out[(ch * h + y) * w + x] = image[(y * w + x) * c + ch];
            }
        }
    }
    out
}
