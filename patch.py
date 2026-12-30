import re
p='crates/bae-aex-runner/src/using.rs'; s=open(p).read()
s=s.replace('const SIZE: [u32; 2] = [200, 120];','const SIZE: [u32; 2] = [640, 360];')
s=s.replace('''impl Use {
    fn all(&mut self) {''','''/// Its own control is clicked, with pictures at every time, as BAE does it.
pub fn opened(path: &Path, effect: usize, end: fn(u8) -> !) -> u8 {
    let began = Instant::now();
    let module = Module::load(path, effect).expect("loads");
    let params = module.params();
    println!("loaded {} after {:?}", module.descriptor.name, began.elapsed());
    let mut it = Use { comp: comp_layers(module.descriptor.match_name.as_str()), module, params, step: 0, from: 0, only: None, end };
    let state = State { values: it.params.iter().map(default_of).collect(), kept: Kept::default(), controls: ParamControls::default(), animation: Animation::default() };
    let p = it.params.iter().find(|p| p.name.as_str().contains("Launch")).expect("a control").clone();
    let (w, h) = p.custom_ui_size.unwrap_or((200, 24));
    let (w, h) = (i32::from(w).clamp(20, 600), i32::from(h).clamp(10, 600));
    println!("control {} {w}x{h}", p.name.as_str());
    let mut editors = Editors::default();
    for (kind, point) in [(UiEventKind::Draw, [0, 0]), (UiEventKind::Click, [w / 2, h / 2]), (UiEventKind::Drag { last: true }, [w / 2, h / 2])] {
        let event = UiEvent { param: p.index, panel: 1, over: None, kind, frame: [0, 0, w, h], scale: 1.0, interface: Interface::DARK, point, clicks: 1, modifiers: Modifiers::default() };
        let asks = Asks {
            frames: Box::new(move |t: LayerTime, scale: u32| {
                let size = SIZE.map(|v| v / scale.max(1));
                eprintln!("FRAME at {} s, 1/{scale}, {:.1} s after the start", t.seconds(), began.elapsed().as_secs_f64());
                let all = drawn(size, Depth::Eight, t.seconds(), false);
                let (row, wide) = (Depth::Eight.row_bytes(size[0]), size[0] as usize * 4);
                Some((size, all.chunks(row).flat_map(|r| r[..wide].to_vec()).collect()))
            }),
            pick: Box::new(|_, _| None),
        };
        println!("{kind:?} at {:.1} s", began.elapsed().as_secs_f64());
        let dialog = it.dialog(DialogAction::Event(event), &state);
        let mut script = |source: &str| {
            eprintln!("SCRIPT {}", source.split_whitespace().collect::<Vec<_>>().join(" ").chars().take(400).collect::<String>());
            Ok(match source.contains("folder ? 'folder'") {
                true => r#"["footage","shot.mov",640,360,10,25,1,true,false,9,"",0,true,false,false,false,0]"#.to_owned(),
                false => String::new(),
            })
        };
        let answer = crate::with_scripts(&mut script, || it.module.event(&mut editors, dialog, event, asks));
        match answer {
            Ok(r) => println!("{kind:?} is over at {:.1} s: values {} message {:?} kept {}", began.elapsed().as_secs_f64(), r.values.len(), r.message, r.kept.is_some()),
            Err(e) => println!("{kind:?}: {e}"),
        }
    }
    it.step = 0;
    println!("over");
    (it.end)(0)
}

impl Use {
    fn all(&mut self) {''',1)
open(p,'w').write(s)
p='crates/bae-aex-runner/src/main.rs'; s=open(p).read()
i=s.index('        [command, args @ ..] if command == "use" =>'); 
s=s[:i]+'        [command, flag, plugin] if command == "use" && flag == "--open" => bae_aex_runner::using::opened(Path::new(plugin), 0, end),\n'+s[i:]
open(p,'w').write(s)
