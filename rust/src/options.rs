use std::{env, path::PathBuf};
#[derive(Debug)]
pub struct Options {
    pub size: (u32, u32),
    pub seed: u64,
    pub fullscreen: bool,
    pub reduced: bool,
    pub headless: bool,
    pub frames: Option<u64>,
    pub screenshot: Option<PathBuf>,
    pub software: bool,
    pub benchmark: Option<f64>,
    pub snow: f64,
    pub fireworks: u8,
    pub font: Option<PathBuf>,
    pub fps: Option<f64>,
    pub trace: Option<PathBuf>,
    pub benchmark_lock: bool,
    pub display: Option<i32>,
    pub export_assets: Option<PathBuf>,
}
impl Options {
    pub fn parse() -> Result<Option<Self>, String> {
        Self::from_args(env::args().skip(1))
    }
    fn from_args(args: impl IntoIterator<Item = String>) -> Result<Option<Self>, String> {
        let mut o = Self {
            size: (1280, 960),
            seed: 12,
            fullscreen: false,
            reduced: false,
            headless: false,
            frames: None,
            screenshot: None,
            software: false,
            benchmark: None,
            snow: 1.,
            fireworks: 2,
            font: None,
            fps: None,
            trace: None,
            benchmark_lock: false,
            display: None,
            export_assets: None,
        };
        let mut args = args.into_iter();
        while let Some(key) = args.next() {
            if key == "--help" || key == "-h" {
                println!(
                    r#"Winter Night — Rust

Запуск: winter-night [параметры]
--size WIDTHxHEIGHT   размер окна, по умолчанию 1280x960
--fullscreen          полный экран
--display INDEX       явно выбрать монитор (нумерация с нуля)
--snow 0..2.5         плотность и размер снега
--fireworks 1..5      интенсивность салютов
--seed NUMBER        воспроизводимая сцена
--reduced-motion     спокойный режим
--headless           рендер без окна
--frames NUMBER      фиксированный шаг 1/60 секунды
--screenshot FILE    сохранить PNG
--benchmark SECONDS  замер реального времени
--benchmark-lock     не менять нагрузку клавишами/кликами (Esc — выход)
--trace CSV          покадровые тайминги, вместе с --benchmark
--software           программный вывод SDL
--font FILE          моноширинный TTF/OTF/TTC
--fps NUMBER         необязательный лимит (по умолчанию нет лимита/VSync)
--export-assets FILE записать gzip-пакет статических ресурсов для C/Go

Клавиши: A авто; [ ] частота; клик салют; +/- снег;
Ctrl/Cmd +/- размер; Ctrl/Cmd 0 сброс; F полный экран;
R повтор; SPACE пауза; H помощь; ESC выход."#
                );
                return Ok(None);
            }
            match key.as_str() {
                "--fullscreen" => o.fullscreen = true,
                "--reduced-motion" => o.reduced = true,
                "--headless" => o.headless = true,
                "--software" => o.software = true,
                "--benchmark-lock" => o.benchmark_lock = true,
                _ => {
                    let value = args
                        .next()
                        .ok_or_else(|| format!("Нет значения для {key}"))?;
                    let invalid = || format!("Некорректное значение {key}: {value}");
                    match key.as_str() {
                        "--size" => {
                            let (a, b) = value
                                .to_lowercase()
                                .split_once('x')
                                .map(|(a, b)| (a.to_string(), b.to_string()))
                                .ok_or_else(invalid)?;
                            o.size = (
                                a.parse().map_err(|_| invalid())?,
                                b.parse().map_err(|_| invalid())?,
                            );
                            if o.size.0 < 480
                                || o.size.1 < 320
                                || o.size.0 > 7680
                                || o.size.1 > 4320
                            {
                                return Err(invalid());
                            }
                        }
                        "--seed" => o.seed = value.parse().map_err(|_| invalid())?,
                        "--frames" => {
                            let n = value.parse().map_err(|_| invalid())?;
                            if n == 0 {
                                return Err(invalid());
                            }
                            o.frames = Some(n)
                        }
                        "--benchmark" => {
                            let n: f64 = value.parse().map_err(|_| invalid())?;
                            if !n.is_finite() || n <= 0. {
                                return Err(invalid());
                            }
                            o.benchmark = Some(n)
                        }
                        "--snow" => {
                            o.snow = value.parse().map_err(|_| invalid())?;
                            if !o.snow.is_finite() || !(0.0..=2.5).contains(&o.snow) {
                                return Err(invalid());
                            }
                        }
                        "--fireworks" => {
                            o.fireworks = value.parse().map_err(|_| invalid())?;
                            if !(1..=5).contains(&o.fireworks) {
                                return Err(invalid());
                            }
                        }
                        "--screenshot" => o.screenshot = Some(value.into()),
                        "--font" => o.font = Some(value.into()),
                        "--trace" => o.trace = Some(value.into()),
                        "--export-assets" => o.export_assets = Some(value.into()),
                        "--display" => {
                            let index: i32 = value.parse().map_err(|_| invalid())?;
                            if index < 0 {
                                return Err(invalid());
                            }
                            o.display = Some(index);
                        }
                        "--fps" => {
                            let n: f64 = value.parse().map_err(|_| invalid())?;
                            if !n.is_finite() || n <= 0. {
                                return Err(invalid());
                            }
                            o.fps = Some(n);
                        }
                        _ => return Err(format!("Неизвестный параметр: {key}")),
                    }
                }
            }
        }
        if o.headless && o.frames.is_none() && o.benchmark.is_none() {
            o.frames = Some(360)
        }
        if o.trace.is_some() && o.benchmark.is_none() {
            return Err("--trace требует --benchmark".into());
        }
        if o.benchmark_lock && o.benchmark.is_none() {
            return Err("--benchmark-lock требует --benchmark".into());
        }
        if o.export_assets.is_some() {
            if o.benchmark.is_some() || o.trace.is_some() {
                return Err("--export-assets нельзя сочетать с --benchmark или --trace".into());
            }
            o.headless = true;
        }
        Ok(Some(o))
    }
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn invalid_numbers_are_rejected() {
        for arg in ["NaN", "inf", "-1", "3"] {
            assert!(Options::from_args(["--snow".into(), arg.into()]).is_err());
        }
        assert!(Options::from_args(["--frames".into(), "0".into()]).is_err());
    }
    #[test]
    fn headless_has_finite_default() {
        assert_eq!(
            Options::from_args(["--headless".into()])
                .unwrap()
                .unwrap()
                .frames,
            Some(360)
        );
    }
    #[test]
    fn fps_is_uncapped_by_default_and_invalid_caps_are_rejected() {
        assert!(Options::from_args(Vec::<String>::new())
            .unwrap()
            .unwrap()
            .fps
            .is_none());
        for value in ["NaN", "inf", "0", "-60"] {
            assert!(Options::from_args(["--fps".into(), value.into()]).is_err());
        }
        assert_eq!(
            Options::from_args(["--fps".into(), "60".into()])
                .unwrap()
                .unwrap()
                .fps,
            Some(60.)
        );
    }
    #[test]
    fn benchmark_options_require_a_benchmark() {
        assert!(Options::from_args(["--trace".into(), "times.csv".into()]).is_err());
        assert!(Options::from_args(["--benchmark-lock".into()]).is_err());
    }
    #[test]
    fn asset_export_never_creates_a_window() {
        let opts = Options::from_args(["--export-assets".into(), "scene.pack.gz".into()])
            .unwrap()
            .unwrap();
        assert!(opts.headless);
        assert!(Options::from_args([
            "--export-assets".into(),
            "scene.pack.gz".into(),
            "--benchmark".into(),
            "3".into()
        ])
        .is_err());
    }
}
