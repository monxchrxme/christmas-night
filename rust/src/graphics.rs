use fontdue::{Font, FontSettings};
use std::{
    collections::HashMap,
    fs,
    path::{Path, PathBuf},
};

pub type Color = [u8; 3];
pub fn tint(c: Color, power: f64) -> Color {
    c.map(|v| (v as f64 * power).clamp(0., 255.) as u8)
}
pub fn ease(v: f64) -> f64 {
    let v = v.clamp(0., 1.);
    v * v * (3. - 2. * v)
}

#[derive(Clone)]
pub struct Image {
    pub w: usize,
    pub h: usize,
    pub pixels: Vec<u8>,
}
impl Image {
    pub fn new(w: usize, h: usize) -> Self {
        Self {
            w,
            h,
            pixels: vec![0; w * h * 4],
        }
    }
    pub fn pixel(&mut self, x: i32, y: i32, c: Color, alpha: u8, add: bool) {
        if x < 0 || y < 0 || x >= self.w as i32 || y >= self.h as i32 || alpha == 0 {
            return;
        }
        let i = (y as usize * self.w + x as usize) * 4;
        if add {
            for (j, v) in c.iter().enumerate() {
                self.pixels[i + j] =
                    self.pixels[i + j].saturating_add(((*v as u32 * alpha as u32) / 255) as u8);
            }
            self.pixels[i + 3] = self.pixels[i + 3].max(alpha);
        } else if alpha == 255 || self.pixels[i + 3] == 0 {
            self.pixels[i..i + 3].copy_from_slice(&c);
            self.pixels[i + 3] = alpha;
        } else {
            let sa = alpha as u32;
            let da = self.pixels[i + 3] as u32;
            let a = sa + da * (255 - sa) / 255;
            for (j, v) in c.iter().enumerate() {
                self.pixels[i + j] = ((*v as u32 * sa
                    + self.pixels[i + j] as u32 * da * (255 - sa) / 255)
                    / a.max(1)) as u8;
            }
            self.pixels[i + 3] = a as u8;
        }
    }
    pub fn fill(&mut self, c: Color) {
        for p in self.pixels.chunks_exact_mut(4) {
            p[..3].copy_from_slice(&c);
            p[3] = 255;
        }
    }
    pub fn rect(&mut self, x: i32, y: i32, w: i32, h: i32, c: Color) {
        for yy in y.max(0)..(y + h).min(self.h as i32) {
            for xx in x.max(0)..(x + w).min(self.w as i32) {
                self.pixel(xx, yy, c, 255, false)
            }
        }
    }
    pub fn line(&mut self, a: (f64, f64), b: (f64, f64), c: Color) {
        let n = ((b.0 - a.0).abs().max((b.1 - a.1).abs()).ceil() as usize).max(1);
        for i in 0..=n {
            let t = i as f64 / n as f64;
            self.pixel(
                (a.0 + (b.0 - a.0) * t).round() as i32,
                (a.1 + (b.1 - a.1) * t).round() as i32,
                c,
                255,
                false,
            );
        }
    }
    pub fn circle(&mut self, x: f64, y: f64, r: f64, c: Color) {
        for yy in (-r as i32)..=(r as i32) {
            let half = (r * r - (yy * yy) as f64).max(0.).sqrt() as i32;
            self.rect(x as i32 - half, y as i32 + yy, half * 2 + 1, 1, c);
        }
    }
    pub fn polygon(&mut self, p: &[(f64, f64)], c: Color, outline: bool) {
        if outline {
            for i in 0..p.len() {
                self.line(p[i], p[(i + 1) % p.len()], c)
            }
            return;
        }
        let ymin = p.iter().map(|p| p.1 as i32).min().unwrap_or(0).max(0);
        let ymax = p
            .iter()
            .map(|p| p.1 as i32)
            .max()
            .unwrap_or(0)
            .min(self.h as i32 - 1);
        let mut intersections = Vec::with_capacity(p.len());
        for y in ymin..=ymax {
            intersections.clear();
            for i in 0..p.len() {
                let (a, b) = (p[i], p[(i + 1) % p.len()]);
                let yy = y as f64 + 0.5;
                if (a.1 <= yy && b.1 > yy) || (b.1 <= yy && a.1 > yy) {
                    intersections.push(a.0 + (yy - a.1) * (b.0 - a.0) / (b.1 - a.1));
                }
            }
            intersections.sort_by(f64::total_cmp);
            for span in intersections.chunks_exact(2) {
                self.rect(
                    span[0].ceil() as i32,
                    y,
                    (span[1].ceil() - span[0].ceil()) as i32,
                    1,
                    c,
                )
            }
        }
    }
    pub fn blit(&mut self, src: &Image, x: i32, y: i32, alpha: u8, add: bool) {
        self.blit_area(src, x, y, (0, 0, src.w as i32, src.h as i32), alpha, add);
    }
    pub fn blit_area(
        &mut self,
        src: &Image,
        x: i32,
        y: i32,
        area: (i32, i32, i32, i32),
        alpha: u8,
        add: bool,
    ) {
        let (sx, sy, w, h) = area;
        let x0 = 0.max(-x).max(-sx);
        let y0 = 0.max(-y).max(-sy);
        let x1 = w.min(self.w as i32 - x).min(src.w as i32 - sx);
        let y1 = h.min(self.h as i32 - y).min(src.h as i32 - sy);
        for yy in y0..y1 {
            for xx in x0..x1 {
                let i = ((sy + yy) as usize * src.w + (sx + xx) as usize) * 4;
                let a = (src.pixels[i + 3] as u16 * alpha as u16 / 255) as u8;
                if a != 0 {
                    self.pixel(
                        x + xx,
                        y + yy,
                        [src.pixels[i], src.pixels[i + 1], src.pixels[i + 2]],
                        a,
                        add,
                    );
                }
            }
        }
    }
    pub fn crop(&self, x: i32, y: i32, w: usize, h: usize) -> Self {
        let mut out = Self::new(w, h);
        out.blit_area(self, 0, 0, (x, y, w as i32, h as i32), 255, false);
        out
    }
    pub fn multiply(&mut self, c: Color) {
        for p in self.pixels.chunks_exact_mut(4) {
            for j in 0..3 {
                p[j] = (p[j] as u16 * c[j] as u16 / 255) as u8;
            }
        }
    }
    pub fn resized(&self, w: usize, h: usize) -> Self {
        let mut out = Self::new(w, h);
        for y in 0..h {
            let fy = ((y as f64 + 0.5) * self.h as f64 / h as f64 - 0.5).max(0.);
            let y0 = fy as usize;
            let dy = fy - y0 as f64;
            for x in 0..w {
                let fx = ((x as f64 + 0.5) * self.w as f64 / w as f64 - 0.5).max(0.);
                let x0 = fx as usize;
                let dx = fx - x0 as f64;
                for j in 0..4 {
                    let at = |xx: usize, yy: usize| {
                        self.pixels[(yy.min(self.h - 1) * self.w + xx.min(self.w - 1)) * 4 + j]
                            as f64
                    };
                    out.pixels[(y * w + x) * 4 + j] =
                        ((at(x0, y0) * (1. - dx) + at(x0 + 1, y0) * dx) * (1. - dy)
                            + (at(x0, y0 + 1) * (1. - dx) + at(x0 + 1, y0 + 1) * dx) * dy)
                            .round() as u8;
                }
            }
        }
        out
    }
    pub fn save(&self, path: &Path) -> Result<(), String> {
        if let Some(parent) = path.parent().filter(|p| !p.as_os_str().is_empty()) {
            fs::create_dir_all(parent).map_err(|e| e.to_string())?;
        }
        let file = fs::File::create(path).map_err(|e| e.to_string())?;
        let mut encoder =
            png::Encoder::new(std::io::BufWriter::new(file), self.w as u32, self.h as u32);
        encoder.set_color(png::ColorType::Rgba);
        encoder.set_depth(png::BitDepth::Eight);
        encoder
            .write_header()
            .map_err(|e| e.to_string())?
            .write_image_data(&self.pixels)
            .map_err(|e| e.to_string())
    }
}

