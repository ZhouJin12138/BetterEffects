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

const PLUGINS: usize = 6;
const PROCESSES: usize = 3;

fn running() -> usize {
    let there = |pid: &u32| bae_platform::process::memory_of_pid(*pid).is_some();
    bae_aex::effect::processes()
        .iter()
        .filter(|p| there(p))
        .count()
}

#[test]
fn more_plug_ins_than_processes_draw_the_same() {
    let Some(gpu) = bae_gpu::testing::shared_context() else {
        return;
    };
    let folder = tempfile::tempdir().unwrap();
    let log = folder.path().join("log");
    std::fs::write(&log, "").unwrap();
    // SAFETY: the only test of this program, and nothing else reads them yet.
    unsafe {
        std::env::set_var("BAE_TAKES_MEMORY_LOG", &log);
        std::env::set_var(bae_aex::effect::PROCESSES_ENV, PROCESSES.to_string());
        std::env::set_var(bae_aex::effect::RUNNERS_ENV, "1");
    }
    let plugins = folder.path().join("Plug-ins");
    let name = |n: usize| format!("BAE Crowd {n}");
    for n in 0..PLUGINS {
        install_as(&plugins, "takes_memory", &format!("Crowd {n}"), &name(n));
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
        &[plugins],
        bae_app::PendingRegistrations::start().1,
        false,
    );
    assert_eq!(done.effects, PLUGINS, "{:?}", done.problems);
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
    for frame in 1..=4_u32 {
        let red = frame as f32 / 5.0;
        let content = LayerContent::Solid {
            color: [red, 0.5, 0.25, 1.0],
            width: 64,
            height: 32,
        };
        let path = PrimPath::new("/comp/layers/solid").unwrap();
        let mut layer = RenderLayer::new(path, content);
        layer.effects = (0..PLUGINS).map(effect).collect();
        let mut comp = RenderComp::new(PrimPath::new("/comp").unwrap(), 64, 32);
        (comp.layers, comp.time) = (
            vec![layer],
            bae_model::Time::from_seconds(f64::from(frame) / 30.0),
        );
        let rendered = renderer.render_frame_with(&comp, &RenderRequest::default(), None);
        let picture = renderer.read_rgba8(&rendered.unwrap(), Default::default());
        for pixel in picture.unwrap().data.chunks(4) {
            let is = f32::from(pixel[0]) / 255.0;
            assert!((is - red).abs() < 0.02, "frame {frame}: {is}, not {red}");
        }
        // (One that is told to end takes a moment.)
        let end = Instant::now() + Duration::from_secs(10);
        while running() > PROCESSES {
            assert!(Instant::now() < end, "{} processes", running());
            std::thread::sleep(Duration::from_millis(20));
        }
        assert!(bae_render::effect::take_effect_failures().is_empty());
    }
    // Each of them drew each frame, and some in more than one process.
    let drew = std::fs::read_to_string(&log).unwrap();
    let mut processes: Vec<&str> = drew.lines().collect();
    assert!(processes.len() >= 4 * PLUGINS, "{drew}");
    processes.sort_unstable();
    processes.dedup();
    assert!(processes.len() > PLUGINS, "{processes:?}");
    assert!(notices.take().is_empty());
}
