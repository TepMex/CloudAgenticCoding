use babel_core::Rng;
use serde::{Deserialize, Serialize};

pub const COLORS: [[f32; 3]; 8] = [
    [0.90, 0.18, 0.16],
    [0.95, 0.52, 0.12],
    [0.93, 0.84, 0.16],
    [0.18, 0.72, 0.28],
    [0.12, 0.74, 0.78],
    [0.18, 0.36, 0.90],
    [0.58, 0.24, 0.82],
    [0.90, 0.28, 0.62],
];

#[derive(Clone, Copy, Debug, Serialize, Deserialize, PartialEq)]
pub struct ObjectProps {
    pub color: u8,
    pub shape: u8,
    pub size: u8,
    pub pattern: u8,
    pub mass: f32,
    pub temperature: f32,
    pub friction: f32,
}

impl ObjectProps {
    pub fn naming(color: u8, shape: u8) -> Self {
        Self {
            color,
            shape,
            size: 3,
            pattern: 0,
            mass: 1.0,
            temperature: 0.5,
            friction: 0.4,
        }
    }

    pub fn key(&self) -> u32 {
        (self.color as u32)
            | ((self.shape as u32) << 4)
            | ((self.size as u32) << 8)
            | ((self.pattern as u32) << 12)
    }
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct Rendered {
    pub width: usize,
    pub height: usize,
    pub channels: usize,
    pub pixels: Vec<f32>,
}

pub fn render_object(
    props: &ObjectProps,
    width: usize,
    height: usize,
    channels: usize,
    rng: &mut Rng,
    monochrome: bool,
    noise: f32,
    texture_shift: f32,
) -> Rendered {
    let mut pixels = vec![0.0; width * height * channels.max(1)];
    let bg = 0.07 + texture_shift * 0.02;
    for px in pixels.chunks_mut(channels.max(1)) {
        for c in px.iter_mut() {
            *c = bg;
        }
    }
    let cx = width as f32 * 0.5 + rng.uniform(-1.2, 1.2);
    let cy = height as f32 * 0.5 + rng.uniform(-1.2, 1.2);
    let size_scale = 0.42 + 0.06 * props.size as f32;
    let radius = (width.min(height) as f32) * size_scale * rng.uniform(0.92, 1.08);
    let mut color = COLORS[(props.color as usize) % COLORS.len()];
    for c in &mut color {
        *c = (*c * rng.uniform(0.92, 1.08) + texture_shift * 0.03).clamp(0.0, 1.0);
    }
    if monochrome {
        let y = 0.299 * color[0] + 0.587 * color[1] + 0.114 * color[2];
        color = [y, y, y];
    }
    let rot = rng.uniform(-0.25, 0.25);
    let (sr, cr) = rot.sin_cos();
    for y in 0..height {
        for x in 0..width {
            let dx = (x as f32 + 0.5 - cx) / radius.max(1.0);
            let dy = (y as f32 + 0.5 - cy) / radius.max(1.0);
            let lx = dx * cr - dy * sr;
            let ly = dx * sr + dy * cr;
            if !inside_shape(props.shape, lx, ly) {
                continue;
            }
            let mut rgb = color;
            apply_pattern(props.pattern, lx, ly, &mut rgb);
            let idx = (y * width + x) * channels.max(1);
            if channels == 1 {
                pixels[idx] = (0.299 * rgb[0] + 0.587 * rgb[1] + 0.114 * rgb[2]).clamp(0.0, 1.0);
            } else {
                for c in 0..channels.min(3) {
                    let n = if noise > 0.0 { rng.normal() * noise } else { 0.0 };
                    pixels[idx + c] = (rgb[c] + n).clamp(0.0, 1.0);
                }
            }
        }
    }
    Rendered {
        width,
        height,
        channels: channels.max(1),
        pixels,
    }
}

fn inside_shape(shape: u8, x: f32, y: f32) -> bool {
    match shape % 8 {
        0 => x * x + y * y <= 1.0,
        1 => x.abs().max(y.abs()) <= 0.82,
        2 => y > -0.85 && y < 0.9 && x.abs() < (0.9 - y) * 0.7,
        3 => x.abs() + y.abs() <= 1.0,
        4 => {
            let a = (y + 1.0) * 0.7;
            y > -0.8 && y < 0.85 && x.abs() < a.max(0.15)
        }
        5 => {
            let ang = y.atan2(x);
            let r = (x * x + y * y).sqrt();
            r <= 0.78 + 0.08 * (ang * 3.0).cos()
        }
        6 => (x.abs() < 0.28 && y.abs() < 0.9) || (y.abs() < 0.28 && x.abs() < 0.9),
        _ => {
            let r = (x * x + y * y).sqrt();
            let ang = y.atan2(x);
            r <= 0.45 + 0.4 * (ang * 2.5).cos().abs()
        }
    }
}

fn apply_pattern(pattern: u8, x: f32, y: f32, rgb: &mut [f32; 3]) {
    match pattern % 8 {
        0 => {}
        1 => {
            if ((y * 6.0).floor() as i32) % 2 == 0 {
                for c in rgb.iter_mut() {
                    *c *= 0.55;
                }
            }
        }
        2 => {
            let gx = (x * 4.0).floor();
            let gy = (y * 4.0).floor();
            if ((gx + gy) as i32) % 2 == 0 {
                for c in rgb.iter_mut() {
                    *c *= 0.6;
                }
            }
        }
        3 => {
            if ((x * 5.0).floor() as i32 + (y * 5.0).floor() as i32) % 2 == 0 {
                for c in rgb.iter_mut() {
                    *c = (*c * 0.45 + 0.1).clamp(0.0, 1.0);
                }
            }
        }
        4 => {
            if x * x + y * y < 0.28 {
                for c in rgb.iter_mut() {
                    *c *= 0.35;
                }
            }
        }
        5 => {
            let shade = (0.55 + 0.45 * (x + 1.0) * 0.5).clamp(0.2, 1.0);
            for c in rgb.iter_mut() {
                *c *= shade;
            }
        }
        6 => {
            if ((x + y) * 5.0).sin().abs() < 0.35 || ((x - y) * 5.0).sin().abs() < 0.35 {
                for c in rgb.iter_mut() {
                    *c *= 0.5;
                }
            }
        }
        _ => {
            if x.abs().max(y.abs()) > 0.62 || x * x + y * y > 0.72 {
                for c in rgb.iter_mut() {
                    *c = (*c + 0.25).clamp(0.0, 1.0);
                }
            }
        }
    }
}

pub fn images_differ(a: &Rendered, b: &Rendered) -> bool {
    a.pixels
        .iter()
        .zip(b.pixels.iter())
        .any(|(x, y)| (x - y).abs() > 1e-4)
}

#[derive(Clone, Debug)]
pub struct NamingEpisode {
    pub target: ObjectProps,
    pub candidates: Vec<ObjectProps>,
    pub target_index: usize,
    pub sender_view: Rendered,
    pub receiver_views: Vec<Rendered>,
}

pub fn sample_naming_episode(
    rng: &mut Rng,
    width: usize,
    height: usize,
    channels: usize,
    monochrome: bool,
    noise: f32,
    texture_shift: f32,
    hard_negatives: bool,
) -> NamingEpisode {
    let color = rng.gen_range(8) as u8;
    let shape = rng.gen_range(4) as u8;
    let target = ObjectProps::naming(color, shape);
    let mut candidates = vec![target];
    if hard_negatives {
        let other_shape = (shape + 1 + rng.gen_range(3) as u8) % 4;
        candidates.push(ObjectProps::naming(color, other_shape));
        let other_color = (color + 1 + rng.gen_range(7) as u8) % 8;
        candidates.push(ObjectProps::naming(other_color, shape));
    }
    while candidates.len() < 5 {
        let c = ObjectProps::naming(rng.gen_range(8) as u8, rng.gen_range(4) as u8);
        if candidates.iter().all(|o| o.color != c.color || o.shape != c.shape) {
            candidates.push(c);
        }
    }
    let mut order: Vec<usize> = (0..candidates.len()).collect();
    rng.shuffle(&mut order);
    let candidates: Vec<ObjectProps> = order.iter().map(|i| candidates[*i]).collect();
    let target_index = candidates
        .iter()
        .position(|o| o.color == target.color && o.shape == target.shape)
        .unwrap_or(0);
    let sender_view = render_object(
        &target,
        width,
        height,
        channels,
        rng,
        monochrome,
        noise,
        texture_shift,
    );
    let receiver_views = candidates
        .iter()
        .map(|props| {
            render_object(
                props,
                width,
                height,
                channels,
                rng,
                monochrome,
                noise,
                texture_shift,
            )
        })
        .collect();
    NamingEpisode {
        target,
        candidates,
        target_index,
        sender_view,
        receiver_views,
    }
}

pub fn sample_composition_object(rng: &mut Rng, allowed: Option<&[ObjectProps]>) -> ObjectProps {
    if let Some(list) = allowed {
        return list[rng.gen_range(list.len())];
    }
    ObjectProps {
        color: rng.gen_range(8) as u8,
        shape: rng.gen_range(8) as u8,
        size: rng.gen_range(8) as u8,
        pattern: rng.gen_range(8) as u8,
        mass: 1.0,
        temperature: 0.5,
        friction: 0.4,
    }
}

pub fn composition_split(seed: u64) -> (Vec<ObjectProps>, Vec<ObjectProps>) {
    let mut all = Vec::new();
    for color in 0..8u8 {
        for shape in 0..8u8 {
            for size in 0..8u8 {
                for pattern in 0..8u8 {
                    all.push(ObjectProps {
                        color,
                        shape,
                        size,
                        pattern,
                        mass: 1.0,
                        temperature: 0.5,
                        friction: 0.4,
                    });
                }
            }
        }
    }
    let mut rng = Rng::new(seed ^ 0xC0FFEE);
    rng.shuffle(&mut all);
    let hold = all.len() / 5;
    let mut held = all[..hold].to_vec();
    let mut train = all[hold..].to_vec();
    // Keep every attribute value represented in training.
    for value in 0..8u8 {
        ensure_value(&mut train, &mut held, value);
    }
    (train, held)
}

fn ensure_value(train: &mut Vec<ObjectProps>, held: &mut Vec<ObjectProps>, value: u8) {
    let present = |list: &[ObjectProps]| {
        list.iter().any(|o| o.color == value)
            && list.iter().any(|o| o.shape == value)
            && list.iter().any(|o| o.size == value)
            && list.iter().any(|o| o.pattern == value)
    };
    if present(train) {
        return;
    }
    if let Some(idx) = held.iter().position(|o| {
        o.color == value || o.shape == value || o.size == value || o.pattern == value
    }) {
        train.push(held.remove(idx));
    }
}

pub fn sample_composition_episode(
    rng: &mut Rng,
    pool: &[ObjectProps],
    width: usize,
    height: usize,
    channels: usize,
    monochrome: bool,
    noise: f32,
    texture_shift: f32,
) -> NamingEpisode {
    let target = pool[rng.gen_range(pool.len())];
    let mut candidates = vec![target];
    // Hard negatives differ by one property.
    let mut hard = target;
    hard.color = (hard.color + 1) % 8;
    candidates.push(hard);
    hard = target;
    hard.shape = (hard.shape + 1) % 8;
    candidates.push(hard);
    hard = target;
    hard.size = (hard.size + 1) % 8;
    candidates.push(hard);
    hard = target;
    hard.pattern = (hard.pattern + 1) % 8;
    candidates.push(hard);
    let mut order: Vec<usize> = (0..candidates.len()).collect();
    rng.shuffle(&mut order);
    let candidates: Vec<ObjectProps> = order.iter().map(|i| candidates[*i]).collect();
    let target_index = candidates.iter().position(|o| o.key() == target.key()).unwrap_or(0);
    let sender_view = render_object(&target, width, height, channels, rng, monochrome, noise, texture_shift);
    let receiver_views = candidates
        .iter()
        .map(|props| render_object(props, width, height, channels, rng, monochrome, noise, texture_shift))
        .collect();
    NamingEpisode {
        target,
        candidates,
        target_index,
        sender_view,
        receiver_views,
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn independent_renders_differ() {
        let props = ObjectProps::naming(2, 1);
        let mut a = Rng::new(1);
        let mut b = Rng::new(2);
        let ia = render_object(&props, 16, 16, 3, &mut a, false, 0.0, 0.0);
        let ib = render_object(&props, 16, 16, 3, &mut b, false, 0.0, 0.0);
        assert!(images_differ(&ia, &ib));
    }

    #[test]
    fn naming_episode_has_unique_target() {
        let mut rng = Rng::new(9);
        let ep = sample_naming_episode(&mut rng, 16, 16, 3, false, 0.0, 0.0, true);
        assert_eq!(ep.candidates.len(), 5);
        let matches = ep
            .candidates
            .iter()
            .filter(|o| o.color == ep.target.color && o.shape == ep.target.shape)
            .count();
        assert_eq!(matches, 1);
        assert_eq!(
            ep.candidates[ep.target_index].color, ep.target.color
        );
    }

    #[test]
    fn holdout_is_about_twenty_percent() {
        let (train, held) = composition_split(1);
        assert_eq!(train.len() + held.len(), 4096);
        assert!(held.len() > 700 && held.len() < 900);
    }
}