struct Glyph {
    w: usize,
    h: usize,
    dx: i32,
    dy: i32,
    advance: f32,
    mask: Vec<u8>,
}
pub struct Ink {
    glyphs: HashMap<(u8, u16), Glyph>,
    pub font_path: PathBuf,
}
impl Ink {
    pub fn new(requested: Option<&Path>) -> Result<Self, String> {
        let paths = [
            "/System/Library/Fonts/Menlo.ttc",
            "/System/Library/Fonts/Monaco.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
            "/usr/share/fonts/truetype/liberation2/LiberationMono-Regular.ttf",
            "C:/Windows/Fonts/consola.ttf",
        ];
        let path = requested
            .map(Path::to_path_buf)
            .or_else(|| paths.iter().map(PathBuf::from).find(|p| p.exists()))
            .ok_or("Не найден моноширинный шрифт. Укажите --font /path/to/font.ttf")?;
        let bytes = fs::read(&path).map_err(|e| format!("{}: {e}", path.display()))?;
        let font = Font::from_bytes(bytes, FontSettings::default()).map_err(str::to_string)?;
        let mut glyphs = HashMap::new();
        for size in [8, 9, 10, 11, 12, 17, 22] {
            for ch in 32u8..=126 {
                let (m, mask) = font.rasterize(ch as char, size as f32);
                glyphs.insert(
                    (ch, size),
                    Glyph {
                        w: m.width,
                        h: m.height,
                        dx: m.xmin,
                        dy: (size as f64 * 0.9).round() as i32 - m.height as i32 - m.ymin,
                        advance: m.advance_width,
                        mask,
                    },
                );
            }
        }
        Ok(Self {
            glyphs,
            font_path: path,
        })
    }
    pub fn char(&self, img: &mut Image, ch: u8, x: f64, y: f64, c: Color, size: u16) {
        let Some(g) = self.glyphs.get(&(ch, size)) else {
            return;
        };
        let x = x as i32 + g.dx;
        let y = y as i32 + g.dy;
        for yy in 0..g.h {
            for xx in 0..g.w {
                let a = g.mask[yy * g.w + xx];
                if a != 0 {
                    img.pixel(x + xx as i32, y + yy as i32, c, a, false)
                }
            }
        }
    }
    pub fn text(&self, img: &mut Image, text: &str, x: f64, y: f64, c: Color, size: u16) {
        let mut pos = x;
        for ch in text.bytes() {
            self.char(img, ch, pos, y, c, size);
            pos += self
                .glyphs
                .get(&(ch, size))
                .map(|g| g.advance)
                .unwrap_or(size as f32 * 0.6) as f64;
        }
    }
    pub fn panel(&self, text: &str) -> Image {
        let width = (text.len() as f64 * 7.3 + 32.).ceil() as usize;
        let mut out = Image::new(width, 32);
        out.fill([3, 8, 18]);
        self.text(&mut out, text, 16., 8., [173, 195, 209], 12);
        out
    }
    pub fn glyph_image(&self, ch: u8, size: u16) -> Image {
        let mut image = Image::new(size as usize + 6, size as usize + 6);
        self.char(&mut image, ch, 2., 2., [255; 3], size);
        image
    }
}

