//! What After Effects has no place for is kept in the `.aep` and comes back
//! (`bae_interop_ae::aep::with_kept`), and nothing else does.

use std::io::{Read, Write};
use std::path::Path;

use bae_interop_ae::{Interchange, aep, export, open_document_into};
use bae_model::{
    AttrSpec, AuthorId, EffectDef, Op, PrimPath, PrimSpec, PrimTree, PrimType, Stage, Time, Value,
    base64_bytes,
};

const NONE: fn(&str) -> Option<EffectDef> = |_| None;

fn text(s: &str) -> Value {
    Value::String(s.into())
}
fn token(s: &str) -> Value {
    Value::Enum(s.into())
}
fn seconds(s: f64) -> Value {
    Value::Time(Time::from_seconds(s))
}
fn path(p: &str) -> PrimPath {
    PrimPath::new(p).unwrap()
}

fn node(name: &str, ty: PrimType, attrs: Vec<(&str, Value)>, children: Vec<PrimTree>) -> PrimTree {
    let mut spec = PrimSpec::def(ty);
    for (name, value) in attrs {
        spec.attrs.insert(name.into(), AttrSpec::with_value(value));
    }
    PrimTree {
        name: name.into(),
        spec,
        children,
    }
}
fn folder(name: &str, children: Vec<PrimTree>) -> PrimTree {
    node(name, PrimType::FOLDER, Vec::new(), children)
}

fn stage_of(trees: Vec<PrimTree>) -> Stage {
    let mut stage = Stage::new();
    for tree in trees {
        let op = Op::RestorePrim {
            path: path(&format!("/{}", tree.name)),
            tree,
            index: None,
        };
        stage
            .transact::<_, bae_model::ModelError>(&AuthorId::system(), "fixture", |tx| tx.apply(op))
            .unwrap();
    }
    stage
}

/// A project with some of each kind of thing AE has no place for.
fn project() -> Vec<PrimTree> {
    let solid = |name: &str, more: Vec<(&str, Value)>, children| {
        let mut attrs = vec![
            ("kind", token("solid")),
            ("name", text(name)),
            ("source", Value::PrimRef(path("/assets/Red"))),
        ];
        attrs.extend(more);
        node(name, PrimType::LAYER, attrs, children)
    };
    let red = vec![
        ("kind", token("solid")),
        ("width", Value::Int(100)),
        ("height", Value::Int(50)),
        ("solid_color", Value::Color([1.0, 0.0, 0.0, 1.0])),
    ];
    let mask = |name: &str, more| node(name, PrimType::MASK, more, Vec::new());
    let picture = vec![
        ("name", text("Picture Mask")),
        ("psd:channel_mask", Value::Bool(true)),
        ("file:original", text("/Users/somebody/Desktop/face.psd")),
        ("file:relative", text("../somebody/face.psd")),
    ];
    let above = solid(
        "Above",
        vec![
            ("markers_locked", Value::Bool(true)),
            (
                "tracker:camera",
                Value::PrimRef(path("/comps/Main/layers/Below")),
            ),
        ],
        vec![folder(
            "masks",
            vec![
                mask("First", vec![("mode", token("add"))]),
                mask("Picture", picture),
                mask("Last", vec![("mode", token("subtract"))]),
            ],
        )],
    );
    let dashes = Value::FloatList(vec![9.0, 8.0, 7.0, 6.0, 5.0, 4.0, 3.0, 2.0]);
    let stroke = node(
        "Line",
        PrimType::STROKE,
        vec![("dashes", dashes)],
        Vec::new(),
    );
    let shape = node(
        "Shape",
        PrimType::LAYER,
        vec![("kind", token("shape")), ("name", text("Shape"))],
        vec![folder("contents", vec![stroke])],
    );
    let below = solid(
        "Below",
        vec![("hide_locked_masks", Value::Bool(true))],
        vec![],
    );
    let main = node(
        "Main",
        PrimType::COMP,
        vec![("name", text("Main")), ("poster_time", seconds(1.5))],
        vec![folder("layers", vec![above, shape, below])],
    );
    vec![
        folder(
            "assets",
            vec![node("Red", PrimType::ASSET, red, Vec::new())],
        ),
        folder("comps", vec![main]),
    ]
}

