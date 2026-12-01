use sdl2::{rect::Rect, VideoSubsystem};
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Area {
    pub x: i32,
    pub y: i32,
    pub w: u32,
    pub h: u32,
}
impl From<Rect> for Area {
    fn from(r: Rect) -> Self {
        Self {
            x: r.x(),
            y: r.y(),
            w: r.width(),
            h: r.height(),
        }
    }
}
impl Area {
    pub fn center(self) -> (i32, i32) {
        (self.x + self.w as i32 / 2, self.y + self.h as i32 / 2)
    }
    pub fn contains(self, p: (i32, i32)) -> bool {
        p.0 >= self.x
            && p.1 >= self.y
            && p.0 < self.x + self.w as i32
            && p.1 < self.y + self.h as i32
    }
    pub fn inset(self) -> Self {
        Self {
            x: self.x + 16,
            y: self.y + 40,
            w: self.w.saturating_sub(32).max(1),
            h: self.h.saturating_sub(56).max(1),
        }
    }
    pub fn fit(self, size: (u32, u32)) -> (u32, u32) {
        let a = self.inset();
        let s = (a.w as f64 / size.0 as f64)
            .min(a.h as f64 / size.1 as f64)
            .min(1.);
        (
            (size.0 as f64 * s).round().max(1.) as u32,
            (size.1 as f64 * s).round().max(1.) as u32,
        )
    }
    pub fn place(self, size: (u32, u32), center: (i32, i32)) -> (i32, i32) {
        let a = self.inset();
        (
            (center.0 - size.0 as i32 / 2).clamp(a.x, (a.x + a.w as i32 - size.0 as i32).max(a.x)),
            (center.1 - size.1 as i32 / 2).clamp(a.y, (a.y + a.h as i32 - size.1 as i32).max(a.y)),
        )
    }
}
pub fn choose_monitor(monitors: &[Area], launch: Area) -> usize {
    if let Some(i) = monitors.iter().position(|m| m.contains(launch.center())) {
        return i;
    }
    monitors
        .iter()
        .enumerate()
        .max_by_key(|(_, m)| {
            let w = (m.x + m.w as i32).min(launch.x + launch.w as i32) - m.x.max(launch.x);
            let h = (m.y + m.h as i32).min(launch.y + launch.h as i32) - m.y.max(launch.y);
            w.max(0) as i64 * h.max(0) as i64
        })
        .map(|(i, _)| i)
        .unwrap_or(0)
}
pub fn startup(video: &VideoSubsystem, launch: Option<Area>) -> Result<(i32, Area), String> {
    let monitors: Vec<Area> = (0..video.num_video_displays()?)
        .map(|i| video.display_bounds(i).map(Area::from))
        .collect::<Result<_, _>>()?;
    if monitors.is_empty() {
        return Err("Не найден экран".into());
    }
    let launch = launch.unwrap_or_else(|| {
        let (mut x, mut y) = (0, 0);
        unsafe {
            sdl2::sys::SDL_GetGlobalMouseState(&mut x, &mut y);
        }
        Area { x, y, w: 1, h: 1 }
    });
    let index = choose_monitor(&monitors, launch) as i32;
    Ok((
        index,
        video
            .display_usable_bounds(index)
            .or_else(|_| video.display_bounds(index))?
            .into(),
    ))
}
#[cfg(not(target_os = "macos"))]
pub fn launcher_window() -> Option<Area> {
    None
}
#[cfg(target_os = "macos")]
pub fn launcher_window() -> Option<Area> {
    macos::launcher()
}

