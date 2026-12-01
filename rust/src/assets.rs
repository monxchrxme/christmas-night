use crate::graphics::{ease, glow, tint, Color, Image, Ink, Rng};
use std::f64::consts::{PI, TAU};
pub const W: usize = 1280;
pub const H: usize = 960;
pub const CX: f64 = 640.;
pub const TOP: f64 = 159.;
pub const BASE: f64 = 852.;
pub const COLORS: [Color; 4] = [
    [255, 182, 70],
    [92, 220, 255],
    [255, 100, 116],
    [255, 226, 155],
];
pub struct Placed {
    pub image: Image,
    pub x: i32,
    pub y: i32,
}
pub struct Lamp {
    pub x: f64,
    pub y: f64,
    pub color: usize,
    pub phase: f64,
    pub front: bool,
}
pub struct Assets {
    pub background: Image,
    pub ambient: Image,
    pub tree: Image,
    pub decorations: Image,
    pub tree_glow: Image,
    pub foliage: Vec<Placed>,
    pub gifts: Vec<Placed>,
    pub stars: Vec<Image>,
    pub lamps: Vec<Lamp>,
    pub lamp_sprites: Vec<Vec<Image>>,
    pub spark_sprites: Vec<Vec<Vec<Image>>>,
    pub flashes: Vec<Vec<Image>>,
    pub rockets: Vec<Image>,
}
pub fn half_width(u: f64, side: f64) -> f64 {
    let tier = (u * 14. + (u * 19. + side).sin() * 0.08).rem_euclid(1.);
    let branch = 0.77 + 0.23 * tier.powf(0.48);
    let needles = 1. + 0.024 * (u * 231. + side * 2.).sin() + 0.019 * (u * 477. - side).sin();
    (u * 239. * branch * needles * (1. + 0.025 * (u * 27. + side * 1.8).sin())).max(2.)
}
impl Assets {
    pub fn new(ink: &Ink, seed: u64) -> Self {
        let mut rng = Rng::new(seed);
        let background = background(ink, &mut rng);
        let tree = tree(ink, &mut rng);
        let (decorations, lamps) = decorations(ink, &mut rng);
        let gifts = make_gifts(ink, &mut rng);
        let mut emission = tree.clone();
        emission.multiply([110, 160, 110]);
        let tree_glow = emission.resized(W / 24, H / 24).resized(W, H);
        let mut ambient = background.clone();
        ambient.blit(&tree_glow, 0, 0, 255, true);
        let mut foliage_image = tree.clone();
        foliage_image.blit(&decorations, 0, 0, 255, false);
        let mut foliage = Vec::new();
        for y in ((TOP as i32 - 20)..(BASE as i32 + 20)).step_by(16) {
            foliage.push(Placed {
                image: foliage_image.crop(CX as i32 - 255, y, 510, 16),
                x: CX as i32 - 255,
                y,
            });
        }
        let lamp_colors = [[133, 255, 174], [207, 255, 215], [255, 227, 140]];
        let lamp_sprites = lamp_colors
            .iter()
            .map(|&color| {
                (0..8)
                    .map(|level| {
                        let power = 0.55 + level as f64 * 0.10;
                        let mut img = glow(17, color, power);
                        ink.char(
                            &mut img,
                            if level > 4 { b'+' } else { b'*' },
                            14.,
                            12.,
                            tint(color, power.min(1.)),
                            10,
                        );
                        img
                    })
                    .collect()
            })
            .collect();
        let spark_sprites = COLORS
            .iter()
            .map(|&color| {
                b".+*:"
                    .iter()
                    .map(|&ch| {
                        (0..16)
                            .map(|level| {
                                let mut img = Image::new(14, 14);
                                if level > 0 {
                                    let strength = (level as f64 / 15.).powf(1.2);
                                    let hot = ((level as f64 - 12.) / 3.).max(0.) * 0.72;
                                    let rgb =
                                        color.map(|c| (c as f64 * (1. - hot) + 255. * hot) as u8);
                                    img.circle(7., 7., 6., tint(color, strength * 0.045));
                                    img.circle(7., 7., 3., tint(color, strength * 0.12));
                                    ink.char(&mut img, ch, 4., 1., tint(rgb, strength), 10);
                                }
                                img
                            })
                            .collect()
                    })
                    .collect()
            })
            .collect();
        let flashes = COLORS
            .iter()
            .map(|&c| (0..9).map(|i| glow(80, c, i as f64 / 8.)).collect())
            .collect();
        let rockets = COLORS
            .iter()
            .map(|&c| {
                let mut img = Image::new(36, 90);
                let g = glow(18, c, 1.);
                img.blit(&g, 0, 0, 255, true);
                for i in 0..10 {
                    img.circle(18., 18. + i as f64 * 5., 1., tint(c, 1. - i as f64 / 10.));
                }
                img
            })
            .collect();
        Self {
            background,
            ambient,
            tree,
            decorations,
            tree_glow,
            foliage,
            gifts,
            stars: stars(ink),
            lamps,
            lamp_sprites,
            spark_sprites,
            flashes,
            rockets,
        }
    }
}
fn background(ink: &Ink, rng: &mut Rng) -> Image {
    let mut img = Image::new(W, H);
    for y in 0..H {
        let k = y as f64 / H as f64;
        img.rect(
            0,
            y as i32,
            W as i32,
            1,
            [
                (3. + k * 2.) as u8,
                (8. + k * 7.) as u8,
                (18. + k * 13.) as u8,
            ],
        );
    }
    img.blit(&glow(120, [59, 120, 193], 0.8), 65, -16, 255, true);
    for _ in 0..320 {
        let x = rng.range(0., W as f64);
        let y = rng.range(0., 670.);
        let ch = rng.pick(b"..+");
        let color = rng.pick(&[[28, 50, 73], [50, 76, 103], [79, 104, 126]]);
        ink.char(&mut img, ch, x, y, color, 9);
    }
    for y in (-44i32..45).step_by(6) {
        for x in (-44i32..45).step_by(5) {
            if x * x + y * y < 44 * 44 {
                let (xx, yy) = (x as f64, y as f64);
                let crater = (xx * 0.21 + yy * 0.13).sin() * (yy * 0.19 - xx * 0.08).sin();
                let shade = 0.8 + crater * 0.15 - (-xx - 13.).max(0.) / 95.;
                ink.char(
                    &mut img,
                    rng.pick(b"=-+o"),
                    183. + xx,
                    105. + yy,
                    tint([190, 229, 241], shade),
                    9,
                );
            }
        }
    }
    for layer in 0..3 {
        for x in (-40i32..W as i32 + 60).step_by(28 + layer * 16) {
            let height = rng.int(55, 155) as i32 + layer as i32 * 15;
            let bottom = 611 + layer as i32 * 25 + rng.int(0, 22) as i32 - 8;
            let peak = bottom - height;
            for y in (peak..bottom).step_by(6) {
                let u = (y - peak) as f64 / height as f64;
                let width = u * (18. + layer as f64 * 9.) * (0.78 + 0.22 * (u * 25.).sin());
                for xx in ((x as f64 - width) as i32..(x as f64 + width) as i32).step_by(6) {
                    if rng.unit() < 0.15 {
                        continue;
                    }
                    let col = rng.pick(&[[17, 47, 93], [24, 67, 132], [35, 88, 167]]);
                    ink.char(
                        &mut img,
                        rng.pick(b"/^|:."),
                        xx as f64,
                        y as f64,
                        tint(col, 0.65 + layer as f64 * 0.25),
                        9,
                    );
                }
            }
        }
    }
    for y in (645..H).step_by(6) {
        for x in (0..W).step_by(6) {
            if rng.unit() < 0.23 {
                continue;
            }
            let (xx, yy) = (x as f64, y as f64);
            let ripple = (xx * 0.016 + yy * 0.085).sin() + (xx * 0.035 - yy * 0.12).sin();
            let k = (yy - 645.) / (H as f64 - 645.);
            let strength = (0.33 + 0.22 * ripple + rng.unit() * 0.35) * (0.65 + k * 0.4);
            ink.char(
                &mut img,
                rng.pick(b"-_.~:"),
                xx,
                yy,
                tint([57, 131, 218], strength.max(0.18)),
                10,
            );
        }
    }
    for _ in 0..700 {
        let x = rng.range(0., W as f64);
        let y = rng.range(650., H as f64);
        let c = rng.pick(&[[39, 83, 123], [61, 121, 163], [111, 160, 190]]);
        ink.char(&mut img, b'.', x, y, c, 10);
    }
    for _ in 0..160 {
        let x = rng.normal(CX, 130.);
        let y = rng.range(BASE + 10., H as f64);
        let c = [16, rng.int(45, 95) as u8, 58];
        ink.char(&mut img, rng.pick(b"-._"), x, y, c, 9);
    }
    img
}
fn tree(ink: &Ink, rng: &mut Rng) -> Image {
    let mut img = Image::new(W, H);
    for y in TOP as i32..BASE as i32 {
        let u = (y as f64 - TOP) / (BASE - TOP);
        let left = half_width(u, -1.);
        let right = half_width(u, 1.);
        img.rect(
            (CX - left) as i32,
            y,
            (left + right) as i32 + 1,
            1,
            [3, 56, 23],
        );
    }
    let palette = [
        [18, 158, 60],
        [24, 193, 73],
        [37, 224, 91],
        [53, 249, 113],
        [89, 255, 145],
        [138, 255, 177],
    ];
    for y in ((TOP as i32 + 2)..BASE as i32).step_by(5) {
        let yy = y as f64;
        let u = (yy - TOP) / (BASE - TOP);
        let left = half_width(u, -1.);
        let right = half_width(u, 1.);
        let band = (u * TAU * 14.).sin();
        for x in ((CX - left) as i32..(CX + right) as i32).step_by(4) {
            let xx = x as f64;
            let center = 1. - ((xx - CX) / ((left + right) / 2.).max(1.)).abs();
            let patch = (xx * 0.037 + yy * 0.029).sin() * (yy * 0.061 - xx * 0.014).sin()
                + (xx * 0.103 - yy * 0.047).sin() * 0.45;
            let index = (2. + center + band * 0.65 + patch * 1.4 + rng.range(-0.7, 0.7))
                .round()
                .clamp(0., 5.) as usize;
            let ch = rng.pick(b"==-_+~/\\");
            let dx = rng.pick(&[0., 0., 0., 1.]);
            let dy = rng.pick(&[0., 0., 1.]);
            ink.char(&mut img, ch, xx + dx, yy - 1. + dy, palette[index], 8);
            if rng.unit() < 0.025 {
                ink.char(&mut img, b'.', xx, yy, [187, 255, 212], 10);
            }
        }
    }
    for n in 1..15 {
        let u = n as f64 / 14.35;
        let y = TOP + u * (BASE - TOP);
        for side in [-1., 1.] {
            let half = half_width(u, side);
            for j in 0..(half / 4.) as usize {
                let x = CX + side * j as f64 * 4.;
                let yy = y
                    + (j as f64 * 4. / half).powf(1.5) * 10.
                    + (j as f64 * 0.35 + n as f64).sin() * 2.;
                if rng.unit() < 0.18 {
                    continue;
                }
                let ch = rng.pick(&[b'-', b'=', b'.', if side < 0. { b'/' } else { b'\\' }]);
                let c = rng.pick(&[[79, 245, 133], [38, 178, 80], [111, 255, 160]]);
                ink.char(&mut img, ch, x, yy, c, 8);
            }
            for j in 0..5 {
                ink.char(
                    &mut img,
                    if side < 0. { b'/' } else { b'\\' },
                    CX + side * (half + j as f64 * 2.),
                    y + 7. + j as f64 * 2.,
                    [35, 183, 82],
                    8,
                );
            }
        }
    }
    for y in (BASE as i32..BASE as i32 + 17).step_by(6) {
        for x in (CX as i32 - 14..CX as i32 + 15).step_by(5) {
            ink.char(&mut img, b'|', x as f64, y as f64, [95, 66, 39], 9);
        }
    }
    img
}
fn ornament(img: &mut Image, ink: &Ink, rng: &mut Rng, x: f64, y: f64, r: i32, color: Color) {
    img.circle(x, y, r as f64, tint(color, 0.28));
    ink.char(img, b'n', x - 3., y - r as f64 - 7., [211, 180, 103], 9);
    for yy in (-r..r + 1).step_by(4) {
        for xx in (-r..r + 1).step_by(4) {
            if xx * xx + yy * yy > r * r {
                continue;
            }
            let light = 0.62
                + 0.54
                    * (1.
                        - (xx as f64 + r as f64 * 0.3).hypot(yy as f64 + r as f64 * 0.3)
                            / (r as f64 * 1.6))
                        .max(0.);
            ink.char(
                img,
                rng.pick(b"o=-:"),
                x + xx as f64 - 2.,
                y + yy as f64 - 3.,
                tint(color, light),
                8,
            );
        }
    }
    ink.char(
        img,
        b'+',
        x - r as f64 * 0.4,
        y - r as f64 * 0.6,
        [255, 239, 203],
        8,
    );
}
fn decorations(ink: &Ink, rng: &mut Rng) -> (Image, Vec<Lamp>) {
    let mut img = Image::new(W, H);
    for n in 1..11 {
        let u = n as f64 / 11.2;
        let half = half_width(u, 1.) * 0.91;
        for i in 0..=(half * 2. / 4.) as usize {
            let q = i as f64 * 4. / (half * 2.);
            let x = CX - half + q * half * 2.;
            let y = TOP + u * (BASE - TOP) + (q * PI * 3.).sin().powi(2) * (7. + u * 11.);
            let color = rng.pick(&[[220, 177, 68], [255, 219, 116], [163, 135, 55]]);
            ink.char(
                &mut img,
                if i % 3 != 0 { b'u' } else { b'o' },
                x,
                y,
                color,
                10,
            );
        }
    }
    let palette = [
        [255, 64, 88],
        [255, 193, 68],
        [117, 202, 233],
        [226, 67, 91],
    ];
    for row in 1..10 {
        let u = row as f64 / 10.3;
        let half = half_width(u, 1.) * 0.80;
        let count = 1 + row / 2;
        for n in 0..count {
            let x = CX
                + (n as f64 - (count - 1) as f64 / 2.) * half * 1.6 / ((count - 1).max(1)) as f64
                + rng.range(-7., 7.);
            let y = TOP + u * (BASE - TOP) + rng.range(-8., 9.);
            let r = rng.int(10, 15 + row / 3) as i32;
            ornament(
                &mut img,
                ink,
                rng,
                x,
                y,
                r,
                palette[(row + n) % palette.len()],
            );
        }
    }
    let mut lamps = Vec::new();
    for i in 0..210 {
        let u = (i + 2) as f64 / 214.;
        let angle = u * TAU * 9.4;
        lamps.push(Lamp {
            x: CX + angle.sin() * half_width(u, 1.) * 0.94,
            y: TOP + u * (BASE - TOP),
            color: rng.int(0, 3),
            phase: rng.range(0., TAU),
            front: angle.cos() > -0.25,
        });
    }
    (img, lamps)
}
fn gift(
    ink: &Ink,
    rng: &mut Rng,
    position: (f64, f64),
    size: (f64, f64),
    color: Color,
    ribbon: Color,
) -> Placed {
    let (x, bottom) = position;
    let (w, h) = size;
    let y = bottom - h;
    let depth = (w * 0.17).floor().max(8.);
    let mut img = Image::new(W, H);
    img.rect(x as i32, y as i32, w as i32, h as i32, tint(color, 0.24));
    img.polygon(
        &[
            (x, y),
            (x + depth, y - depth),
            (x + w + depth, y - depth),
            (x + w, y),
        ],
        tint(color, 0.22),
        false,
    );
    img.polygon(
        &[
            (x + w, y),
            (x + w + depth, y - depth),
            (x + w + depth, bottom - depth),
            (x + w, bottom),
        ],
        tint(color, 0.1),
        false,
    );
    for yy in (y as i32..bottom as i32).step_by(6) {
        for xx in (x as i32..(x + w) as i32).step_by(5) {
            let is_ribbon = (xx as f64 - (x + w * 0.48)).abs() < w * 0.11;
            let shade = if is_ribbon {
                1. + rng.unit() * 0.28
            } else {
                0.72 + rng.unit() * 0.45
            };
            let ch = if is_ribbon { b'|' } else { rng.pick(b"=-:+") };
            ink.char(
                &mut img,
                ch,
                xx as f64,
                yy as f64,
                tint(if is_ribbon { ribbon } else { color }, shade),
                9,
            );
        }
        ink.char(&mut img, b'|', x, yy as f64, tint(color, 1.1), 9);
        ink.char(&mut img, b'|', x + w, yy as f64, tint(color, 0.5), 9);
        ink.char(
            &mut img,
            b':',
            x + w + depth,
            yy as f64 - depth,
            tint(color, 0.45),
            9,
        );
    }
    for xx in (x as i32..(x + w) as i32).step_by(5) {
        ink.char(&mut img, b'=', xx as f64, y - 2., tint(color, 1.05), 9);
        ink.char(&mut img, b'-', xx as f64, bottom, tint(color, 0.8), 9);
    }
    let mid = x + w * 0.48;
    for dir in [-1., 1.] {
        for i in 0..18 {
            let a = i as f64 / 17. * TAU;
            ink.char(
                &mut img,
                b'.',
                mid + dir * (8. + a.cos() * 8.),
                y - 10. - depth / 2. + a.sin() * 6.,
                ribbon,
                9,
            );
        }
    }
    ink.char(
        &mut img,
        b'+',
        mid - 1.,
        y - depth / 2. - 9.,
        [255, 235, 180],
        11,
    );
    let bx = x as i32 - 5;
    let by = (y - w * 0.17 - 28.) as i32;
    let bw = (w * 1.17 + 16.) as usize;
    let bh = (h + w * 0.17 + 42.) as usize;
    Placed {
        image: img.crop(bx, by, bw, bh),
        x: bx,
        y: by,
    }
}
fn make_gifts(ink: &Ink, rng: &mut Rng) -> Vec<Placed> {
    let red = [217, 40, 63];
    let gold = [248, 191, 78];
    let ice = [195, 226, 229];
    [
        (326., 866., 69., 97., gold),
        (409., 893., 74., 83., ice),
        (493., 901., 59., 48., gold),
        (727., 903., 69., 77., ice),
        (805., 898., 86., 109., gold),
        (906., 884., 56., 59., ice),
    ]
    .iter()
    .map(|&(x, b, w, h, r)| gift(ink, rng, (x, b), (w, h), red, r))
    .collect()
}
fn stars(ink: &Ink) -> Vec<Image> {
    let mut base = glow(89, [255, 186, 55], 1.3).crop(0, 0, 180, 180);
    base.blit(&glow(38, [255, 230, 132], 1.5), 52, 52, 255, true);
    let points: Vec<_> = (0..10)
        .map(|i| {
            let a = -PI / 2. + i as f64 * PI / 5.;
            let r = if i % 2 == 0 { 31. } else { 12. };
            (90. + a.cos() * r, 90. + a.sin() * r)
        })
        .collect();
    base.polygon(&points, [225, 179, 70], true);
    for (yy, row) in [
        "    *    ",
        "    +    ",
        " +++*+++ ",
        "  *+*+*  ",
        "   ***   ",
        "  +   +  ",
    ]
    .iter()
    .enumerate()
    {
        for (xx, ch) in row.bytes().enumerate() {
            if ch != b' ' {
                ink.char(
                    &mut base,
                    ch,
                    65. + xx as f64 * 6.,
                    66. + yy as f64 * 7.,
                    [255, 237, 162],
                    11,
                );
            }
        }
    }
    for i in 0..70 {
        let a = i as f64 * 2.399;
        let r = 28. + (i % 5) as f64 * 5.;
        ink.char(
            &mut base,
            b'.',
            90. + a.cos() * r,
            90. + a.sin() * r,
            [194, 153, 64],
            9,
        );
    }
    (0..48)
        .map(|i| {
            let a = i as f64 / 48. * TAU;
            let mut frame = base.clone();
            frame.multiply(tint([255; 3], 0.85 + 0.15 * a.sin()));
            for j in 0..12 {
                let angle = a + j as f64 * 2.399;
                let r = 32. + (j % 4) as f64 * 6. + (a * 2. + j as f64).sin() * 5.;
                ink.char(
                    &mut frame,
                    if j % 3 == 0 { b'+' } else { b'.' },
                    90. + angle.cos() * r,
                    90. + angle.sin() * r,
                    if j % 3 == 0 {
                        [255, 242, 180]
                    } else {
                        [205, 161, 67]
                    },
                    9,
                );
            }
            let angle = -PI / 2. + (i / 10 % 5) as f64 * TAU / 5.;
            frame.blit(
                &glow(13, [255, 235, 150], 1.2),
                (90. + angle.cos() * 29. - 13.) as i32,
                (90. + angle.sin() * 29. - 13.) as i32,
                255,
                true,
            );
            frame
        })
        .collect()
}

pub fn gift_progress(time: f64, index: usize) -> f64 {
    ease((time - 2.3 - index as f64 * 0.36) / 0.65)
}