/// `stage` as an `.aep`: what looks the same in AE, and with all of it.
fn saved(stage: &Stage) -> (Vec<u8>, Vec<u8>) {
    let doc = aep::with_ids(export::export(stage, &Default::default()), None);
    let bare = aep::encode(&aep::without_unwritable(&doc, &NONE), &NONE).unwrap();
    let (whole, left) = aep::with_kept(&doc, &doc, None, bare.clone()).unwrap();
    assert_eq!(left, Vec::<String>::new());
    (bare, whole)
}

fn opened(file: &[u8]) -> (Interchange, Stage) {
    let doc = aep::read_aep(file, "kept.aep").unwrap();
    let mut stage = Stage::new();
    open_document_into(&doc, Path::new("/nonexistent/kept.aep"), &mut stage, &NONE).unwrap();
    (doc, stage)
}

fn value(stage: &Stage, at: &str, attr: &str) -> Option<Value> {
    stage.prim(&path(at))?.value(attr).cloned()
}

/// Everything after the file's body: where AE has the project's metadata.
fn metadata(file: &[u8]) -> &[u8] {
    let len = u32::from_be_bytes(file[4..8].try_into().unwrap()) as usize;
    &file[8 + len..]
}

/// For After Effects to open (`BAE_NEW_AEP_OUT`: the folder).
fn for_ae(name: &str, file: &[u8]) {
    if let Some(out) = std::env::var_os("BAE_NEW_AEP_OUT") {
        std::fs::write(Path::new(&out).join(name), file).unwrap();
    }
}

/// AE cuts a PSD's layer by its pixel mask when it reads the file, but not by a group's
/// (AE 26.2.1): only that one, and one that was changed here, looks different there. All
/// are kept.
#[test]
fn a_pixel_mask_is_told_of_where_ae_shows_another_picture() {
    let told = |more: Vec<(&str, Value)>| {
        let mut attrs = vec![("psd:channel_mask", Value::Bool(true))];
        attrs.extend(more);
        let mask = node("Pixels", PrimType::MASK, attrs, Vec::new());
        let solid = vec![("kind", token("null")), ("name", text("L"))];
        let layer = node(
            "L",
            PrimType::LAYER,
            solid,
            vec![folder("masks", vec![mask])],
        );
        let comp = node(
            "C",
            PrimType::COMP,
            Vec::new(),
            vec![folder("layers", vec![layer])],
        );
        let stage = stage_of(vec![folder("comps", vec![comp])]);
        let (_, whole) = saved(&stage);
        assert!(aep::has_kept(&whole));
        let doc = export::export(&stage, &Default::default());
        !doc.report.unsupported.is_empty()
    };
    let as_it_comes = vec![
        ("mode", token("add")),
        ("inverted", Value::Bool(false)),
        ("opacity", Value::Float(100.0)),
    ];
    assert!(!told(Vec::new()) && !told(as_it_comes));
    assert!(told(vec![("inverted", Value::Bool(true))]));
    assert!(told(vec![("feather", Value::Vec2([3.0, 3.0]))]));
    assert!(told(vec![(bae_model::psd::LayerImage::KEY, Value::Int(4))]));
}

/// The JSON kept in `file`.
fn kept(file: &[u8]) -> String {
    let xmp = std::str::from_utf8(metadata(file)).unwrap();
    let text = xmp.split("<bae:kept>").nth(1).unwrap();
    let text = text.split("</bae:kept>").next().unwrap();
    let bytes = base64_bytes::decode(text).unwrap();
    let mut json = String::new();
    let mut read = flate2::read::ZlibDecoder::new(&bytes[..]);
    read.read_to_string(&mut json).unwrap();
    json
}

