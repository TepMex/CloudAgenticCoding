use std::collections::HashMap;

use serde::{Deserialize, Serialize};

#[derive(Clone, Copy, Debug, Serialize, Deserialize, PartialEq, Eq)]
pub enum Shape {
    Circle,
    Rect,
}

#[derive(Clone, Copy, Debug, Serialize, Deserialize, PartialEq, Eq)]
pub enum Kind {
    Agent,
    Movable,
    Obstacle,
    Energy,
    Container,
    Door,
    Switch,
    Sound,
    Light,
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct Body {
    pub id: u32,
    pub label: String,
    pub kind: Kind,
    pub shape: Shape,
    pub x: f32,
    pub y: f32,
    pub vx: f32,
    pub vy: f32,
    pub heading: f32,
    pub omega: f32,
    pub radius: f32,
    pub half_w: f32,
    pub half_h: f32,
    pub mass: f32,
    pub density: f32,
    pub friction: f32,
    pub restitution: f32,
    pub temperature: f32,
    pub strength: f32,
    pub energy_value: f32,
    pub mobile: bool,
    pub graspable: bool,
    pub held_by: Option<u32>,
    pub color: [f32; 3],
    pub open: bool,
    pub sound_hz: f32,
    pub light: f32,
    pub contained_in: Option<u32>,
}

impl Body {
    pub fn new(id: u32, kind: Kind, x: f32, y: f32) -> Self {
        Self {
            id,
            label: format!("body-{id}"),
            kind,
            shape: Shape::Circle,
            x,
            y,
            vx: 0.0,
            vy: 0.0,
            heading: 0.0,
            omega: 0.0,
            radius: 1.2,
            half_w: 1.2,
            half_h: 1.2,
            mass: 1.0,
            density: 1.0,
            friction: 0.3,
            restitution: 0.2,
            temperature: 0.5,
            strength: 1.0,
            energy_value: 0.0,
            mobile: !matches!(kind, Kind::Obstacle | Kind::Light),
            graspable: matches!(kind, Kind::Movable),
            held_by: None,
            color: [0.7, 0.7, 0.7],
            open: true,
            sound_hz: 0.0,
            light: if matches!(kind, Kind::Light) { 1.0 } else { 0.2 },
            contained_in: None,
        }
    }
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct ContactEvent {
    pub a: u32,
    pub b: u32,
    pub impulse: f32,
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct World {
    pub width: f32,
    pub height: f32,
    pub dt: f32,
    pub time: f32,
    pub bodies: Vec<Body>,
    pub events: Vec<ContactEvent>,
    pub next_id: u32,
}

impl World {
    pub fn new(width: f32, height: f32, dt: f32) -> Self {
        Self {
            width,
            height,
            dt,
            time: 0.0,
            bodies: Vec::new(),
            events: Vec::new(),
            next_id: 1,
        }
    }

    pub fn spawn(&mut self, mut body: Body) -> u32 {
        let id = self.next_id;
        self.next_id += 1;
        body.id = id;
        self.bodies.push(body);
        id
    }

    pub fn get(&self, id: u32) -> Option<&Body> {
        self.bodies.iter().find(|b| b.id == id)
    }

    pub fn get_mut(&mut self, id: u32) -> Option<&mut Body> {
        self.bodies.iter_mut().find(|b| b.id == id)
    }

    pub fn remove(&mut self, id: u32) {
        self.bodies.retain(|b| b.id != id);
    }

    pub fn step(&mut self) {
        self.events.clear();
        let dt = self.dt;
        for body in &mut self.bodies {
            if let Some(holder) = body.held_by {
                let _ = holder;
                continue;
            }
            if !body.mobile {
                continue;
            }
            body.vx *= 1.0 - body.friction * dt;
            body.vy *= 1.0 - body.friction * dt;
            body.x += body.vx * dt;
            body.y += body.vy * dt;
            body.heading += body.omega * dt;
            if body.x < body.radius {
                body.x = body.radius;
                body.vx = -body.vx * body.restitution;
            }
            if body.y < body.radius {
                body.y = body.radius;
                body.vy = -body.vy * body.restitution;
            }
            if body.x > self.width - body.radius {
                body.x = self.width - body.radius;
                body.vx = -body.vx * body.restitution;
            }
            if body.y > self.height - body.radius {
                body.y = self.height - body.radius;
                body.vy = -body.vy * body.restitution;
            }
        }
        self.resolve_collisions();
        self.follow_holders();
        self.time += dt;
    }

    fn follow_holders(&mut self) {
        let holders: Vec<(u32, f32, f32, f32)> = self
            .bodies
            .iter()
            .map(|b| (b.id, b.x, b.y, b.heading))
            .collect();
        for body in &mut self.bodies {
            if let Some(holder) = body.held_by {
                if let Some((_, x, y, heading)) = holders.iter().find(|h| h.0 == holder) {
                    body.x = x + heading.cos() * 1.6;
                    body.y = y + heading.sin() * 1.6;
                    body.vx = 0.0;
                    body.vy = 0.0;
                }
            }
        }
    }

    fn resolve_collisions(&mut self) {
        let pairs = self.broadphase();
        for (i, j) in pairs {
            if i >= self.bodies.len() || j >= self.bodies.len() {
                continue;
            }
            let (left, right) = self.bodies.split_at_mut(j);
            let a = &mut left[i];
            let b = &mut right[0];
            if a.held_by.is_some() || b.held_by.is_some() {
                continue;
            }
            if a.contained_in.is_some() || b.contained_in.is_some() {
                continue;
            }
            if matches!(a.kind, Kind::Door) && a.open {
                continue;
            }
            if matches!(b.kind, Kind::Door) && b.open {
                continue;
            }
            let dx = b.x - a.x;
            let dy = b.y - a.y;
            let dist = (dx * dx + dy * dy).sqrt().max(1e-5);
            let min_dist = a.radius + b.radius;
            if dist >= min_dist {
                continue;
            }
            let nx = dx / dist;
            let ny = dy / dist;
            let overlap = min_dist - dist;
            let inv_a = if a.mobile { 1.0 / a.mass.max(0.05) } else { 0.0 };
            let inv_b = if b.mobile { 1.0 / b.mass.max(0.05) } else { 0.0 };
            let inv_sum = (inv_a + inv_b).max(1e-5);
            a.x -= nx * overlap * (inv_a / inv_sum);
            a.y -= ny * overlap * (inv_a / inv_sum);
            b.x += nx * overlap * (inv_b / inv_sum);
            b.y += ny * overlap * (inv_b / inv_sum);
            let rvx = b.vx - a.vx;
            let rvy = b.vy - a.vy;
            let vel_n = rvx * nx + rvy * ny;
            if vel_n < 0.0 {
                let e = a.restitution.min(b.restitution);
                let impulse = -(1.0 + e) * vel_n / inv_sum;
                a.vx -= impulse * inv_a * nx;
                a.vy -= impulse * inv_a * ny;
                b.vx += impulse * inv_b * nx;
                b.vy += impulse * inv_b * ny;
                self.events.push(ContactEvent {
                    a: a.id,
                    b: b.id,
                    impulse: impulse.abs(),
                });
                a.sound_hz = 180.0 + impulse.abs() * 40.0;
                b.sound_hz = a.sound_hz;
            }
        }
    }

    fn broadphase(&self) -> Vec<(usize, usize)> {
        let cell = 4.0;
        let mut buckets: HashMap<(i32, i32), Vec<usize>> = HashMap::new();
        for (i, body) in self.bodies.iter().enumerate() {
            let key = ((body.x / cell).floor() as i32, (body.y / cell).floor() as i32);
            buckets.entry(key).or_default().push(i);
        }
        let mut pairs = Vec::new();
        for (i, body) in self.bodies.iter().enumerate() {
            let cx = (body.x / cell).floor() as i32;
            let cy = (body.y / cell).floor() as i32;
            for oy in -1..=1 {
                for ox in -1..=1 {
                    if let Some(list) = buckets.get(&(cx + ox, cy + oy)) {
                        for &j in list {
                            if j > i {
                                pairs.push((i, j));
                            }
                        }
                    }
                }
            }
        }
        pairs
    }

    pub fn apply_force(&mut self, id: u32, fx: f32, fy: f32) {
        let dt = self.dt;
        if let Some(body) = self.get_mut(id) {
            if body.mobile {
                let mass = body.mass.max(0.05);
                body.vx += fx / mass * dt;
                body.vy += fy / mass * dt;
            }
        }
    }

    pub fn grasp(&mut self, agent: u32, target: u32) -> bool {
        let Some(agent_body) = self.get(agent).cloned() else {
            return false;
        };
        let Some(target_body) = self.get(target) else {
            return false;
        };
        if !target_body.graspable || target_body.held_by.is_some() {
            return false;
        }
        let dx = target_body.x - agent_body.x;
        let dy = target_body.y - agent_body.y;
        if dx * dx + dy * dy > 9.0 {
            return false;
        }
        if let Some(body) = self.get_mut(target) {
            body.held_by = Some(agent);
            true
        } else {
            false
        }
    }

    pub fn release(&mut self, agent: u32) {
        for body in &mut self.bodies {
            if body.held_by == Some(agent) {
                body.held_by = None;
            }
        }
    }

    pub fn transfer(&mut self, from: u32, to: u32) -> bool {
        let Some(dest) = self.get(to).cloned() else {
            return false;
        };
        for body in &mut self.bodies {
            if body.held_by == Some(from) {
                let dx = dest.x - body.x;
                let dy = dest.y - body.y;
                if dx * dx + dy * dy < 16.0 {
                    body.held_by = Some(to);
                    return true;
                }
            }
        }
        false
    }

    pub fn consume_energy(&mut self, agent: u32) -> f32 {
        let Some(agent_body) = self.get(agent).cloned() else {
            return 0.0;
        };
        let mut gained = 0.0;
        for body in &mut self.bodies {
            if matches!(body.kind, Kind::Energy) {
                let dx = body.x - agent_body.x;
                let dy = body.y - agent_body.y;
                if dx * dx + dy * dy < 6.0 && body.energy_value > 0.0 {
                    gained += body.energy_value;
                    body.energy_value = 0.0;
                }
            }
        }
        gained
    }

    pub fn place_inside(&mut self, object: u32, container: u32) -> bool {
        let Some(container_body) = self.get(container).cloned() else {
            return false;
        };
        if !matches!(container_body.kind, Kind::Container) {
            return false;
        }
        if let Some(body) = self.get_mut(object) {
            body.contained_in = Some(container);
            body.held_by = None;
            body.x = container_body.x;
            body.y = container_body.y;
            true
        } else {
            false
        }
    }

    pub fn toggle_switch(&mut self, switch_id: u32) {
        let Some(switch) = self.get(switch_id).cloned() else {
            return;
        };
        if !matches!(switch.kind, Kind::Switch) {
            return;
        }
        for body in &mut self.bodies {
            if matches!(body.kind, Kind::Door) {
                body.open = !body.open;
            }
        }
    }

    pub fn query_radius(&self, x: f32, y: f32, radius: f32) -> Vec<u32> {
        self.bodies
            .iter()
            .filter(|b| {
                let dx = b.x - x;
                let dy = b.y - y;
                dx * dx + dy * dy <= radius * radius
            })
            .map(|b| b.id)
            .collect()
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn collision_separates_bodies() {
        let mut world = World::new(32.0, 32.0, 0.05);
        let mut a = Body::new(0, Kind::Movable, 10.0, 10.0);
        a.vx = 4.0;
        let mut b = Body::new(0, Kind::Movable, 12.0, 10.0);
        b.vx = -4.0;
        world.spawn(a);
        world.spawn(b);
        for _ in 0..8 {
            world.step();
        }
        let dx = world.bodies[0].x - world.bodies[1].x;
        let dy = world.bodies[0].y - world.bodies[1].y;
        let dist = (dx * dx + dy * dy).sqrt();
        assert!(dist > 1.5);
    }

    #[test]
    fn grasp_and_release() {
        let mut world = World::new(32.0, 32.0, 0.05);
        let agent = world.spawn(Body::new(0, Kind::Agent, 8.0, 8.0));
        let mut item = Body::new(0, Kind::Movable, 9.0, 8.0);
        item.graspable = true;
        let object = world.spawn(item);
        assert!(world.grasp(agent, object));
        assert_eq!(world.get(object).unwrap().held_by, Some(agent));
        world.release(agent);
        assert_eq!(world.get(object).unwrap().held_by, None);
    }
}
