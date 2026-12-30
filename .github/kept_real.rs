//! Not for the repository: real AE projects opened, one thing changed, saved: how long it takes with and without what BAE
//! keeps in the file, and what that is. `kept_real <list of paths> <folder to write into> <times>`; `BAE_NO_KEPT` switches it off.
#![allow(warnings, clippy::all, clippy::pedantic)]
use bae_host::aep::{AepSource, Saving, load_ae, write_aep};
use bae_model::{AuthorId, ModelError, Op, Stage, Value};
use std::collections::BTreeMap;
use std::io::Read as _;
use std::path::Path;
use std::time::Instant;

fn kept(file: &[u8]) -> String {
    let Some(at) = file.windows(10).position(|w| w == b"<bae:kept>") else { return "-".into() };
    let end = file[at..].windows(11).position(|w| w == b"</bae:kept>").unwrap();
    let text = std::str::from_utf8(&file[at + 10..at + end]).unwrap();
    let mut json = String::new();
    flate2::read::ZlibDecoder::new(&bae_model::base64_bytes::decode(text).unwrap()[..]).read_to_string(&mut json).unwrap();
    let pack: serde_json::Value = serde_json::from_str(&json).unwrap();
    let mut names = BTreeMap::<String, usize>::new();
    let mut first = BTreeMap::<String, String>::new();
    for t in pack["things"].as_array().unwrap() {
        let on = &pack["places"][t["at"].as_u64().unwrap() as usize];
        let kind = on["way"].as_array().and_then(|w| w.last()).map_or(on["on"].as_str().unwrap()[..1].to_owned(), |s| s.to_string());
        let what = match t["set"]["name"].as_str() {
            Some(n) => format!("{kind}:{n}"),
            None => format!("{kind}+{}", t["add"]["tree"]["prim_type"]),
        };
        let cut = |v: &serde_json::Value| v.to_string().chars().take(160).collect::<String>();
        first.entry(what.clone()).or_insert_with(|| format!("{} NOT {}", cut(&t["set"]["value"]), cut(&t["set"]["instead"])));
        *names.entry(what).or_default() += 1;
    }
    let list: Vec<String> = names.iter().map(|(n, c)| format!("{c} x {n} [{}]", first[n])).collect();
    format!("{} KB: {}", text.len() >> 10, list.join(" ;; "))
}

/// How many there are of each kind of list and of each property's name in `file`.
fn parts(file: &[u8]) -> BTreeMap<String, usize> {
    fn look(mut data: &[u8], out: &mut BTreeMap<String, usize>) {
        while data.len() >= 8 {
            let size = u32::from_be_bytes(data[4..8].try_into().unwrap()) as usize;
            let (id, body) = (&data[..4], &data[8..(8 + size).min(data.len())]);
            if id == b"LIST" && body.len() >= 4 {
                *out.entry(format!("LIST {}", String::from_utf8_lossy(&body[..4]))).or_default() += 1;
                if &body[..4] != b"btdk" { look(&body[4..], out); }
            } else if id == b"tdmn" {
                let name = body.split(|b| *b == 0).next().unwrap();
                *out.entry(String::from_utf8_lossy(name).into_owned()).or_default() += 1;
            }
            data = &data[(8 + size + size % 2).min(data.len())..];
        }
    }
    let mut out = BTreeMap::new();
    let end = 8 + u32::from_be_bytes(file[4..8].try_into().unwrap()) as usize;
    look(&file[12..end.min(file.len())], &mut out);
    out
}

/// What `now` has less of than `was`.
fn lost(was: &[u8], now: &[u8]) -> String {
    let (was, now) = (parts(was), parts(now));
    let less: Vec<String> = was.iter().filter_map(|(k, n)| { let m = now.get(k).copied().unwrap_or(0); (m < *n).then(|| format!("{k} {n}->{m}")) }).collect();
    if less.is_empty() { "nothing".into() } else { less.join(", ") }
}

fn brushes(stage: &Stage, at: &bae_model::PrimPath, out: &mut Vec<bae_model::PrimPath>) {
    for child in stage.children(at) {
        let is = stage.prim(&child).is_some_and(|p| p.value("match_name").and_then(|v| v.as_str()) == Some("ADBE Samurai"));
        if is { out.push(child.clone()); }
        brushes(stage, &child, out);
    }
}

fn without(on: bool) {
    // SAFETY: no other thread reads it meanwhile.
    unsafe { if on { std::env::set_var("BAE_NO_KEPT", "1") } else { std::env::remove_var("BAE_NO_KEPT") } }
}

fn saved(stage: &Stage, base: Option<&Path>, source: Option<&AepSource>, to: &Path) -> Result<f64, String> {
    // (Over a file that is there, BAE leaves a copy of it each time: 3.6 GB on 12-29.)
    let _ = std::fs::remove_file(to);
    let begun = Instant::now();
    let what = Saving { stage, base_dir: base, view: None };
    write_aep(what, source, true, to).map_err(|e| format!("{e:#}"))?;
    Ok(begun.elapsed().as_secs_f64() * 1000.0)
}

