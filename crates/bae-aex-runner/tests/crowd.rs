//! A frame with more plug-ins than there may be processes: those that have drawn go for those
//! that are to, the picture is the same, and nobody hears of a crash. With one of BAE's own
//! (`examples/takes_memory.rs`) under several names.

mod install;

use std::path::Path;
use std::sync::Arc;
use std::time::{Duration, Instant};

use bae_aex::catalog::{CacheFile, register_installed};
use bae_model::{PrimPath, Value};
use bae_plugin::{AppEffectRegistries, Notices};
use bae_render::{LayerContent, RenderComp, RenderEffect, RenderLayer, RenderRequest, Renderer};
use install::{RUNNER, install_as};

/// The processes of plug-ins there are.
fn running() -> usize {
    let there = |pid: &u32| bae_platform::process::memory_of_pid(*pid).is_some();
    let all = bae_aex::effect::processes();
    all.iter().filter(|pid| there(pid)).count()
}

/// What came of [`draw`].
struct Drew {
    /// How long each frame took, in ms.
    took: Vec<f64>,
    /// The most processes there were after a frame.
    most: usize,
    /// The process of each time one drew.
    processes: Vec<String>,
}

/// Draws `frames` frames of a layer with so many `plugins` one after the other on it; every
/// picture is the layer's own. None: no graphics card. Once a program: it sets the environment.
fn draw(plugins: usize, frames: u32, limit: Option<usize>) -> Option<Drew> {
    let gpu = bae_gpu::testing::shared_context()?;
    let folder = tempfile::tempdir().unwrap();
    let log = folder.path().join("log");
    std::fs::write(&log, "").unwrap();
    // SAFETY: nothing else reads them yet.
    unsafe {
        std::env::set_var("BAE_TAKES_MEMORY_LOG", &log);
        if let Some(limit) = limit {
            std::env::set_var(bae_aex::effect::PROCESSES_ENV, limit.to_string());
        }
        std::env::set_var(bae_aex::effect::RUNNERS_ENV, "1");
    }
    let installed = folder.path().join("Plug-ins");
    let name = |n: usize| format!("BAE Crowd {n}");
    for n in 0..plugins {
        install_as(&installed, "takes_memory", &format!("Crowd {n}"), &name(n));
    }
    let registries = AppEffectRegistries {
        definitions: Arc::new(bae_app::Registry::default()),
        effects: Arc::new(bae_app::Registry::default()),
    };
    let notices = Notices::default();
    let done = register_installed(
        &registries,
        &notices,
        Path::new(RUNNER),
        &CacheFile::new(folder.path().join("cache.json")),
        &[installed],
        bae_app::PendingRegistrations::start().1,
        false,
    );
    assert_eq!(done.effects, plugins, "{:?}", done.problems);
    let effect = |n: usize| {
        let called = name(n);
        let id = bae_render::effect::registry_id(&called);
        let megabytes = registries.definitions.get(&id).unwrap().params[0].id;
        RenderEffect {
            path: PrimPath::new(&format!("/comp/layers/solid/effects/e{n}")).unwrap(),
            effect: called.clone(),
            enabled: true,
            params: vec![(megabytes, Value::Int(1))],
        }
    };
    let mut renderer = Renderer::new(gpu);
    renderer.sync_effects(&registries.effects);
    let (mut took, mut most) = (Vec::new(), 0);
    for frame in 1..=frames {
        let red = (frame % 8) as f32 / 8.0;
        let content = LayerContent::Solid {
            color: [red, 0.5, 0.25, 1.0],
            width: 64,
            height: 32,
        };
        let path = PrimPath::new("/comp/layers/solid").unwrap();
        let mut layer = RenderLayer::new(path, content);
        layer.effects = (0..plugins).map(effect).collect();
        let mut comp = RenderComp::new(PrimPath::new("/comp").unwrap(), 64, 32);
        comp.time = bae_model::Time::from_seconds(f64::from(frame) / 30.0);
        comp.layers = vec![layer];
        let began = Instant::now();
        let rendered = renderer.render_frame_with(&comp, &RenderRequest::default(), None);
        let picture = renderer.read_rgba8(&rendered.unwrap(), Default::default());
        took.push(began.elapsed().as_secs_f64() * 1000.0);
        for pixel in picture.unwrap().data.chunks(4) {
            let is = f32::from(pixel[0]) / 255.0;
            assert!((is - red).abs() < 0.02, "frame {frame}: {is}, not {red}");
        }
        if let Some(limit) = limit {
            // (One that is told to end takes a moment.)
            let end = Instant::now() + Duration::from_secs(10);
            while running() > limit {
                assert!(Instant::now() < end, "{} processes", running());
                std::thread::sleep(Duration::from_millis(20));
            }
        }
        most = most.max(running());
        assert!(bae_render::effect::take_effect_failures().is_empty());
    }
    assert!(notices.take().is_empty());
    let log = std::fs::read_to_string(&log).unwrap();
    let processes = log.lines().map(str::to_owned).collect();
    Some(Drew {
        took,
        most,
        processes,
    })
}

fn different(processes: &[String]) -> usize {
    let all: std::collections::BTreeSet<_> = processes.iter().collect();
    all.len()
}

#[test]
fn more_plug_ins_than_processes_draw_the_same() {
    let Some(drew) = draw(6, 4, Some(3)) else {
        return;
    };
    assert!(drew.most <= 3);
    // Each of them drew each frame, and some in more than one process.
    assert!(drew.processes.len() >= 4 * 6, "{:?}", drew.processes);
    assert!(different(&drew.processes) > 6, "{:?}", drew.processes);
}

/// What frames cost that use `BAE_CROWD` plug-ins each, for a computer with little memory:
/// `cargo test -p bae-aex-runner --test crowd what_they_cost -- --ignored --nocapture`, with
/// `BAE_AEX_PROCESSES=10000` as it was without a limit.
#[test]
#[ignore = "a measurement"]
fn what_they_cost() {
    let plugins = std::env::var("BAE_CROWD").map_or(20, |n| n.parse().unwrap());
    let Some(drew) = draw(plugins, 30, None) else {
        return;
    };
    let mut later = drew.took[5..].to_vec();
    later.sort_by(f64::total_cmp);
    println!(
        "{plugins} plug-ins: first frame {:.0} ms, then {:.1} (at most {:.1}); {} processes at \
         once, {} in all",
        drew.took[0],
        later[later.len() / 2],
        later[later.len() - 1],
        drew.most,
        different(&drew.processes),
    );
}