pub fn glow(radius: usize, color: Color, power: f64) -> Image {
    let mut out = Image::new(radius * 2 + 2, radius * 2 + 2);
    for r in (1..=radius).rev().step_by(2) {
        let strength = (1. - r as f64 / radius as f64).powi(2) * power * 0.36;
        out.circle(
            radius as f64 + 1.,
            radius as f64 + 1.,
            r as f64,
            tint(color, strength),
        );
    }
    out
}

#[derive(Clone)]
pub struct Rng(u64);
impl Rng {
    pub fn new(seed: u64) -> Self {
        Self(seed.wrapping_add(0x9e3779b97f4a7c15))
    }
    pub fn unit(&mut self) -> f64 {
        let mut x = self.0;
        x ^= x >> 12;
        x ^= x << 25;
        x ^= x >> 27;
        self.0 = x;
        ((x.wrapping_mul(2685821657736338717) >> 11) as f64) / (1u64 << 53) as f64
    }
    pub fn range(&mut self, a: f64, b: f64) -> f64 {
        a + (b - a) * self.unit()
    }
    pub fn int(&mut self, a: usize, b: usize) -> usize {
        a + (self.unit() * (b - a) as f64) as usize
    }
    pub fn pick<T: Copy>(&mut self, items: &[T]) -> T {
        items[self.int(0, items.len())]
    }
    pub fn normal(&mut self, mean: f64, sigma: f64) -> f64 {
        mean + sigma
            * (-2. * self.unit().max(1e-12).ln()).sqrt()
            * (std::f64::consts::TAU * self.unit()).cos()
    }
}