/// `bare` with `text` as what is kept in it.
fn with(bare: &[u8], text: &str) -> Vec<u8> {
    let xmp = format!(
        "<x:xmpmeta xmlns:x=\"adobe:ns:meta/\"><rdf:RDF><rdf:Description xmlns:bae=\"http://ns.bae/aep/1.0/\"><bae:kept>{text}</bae:kept></rdf:Description></rdf:RDF></x:xmpmeta>"
    );
    [bare, xmp.as_bytes()].concat()
}
fn packed(json: &[u8]) -> String {
    let mut out = flate2::write::ZlibEncoder::new(Vec::new(), flate2::Compression::new(6));
    out.write_all(json).unwrap();
    base64_bytes::encode(&out.finish().unwrap())
}

#[test]
fn what_ae_has_no_place_for_comes_back() {
    let (bare, whole) = saved(&stage_of(project()));
    for_ae("kept.aep", &whole);
    let (doc, stage) = opened(&whole);
    assert_eq!(doc.not_placed, Vec::<String>::new());
    let above = "/comps/Main/layers/Above";
    let on = Some(Value::Bool(true));
    assert_eq!(value(&stage, above, "markers_locked"), on);
    assert_eq!(
        value(&stage, "/comps/Main/layers/Below", "hide_locked_masks"),
        on
    );
    assert_eq!(
        value(&stage, "/comps/Main", "poster_time"),
        Some(seconds(1.5))
    );
    // A reference is to the same layer.
    let below = Value::PrimRef(path("/comps/Main/layers/Below"));
    assert_eq!(value(&stage, above, "tracker:camera"), Some(below));
    // The mask is where it was, between the two that AE has.
    let masks = stage.children(&path(&format!("{above}/masks")));
    let pictures = masks.iter().map(|m| {
        let mask = stage.prim(m).unwrap();
        mask.value("psd:channel_mask").is_some()
    });
    assert_eq!(pictures.collect::<Vec<_>>(), [false, true, false]);
    // AE has the first six; here it is the whole pattern again, without those.
    let line = stage.children(&path("/comps/Main/layers/Shape/contents"))[0].clone();
    let line = stage.prim(&line).unwrap();
    let all = Value::FloatList(vec![9.0, 8.0, 7.0, 6.0, 5.0, 4.0, 3.0, 2.0]);
    assert_eq!(line.value("dashes"), Some(&all));
    assert_eq!(line.value("dash_1"), None);

    // After Effects sees the same file as without, and there a pattern of six.
    assert_eq!(aep::without_kept(whole), bare);
    let (_, stage) = opened(&bare);
    let line = stage.children(&path("/comps/Main/layers/Shape/contents"))[0].clone();
    let line = stage.prim(&line).unwrap();
    assert_eq!(line.value("dash_1"), Some(&Value::Float(9.0)));
    assert_eq!(line.value("gap_3"), Some(&Value::Float(4.0)));
}

/// A project with nothing of the kind is the same file as ever.
#[test]
fn without_such_things_nothing_is_added() {
    let mut trees = project();
    let main = &mut trees[1].children[0];
    main.spec.attrs.remove("poster_time");
    let layers = &mut main.children[0].children;
    layers.truncate(1);
    layers[0].spec.attrs.remove("markers_locked");
    layers[0].spec.attrs.remove("tracker:camera");
    layers[0].children[0].children.remove(1);
    let (bare, whole) = saved(&stage_of(trees));
    assert_eq!(whole, bare);
    assert!(!aep::has_kept(&whole));
}