#[cfg(target_os = "macos")]
mod macos {
    use super::Area;
    use std::{
        collections::{HashMap, HashSet},
        ffi::{c_void, CString},
        process::Command,
    };
    type Ref = *const c_void;
    #[link(name = "CoreGraphics", kind = "framework")]
    extern "C" {
        fn CGWindowListCopyWindowInfo(options: u32, window: u32) -> Ref;
    }
    #[link(name = "CoreFoundation", kind = "framework")]
    extern "C" {
        fn CFRelease(value: Ref);
        fn CFArrayGetCount(array: Ref) -> isize;
        fn CFArrayGetValueAtIndex(array: Ref, index: isize) -> Ref;
        fn CFDictionaryGetValue(dict: Ref, key: Ref) -> Ref;
        fn CFStringCreateWithCString(allocator: Ref, text: *const i8, encoding: u32) -> Ref;
        fn CFNumberGetValue(number: Ref, kind: i32, value: *mut c_void) -> bool;
    }
    extern "C" {
        fn getppid() -> i32;
    }
    struct Owned(Ref);
    impl Drop for Owned {
        fn drop(&mut self) {
            if !self.0.is_null() {
                unsafe { CFRelease(self.0) }
            }
        }
    }
    fn key(s: &str) -> Owned {
        let c = CString::new(s).unwrap();
        Owned(unsafe { CFStringCreateWithCString(std::ptr::null(), c.as_ptr(), 0x08000100) })
    }
    fn number(dict: Ref, key: &Owned) -> Option<f64> {
        let value = unsafe { CFDictionaryGetValue(dict, key.0) };
        if value.is_null() {
            return None;
        }
        let mut out = 0f64;
        unsafe { CFNumberGetValue(value, 13, &mut out as *mut f64 as *mut c_void) }.then_some(out)
    }
    fn ancestors() -> HashSet<u32> {
        let ppid = unsafe { getppid() } as u32;
        let mut set = HashSet::from([std::process::id(), ppid]);
        if let Ok(out) = Command::new("/bin/ps")
            .args(["-axo", "pid=,ppid="])
            .output()
        {
            let parents: HashMap<u32, u32> = String::from_utf8_lossy(&out.stdout)
                .lines()
                .filter_map(|row| {
                    let mut v = row.split_whitespace();
                    Some((v.next()?.parse().ok()?, v.next()?.parse().ok()?))
                })
                .collect();
            let mut current = ppid;
            while let Some(&parent) = parents.get(&current) {
                if parent <= 1 || !set.insert(parent) {
                    break;
                }
                current = parent;
            }
        }
        set
    }
    pub fn launcher() -> Option<Area> {
        let parents = ancestors();
        let windows = Owned(unsafe { CGWindowListCopyWindowInfo(1 | 16, 0) });
        if windows.0.is_null() {
            return None;
        }
        let (layer, pid, alpha, bounds) = (
            key("kCGWindowLayer"),
            key("kCGWindowOwnerPID"),
            key("kCGWindowAlpha"),
            key("kCGWindowBounds"),
        );
        let (x, y, width, height) = (key("X"), key("Y"), key("Width"), key("Height"));
        let mut first = None;
        for i in 0..unsafe { CFArrayGetCount(windows.0) } {
            let window = unsafe { CFArrayGetValueAtIndex(windows.0, i) };
            if window.is_null() {
                continue;
            }
            if number(window, &layer).unwrap_or(0.) != 0.
                || number(window, &alpha).unwrap_or(1.) <= 0.
            {
                continue;
            }
            let b = unsafe { CFDictionaryGetValue(window, bounds.0) };
            if b.is_null() {
                continue;
            }
            let (w, h) = (
                number(b, &width).unwrap_or(0.),
                number(b, &height).unwrap_or(0.),
            );
            if w < 160. || h < 120. {
                continue;
            }
            let rect = Area {
                x: number(b, &x).unwrap_or(0.).round() as i32,
                y: number(b, &y).unwrap_or(0.).round() as i32,
                w: w.round() as u32,
                h: h.round() as u32,
            };
            if parents.contains(&(number(window, &pid).unwrap_or(0.) as u32)) {
                return Some(rect);
            }
            if first.is_none() {
                first = Some(rect)
            }
        }
        first
    }
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn launch_uses_monitor_left_and_above() {
        let monitors = [
            Area {
                x: 0,
                y: 0,
                w: 1920,
                h: 1080,
            },
            Area {
                x: -2560,
                y: -200,
                w: 2560,
                h: 1440,
            },
            Area {
                x: 0,
                y: -1440,
                w: 2560,
                h: 1440,
            },
        ];
        assert_eq!(
            choose_monitor(
                &monitors,
                Area {
                    x: -2300,
                    y: 100,
                    w: 1200,
                    h: 800
                }
            ),
            1
        );
        assert_eq!(
            choose_monitor(
                &monitors,
                Area {
                    x: 400,
                    y: -1300,
                    w: 1200,
                    h: 800
                }
            ),
            2
        );
    }
    #[test]
    fn resize_never_clamps_to_primary_origin() {
        for area in [
            Area {
                x: 1920,
                y: 0,
                w: 2560,
                h: 1440,
            },
            Area {
                x: -2560,
                y: 0,
                w: 2560,
                h: 1440,
            },
            Area {
                x: 0,
                y: -1440,
                w: 2560,
                h: 1440,
            },
        ] {
            let size = area.fit((3000, 2250));
            let p = area.place(size, area.center());
            assert!(area.contains(p));
            assert!(area.contains((p.0 + size.0 as i32 - 1, p.1 + size.1 as i32 - 1)));
            assert!((size.0 as f64 / size.1 as f64 - 4. / 3.).abs() < 0.003);
        }
    }
}
