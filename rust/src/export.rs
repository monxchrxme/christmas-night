//! Language-neutral, generated textures. C and Go still simulate/rasterize in their own code.
use crate::{
    assets::Assets,
    graphics::{Image, Ink},
};
use std::{fs::File, io::Write, path::Path};
pub fn assets(a: &Assets, ink: &Ink, path: &Path) -> Result<(), String> {
    let mut records: Vec<(String, &Image, i32, i32)> = vec![
        ("background".into(), &a.background, 0, 0),
        ("ambient".into(), &a.ambient, 0, 0),
        ("tree".into(), &a.tree, 0, 0),
        ("decorations".into(), &a.decorations, 0, 0),
        ("tree_glow".into(), &a.tree_glow, 0, 0),
    ];
    for (i, p) in a.foliage.iter().enumerate() {
        records.push((format!("foliage/{i}"), &p.image, p.x, p.y));
    }
    for (i, p) in a.gifts.iter().enumerate() {
        records.push((format!("gift/{i}"), &p.image, p.x, p.y));
    }
    for (i, p) in a.stars.iter().enumerate() {
        records.push((format!("star/{i}"), p, 0, 0));
    }
    for (c, v) in a.lamp_sprites.iter().enumerate() {
        for (l, p) in v.iter().enumerate() {
            records.push((format!("lamp/{c}/{l}"), p, 0, 0));
        }
    }
    for (c, v) in a.spark_sprites.iter().enumerate() {
        for (s, levels) in v.iter().enumerate() {
            for (l, p) in levels.iter().enumerate() {
                records.push((format!("spark/{c}/{s}/{l}"), p, 0, 0));
            }
        }
    }
    for (c, v) in a.flashes.iter().enumerate() {
        for (l, p) in v.iter().enumerate() {
            records.push((format!("flash/{c}/{l}"), p, 0, 0));
        }
    }
    for (c, p) in a.rockets.iter().enumerate() {
        records.push((format!("rocket/{c}"), p, 0, 0));
    }
    let glyphs: Vec<_> = [8, 9, 10, 11, 12, 17, 22]
        .iter()
        .flat_map(|&size| {
            (32u8..=126).map(move |ch| (format!("glyph/{size}/{ch}"), ink.glyph_image(ch, size)))
        })
        .collect();
    for (name, p) in &glyphs {
        records.push((name.clone(), p, 0, 0));
    }
    if let Some(parent) = path.parent().filter(|p| !p.as_os_str().is_empty()) {
        std::fs::create_dir_all(parent).map_err(|e| e.to_string())?;
    }
    let mut w = flate2::write::GzEncoder::new(
        File::create(path).map_err(|e| e.to_string())?,
        flate2::Compression::default(),
    );
    let write = |w: &mut flate2::write::GzEncoder<File>, bytes: &[u8]| {
        w.write_all(bytes).map_err(|e| e.to_string())
    };
    write(&mut w, b"WNPK0001")?;
    write(&mut w, &(records.len() as u32).to_le_bytes())?;
    for (name, p, x, y) in records {
        write(&mut w, &(name.len() as u16).to_le_bytes())?;
        write(&mut w, name.as_bytes())?;
        for n in [p.w as u32, p.h as u32, x as u32, y as u32] {
            write(&mut w, &n.to_le_bytes())?;
        }
        write(&mut w, &p.pixels)?;
    }
    write(&mut w, &(a.lamps.len() as u32).to_le_bytes())?;
    for l in &a.lamps {
        for n in [l.x, l.y, l.phase] {
            write(&mut w, &n.to_le_bytes())?;
        }
        for n in [l.color as u32, l.front as u32] {
            write(&mut w, &n.to_le_bytes())?;
        }
    }
    w.finish().map_err(|e| e.to_string())?;
    println!("Assets: {}", path.display());
    Ok(())
}