fn one(path: &Path, to: &Path, times: usize) -> Result<String, String> {
    let lookup = bae_effects::registries::ae_effect_lookup(&bae_app::Resources::default());
    let bytes = std::fs::read(path).map_err(|e| e.to_string())?;
    let begun = Instant::now();
    let (opened, (source, report)) = load_ae(path, &lookup).map_err(|e| format!("{e:#}"))?;
    let load = begun.elapsed().as_millis();
    let mut project = opened.project;
    let base = path.parent();
    without(true);
    saved(&project.stage, base, Some(&source), to)?;
    let before = std::fs::read(to).unwrap();
    without(false);
    saved(&project.stage, base, Some(&source), to)?;
    // (As it is written without anything kept: footage found beside the project is noted in another folder.)
    let same = std::fs::read(to).unwrap() == before;
    let comps = bae_motion::query::comps(&project.stage);
    let Some(comp) = comps.first().cloned() else { return Ok(format!("{} KB\topen {load} ms\tuntouched same: {same}\tno comp", bytes.len() >> 10)) };
    let note = Op::SetValue { path: comp, attr: "label".into(), value: Some(Value::Int(7)) };
    project.stage.transact::<_, ModelError>(&AuthorId::system(), "note", |tx| tx.apply(note)).map_err(|e| e.to_string())?;
    let (mut with, mut bare) = (Vec::new(), Vec::new());
    let (mut a, mut b) = (Vec::new(), Vec::new());
    for _ in 0..times {
        without(true);
        bare.push(saved(&project.stage, base, Some(&source), to)?);
        b = std::fs::read(to).unwrap();
        without(false);
        with.push(saved(&project.stage, base, Some(&source), to)?);
        a = std::fs::read(to).unwrap();
    }
    let changed = kept(&a);
    without(true);
    let anew = saved(&project.stage, base, None, to).map(|_| std::fs::read(to).unwrap());
    without(false);
    let anew = anew.and_then(|_| saved(&project.stage, base, None, to)).map(|_| kept(&std::fs::read(to).unwrap()));
    let middle = |v: &mut Vec<f64>| { v.sort_by(f64::total_cmp); v[v.len() / 2] };
    // A Roto Brush's feather, in each of them: its strokes have to stay.
    let mut roto = Vec::new();
    brushes(&project.stage, &bae_model::PrimPath::root(), &mut roto);
    let mut brushed = String::new();
    if !roto.is_empty() {
        let set = roto.iter().map(|p| Op::SetValue { path: p.clone(), attr: "param:0016".into(), value: Some(Value::Float(12.0)) });
        project.stage.transact::<_, ModelError>(&AuthorId::system(), "note", |tx| set.into_iter().try_for_each(|op| tx.apply(op))).map_err(|e| e.to_string())?;
        saved(&project.stage, base, Some(&source), to)?;
        let now = std::fs::read(to).unwrap();
        let (_, (_, again)) = load_ae(to, &lookup).map_err(|e| format!("{e:#}"))?;
        brushed = format!("\tROTO {} brushes changed, lost: {}, kept {}, not placed {}", roto.len(), lost(&bytes, &now), kept(&now), again.not_placed.len());
    }
    let less = lost(&bytes, &a);
    Ok(format!("{} KB\topen {load} ms\tuntouched same: {same}\tchanged same: {}\tbare {:.0} ms\twith {:.0} ms\tKEPT {changed}\tANEW {}\tnot placed {}\tLOST {less}{brushed}", bytes.len() >> 10, a == b, middle(&mut bare), middle(&mut with), anew.unwrap_or_else(|e| format!("!! {}", e.replace('\n', " / "))), report.not_placed.len()))
}

fn main() {
    // BAE's effects, as the app has them.
    let mut app = bae_app::AppBuilder::new();
    app.add_module(bae_effects::EffectsModule);
    app.add_module(bae_motion::MotionModule);
    let _app = app.build();
    let args: Vec<String> = std::env::args().skip(1).collect();
    let times = args.get(2).map_or(1, |n| n.parse().unwrap());
    std::fs::create_dir_all(&args[1]).unwrap();
    for path in std::fs::read_to_string(&args[0]).unwrap().lines() {
        let to = Path::new(&args[1]).join("out.aep");
        let done = std::panic::catch_unwind(|| one(Path::new(path), &to, times));
        let said = match done { Ok(Ok(s)) => s, Ok(Err(e)) => format!("!! {}", e.replace('\n', " / ")), Err(_) => "!! panicked".into() };
        let _ = std::fs::remove_file(&to);
        println!("{path}\t{said}");
    }
}
