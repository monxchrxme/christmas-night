use crate::{
    assets::{gift_progress, Assets, BASE, CX, H, TOP, W},
    graphics::{ease, Image, Ink, Rng},
};
use std::f64::consts::TAU;

pub const MAX_SNOW: f64 = 2.5;
struct Snow {
    x: f64,
    y: f64,
    speed: f64,
    phase: f64,
    depth: usize,
    ch: u8,
}
struct Spark {
    vx: f64,
    vy: f64,
    life: f64,
    phase: f64,
    rate: f64,
    intensity: f64,
    style: usize,
}
pub struct Firework {
    pub active: bool,
    pub color: usize,
    pub age: f64,
    x: f64,
    y: f64,
    rotation: f64,
    speed: f64,
    sparks: Vec<Spark>,
}
impl Firework {
    fn new(color: usize, rng: &mut Rng) -> Self {
        let sparks = (0..680)
            .map(|_| {
                let angle = rng.range(0., TAU);
                let z = rng.range(-1., 1.);
                let mut speed = rng.range(260., 340.) * (1. - z * z).sqrt();
                if rng.unit() < 0.16 {
                    speed *= rng.range(0.3, 0.75)
                }
                let style = match rng.unit() {
                    v if v < 0.46 => 0,
                    v if v < 0.73 => 1,
                    v if v < 0.88 => 2,
                    _ => 3,
                };
                Spark {
                    vx: angle.cos() * speed,
                    vy: angle.sin() * speed,
                    life: rng.range(1.55, 3.8),
                    phase: rng.range(0., TAU),
                    rate: rng.range(10., 25.),
                    intensity: rng.range(0.75, 1.),
                    style,
                }
            })
            .collect();
        Self {
            active: false,
            color,
            age: 5.,
            x: 0.,
            y: 0.,
            rotation: 0.,
            speed: 1.,
            sparks,
        }
    }
    fn reset(&mut self, x: f64, y: f64, rng: &mut Rng, launch: bool) {
        self.active = true;
        self.x = x;
        self.y = y;
        self.age = if launch { -0.7 } else { 0. };
        self.rotation = rng.range(0., TAU);
        self.speed = rng.range(0.83, 1.13);
    }
    fn motion(t: f64) -> (f64, f64) {
        let travel = (1. - (-0.85 * t).exp()) / 0.85;
        (travel, 78. / 0.85 * (t - travel))
    }
    fn draw(&self, out: &mut Image, assets: &Assets) {
        if !self.active {
            return;
        }
        let age = self.age;
        if age < 0. {
            let y = self.y + (-age / 0.7).powf(1.5) * (H as f64 - self.y);
            out.blit(
                &assets.rockets[self.color],
                self.x as i32 - 18,
                y as i32 - 18,
                255,
                true,
            );
            return;
        }
        if age < 0.25 {
            let level = ((1. - age * 4.) * 8.).round().clamp(0., 8.) as usize;
            out.blit(
                &assets.flashes[self.color][level],
                self.x as i32 - 80,
                self.y as i32 - 80,
                255,
                true,
            );
        }
        let times = [age, (age - 0.045).max(0.), (age - 0.10).max(0.)];
        let motion = times.map(Self::motion);
        let (cos, sin) = (
            self.rotation.cos() * self.speed,
            self.rotation.sin() * self.speed,
        );
        for p in &self.sparks {
            if age >= p.life {
                continue;
            }
            let dx = p.vx * cos - p.vy * sin;
            let dy = p.vx * sin + p.vy * cos;
            let fade = (((p.life - age) / p.life) * 2.1).min(1.).powf(0.7);
            let flicker = 0.82 + 0.18 * (p.phase + age * p.rate).sin();
            let level = (15. * fade * p.intensity * flicker).clamp(1., 15.) as usize;
            for (i, &(travel, fall)) in motion.iter().enumerate() {
                let l = match i {
                    0 => level,
                    1 => (level as f64 * 0.55) as usize,
                    _ => (level as f64 * 0.23) as usize,
                };
                if l == 0 {
                    continue;
                }
                out.blit(
                    &assets.spark_sprites[self.color][if i == 0 { p.style } else { 0 }][l],
                    (self.x + dx * travel - 7.) as i32,
                    (self.y + dy * travel + fall - 7.) as i32,
                    255,
                    true,
                );
            }
        }
    }
}
pub struct Scene {
    pub time: f64,
    pub snow_level: f64,
    pub firework_level: u8,
    pub auto_fireworks: bool,
    pub reduced: bool,
    pub fireworks: Vec<Firework>,
    rng: Rng,
    snow: Vec<Snow>,
    next_firework: f64,
    side: f64,
}
impl Scene {
    pub fn new(seed: u64, reduced: bool) -> Self {
        let mut rng = Rng::new(seed);
        let snow = (0..3200)
            .map(|_| {
                let depth = match rng.unit() {
                    v if v < 0.43 => 0,
                    v if v < 0.83 => 1,
                    _ => 2,
                };
                Snow {
                    x: rng.range(-30., W as f64 + 30.),
                    y: rng.range(0., H as f64),
                    speed: rng.range(18., 34.) * (1. + depth as f64 * 0.75),
                    phase: rng.range(0., TAU),
                    depth,
                    ch: rng.pick(b"..+*"),
                }
            })
            .collect();
        let mut fireworks = Vec::with_capacity(12);
        for color in 0..4 {
            for _ in 0..3 {
                fireworks.push(Firework::new(color, &mut rng));
            }
        }
        Self {
            time: 0.,
            snow_level: 1.,
            firework_level: 2,
            auto_fireworks: !reduced,
            reduced,
            fireworks,
            rng,
            snow,
            next_firework: 5.4,
            side: -1.,
        }
    }
    pub fn restart(&mut self) {
        self.time = 0.;
        self.next_firework = 5.4;
        self.side = -1.;
        for f in &mut self.fireworks {
            f.active = false
        }
        for f in &mut self.snow {
            f.x = self.rng.range(-30., W as f64 + 30.);
            f.y = self.rng.range(0., H as f64);
        }
    }
    pub fn set_snow(&mut self, value: f64) {
        self.snow_level = value.clamp(0., MAX_SNOW);
    }
    pub fn change_fireworks(&mut self, delta: i8) {
        self.firework_level = (self.firework_level as i8 + delta).clamp(1, 5) as u8;
    }
    pub fn toggle_auto(&mut self) {
        self.auto_fireworks = !self.auto_fireworks;
        if self.auto_fireworks {
            self.next_firework = self.time
        }
    }
    pub fn burst(&mut self, position: Option<(f64, f64)>, launch: bool) {
        let (x, y) = position.unwrap_or_else(|| {
            let x = CX + self.side * self.rng.range(365., 440.);
            self.side *= -1.;
            (x, self.rng.range(230., 400.))
        });
        let color = self.rng.int(0, 4);
        let index = self
            .fireworks
            .iter()
            .position(|f| f.color == color && !f.active)
            .unwrap_or_else(|| {
                self.fireworks
                    .iter()
                    .enumerate()
                    .filter(|(_, f)| f.color == color)
                    .max_by(|(_, a), (_, b)| a.age.total_cmp(&b.age))
                    .map(|(i, _)| i)
                    .unwrap()
            });
        self.fireworks[index].reset(x, y, &mut self.rng, launch);
    }
    pub fn update(&mut self, dt: f64) {
        self.time += dt;
        if !self.reduced {
            let wind = 11. + (self.time * 0.17).sin() * 15.;
            for f in &mut self.snow {
                f.y += f.speed * dt;
                f.x += (wind + (self.time * 0.65 + f.phase).sin() * 12.)
                    * dt
                    * (1. + f.depth as f64 * 0.35);
                if f.y > H as f64 + 15. {
                    f.y = -15.
                }
                f.x = (f.x + 30.).rem_euclid(W as f64 + 60.) - 30.;
            }
        }
        if self.auto_fireworks && self.time >= self.next_firework {
            self.burst(None, true);
            let finale = self.time as u64 % 34 >= 27;
            let interval = self.rng.range(1.35, 1.85) / (0.65 + self.firework_level as f64 * 0.35);
            self.next_firework = self.time + interval * if finale { 0.6 } else { 1. };
        }
        for f in &mut self.fireworks {
            if f.active {
                f.age += dt;
                if f.age >= 4. {
                    f.active = false
                }
            }
        }
    }
    fn sway(&self, y: f64) -> i32 {
        let u = ((y - TOP) / (BASE - TOP)).clamp(0., 1.);
        ((self.time * 0.8 + u * 2.2).sin() * (1. - u) * 3.).round() as i32
    }
    fn draw_snow(&self, out: &mut Image, ink: &Ink, depth: usize) {
        let fraction = (self.snow_level * 0.45).min(1.);
        let count =
            (self.snow.iter().filter(|s| s.depth == depth).count() as f64 * fraction) as usize;
        let color = [[94, 133, 167], [181, 208, 228], [245, 252, 255]][depth];
        let variant = ((self.snow_level - 1.) * 1.6).clamp(0., 2.) as usize;
        let size = if depth == 2 {
            [12, 17, 22][variant]
        } else {
            [8, 10][depth]
        };
        for f in self.snow.iter().filter(|s| s.depth == depth).take(count) {
            ink.char(out, f.ch, f.x, f.y, color, size);
        }
    }
    pub fn draw(&self, out: &mut Image, ink: &Ink, assets: &Assets) {
        let ready = self.time >= 5.2 || self.reduced;
        out.pixels.copy_from_slice(if ready {
            &assets.ambient.pixels
        } else {
            &assets.background.pixels
        });
        self.draw_snow(out, ink, 0);
        for f in &self.fireworks {
            f.draw(out, assets)
        }
        let reveal = if self.reduced {
            1.
        } else {
            ease(self.time / 2.4)
        };
        let cutoff = (BASE - (BASE - TOP + 8.) * reveal) as i32;
        if ready {
            for part in &assets.foliage {
                out.blit(
                    &part.image,
                    part.x + self.sway(part.y as f64 + 8.),
                    part.y,
                    255,
                    false,
                );
            }
        } else {
            let area = (0, cutoff, W as i32, H as i32 - cutoff);
            out.blit_area(&assets.tree_glow, 0, cutoff, area, 255, true);
            out.blit_area(&assets.tree, 0, cutoff, area, 255, false);
            if self.time > 1.4 {
                let height = (ease((self.time - 1.4) / 2.) * (BASE - TOP + 50.)).round() as i32;
                out.blit_area(
                    &assets.decorations,
                    0,
                    TOP as i32 - 20,
                    (0, TOP as i32 - 20, W as i32, height),
                    255,
                    false,
                );
            }
            for (i, g) in assets.gifts.iter().enumerate() {
                let progress = gift_progress(self.time, i);
                if progress > 0. {
                    out.blit(
                        &g.image,
                        g.x,
                        g.y + ((1. - progress) * 25.).round() as i32,
                        (progress * 255.).round() as u8,
                        false,
                    );
                }
            }
        }
        for l in &assets.lamps {
            if l.y < cutoff as f64 || !l.front {
                continue;
            }
            let pulse = (self.time * 2.2 + l.phase).sin() * 0.5 + 0.5;
            let level = ((pulse * 8.) as usize).min(7);
            out.blit(
                &assets.lamp_sprites[l.color][level],
                l.x as i32 - 17 + if ready { self.sway(l.y) } else { 0 },
                l.y as i32 - 17,
                255,
                true,
            );
        }
        if self.time > 4.4 || self.reduced {
            out.blit(
                &assets.stars[(self.time * 20.) as usize % 48],
                CX as i32 - 90 + self.sway(TOP),
                TOP as i32 - 104,
                255,
                true,
            );
        }
        if ready {
            for g in &assets.gifts {
                out.blit(&g.image, g.x, g.y, 255, false);
            }
        }
        self.draw_snow(out, ink, 1);
        self.draw_snow(out, ink, 2);
    }
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn auto_toggle_does_not_remove_manual_bursts() {
        let mut s = Scene::new(12, false);
        s.toggle_auto();
        for _ in 0..600 {
            s.update(1. / 60.)
        }
        assert!(!s.fireworks.iter().any(|f| f.active));
        s.burst(Some((200., 200.)), false);
        assert_eq!(s.fireworks.iter().filter(|f| f.active).count(), 1);
        s.update(5.);
        assert!(!s.fireworks.iter().any(|f| f.active));
        s.toggle_auto();
        s.update(0.01);
        assert!(s.fireworks.iter().any(|f| f.active));
        s.toggle_auto();
        assert!(s.fireworks.iter().any(|f| f.active));
    }
    #[test]
    fn long_run_keeps_particles_bounded_and_pool_fixed() {
        let mut s = Scene::new(4, false);
        s.firework_level = 5;
        for _ in 0..7200 {
            s.update(1. / 60.)
        }
        assert_eq!(s.fireworks.len(), 12);
        assert!(s
            .snow
            .iter()
            .all(|f| f.x >= -30. && f.x < W as f64 + 30. && f.y >= -15. && f.y <= H as f64 + 15.));
    }
    #[test]
    fn replay_preserves_preferences_and_allocations() {
        let mut s = Scene::new(4, false);
        s.set_snow(2.5);
        s.firework_level = 5;
        s.auto_fireworks = false;
        let ptr = s.fireworks.as_ptr();
        s.burst(None, false);
        s.restart();
        assert_eq!(s.fireworks.as_ptr(), ptr);
        assert_eq!(s.snow_level, 2.5);
        assert_eq!(s.firework_level, 5);
        assert!(!s.auto_fireworks);
        assert!(!s.fireworks.iter().any(|f| f.active));
    }
    #[test]
    fn sparks_spread_and_fall() {
        let (a, ya) = Firework::motion(0.25);
        let (b, yb) = Firework::motion(1.35);
        assert!(b > a * 2.);
        assert!(yb > ya + 25.);
    }
    #[test]
    fn reduced_motion_stops_snow() {
        let mut s = Scene::new(4, true);
        let pos = (s.snow[0].x, s.snow[0].y);
        s.update(30.);
        assert_eq!(pos, (s.snow[0].x, s.snow[0].y));
        assert!(!s.fireworks.iter().any(|f| f.active));
        s.toggle_auto();
        s.update(0.01);
        assert!(s.fireworks.iter().any(|f| f.active));
    }
    #[test]
    fn gifts_appear_in_order() {
        assert_eq!(gift_progress(2., 0), 0.);
        assert!(gift_progress(3., 0) > gift_progress(3., 5));
        assert_eq!(gift_progress(5.2, 5), 1.);
    }
}