/// Items of one name are numbered anew in a file, so what refers to them has another path there:
/// that is no difference. What is kept beside goes to the right one.
#[test]
fn items_of_one_name_are_not_taken_for_others() {
    let red = |name: &str, width| {
        let attrs = vec![
            ("kind", token("solid")),
            ("name", text("Red")),
            ("width", Value::Int(width)),
            ("height", Value::Int(50)),
            ("solid_color", Value::Color([1.0, 0.0, 0.0, 1.0])),
        ];
        node(name, PrimType::ASSET, attrs, Vec::new())
    };
    // (Named so that the file's own numbers go to others.)
    let names = ["Zoe", "Red_3", "Red", "Red_2", "A"];
    let assets: Vec<PrimTree> = names.iter().zip(10..).map(|(n, w)| red(n, w)).collect();
    let layers = |locked: bool| {
        let layer = |name: &str| {
            let source = path(&format!("/assets/{name}"));
            let mut attrs = vec![
                ("kind", token("solid")),
                ("name", text(name)),
                ("source", Value::PrimRef(source)),
            ];
            if locked && name == "Red_2" {
                attrs.push(("markers_locked", Value::Bool(true)));
            }
            node(&format!("On_{name}"), PrimType::LAYER, attrs, Vec::new())
        };
        let layers = folder("layers", names.iter().map(|n| layer(n)).collect());
        let comp = node("C", PrimType::COMP, vec![("name", text("C"))], vec![layers]);
        stage_of(vec![
            folder("assets", assets.clone()),
            folder("comps", vec![comp]),
        ])
    };
    let (bare, whole) = saved(&layers(false));
    assert_eq!(whole, bare);
    let (_, whole) = saved(&layers(true));
    let (doc, stage) = opened(&whole);
    assert_eq!(doc.not_placed, Vec::<String>::new());
    let locked: Vec<Value> = (stage.traverse().into_iter())
        .filter_map(|p| {
            let layer = stage.prim(&p)?;
            layer.value("markers_locked")?;
            let of = layer.value("source")?.as_prim_ref()?.clone();
            stage.prim(&of)?.value("width").cloned()
        })
        .collect();
    assert_eq!(locked, [Value::Int(13)]);
}

/// What was changed in AE is as it is there. A layer that got another name or place is
/// the same one; nothing comes to one that is not.
#[test]
fn what_was_changed_in_ae_is_left_alone() {
    let (bare, whole) = saved(&stage_of(project()));
    // As AE would save it: what is after the body as it was.
    let changed = |change: &dyn Fn(&mut Interchange)| {
        let mut doc = aep::read_aep(&bare, "bare.aep").unwrap();
        change(&mut doc);
        let bytes = aep::encode(&doc, &NONE).unwrap();
        let len = bytes.len() - metadata(&bytes).len();
        opened(&[&bytes[..len], metadata(&whole)].concat())
    };
    fn layers(doc: &mut Interchange) -> &mut Vec<PrimTree> {
        let comps = doc.prims.iter_mut().find(|t| t.name == "comps").unwrap();
        let lists = comps.children[0].children.iter_mut();
        &mut { lists }.find(|c| c.name == "layers").unwrap().children
    }
    let locked = Some(Value::Bool(true));

    // Another name, and at the bottom.
    let (doc, stage) = changed(&|doc| {
        let layers = layers(doc);
        let mut layer = layers.remove(0);
        let name = AttrSpec::with_value(text("Renamed"));
        layer.spec.attrs.insert("name".into(), name);
        layers.push(layer);
    });
    assert_eq!(doc.not_placed, Vec::<String>::new());
    let renamed = stage.children(&path("/comps/Main/layers"))[2].clone();
    let renamed = stage.prim(&renamed).unwrap();
    assert_eq!(renamed.value("name"), Some(&text("Renamed")));
    assert_eq!(renamed.value("markers_locked").cloned(), locked);

    // Deleted: what was on it is gone, and so is what was said of it.
    let (doc, stage) = changed(&|doc| drop(layers(doc).remove(2)));
    assert_eq!(doc.not_placed.len(), 2, "{:?}", doc.not_placed);
    assert_eq!(
        value(&stage, "/comps/Main/layers/Above", "markers_locked"),
        locked
    );
    assert_eq!(
        value(&stage, "/comps/Main/layers/Above", "tracker:camera"),
        None
    );

    // Another number in its place, which is somebody else: another kind of layer.
    let (doc, stage) = changed(&|doc| {
        let layers = layers(doc);
        let kind = AttrSpec::with_value(token("null"));
        layers[2].spec.attrs.insert("kind".into(), kind);
    });
    assert!(!doc.not_placed.is_empty());
    let below = stage.children(&path("/comps/Main/layers"))[2].clone();
    assert_eq!(stage.prim(&below).unwrap().value("hide_locked_masks"), None);

    // A dash made longer in AE: AE's pattern.
    let (doc, stage) = changed(&|doc| {
        let line = &mut layers(doc)[1].children[0].children[0].spec.attrs;
        let dash = line.iter_mut().find(|(name, _)| name.ends_with("Dash_1"));
        dash.unwrap().1.value = Some(Value::Float(33.0));
    });
    assert_eq!(doc.not_placed.len(), 1, "{:?}", doc.not_placed);
    let line = stage.children(&path("/comps/Main/layers/Shape/contents"))[0].clone();
    let line = stage.prim(&line).unwrap();
    assert_eq!(line.value("dash_1"), Some(&Value::Float(33.0)));
    assert_eq!(line.value("dashes"), None);
}

