use std::collections::{HashMap, HashSet};

use babel_language::pseudowords;
use serde::{Deserialize, Serialize};

#[derive(Clone, Debug, Default, Serialize, Deserialize)]
pub struct MetricPoint {
    pub step: u64,
    pub name: String,
    pub value: f32,
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct SymbolUse {
    pub symbols: Vec<u16>,
    pub color: u8,
    pub shape: u8,
    pub size: u8,
    pub pattern: u8,
    pub action: u8,
    pub agent: u32,
    pub success: bool,
    pub step: u64,
}

#[derive(Clone, Debug, Default, Serialize, Deserialize)]
pub struct SymbolHypothesis {
    pub symbol: u16,
    pub word: String,
    pub count: u64,
    pub first_step: u64,
    pub best_attribute: String,
    pub best_value: u8,
    pub confidence: f32,
    pub mutual_information: f32,
}

#[derive(Clone, Debug, Default, Serialize, Deserialize)]
pub struct CommunicationStats {
    pub task_success_rate: f32,
    pub reward: f32,
    pub vocabulary_size: usize,
    pub effective_vocabulary_size: f32,
    pub message_entropy: f32,
    pub mean_message_length: f32,
    pub unique_message_count: usize,
    pub communication_frequency: f32,
    pub mutual_information: f32,
    pub topographic_similarity: f32,
    pub positional_disentanglement: f32,
}

#[derive(Clone, Debug, Default, Serialize, Deserialize)]
pub struct AnalysisState {
    pub uses: Vec<SymbolUse>,
    pub successes: u64,
    pub trials: u64,
    pub reward_sum: f32,
    pub silent: u64,
}

impl AnalysisState {
    pub fn record(&mut self, item: SymbolUse) {
        self.trials += 1;
        if item.success {
            self.successes += 1;
        }
        if item.symbols.is_empty() {
            self.silent += 1;
        }
        self.reward_sum += if item.success { 1.0 } else { 0.0 };
        self.uses.push(item);
        if self.uses.len() > 4000 {
            let drop = self.uses.len() - 4000;
            self.uses.drain(0..drop);
        }
    }

    pub fn stats(&self) -> CommunicationStats {
        let mut symbol_counts: HashMap<u16, u64> = HashMap::new();
        let mut message_counts: HashMap<Vec<u16>, u64> = HashMap::new();
        let mut length_sum = 0.0;
        for item in &self.uses {
            length_sum += item.symbols.len() as f32;
            *message_counts.entry(item.symbols.clone()).or_insert(0) += 1;
            for s in &item.symbols {
                *symbol_counts.entry(*s).or_insert(0) += 1;
            }
        }
        let total_symbols: u64 = symbol_counts.values().sum();
        let entropy = entropy_counts(symbol_counts.values().copied(), total_symbols);
        let msg_total: u64 = message_counts.values().sum();
        let message_entropy = entropy_counts(message_counts.values().copied(), msg_total);
        CommunicationStats {
            task_success_rate: if self.trials == 0 {
                0.0
            } else {
                self.successes as f32 / self.trials as f32
            },
            reward: if self.trials == 0 {
                0.0
            } else {
                self.reward_sum / self.trials as f32
            },
            vocabulary_size: symbol_counts.len(),
            effective_vocabulary_size: entropy.exp(),
            message_entropy,
            mean_message_length: if self.uses.is_empty() {
                0.0
            } else {
                length_sum / self.uses.len() as f32
            },
            unique_message_count: message_counts.len(),
            communication_frequency: if self.trials == 0 {
                0.0
            } else {
                1.0 - self.silent as f32 / self.trials as f32
            },
            mutual_information: mutual_information_symbol_color(&self.uses),
            topographic_similarity: topographic_similarity(&self.uses),
            positional_disentanglement: positional_disentanglement(&self.uses),
        }
    }

