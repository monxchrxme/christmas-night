mod assets;
mod export;
mod graphics;
mod options;
mod platform;
mod scene;
use assets::{Assets, H, W};
use graphics::{Image, Ink};
use options::Options;
use platform::Area;
use scene::Scene;
use sdl2::{
    event::{Event, WindowEvent},
    keyboard::{Mod, Scancode},
    mouse::MouseButton,
    pixels::PixelFormatEnum,
    rect::Rect,
    render::WindowCanvas,
    video::{FullscreenType, WindowPos},
    VideoSubsystem,
};
use std::time::{Duration, Instant};

fn viewport(size: (u32, u32)) -> Rect {
    let scale = (size.0 as f64 / W as f64).min(size.1 as f64 / H as f64);
    let w = (W as f64 * scale).round().max(1.) as u32;
    let h = (H as f64 * scale).round().max(1.) as u32;
    Rect::new(
        (size.0.saturating_sub(w) / 2) as i32,
        (size.1.saturating_sub(h) / 2) as i32,
        w,
        h,
    )
}
struct Display {
    canvas: WindowCanvas,
    video: VideoSubsystem,
    fullscreen: bool,
    windowed: (u32, u32),
    backend: String,
    start_display: i32,
}
impl Display {
    fn new(video: VideoSubsystem, o: &Options, launch: Option<Area>) -> Result<Self, String> {
        let (index, bounds) = if let Some(index) = o.display {
            (
                index,
                Area::from(
                    video
                        .display_usable_bounds(index)
                        .or_else(|_| video.display_bounds(index))?,
                ),
            )
        } else {
            platform::startup(&video, launch)?
        };
        let size = bounds.fit(o.size);
        let position = bounds.place(size, bounds.inset().center());
        let make_window = || {
            let mut builder = video.window("Winter Night · ASCII Christmas · Rust", size.0, size.1);
            builder.position(position.0, position.1).resizable();
            builder.build().map_err(|e| e.to_string())
        };
        let mut canvas = if o.software {
            make_window()?
                .into_canvas()
                .software()
                .build()
                .map_err(|e| e.to_string())?
        } else {
            // No VSync: measure the actual throughput instead of monitor refresh.
            let result = make_window()?.into_canvas().accelerated().build();
            match result {
                Ok(canvas) => canvas,
                Err(e) => {
                    eprintln!("GPU недоступен ({e}); программный вывод SDL");
                    make_window()?
                        .into_canvas()
                        .software()
                        .build()
                        .map_err(|e| e.to_string())?
                }
            }
        };
        let backend = canvas.info().name.to_string();
        if o.fullscreen {
            canvas
                .window_mut()
                .set_fullscreen(FullscreenType::Desktop)?;
        }
        Ok(Self {
            canvas,
            video,
            fullscreen: o.fullscreen,
            windowed: size,
            backend,
            start_display: index,
        })
    }
    fn toggle_fullscreen(&mut self) -> Result<(), String> {
        if self.fullscreen {
            self.canvas
                .window_mut()
                .set_fullscreen(FullscreenType::Off)?;
            self.canvas
                .window_mut()
                .set_size(self.windowed.0, self.windowed.1)
                .map_err(|e| e.to_string())?;
        } else {
            self.windowed = self.canvas.window().size();
            self.canvas
                .window_mut()
                .set_fullscreen(FullscreenType::Desktop)?;
        }
        self.fullscreen = !self.fullscreen;
        Ok(())
    }
    fn resize(&mut self, factor: Option<f64>) -> Result<(u32, u32), String> {
        let index = self.canvas.window().display_index()?;
        let bounds: Area = self
            .video
            .display_usable_bounds(index)
            .or_else(|_| self.video.display_bounds(index))?
            .into();
        let original = Area {
            x: self.canvas.window().position().0,
            y: self.canvas.window().position().1,
            w: self.canvas.window().size().0,
            h: self.canvas.window().size().1,
        };
        let old = if self.fullscreen {
            self.windowed
        } else {
            self.canvas.window().size()
        };
        let target = if let Some(factor) = factor {
            let factor = factor.max(640. / old.0 as f64).max(480. / old.1 as f64);
            (
                (old.0 as f64 * factor).round() as u32,
                (old.1 as f64 * factor).round() as u32,
            )
        } else {
            (1280, 960)
        };
        let target = bounds.fit(target);
        let position = bounds.place(target, original.center());
        if self.fullscreen {
            self.toggle_fullscreen()?;
        }
        self.canvas
            .window_mut()
            .set_size(target.0, target.1)
            .map_err(|e| e.to_string())?;
        self.canvas.window_mut().set_position(
            WindowPos::Positioned(position.0),
            WindowPos::Positioned(position.1),
        );
        self.windowed = target;
        Ok(target)
    }
    fn scene_point(&self, x: i32, y: i32) -> Option<(f64, f64)> {
        let rect = viewport(self.canvas.window().size());
        rect.contains_point((x, y)).then(|| {
            (
                (x - rect.x()) as f64 * W as f64 / rect.width() as f64,
                (y - rect.y()) as f64 * H as f64 / rect.height() as f64,
            )
        })
    }
}
fn summary(values: &[f64]) -> serde_json::Value {
    let mut v = values.to_vec();
    v.sort_by(f64::total_cmp);
    let quantile = |q: f64| v[((v.len() - 1) as f64 * q).round() as usize];
    serde_json::json!({"median_ms":quantile(0.5),"p95_ms":quantile(0.95),"p99_ms":quantile(0.99),"max_ms":v.last(),"over_33ms":v.iter().filter(|&&v|v>1000./30.).count(),"over_50ms":v.iter().filter(|&&v|v>50.).count()})
}
fn export_image(frame: &Image, size: (u32, u32)) -> Image {
    if size == (W as u32, H as u32) {
        return frame.clone();
    }
    let rect = viewport(size);
    let mut img = Image::new(size.0 as usize, size.1 as usize);
    img.fill([2, 5, 11]);
    img.blit(
        &frame.resized(rect.width() as usize, rect.height() as usize),
        rect.x(),
        rect.y(),
        255,
        false,
    );
    img
}
fn run() -> Result<(), String> {
    let Some(o) = Options::parse()? else {
        return Ok(());
    };
    // Capture launch context before SDL registers and activates its own app.
    let launch = if o.headless {
        None
    } else {
        platform::launcher_window()
    };
    let sdl = if o.headless {
        None
    } else {
        Some(sdl2::init()?)
    };
    sdl2::hint::set("SDL_RENDER_SCALE_QUALITY", "1");
    sdl2::hint::set("SDL_VIDEO_MINIMIZE_ON_FOCUS_LOSS", "0");
    let mut display = if let Some(sdl) = &sdl {
        let video = sdl.video()?;
        video.text_input().stop();
        Some(Display::new(video, &o, launch)?)
    } else {
        None
    };
    let mut pump = sdl.as_ref().map(|s| s.event_pump()).transpose()?;
    let ink = Ink::new(o.font.as_deref())?;
    let assets = Assets::new(&ink, o.seed);
    if let Some(path) = &o.export_assets {
        export::assets(&assets, &ink, path)?;
        return Ok(());
    }
    let mut scene = Scene::new(o.seed, o.reduced);
    scene.set_snow((o.snow * 4.).round() / 4.);
    scene.firework_level = o.fireworks;
    let mut frame = Image::new(W, H);
    let creator = display.as_ref().map(|d| d.canvas.texture_creator());
    let mut texture = creator
        .as_ref()
        .map(|c| {
            c.create_texture_streaming(PixelFormatEnum::RGBA32, W as u32, H as u32)
                .map_err(|e| e.to_string())
        })
        .transpose()?;
    let help=ink.panel("SPACE pause / click burst / A auto / [] bursts / +/- snow / Ctrl/Cmd +/- size / Ctrl/Cmd 0 reset / F full / R replay / H help / ESC");
    let pause = ink.panel("PAUSED / SPACE resume / A auto fireworks / H help / ESC exit");
    let mut status: Option<(Image, Instant)> = None;
    let (mut paused, mut help_visible) = (false, false);
    if let Some(d) = display.as_mut() {
        d.canvas.window_mut().raise();
    }
    let start = Instant::now();
    let mut previous = start;
    let target = Duration::from_secs_f64(1. / o.fps.unwrap_or(60.));
    let mut deadline = start;
    let mut count = 0u64;
    let (mut frame_times, mut render_times, mut present_times) =
        (Vec::new(), Vec::new(), Vec::new());
    'main: loop {
        if o.frames.is_none() && o.fps.is_some() {
            deadline += target;
            let now = Instant::now();
            if deadline > now {
                std::thread::sleep(deadline - now)
            } else if now.duration_since(deadline) > target {
                deadline = now
            }
        }
        let now = Instant::now();
        let elapsed = now.duration_since(previous).as_secs_f64();
        previous = now;
        let dt = if o.frames.is_some() {
            1. / 60.
        } else {
            elapsed.min(0.1)
        };
        let render_start = Instant::now();
        if let Some(pump) = &mut pump {
            for event in pump.poll_iter() {
                match event {
                    Event::Quit { .. }
                    | Event::Window {
                        win_event: WindowEvent::Close,
                        ..
                    } => break 'main,
                    Event::KeyDown {
                        scancode: Some(key),
                        keymod,
                        repeat,
                        ..
                    } => {
                        if repeat
                            && matches!(key, Scancode::A | Scancode::H | Scancode::F | Scancode::R)
                        {
                            continue;
                        }
                        if o.benchmark_lock && key != Scancode::Escape {
                            continue;
                        }
                        let modifier = keymod.intersects(
                            Mod::LCTRLMOD | Mod::RCTRLMOD | Mod::LGUIMOD | Mod::RGUIMOD,
                        );
                        let message = if key == Scancode::Escape {
                            break 'main;
                        } else if modifier
                            && matches!(
                                key,
                                Scancode::Equals
                                    | Scancode::Minus
                                    | Scancode::KpPlus
                                    | Scancode::KpMinus
                                    | Scancode::Num0
                                    | Scancode::Kp0
                            )
                        {
                            if let Some(d) = &mut display {
                                let size =
                                    d.resize(if matches!(key, Scancode::Num0 | Scancode::Kp0) {
                                        None
                                    } else {
                                        Some(
                                            if matches!(key, Scancode::Equals | Scancode::KpPlus) {
                                                1.15
                                            } else {
                                                1. / 1.15
                                            },
                                        )
                                    })?;
                                Some(format!(
                                    "WINDOW {} x {} / Ctrl/Cmd +/- size / Ctrl/Cmd 0 reset",
                                    size.0, size.1
                                ))
                            } else {
                                None
                            }
                        } else {
                            match key {
                                Scancode::Space => {
                                    paused = !paused;
                                    None
                                }
                                Scancode::H => {
                                    help_visible = !help_visible;
                                    None
                                }
                                Scancode::R => {
                                    scene.restart();
                                    None
                                }
                                Scancode::A => {
                                    scene.toggle_auto();
                                    Some(format!(
                                        "A / AUTO FIREWORKS {} / click to launch",
                                        if scene.auto_fireworks { "ON" } else { "OFF" }
                                    ))
                                }
                                Scancode::F => {
                                    if let Some(d) = &mut display {
                                        d.toggle_fullscreen()?
                                    }
                                    None
                                }
                                Scancode::Equals | Scancode::KpPlus | Scancode::Up => {
                                    scene.set_snow(scene.snow_level + 0.25);
                                    Some(format!(
                                        "SNOW {}/10 / +/- change / larger flakes at high levels",
                                        (scene.snow_level * 4.) as u8
                                    ))
                                }
                                Scancode::Minus | Scancode::KpMinus | Scancode::Down => {
                                    scene.set_snow(scene.snow_level - 0.25);
                                    Some(format!(
                                        "SNOW {}/10 / +/- change / larger flakes at high levels",
                                        (scene.snow_level * 4.) as u8
                                    ))
                                }
                                Scancode::LeftBracket | Scancode::RightBracket => {
                                    scene.change_fireworks(if key == Scancode::RightBracket {
                                        1
                                    } else {
                                        -1
                                    });
                                    Some(format!(
                                        "FIREWORKS {}/5 / [ less / ] more / A auto",
                                        scene.firework_level
                                    ))
                                }
                                _ => None,
                            }
                        };
                        if let Some(message) = message {
                            status = Some((
                                ink.panel(&message),
                                Instant::now() + Duration::from_millis(2500),
                            ));
                        }
                    }
                    Event::MouseButtonDown {
                        mouse_btn: MouseButton::Left,
                        x,
                        y,
                        ..
                    } if !paused && !o.benchmark_lock => {
                        if let Some(point) = display.as_ref().and_then(|d| d.scene_point(x, y)) {
                            scene.burst(Some(point), false);
                        }
                    }
                    _ => {}
                }
            }
        }
        if !paused {
            scene.update(dt)
        }
        scene.draw(&mut frame, &ink, &assets);
        let overlay = if paused {
            Some(&pause)
        } else if help_visible {
            Some(&help)
        } else {
            status
                .as_ref()
                .filter(|(_, expires)| Instant::now() < *expires)
                .map(|(img, _)| img)
        };
        if let Some(overlay) = overlay {
            frame.blit(
                overlay,
                (W as i32 - overlay.w as i32) / 2,
                H as i32 - 48,
                235,
                false,
            )
        }
        let present_start = Instant::now();
        if let (Some(d), Some(texture)) = (&mut display, &mut texture) {
            texture
                .update(None, &frame.pixels, W * 4)
                .map_err(|e| e.to_string())?;
            d.canvas.set_draw_color(sdl2::pixels::Color::RGB(2, 5, 11));
            d.canvas.clear();
            let rect = viewport(d.canvas.output_size()?);
            d.canvas.copy(texture, None, rect)?;
            d.canvas.present();
        }
        count += 1;
        if o.benchmark.is_some() {
            frame_times.push(elapsed * 1000.);
            render_times.push(present_start.duration_since(render_start).as_secs_f64() * 1000.);
            present_times.push(present_start.elapsed().as_secs_f64() * 1000.);
        }
        if o.frames.is_some_and(|limit| count >= limit)
            || o.benchmark
                .is_some_and(|seconds| start.elapsed().as_secs_f64() >= seconds)
        {
            break;
        }
    }
    if let Some(path) = &o.screenshot {
        let size = display
            .as_ref()
            .map(|d| d.canvas.window().size())
            .unwrap_or(o.size);
        export_image(&frame, size).save(path)?;
        println!("Сохранено: {}", path.display());
    }
    if o.benchmark.is_some() && !frame_times.is_empty() {
        let seconds = start.elapsed().as_secs_f64();
        let d = display.as_ref();
        let result = serde_json::json!({"edition":"rust","fps_limit":o.fps,"vsync":d.is_some_and(|d|d.canvas.info().flags & 4 != 0),"sdl_version":sdl2::version::version().to_string(),"backend":d.map(|d|d.backend.as_str()).unwrap_or("headless"),"seconds":seconds,"frames":count,"fps":count as f64/seconds,"scene_size":[W,H],"window_size":d.map(|d|d.canvas.window().size()),"window_position":d.map(|d|d.canvas.window().position()),"startup_display":d.map(|d|d.start_display),"font":ink.font_path,"snow":scene.snow_level,"firework_level":scene.firework_level,"frame":summary(&frame_times),"render":summary(&render_times),"present":summary(&present_times)});
        println!(
            "{}",
            serde_json::to_string_pretty(&result).map_err(|e| e.to_string())?
        );
    }
    if let Some(path) = &o.trace {
        use std::io::Write;
        if let Some(parent) = path.parent().filter(|p| !p.as_os_str().is_empty()) {
            std::fs::create_dir_all(parent).map_err(|e| e.to_string())?;
        }
        let mut writer =
            std::io::BufWriter::new(std::fs::File::create(path).map_err(|e| e.to_string())?);
        writeln!(writer, "frame,elapsed_s,frame_ms,render_ms,present_ms")
            .map_err(|e| e.to_string())?;
        let mut elapsed = 0.;
        for (i, ((frame, render), present)) in frame_times
            .iter()
            .zip(&render_times)
            .zip(&present_times)
            .enumerate()
        {
            elapsed += frame / 1000.;
            writeln!(
                writer,
                "{i},{elapsed:.9},{frame:.6},{render:.6},{present:.6}"
            )
            .map_err(|e| e.to_string())?;
        }
        writer.flush().map_err(|e| e.to_string())?;
    }
    Ok(())
}
fn main() {
    if let Err(error) = run() {
        eprintln!("Ошибка: {error}");
        std::process::exit(1)
    }
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn viewport_keeps_ratio_and_maps_center() {
        for size in [(640, 480), (1920, 1080), (900, 1400)] {
            let r = viewport(size);
            assert!(r.width() <= size.0 && r.height() <= size.1);
            assert!((r.width() as f64 / r.height() as f64 - 4. / 3.).abs() < 0.003);
            assert_eq!(r.center().x(), size.0 as i32 / 2);
        }
    }
}