/// An `.aep` is given to others: what BAE adds to it says nothing of this computer.
#[test]
fn nothing_of_this_computer_is_in_it() {
    let mut trees = project();
    let attrs = &mut trees[1].children[0].spec.attrs;
    let notes = [
        ("vr:note", r"C:\Users\Public\My Project\plate 1.exr"),
        (
            "vr:list",
            r#"{"lut": "/Users/somebody/looks/warm.cube", "to": "/comps/Main"}"#,
        ),
        ("vr:share", r"\\NAS-7\jobs\shot.mov"),
        (
            "vr:link",
            "see https://example.com/tmp/a and file:///home/somebody/b.txt",
        ),
    ];
    for (name, note) in notes {
        attrs.insert(name.into(), AttrSpec::with_value(text(note)));
    }
    let (_, whole) = saved(&stage_of(trees));
    let json = kept(&whole);
    for of_here in [
        "somebody",
        "Public",
        "NAS-7",
        "Users",
        "Desktop",
        "My Project",
    ] {
        assert!(!json.contains(of_here), "{of_here}: {json}");
    }
    let (_, stage) = opened(&whole);
    let note = |name: &str| value(&stage, "/comps/Main", name);
    assert_eq!(note("vr:note"), Some(text("plate 1.exr")));
    let list = r#"{"lut": "warm.cube", "to": "/comps/Main"}"#;
    assert_eq!(note("vr:list"), Some(text(list)));
    assert_eq!(note("vr:share"), Some(text("shot.mov")));
    let link = "see https://example.com/tmp/a and b.txt";
    assert_eq!(note("vr:link"), Some(text(link)));
}

/// What a made-up file may have more of than is read: how it begins, one of them, how many, and
/// how it ends.
const TOO_MANY: [(&str, &str, &str, usize, &str); 7] = [
    (
        "too many things",
        r#"{"version":1,"places":[],"things":["#,
        r#"{"at":0}"#,
        12_000_000,
        "]}",
    ),
    (
        "too many places",
        r#"{"version":1,"things":[],"places":["#,
        r#"{"on":""}"#,
        12_000_000,
        "]}",
    ),
    (
        "too many in place of one",
        r#"{"version":1,"places":[],"things":[{"at":0,"set":{"name":"a","value":{},"instead":["#,
        r#"["",{}]"#,
        15_000_000,
        "]}}]}",
    ),
    (
        "too long a way",
        r#"{"version":1,"things":[],"places":[{"on":"","way":["#,
        r#""""#,
        40_000_000,
        "]}]}",
    ),
    (
        "too many prims in one",
        r#"{"version":1,"places":[],"things":[{"at":0,"add":{"index":0,"tree":{"name":"a","children":["#,
        r#"{"name":""}"#,
        10_000_000,
        "]}}}]}",
    ),
    (
        "too many settings of one",
        r#"{"version":1,"places":[],"things":[{"at":0,"add":{"index":0,"tree":{"name":"a","attrs":["#,
        "[]",
        40_000_000,
        "]}}}]}",
    ),
    (
        "too many numbers",
        r#"{"version":1,"places":[],"things":[{"at":0,"set":{"name":"a","value":{"value":{"type":"float_list","value":["#,
        "0",
        60_000_000,
        "]}}}}]}",
    ),
];

