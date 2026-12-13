use babel_core::Rng;
use babel_physics::{Body, Kind, World};
use serde::{Deserialize, Serialize};

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct SensorConfig {
    pub vision: bool,
    pub hearing: bool,
    pub touch: bool,
    pub proprioception: bool,
    pub width: usize,
    pub height: usize,
    pub channels: usize,
    pub fov_degrees: f32,
    pub range: f32,
    pub noise: f32,
    pub monochrome: bool,
    pub hearing_channels: usize,
    pub directional: bool,
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct Observation {
    pub vision: Vec<f32>,
    pub hearing: Vec<f32>,
    pub touch: Vec<f32>,
    pub body: Vec<f32>,
}

pub fn observe(
    world: &World,
    agent_id: u32,
    cfg: &SensorConfig,
    previous_action: &[f32],
    energy: f32,
    rng: &mut Rng,
) -> Observation {
    let agent = world.get(agent_id);
    Observation {
        vision: if cfg.vision {
            render_vision(world, agent, cfg, rng)
        } else {
            vec![0.0; cfg.width * cfg.height * cfg.channels.max(1)]
        },
        hearing: if cfg.hearing {
            hear(world, agent, cfg)
        } else {
            vec![0.0; cfg.hearing_channels + if cfg.directional { 2 } else { 0 }]
        },
        touch: if cfg.touch {
            touch(world, agent)
        } else {
            vec![0.0; 5]
        },
        body: if cfg.proprioception {
            proprioception(world, agent, previous_action, energy)
        } else {
            vec![0.0; 8]
        },
    }
}

fn render_vision(world: &World, agent: Option<&Body>, cfg: &SensorConfig, rng: &mut Rng) -> Vec<f32> {
    let channels = cfg.channels.max(1);
    let mut pixels = vec![0.02; cfg.width * cfg.height * channels];
    let Some(agent) = agent else {
        return pixels;
    };
    let fov = cfg.fov_degrees.to_radians();
    for y in 0..cfg.height {
        for x in 0..cfg.width {
            let u = (x as f32 + 0.5) / cfg.width as f32 - 0.5;
            let angle = agent.heading + u * fov;
            let v = (y as f32 + 0.5) / cfg.height as f32;
            let max_dist = cfg.range * (0.35 + 0.65 * v);
            let mut best: Option<(f32, [f32; 3], f32)> = None;
            for body in &world.bodies {
                if body.id == agent.id || body.contained_in.is_some() {
                    continue;
                }
                let dx = body.x - agent.x;
                let dy = body.y - agent.y;
                let dist = (dx * dx + dy * dy).sqrt();
                if dist > max_dist || dist < 0.05 {
                    continue;
                }
                let bearing = dy.atan2(dx);
                let mut delta = bearing - angle;
                while delta > std::f32::consts::PI {
                    delta -= std::f32::consts::TAU;
                }
                while delta < -std::f32::consts::PI {
                    delta += std::f32::consts::TAU;
                }
                let angular = (body.radius / dist.max(0.2)).atan();
                if delta.abs() > angular + 0.02 {
                    continue;
                }
                let shade = (body.light + 0.15).clamp(0.05, 1.0);
                if best.map(|b| dist < b.0).unwrap_or(true) {
                    best = Some((dist, body.color, shade));
                }
            }
            if let Some((_, color, shade)) = best {
                let idx = (y * cfg.width + x) * channels;
                if cfg.monochrome || channels == 1 {
                    let lum = 0.299 * color[0] + 0.587 * color[1] + 0.114 * color[2];
                    pixels[idx] = (lum * shade).clamp(0.0, 1.0);
                } else {
                    for c in 0..channels.min(3) {
                        let n = if cfg.noise > 0.0 { rng.normal() * cfg.noise } else { 0.0 };
                        pixels[idx + c] = (color[c] * shade + n).clamp(0.0, 1.0);
                    }
                }
            }
        }
    }
    pixels
}

fn hear(world: &World, agent: Option<&Body>, cfg: &SensorConfig) -> Vec<f32> {
    let mut channels = vec![0.0; cfg.hearing_channels];
    let mut left = 0.0;
    let mut right = 0.0;
    let Some(agent) = agent else {
        return channels;
    };
    for body in &world.bodies {
        if body.id == agent.id {
            continue;
        }
        let dx = body.x - agent.x;
        let dy = body.y - agent.y;
        let dist = (dx * dx + dy * dy).sqrt();
        let source = if body.sound_hz > 0.0 {
            body.sound_hz
        } else if matches!(body.kind, Kind::Sound) {
            440.0
        } else {
            0.0
        };
        if source <= 0.0 {
            continue;
        }
        let amp = 1.0 / (1.0 + dist * dist * 0.05);
        let bin = ((source / 80.0) as usize) % cfg.hearing_channels.max(1);
        channels[bin] += amp;
        let rel = dy.atan2(dx) - agent.heading;
        left += amp * (0.5 + 0.5 * rel.sin());
        right += amp * (0.5 - 0.5 * rel.sin());
    }
    if cfg.directional {
        channels.push(left);
        channels.push(right);
    }
    channels
}

fn touch(world: &World, agent: Option<&Body>) -> Vec<f32> {
    let mut out = vec![0.0; 5];
    let Some(agent) = agent else {
        return out;
    };
    let mut contacts = 0.0;
    let mut pressure = 0.0;
    let mut temperature = 0.0;
    let mut resistance = 0.0;
    for body in &world.bodies {
        if body.id == agent.id {
            continue;
        }
        let dx = body.x - agent.x;
        let dy = body.y - agent.y;
        let dist = (dx * dx + dy * dy).sqrt();
        if dist <= agent.radius + body.radius + 0.15 {
            contacts += 1.0;
            pressure += (agent.radius + body.radius + 0.15 - dist).max(0.0);
            temperature += body.temperature;
            resistance += body.friction * body.mass;
        }
    }
    let holding = world.bodies.iter().any(|b| b.held_by == Some(agent.id));
    out[0] = contacts;
    out[1] = pressure;
    out[2] = resistance;
    out[3] = if holding { 1.0 } else { 0.0 };
    out[4] = if contacts > 0.0 { temperature / contacts } else { 0.0 };
    out
}

fn proprioception(world: &World, agent: Option<&Body>, previous_action: &[f32], energy: f32) -> Vec<f32> {
    let Some(agent) = agent else {
        return vec![0.0; 8];
    };
    let speed = (agent.vx * agent.vx + agent.vy * agent.vy).sqrt();
    let holding = world.bodies.iter().any(|b| b.held_by == Some(agent.id));
    let mut out = vec![
        speed,
        agent.omega,
        if holding { 1.0 } else { 0.0 },
        energy,
        agent.heading.sin(),
        agent.heading.cos(),
    ];
    out.extend(previous_action.iter().copied().take(4));
    out
}

#[cfg(test)]
mod tests {
    use super::*;
    use babel_physics::{Body, Kind, World};

    #[test]
    fn vision_sees_nearby_object() {
        let mut world = World::new(32.0, 32.0, 0.05);
        let mut agent = Body::new(0, Kind::Agent, 8.0, 8.0);
        agent.heading = 0.0;
        let id = world.spawn(agent);
        let mut obj = Body::new(0, Kind::Movable, 12.0, 8.0);
        obj.color = [0.9, 0.1, 0.1];
        world.spawn(obj);
        let cfg = SensorConfig {
            vision: true,
            hearing: true,
            touch: true,
            proprioception: true,
            width: 16,
            height: 16,
            channels: 3,
            fov_degrees: 90.0,
            range: 20.0,
            noise: 0.0,
            monochrome: false,
            hearing_channels: 8,
            directional: true,
        };
        let mut rng = Rng::new(1);
        let obs = observe(&world, id, &cfg, &[], 1.0, &mut rng);
        assert!(obs.vision.iter().any(|v| *v > 0.1));
        assert_eq!(obs.touch.len(), 5);
    }

    #[test]
    fn disabled_vision_is_blank() {
        let mut world = World::new(16.0, 16.0, 0.05);
        let id = world.spawn(Body::new(0, Kind::Agent, 4.0, 4.0));
        let cfg = SensorConfig {
            vision: false,
            hearing: false,
            touch: false,
            proprioception: false,
            width: 8,
            height: 8,
            channels: 3,
            fov_degrees: 90.0,
            range: 10.0,
            noise: 0.0,
            monochrome: false,
            hearing_channels: 8,
            directional: false,
        };
        let mut rng = Rng::new(1);
        let obs = observe(&world, id, &cfg, &[], 1.0, &mut rng);
        assert!(obs.vision.iter().all(|v| *v == 0.0));
    }
}