    pub fn hypotheses(&self) -> Vec<SymbolHypothesis> {
        let mut by_symbol: HashMap<u16, Vec<&SymbolUse>> = HashMap::new();
        for item in &self.uses {
            if let Some(first) = item.symbols.first() {
                by_symbol.entry(*first).or_default().push(item);
            }
            for s in &item.symbols {
                by_symbol.entry(*s).or_default();
            }
        }
        let mut out = Vec::new();
        for (symbol, items) in by_symbol {
            if items.is_empty() {
                continue;
            }
            let mut best = ("color".to_string(), 0u8, 0.0f32);
            for (name, getter) in [
                ("color", 0usize),
                ("shape", 1),
                ("size", 2),
                ("pattern", 3),
            ] {
                let mut counts = [0u32; 8];
                for item in &items {
                    let value = match getter {
                        0 => item.color,
                        1 => item.shape,
                        2 => item.size,
                        _ => item.pattern,
                    } as usize
                        % 8;
                    counts[value] += 1;
                }
                let used = counts.iter().filter(|c| **c > 0).count();
                if used <= 1 {
                    continue;
                }
                let (value, count) = counts
                    .iter()
                    .enumerate()
                    .max_by_key(|(_, c)| *c)
                    .map(|(i, c)| (i as u8, *c))
                    .unwrap_or((0, 0));
                let conf = count as f32 / items.len() as f32;
                if conf > best.2 {
                    best = (name.to_string(), value, conf);
                }
            }
            let first_step = items.iter().map(|i| i.step).min().unwrap_or(0);
            out.push(SymbolHypothesis {
                symbol,
                word: pseudowords(&[symbol]),
                count: items.len() as u64,
                first_step,
                best_attribute: best.0,
                best_value: best.1,
                confidence: best.2,
                mutual_information: best.2,
            });
        }
        out.sort_by(|a, b| b.count.cmp(&a.count));
        out
    }
}

fn entropy_counts<I: Iterator<Item = u64>>(counts: I, total: u64) -> f32 {
    if total == 0 {
        return 0.0;
    }
    let mut h = 0.0;
    for c in counts {
        if c == 0 {
            continue;
        }
        let p = c as f32 / total as f32;
        h -= p * p.ln();
    }
    h
}

fn mutual_information_symbol_color(uses: &[SymbolUse]) -> f32 {
    if uses.is_empty() {
        return 0.0;
    }
    let mut joint: HashMap<(u16, u8), u64> = HashMap::new();
    let mut sym: HashMap<u16, u64> = HashMap::new();
    let mut col: HashMap<u8, u64> = HashMap::new();
    let mut n = 0u64;
    for item in uses {
        let Some(s) = item.symbols.first() else { continue };
        *joint.entry((*s, item.color)).or_insert(0) += 1;
        *sym.entry(*s).or_insert(0) += 1;
        *col.entry(item.color).or_insert(0) += 1;
        n += 1;
    }
    if n == 0 {
        return 0.0;
    }
    let mut mi = 0.0;
    for ((s, c), count) in joint {
        let pxy = count as f32 / n as f32;
        let px = sym[&s] as f32 / n as f32;
        let py = col[&c] as f32 / n as f32;
        mi += pxy * (pxy / (px * py).max(1e-8)).ln();
    }
    mi
}

fn meaning_distance(a: &SymbolUse, b: &SymbolUse) -> f32 {
    let mut d = 0.0;
    if a.color != b.color {
        d += 1.0;
    }
    if a.shape != b.shape {
        d += 1.0;
    }
    if a.size != b.size {
        d += 1.0;
    }
    if a.pattern != b.pattern {
        d += 1.0;
    }
    d
}

fn message_distance(a: &[u16], b: &[u16]) -> f32 {
    let n = a.len().max(b.len());
    if n == 0 {
        return 0.0;
    }
    let mut d = 0.0;
    for i in 0..n {
        let x = a.get(i).copied().unwrap_or(u16::MAX);
        let y = b.get(i).copied().unwrap_or(u16::MAX);
        if x != y {
            d += 1.0;
        }
    }
    d
}

fn topographic_similarity(uses: &[SymbolUse]) -> f32 {
    let sample: Vec<&SymbolUse> = uses.iter().rev().take(80).collect();
    if sample.len() < 4 {
        return 0.0;
    }
    let mut xs = Vec::new();
    let mut ys = Vec::new();
    for i in 0..sample.len() {
        for j in (i + 1)..sample.len() {
            xs.push(meaning_distance(sample[i], sample[j]));
            ys.push(message_distance(&sample[i].symbols, &sample[j].symbols));
        }
    }
    pearson(&xs, &ys)
}

fn positional_disentanglement(uses: &[SymbolUse]) -> f32 {
    if uses.is_empty() {
        return 0.0;
    }
    let max_len = uses.iter().map(|u| u.symbols.len()).max().unwrap_or(0);
    if max_len == 0 {
        return 0.0;
    }
    let mut score = 0.0;
    for pos in 0..max_len {
        let mut best: f32 = 0.0;
        for attr in 0..4 {
            let mut table: HashMap<(u16, u8), u32> = HashMap::new();
            let mut total = 0u32;
            for item in uses {
                let Some(sym) = item.symbols.get(pos) else { continue };
                let value = match attr {
                    0 => item.color,
                    1 => item.shape,
                    2 => item.size,
                    _ => item.pattern,
                };
                *table.entry((*sym, value)).or_insert(0) += 1;
                total += 1;
            }
            if total == 0 {
                continue;
            }
            let mut by_sym: HashMap<u16, (u8, u32, u32)> = HashMap::new();
            for ((sym, value), count) in table {
                let entry = by_sym.entry(sym).or_insert((value, 0, 0));
                entry.2 += count;
                if count > entry.1 {
                    entry.0 = value;
                    entry.1 = count;
                }
            }
            let mut purity = 0.0;
            let mut weight = 0.0;
            for (_, (_, best_count, total_count)) in by_sym {
                purity += best_count as f32;
                weight += total_count as f32;
            }
            if weight > 0.0 {
                best = best.max(purity / weight);
            }
        }
        score += best;
    }
    score / max_len as f32
}

fn pearson(x: &[f32], y: &[f32]) -> f32 {
    if x.len() != y.len() || x.is_empty() {
        return 0.0;
    }
    let n = x.len() as f32;
    let mx = x.iter().sum::<f32>() / n;
    let my = y.iter().sum::<f32>() / n;
    let mut num = 0.0;
    let mut dx = 0.0;
    let mut dy = 0.0;
    for i in 0..x.len() {
        let a = x[i] - mx;
        let b = y[i] - my;
        num += a * b;
        dx += a * a;
        dy += b * b;
    }
    num / (dx.sqrt() * dy.sqrt()).max(1e-8)
}

pub fn cosine(a: &[f32], b: &[f32]) -> f32 {
    let mut dot = 0.0;
    let mut na = 0.0;
    let mut nb = 0.0;
    for i in 0..a.len().min(b.len()) {
        dot += a[i] * b[i];
        na += a[i] * a[i];
        nb += b[i] * b[i];
    }
    dot / (na.sqrt() * nb.sqrt()).max(1e-8)
}

pub fn pca_2d(vectors: &[Vec<f32>]) -> Vec<[f32; 2]> {
    if vectors.is_empty() {
        return Vec::new();
    }
    let dim = vectors[0].len();
    let mut mean = vec![0.0; dim];
    for v in vectors {
        for i in 0..dim.min(v.len()) {
            mean[i] += v[i];
        }
    }
    for m in &mut mean {
        *m /= vectors.len() as f32;
    }
    let centered: Vec<Vec<f32>> = vectors
        .iter()
        .map(|v| v.iter().enumerate().map(|(i, x)| x - mean.get(i).copied().unwrap_or(0.0)).collect())
        .collect();
    let axis1 = power_axis(&centered, None);
    let axis2 = power_axis(&centered, Some(&axis1));
    centered
        .iter()
        .map(|v| [dot(v, &axis1), dot(v, &axis2)])
        .collect()
}

fn dot(a: &[f32], b: &[f32]) -> f32 {
    a.iter().zip(b.iter()).map(|(x, y)| x * y).sum()
}

fn power_axis(centered: &[Vec<f32>], orthogonal_to: Option<&[f32]>) -> Vec<f32> {
    let dim = centered.first().map(|v| v.len()).unwrap_or(1);
    let mut axis = vec![0.0; dim];
    for i in 0..dim {
        axis[i] = ((i * 17 + 3) % 13) as f32 / 13.0 - 0.5;
    }
    for _ in 0..12 {
        let mut next = vec![0.0; dim];
        for v in centered {
            let proj = dot(v, &axis);
            for i in 0..dim {
                next[i] += proj * v[i];
            }
        }
        if let Some(other) = orthogonal_to {
            let proj = dot(&next, other);
            for i in 0..dim {
                next[i] -= proj * other[i];
            }
        }
        let norm = dot(&next, &next).sqrt().max(1e-8);
        for v in &mut next {
            *v /= norm;
        }
        axis = next;
    }
    axis
}

pub fn kmeans(vectors: &[Vec<f32>], k: usize, seed_shift: usize) -> Vec<usize> {
    if vectors.is_empty() || k == 0 {
        return Vec::new();
    }
    let k = k.min(vectors.len());
    let mut centers: Vec<Vec<f32>> = (0..k).map(|i| vectors[(i * 7 + seed_shift) % vectors.len()].clone()).collect();
    let mut assign = vec![0usize; vectors.len()];
    for _ in 0..8 {
        for (i, v) in vectors.iter().enumerate() {
            let mut best = 0;
            let mut best_d = f32::INFINITY;
            for (c, center) in centers.iter().enumerate() {
                let d = v.iter().zip(center.iter()).map(|(a, b)| (a - b) * (a - b)).sum::<f32>();
                if d < best_d {
                    best_d = d;
                    best = c;
                }
            }
            assign[i] = best;
        }
        let dim = vectors[0].len();
        let mut sums = vec![vec![0.0; dim]; k];
        let mut counts = vec![0usize; k];
        for (i, v) in vectors.iter().enumerate() {
            counts[assign[i]] += 1;
            for d in 0..dim {
                sums[assign[i]][d] += v[d];
            }
        }
        for c in 0..k {
            if counts[c] == 0 {
                continue;
            }
            for d in 0..dim {
                centers[c][d] = sums[c][d] / counts[c] as f32;
            }
        }
    }
    assign
}

pub fn nearest_neighbors(vectors: &[Vec<f32>], index: usize, k: usize) -> Vec<(usize, f32)> {
    if index >= vectors.len() {
        return Vec::new();
    }
    let mut scored: Vec<(usize, f32)> = vectors
        .iter()
        .enumerate()
        .filter(|(i, _)| *i != index)
        .map(|(i, v)| (i, cosine(&vectors[index], v)))
        .collect();
    scored.sort_by(|a, b| b.1.partial_cmp(&a.1).unwrap_or(std::cmp::Ordering::Equal));
    scored.truncate(k);
    scored
}

pub fn effective_dimension(vectors: &[Vec<f32>]) -> f32 {
    if vectors.len() < 2 {
        return 0.0;
    }
    let dim = vectors[0].len();
    let mut var = vec![0.0; dim];
    let mut mean = vec![0.0; dim];
    for v in vectors {
        for i in 0..dim.min(v.len()) {
            mean[i] += v[i];
        }
    }
    for m in &mut mean {
        *m /= vectors.len() as f32;
    }
    for v in vectors {
        for i in 0..dim.min(v.len()) {
            let d = v[i] - mean[i];
            var[i] += d * d;
        }
    }
    let sum: f32 = var.iter().sum();
    let sumsq: f32 = var.iter().map(|v| v * v).sum();
    if sumsq <= 1e-8 {
        0.0
    } else {
        (sum * sum) / sumsq
    }
}

pub fn linear_probe_accuracy(vectors: &[Vec<f32>], labels: &[u8], classes: usize) -> f32 {
    if vectors.is_empty() || vectors.len() != labels.len() {
        return 0.0;
    }
    let dim = vectors[0].len();
    let mut weights = vec![vec![0.0; dim]; classes.max(1)];
    for _ in 0..12 {
        for (v, label) in vectors.iter().zip(labels.iter()) {
            let mut best = 0;
            let mut best_s = f32::NEG_INFINITY;
            for c in 0..classes {
                let s = dot(v, &weights[c]);
                if s > best_s {
                    best_s = s;
                    best = c;
                }
            }
            let y = (*label as usize) % classes.max(1);
            if best != y {
                for d in 0..dim.min(v.len()) {
                    weights[y][d] += 0.05 * v[d];
                    weights[best][d] -= 0.05 * v[d];
                }
            }
        }
    }
    let mut correct = 0;
    for (v, label) in vectors.iter().zip(labels.iter()) {
        let mut best = 0;
        let mut best_s = f32::NEG_INFINITY;
        for c in 0..classes {
            let s = dot(v, &weights[c]);
            if s > best_s {
                best_s = s;
                best = c;
            }
        }
        if best == (*label as usize) % classes.max(1) {
            correct += 1;
        }
    }
    correct as f32 / vectors.len() as f32
}

/// Orthogonal Procrustes alignment error after rotating `source` onto `target`.
pub fn procrustes_error(source: &[Vec<f32>], target: &[Vec<f32>]) -> f32 {
    let n = source.len().min(target.len());
    if n == 0 {
        return 0.0;
    }
    let dim = source[0].len().min(target[0].len());
    // For small dims, align by matching covariance via a few Jacobi-like sweeps on the cross matrix.
    let mut cross = vec![0.0; dim * dim];
    for i in 0..n {
        for r in 0..dim {
            for c in 0..dim {
                cross[r * dim + c] += source[i][r] * target[i][c];
            }
        }
    }
    let rotation = polar_rotation(&cross, dim);
    let mut err = 0.0;
    for i in 0..n {
        for c in 0..dim {
            let mut aligned = 0.0;
            for r in 0..dim {
                aligned += source[i][r] * rotation[r * dim + c];
            }
            let d = aligned - target[i][c];
            err += d * d;
        }
    }
    (err / n as f32).sqrt()
}

fn polar_rotation(cross: &[f32], dim: usize) -> Vec<f32> {
    // Newton iteration for polar decomposition: R <- 0.5 * (R + R^{-T}) is expensive.
    // Use a normalized cross matrix as a practical orthogonalization via Gram-Schmidt on columns.
    let mut m = cross.to_vec();
    for _ in 0..4 {
        let mut next = vec![0.0; dim * dim];
        for c in 0..dim {
            let mut col = vec![0.0; dim];
            for r in 0..dim {
                col[r] = m[r * dim + c];
            }
            for prev in 0..c {
                let mut proj = 0.0;
                for r in 0..dim {
                    proj += col[r] * next[r * dim + prev];
                }
                for r in 0..dim {
                    col[r] -= proj * next[r * dim + prev];
                }
            }
            let norm = col.iter().map(|v| v * v).sum::<f32>().sqrt().max(1e-6);
            for r in 0..dim {
                next[r * dim + c] = col[r] / norm;
            }
        }
        m = next;
    }
    m
}

pub fn pairwise_similarity_correlation(a: &[Vec<f32>], b: &[Vec<f32>]) -> f32 {
    let n = a.len().min(b.len());
    if n < 3 {
        return 0.0;
    }
    let mut xs = Vec::new();
    let mut ys = Vec::new();
    for i in 0..n {
        for j in (i + 1)..n {
            xs.push(cosine(&a[i], &a[j]));
            ys.push(cosine(&b[i], &b[j]));
        }
    }
    pearson(&xs, &ys)
}

pub fn mean_ci(values: &[f32]) -> (f32, f32, f32) {
    if values.is_empty() {
        return (0.0, 0.0, 0.0);
    }
    let mean = values.iter().sum::<f32>() / values.len() as f32;
    if values.len() == 1 {
        return (mean, mean, mean);
    }
    let var = values.iter().map(|v| (v - mean) * (v - mean)).sum::<f32>() / (values.len() - 1) as f32;
    let se = (var / values.len() as f32).sqrt();
    let margin = 1.96 * se;
    (mean, mean - margin, mean + margin)
}

pub fn unique_count(items: &[Vec<u16>]) -> usize {
    items.iter().cloned().collect::<HashSet<_>>().len()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn cosine_of_identical_vectors_is_one() {
        let a = vec![1.0, 0.0, 0.5];
        assert!((cosine(&a, &a) - 1.0).abs() < 1e-5);
    }

    #[test]
    fn confidence_interval_contains_mean() {
        let (mean, lo, hi) = mean_ci(&[0.2, 0.4, 0.6]);
        assert!(lo <= mean && mean <= hi);
    }
}