/// An `.aep` may be a stranger's: whatever is said to be kept in it, the project opens, soon,
/// and has nothing of what is not right.
#[test]
fn made_up_things_do_no_harm() {
    let (bare, whole) = saved(&stage_of(project()));
    let json = kept(&whole);
    let plain = opened(&bare).1.flatten();
    let opens_plain = |what: &str, file: &[u8]| {
        let begun = std::time::Instant::now();
        let (doc, stage) = opened(file);
        assert!(!doc.not_placed.is_empty(), "{what}");
        assert!(stage.flatten() == plain, "{what}");
        assert!(begun.elapsed().as_secs() < 5, "{what}");
    };
    opens_plain("no base64", &with(&bare, "@@@@ no ####"));
    opens_plain(
        "not deflated",
        &with(&bare, &base64_bytes::encode(b"hello")),
    );
    opens_plain("no JSON", &with(&bare, &packed(b"{\"version\":")));
    let half = &packed(json.as_bytes())[..200];
    opens_plain("cut off", &with(&bare, half));
    let later = json.replacen("\"version\":1", "\"version\":2", 1);
    assert_ne!(later, json);
    opens_plain("a later version", &with(&bare, &packed(later.as_bytes())));
    // 300 MB of nothing, in a few hundred KB.
    opens_plain("too large", &with(&bare, &packed(&vec![b' '; 300 << 20])));
    let deep = format!("{}{}", "[".repeat(100_000), "]".repeat(100_000));
    opens_plain("too deep", &with(&bare, &packed(deep.as_bytes())));
    // So many that they would take gigabytes, in as few bytes as can be.
    for (what, begins, one, times, ends) in TOO_MANY {
        let json = [begins, one].concat() + &format!(",{one}").repeat(times - 1) + ends;
        assert!(json.len() < 128 << 20, "{what}: too large, too");
        opens_plain(what, &with(&bare, &packed(json.as_bytes())));
    }

    let comp = json
        .split("\"on\":\"c")
        .nth(1)
        .unwrap()
        .split('"')
        .next()
        .unwrap();
    // Not too many to be read, but to be put in one place.
    let many = |begins: &str, one: &dyn Fn(usize) -> String, n: usize, ends: &str| {
        let all: Vec<String> = (0..n).map(one).collect();
        format!("{begins}{}{ends}", all.join(","))
    };
    let int = r#"{"value":{"type":"int","value":1}}"#;
    let begins = r#"{"version":1,"places":[{"on":"cCOMP"}],"things":["#;
    let begins = begins.replace("COMP", comp);
    // (Backwards: each before all others.)
    let settings = |n: usize| {
        format!(
            r#"{{"at":0,"set":{{"name":"vr:x{}","value":{int}}}}}"#,
            999_999 - n
        )
    };
    let json = many(&begins, &settings, 190_000, "]}");
    let begun = std::time::Instant::now();
    let (doc, _) = opened(&with(&bare, &packed(json.as_bytes())));
    assert!(doc.not_placed.len() > 170_000 && doc.not_placed.len() < 190_000);
    assert!(begun.elapsed().as_secs() < 20, "{:?}", begun.elapsed());
    let one = format!(r#"{begins}{{"at":0,"add":{{"index":0,"tree":{{"name":"a","attrs":{{"#);
    let attrs = |n: usize| format!(r#""vr:x{}":{int}"#, 999_999 - n);
    let json = many(&one, &attrs, 340_000, "}}}}]}");
    opens_plain(
        "340000 settings in one",
        &with(&bare, &packed(json.as_bytes())),
    );
    let one = format!(r#"{begins}{{"at":0,"add":{{"index":0,"tree":{{"name":"a","children":["#);
    let same = |_: usize| r#"{"name":"b"}"#.to_owned();
    let json = many(&one, &same, 1_000_000, "]}}}]}");
    opens_plain(
        "a million of one name",
        &with(&bare, &packed(json.as_bytes())),
    );

    // Things that are not right by themselves, on a comp that is there.
    let on =
        "{\"version\":1,\"places\":[{\"on\":\"COMP\"},{\"on\":\"l99999\"}],\"things\":[THING]}";
    let on = on.replace("COMP", &format!("c{comp}"));
    let set = |at: &str, name: &str, value: &str| {
        format!("{{\"at\":{at},\"set\":{{\"name\":\"{name}\",\"value\":{{\"value\":{value}}}}}}}")
    };
    let add = |tree: &str| format!("{{\"at\":0,\"add\":{{\"index\":4000000000,\"tree\":{tree}}}}}");
    let int = "{\"type\":\"int\",\"value\":1}";
    let mut nested = "{\"name\":\"a\",\"specifier\":\"def\"}".to_owned();
    for _ in 0..50 {
        nested = format!("{{\"name\":\"a\",\"specifier\":\"def\",\"children\":[{nested}]}}");
    }
    for thing in [
        // No such place, or no layer of that number.
        set("7", "poster_time", "{\"type\":\"time\",\"value\":5}"),
        set("1", "markers_locked", "{\"type\":\"bool\",\"value\":true}"),
        // A value of another type, no such token, no name.
        set("0", "poster_time", "{\"type\":\"string\",\"value\":\"now\"}"),
        set("0", "renderer", "{\"type\":\"enum\",\"value\":\"none such\"}"),
        set("0", "a b/c", int),
        set("0", "", int),
        // AE's own: it is not to be changed from here.
        set("0", "width", int),
        // References to nothing.
        set("0", "vr:master", "{\"type\":\"prim_ref\",\"value\":\"/_/n77\"}"),
        set("0", "vr:master", "{\"type\":\"prim_ref\",\"value\":\"/project\"}"),
        // Bytes that are not what they are said to be.
        "{\"at\":0,\"set\":{\"name\":\"vr:x\",\"deflated\":true,\"value\":{\"value\":{\"type\":\"bytes\",\"value\":\"AAAA\"}}}}".into(),
        // Prims of no type BAE has, with no name, one in the other.
        add("{\"name\":\"x\",\"prim_type\":\"com.example:Thing\",\"specifier\":\"def\"}"),
        add("{\"name\":\"../x\",\"specifier\":\"def\"}"),
        add(&nested),
    ] {
        let file = with(&bare, &packed(on.replace("THING", &thing).as_bytes()));
        opens_plain(&thing, &file);
    }
}

/// File ▸ Set Proxy of AE 26.2.1: a footage item with one that is off, a comp with one that is
/// on. They are read, and written so that they are read again.
#[test]
fn proxies_are_where_ae_has_them() {
    let mut bytes = Vec::new();
    let packed = include_bytes!("aep/proxies.aep.gz");
    let mut read = flate2::read::GzDecoder::new(&packed[..]);
    read.read_to_end(&mut bytes).unwrap();
    let proxies = |stage: &Stage| {
        let prims = stage.traverse().into_iter();
        let mut found: Vec<_> = prims
            .filter_map(|p| {
                let proxy = bae_model::asset::proxy_of(stage, &p)?;
                let view = stage.prim(&proxy)?;
                let name = view.value("name")?.as_str()?.to_owned();
                let size = [view.value("width")?.clone(), view.value("height")?.clone()];
                let used = bae_model::asset::proxy_in_use(stage, &p).is_some();
                Some((p.name().to_owned(), name, size, used))
            })
            .collect();
        found.sort_by(|a, b| a.0.cmp(&b.0));
        found
    };
    let (_, stage) = opened(&bytes);
    let picture = |of: &str, used| {
        let size = [Value::Int(50), Value::Int(40)];
        (of.to_owned(), "Pic.png".to_owned(), size, used)
    };
    let expected = [picture("C", true), picture("tc_mov", false)];
    assert_eq!(proxies(&stage), expected);

    // A new file, and AE's own with one of the two switched.
    let before = aep::with_ids(export::export(&stage, &Default::default()), None);
    let anew = aep::encode(&before, &NONE).unwrap();
    for_ae("proxies.aep", &anew);
    assert_eq!(proxies(&opened(&anew).1), expected);
    let mut stage = stage;
    let enabled = Op::SetValue {
        path: path("/tc_mov"),
        attr: "proxy:enabled".into(),
        value: Some(Value::Bool(true)),
    };
    stage
        .transact::<_, bae_model::ModelError>(&AuthorId::system(), "on", |tx| tx.apply(enabled))
        .unwrap();
    let before = aep::with_ids(before, Some((&aep::read_aep(&bytes, "").unwrap(), &bytes)));
    let after = export::export(&stage, &Default::default());
    let after = aep::with_ids(after, Some((&before, &bytes)));
    let edited = aep::encode_edits(&bytes, &before, &after, &NONE).unwrap();
    let expected = [picture("C", true), picture("tc_mov", true)];
    assert_eq!(proxies(&opened(&edited).1), expected);
    // Nothing else of AE's file is another.
    let changed = edited.iter().zip(&bytes).filter(|(a, b)| a != b).count();
    assert!(edited.len() == bytes.len() && changed <= 4, "{changed}");
}

/// Projects AE made, opened and saved as new ones, have nothing that is not among AE's
/// settings: what is written is what is read.
#[test]
fn aes_own_projects_need_nothing_of_the_kind() {
    let dir = Path::new(env!("CARGO_MANIFEST_DIR")).join("tests/aep");
    let mut files: Vec<_> = std::fs::read_dir(dir).unwrap().flatten().collect();
    files.sort_by_key(|f| f.file_name());
    let (mut saved, mut found) = (0, std::collections::BTreeMap::<String, Vec<String>>::new());
    for file in files {
        let name = file.file_name().to_string_lossy().into_owned();
        if !name.ends_with(".aep.gz") {
            continue;
        }
        let mut bytes = Vec::new();
        let packed = std::fs::read(file.path()).unwrap();
        let mut read = flate2::read::GzDecoder::new(&packed[..]);
        read.read_to_end(&mut bytes).unwrap();
        let (_, stage) = opened(&bytes);
        let doc = aep::with_ids(export::export(&stage, &Default::default()), None);
        let written = aep::without_unwritable(&doc, &NONE);
        let Ok(bare) = aep::encode(&written, &NONE) else {
            continue;
        };
        saved += 1;
        // (Without what no `.aep` of BAE's can have: effects of plug-ins that are not here.)
        let (whole, _) = aep::with_kept(&written, &written, None, bare).unwrap();
        if !aep::has_kept(&whole) {
            continue;
        }
        let json: serde_json::Value = serde_json::from_str(&kept(&whole)).unwrap();
        for thing in json["things"].as_array().unwrap() {
            let what = match (&thing["set"], &thing["add"]) {
                (set, _) if set.is_object() => {
                    let was = set["instead"].to_string();
                    let value = set["value"].to_string();
                    let cut = |s: String| s.chars().take(90).collect::<String>();
                    let what = set["name"].as_str().unwrap().to_owned();
                    format!("{what} = {} not {}", cut(value), cut(was))
                }
                (_, add) => format!("+ {}", add["tree"]["prim_type"]),
            };
            let of = &json["places"][thing["at"].as_u64().unwrap() as usize];
            let key = what.split(" = ").next().unwrap().to_owned();
            // (Two that are not in what BAE writes of them: a mesh of AE's old puppet, and
            // the target of a tracker that has none.)
            let known = [
                ("puppet_legacy.aep.gz", "param:0002"),
                ("t38.aep.gz", "target_property"),
            ];
            if known.contains(&(&name, &key)) {
                continue;
            }
            let all = found.entry(key).or_default();
            all.push(format!("{name} {of}: {what}"));
        }
    }
    let short: Vec<String> = found
        .iter()
        .map(|(key, all)| format!("{} x {key}: {}", all.len(), all[0]))
        .collect();
    assert!(saved > 50, "{saved}");
    assert!(short.is_empty(), "{}", short.join("\n"));
}
