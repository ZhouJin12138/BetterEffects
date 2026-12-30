//! What BAE has and After Effects has no place for, kept in the `.aep`.
//!
//! It is one element of BAE's own in the XMP metadata after the file's body, beside the
//! names of the paths ([`super::path_names`]). After Effects 26.2.1 shows nothing of it and
//! writes it back as it was (tried up to 128 MB). A project without such things has no
//! element: the file is the same as ever.
//!
//! Comps, layers and footage are found again by AE's own ids, which AE gives to nothing
//! else later, and have to be what they were (the kind, the source, the comp). Effects,
//! masks and strokes have none: they are the nth of their kind in their list, and there have
//! to be as many as there were. What is changed in AE is AE's: a setting only comes back
//! where the file still has what was written in its place. What finds no place is left
//! out ([`Interchange::not_placed`]).
//!
//! An `.aep` may be anybody's: what is read here is limited in size and depth, and each
//! thing that is not as it should be is left out by itself.

use std::collections::{HashMap, HashSet};
use std::io::{Read, Write};

use bae_anim::camera_points::{LINK, MEASURED, for_small_file, from_small_file};
use bae_model::essential::OVERRIDE_PREFIX;
use bae_model::{AttrSpec, Bytes, PrimPath, PrimTree, PrimType, Time, Value, base64_bytes};
use serde::{Deserialize, Deserializer, Serialize};

use super::path_names::{element, with_element, without_element};
use super::write::{id_in, string};
use crate::Interchange;
use crate::format::{Kept, KeptWhat};

/// The element's name.
const NAME: &str = "kept";
/// How it is written; another one is not read.
const VERSION: u32 = 1;
/// The element is at most this long.
const LONGEST: usize = 64 << 20;
/// And what is unpacked from it.
const LARGEST: u64 = 2 * LONGEST as u64;
/// The prims in a prim that comes back, one in another, at most.
const DEEPEST: usize = 48;
/// The things, the places, and what is said of one of them: so many at most.
const MOST: usize = 200_000;
/// And in all of it the objects (each thing, prim, setting and value is one) and the values of
/// any kind: in memory they take many times what they do in the text.
const MOST_OBJECTS: usize = 1 << 20;
const MOST_VALUES: usize = 1 << 22;
/// The prims that come back, and the settings of one.
const MOST_PRIMS: usize = 50_000;
const MOST_SETTINGS: usize = 10_000;

#[derive(Debug, Default, Serialize, Deserialize)]
struct Pack {
    version: u32,
    /// The prims that are named: each thing says by its number where it belongs, and a
    /// reference in a value is `/_/n<number>`.
    #[serde(deserialize_with = "few")]
    places: Vec<Place>,
    #[serde(deserialize_with = "few")]
    things: Vec<Thing>,
}

/// Where a prim is.
#[derive(Clone, Debug, PartialEq, Eq, Hash, Serialize, Deserialize)]
struct Place {
    /// `c12`, `l37`, `a5`, `f3`: a comp, layer, footage item or folder by AE's id; `project`.
    on: String,
    /// What that has to be.
    #[serde(default, skip_serializing_if = "String::is_empty")]
    is: String,
    /// From there on.
    #[serde(
        default,
        skip_serializing_if = "Vec::is_empty",
        deserialize_with = "few"
    )]
    way: Vec<Step>,
}

#[derive(Clone, Debug, PartialEq, Eq, Hash, Serialize, Deserialize)]
#[serde(untagged)]
enum Step {
    /// Into a list: `effects`.
    List(String),
    /// The nth of so many of a kind.
    Nth(String, u32, u32),
}

/// A setting that comes back, or a prim.
#[derive(Debug, Serialize, Deserialize)]
struct Thing {
    /// The number of the place it is in.
    at: u32,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    set: Option<Setting>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    add: Option<Added>,
}

#[derive(Debug, Serialize, Deserialize)]
struct Setting {
    name: String,
    value: AttrSpec,
    /// The bytes of the value are deflated.
    #[serde(default, skip_serializing_if = "std::ops::Not::not")]
    deflated: bool,
    /// What the file has in its place, as it is read again.
    #[serde(
        default,
        skip_serializing_if = "Vec::is_empty",
        deserialize_with = "few"
    )]
    instead: Vec<(String, AttrSpec)>,
}

#[derive(Debug, Serialize, Deserialize)]
struct Added {
    index: u32,
    tree: PrimTree,
}

/// A list of at most [`MOST`]: with more, reading ends there.
fn few<'de, D: Deserializer<'de>, T: Deserialize<'de>>(from: D) -> Result<Vec<T>, D::Error> {
    struct Few<T>(std::marker::PhantomData<T>);
    impl<'de, T: Deserialize<'de>> serde::de::Visitor<'de> for Few<T> {
        type Value = Vec<T>;

        fn expecting(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
            f.write_str("a list")
        }

        fn visit_seq<A: serde::de::SeqAccess<'de>>(self, mut list: A) -> Result<Vec<T>, A::Error> {
            let mut out = Vec::new();
            while let Some(one) = list.next_element()? {
                if out.len() == MOST {
                    return Err(serde::de::Error::custom("too many"));
                }
                out.push(one);
            }
            Ok(out)
        }
    }
    from.deserialize_seq(Few(std::marker::PhantomData))
}

/// Whether `json` has no more in it than [`MOST_OBJECTS`] and [`MOST_VALUES`].
fn is_few(json: &[u8]) -> bool {
    let (mut objects, mut values) = (0, 0);
    let (mut quoted, mut escaped) = (false, false);
    json.iter().all(|b| {
        match b {
            _ if escaped => escaped = false,
            b'\\' if quoted => escaped = true,
            b'"' => quoted = !quoted,
            _ if quoted => {}
            b'{' => {
                objects += 1;
                values += 1;
            }
            b'[' | b',' => values += 1,
            _ => {}
        }
        objects <= MOST_OBJECTS && values <= MOST_VALUES
    })
}

/// `file`, an `.aep` of `written`, with what `doc`, the whole project, has besides; and the
/// paths of what is too large for it. `back`: the file as it is read again, if it is known.
///
/// That is what the exporter found no place for, what `written` leaves out as no `.aep` can
/// have it, and whatever of `written` is not in the file after all.
pub fn keep(
    doc: &Interchange,
    written: &Interchange,
    back: Option<&super::ReadBack>,
    file: Vec<u8>,
) -> Result<(Vec<u8>, Vec<String>), crate::Error> {
    let bare = without_element(file, NAME);
    // As it will be read: what it takes a layer for is the same then and now.
    let read;
    let back = match back {
        Some(back) => &back.0,
        None => {
            read = super::read_as_named(&bare, "written.aep")?;
            &read
        }
    };
    let mut packer = Packer {
        ours: Roots::of(written),
        back: Roots::of(back),
        places: Vec::new(),
        known: HashMap::new(),
    };
    let mut kept = everything(doc, written);
    packer.unwritten(&mut kept);
    if kept.is_empty() {
        return Ok((bare, Vec::new()));
    }
    smaller_tracks(&mut kept);
    let (mut left, mut on, mut things) = (Vec::new(), Vec::new(), Vec::new());
    for one in kept {
        let of = one.of.clone();
        match packer.thing(one) {
            Ok(Some(thing)) => {
                on.push(of);
                things.push(thing);
            }
            Ok(None) => {}
            Err(NoPlace) => left.push(of),
        }
    }
    let mut pack = Pack {
        version: VERSION,
        places: packer.places,
        things,
    };
    let mut too_many = 1;
    while !pack.things.is_empty() {
        if let Some(text) = packed(&pack) {
            return Ok((with_element(bare, NAME, &text), left));
        }
        // The largest goes: a camera track, of a long shot. Then the next two, four...
        let mut sizes: Vec<_> = pack.things.iter().map(Thing::size).enumerate().collect();
        sizes.sort_by_key(|(_, size)| std::cmp::Reverse(*size));
        let gone: HashSet<usize> = sizes.iter().take(too_many).map(|(at, _)| *at).collect();
        let mut at = 0..;
        (pack.things).retain(|_| at.next().is_none_or(|at| !gone.contains(&at)));
        let (out, stays): (Vec<_>, Vec<_>) =
            (on.into_iter().enumerate()).partition(|(at, _)| gone.contains(at));
        left.extend(out.into_iter().map(|(_, of)| of));
        on = stays.into_iter().map(|(_, of)| of).collect();
        too_many *= 2;
    }
    Ok((bare, left))
}

/// `file` without what is kept in it: as After Effects sees it.
pub fn without(file: Vec<u8>) -> Vec<u8> {
    without_element(file, NAME)
}

/// Before a field of a layer style that is kept on the layer.
pub(crate) const STYLE: &str = "bae:style:";

/// What an entry of a comp's Essential Graphics list that AE has not is called: the others are
/// numbered anew in the file, and a layer's value goes by the entry's name.
fn listed_name(entry: &str) -> String {
    const OURS: &str = "BAE_";
    match entry.starts_with(OURS) {
        true => entry.to_owned(),
        false => format!("{OURS}{entry}"),
    }
}

fn rename_listed(tree: &mut PrimTree) {
    if tree.spec.prim_type.as_ref().map(PrimType::as_str) == Some("EssentialProperty") {
        tree.name = listed_name(&tree.name);
    }
    tree.children.iter_mut().for_each(rename_listed);
}

/// Whether something is kept in `file`.
pub fn is_in(file: &[u8]) -> bool {
    element(file, NAME).is_some()
}

/// It is in nothing that the file has.
struct NoPlace;

/// `pack` as the element has it; `None`: it is too long.
fn packed(pack: &Pack) -> Option<String> {
    let trees = pack.things.iter().filter_map(|t| t.add.as_ref());
    let prims: usize = trees.map(|a| a.tree.len()).sum();
    if pack.things.len().max(pack.places.len()) > MOST || prims > MOST_PRIMS {
        return None;
    }
    let json = serde_json::to_vec(pack).ok()?;
    if json.len() as u64 > LARGEST || !is_few(&json) {
        return None;
    }
    let text = base64_bytes::encode(&deflate(&json));
    (text.len() <= LONGEST).then_some(text)
}

/// The pack in `text`; `None`: it is damaged, too large or of a later version.
fn unpacked(text: &str) -> Option<Pack> {
    let deflated = (text.len() <= LONGEST)
        .then(|| base64_bytes::decode(text.trim()).ok())
        .flatten()?;
    let json = inflate(&deflated, LARGEST)?;
    drop(deflated);
    if !is_few(&json) {
        return None;
    }
    let pack: Pack = bae_model::read_json(&json).ok()?;
    (pack.version == VERSION).then_some(pack)
}

fn deflate(bytes: &[u8]) -> Vec<u8> {
    let mut out = flate2::write::ZlibEncoder::new(Vec::new(), flate2::Compression::new(6));
    out.write_all(bytes).expect("into memory");
    out.finish().expect("into memory")
}

/// `None`: damaged, or more than `most`.
fn inflate(bytes: &[u8], most: u64) -> Option<Vec<u8>> {
    let mut out = Vec::new();
    let mut read = flate2::read::ZlibDecoder::new(bytes).take(most + 1);
    let len = read.read_to_end(&mut out).ok()? as u64;
    (len <= most).then_some(out)
}

impl Thing {
    /// About how much room it takes.
    fn size(&self) -> usize {
        let spec = |s: &AttrSpec| {
            let keys = s.keyframes.values().map(|k| &k.value);
            let values = s.value.iter().chain(keys);
            let size = |v: &Value| match v {
                Value::Bytes(b) => b.len(),
                Value::FloatList(l) => l.len() * 8,
                Value::String(s) => s.len(),
                _ => 32,
            };
            values.map(size).sum::<usize>()
        };
        fn tree(t: &PrimTree, spec: &dyn Fn(&AttrSpec) -> usize) -> usize {
            let own: usize = t.spec.attrs.values().map(spec).sum();
            own + t.children.iter().map(|c| tree(c, spec)).sum::<usize>()
        }
        let set = self.set.as_ref().map_or(0, |s| spec(&s.value));
        set + self.add.as_ref().map_or(0, |a| tree(&a.tree, &spec))
    }
}

/// The recordings of the 3D Camera Tracker in as little room as they need: a minute of
/// footage has millions of positions.
fn smaller_tracks(kept: &mut [Kept]) {
    fn within(t: &mut PrimTree) {
        for_small_file(&mut t.spec.attrs);
        t.children.iter_mut().for_each(within);
    }
    let named = |k: &Kept, of: &str, is: &dyn Fn(&str) -> bool| match &k.what {
        KeptWhat::Setting { name, .. } => k.of == of && is(name),
        KeptWhat::Prim { .. } => false,
    };
    for i in 0..kept.len() {
        if let KeptWhat::Prim { tree, .. } = &mut kept[i].what {
            within(tree);
            continue;
        }
        let of = kept[i].of.clone();
        if !named(&kept[i], &of, &|name| name.starts_with(MEASURED)) {
            continue;
        }
        let Some(link) = kept
            .iter()
            .position(|k| named(k, &of, &|name| name == LINK))
        else {
            continue;
        };
        // The two together, as the effect has them.
        let mut attrs = bae_model::AttrMap::new();
        for at in [i, link] {
            if let KeptWhat::Setting { name, spec, .. } = &kept[at].what {
                attrs.insert(name.as_str().into(), (**spec).clone());
            }
        }
        for_small_file(&mut attrs);
        for (name, spec) in attrs {
            let at = if name == LINK { link } else { i };
            if let KeptWhat::Setting {
                name: was,
                spec: then,
                ..
            } = &mut kept[at].what
            {
                *was = name.to_string();
                **then = spec;
            }
        }
    }
}

/// What the exporter found no place for in `doc`, and what of `doc` is not in `written`,
/// which leaves out what no `.aep` can have.
fn everything(doc: &Interchange, written: &Interchange) -> Vec<Kept> {
    if std::ptr::eq(doc, written) {
        return doc.kept.clone();
    }
    let mut out = Vec::new();
    for (ours, theirs) in doc.prims.iter().filter_map(|a| {
        let b = written.prims.iter().find(|b| b.name == a.name)?;
        Some((a, b))
    }) {
        left_out(&format!("/{}", ours.name), ours, theirs, &mut out);
    }
    // (In a prim that is not there as a whole: with it.)
    let gone: HashMap<String, usize> = (out.iter().enumerate())
        .filter_map(|(i, k)| match &k.what {
            KeptWhat::Prim { tree, .. } => Some((format!("{}/{}", k.of, tree.name), i)),
            KeptWhat::Setting { .. } => None,
        })
        .collect();
    for one in &doc.kept {
        let within = (one.of.match_indices('/').map(|(i, _)| &one.of[..i]))
            .chain([one.of.as_str()])
            .find_map(|above| Some((above.len(), *gone.get(above)?)));
        let Some((above, i)) = within else {
            out.push(one.clone());
            continue;
        };
        if let KeptWhat::Prim { tree, .. } = &mut out[i].what {
            put_into(tree, one.of[above..].trim_start_matches('/'), &one.what);
        }
    }
    out
}

fn put_into(tree: &mut PrimTree, way: &str, what: &KeptWhat) {
    let mut at = tree;
    for name in way.split('/').filter(|n| !n.is_empty()) {
        let Some(next) = at.children.iter_mut().find(|c| c.name == name) else {
            return;
        };
        at = next;
    }
    match what {
        KeptWhat::Setting {
            name,
            spec,
            instead,
        } => {
            instead.iter().for_each(|i| drop(at.spec.attrs.remove(i)));
            let name = name.as_str().into();
            at.spec.attrs.insert(name, (**spec).clone());
        }
        KeptWhat::Prim { index, tree } => {
            let index = (*index).min(at.children.len());
            at.children.insert(index, (**tree).clone());
        }
    }
}

/// What `ours`, at `path`, has and `theirs` has not.
fn left_out(path: &str, ours: &PrimTree, theirs: &PrimTree, out: &mut Vec<Kept>) {
    for (name, spec) in &ours.spec.attrs {
        if theirs.spec.attrs.get(name) != Some(spec) {
            out.push(Kept {
                of: path.to_owned(),
                what: KeptWhat::Setting {
                    name: name.to_string(),
                    spec: Box::new(spec.clone()),
                    instead: Vec::new(),
                },
            });
        }
    }
    // (The same prims in the same order, but for those left out.)
    let mut rest = theirs.children.iter().peekable();
    for (index, c) in ours.children.iter().enumerate() {
        match rest.next_if(|t| t.name == c.name) {
            Some(t) => left_out(&format!("{path}/{}", c.name), c, t, out),
            None => out.push(Kept {
                of: path.to_owned(),
                what: KeptWhat::Prim {
                    index,
                    tree: Box::new(c.clone()),
                },
            }),
        }
    }
}

/// The lists a layer has none of while nothing is in them.
const LISTS: [&str; 6] = [
    "masks",
    "effects",
    "markers",
    "contents",
    "animators",
    super::trackers::FOLDER,
];

/// How a prim's kind is called: an effect is one of its name, all others go by their type.
fn kind(t: &PrimTree) -> &str {
    let ty = t.spec.prim_type.as_ref().map_or("", PrimType::as_str);
    match ty {
        "Effect" => string(t, "match_name").unwrap_or(ty),
        _ => ty,
    }
}

/// Whether `t` only holds others: the layers of a comp, the effects of a layer.
fn is_list(t: &PrimTree) -> bool {
    matches!(
        t.spec.prim_type.as_ref().map(PrimType::as_str),
        None | Some("" | "Folder")
    )
}

/// AE's id of a comp, layer, footage item or folder.
fn id(t: &PrimTree) -> Option<u32> {
    id_in(t, "ae:id").or(id_in(t, bae_model::AE_ID))
}

/// The letter of each kind of item.
fn letter(root: &str) -> Option<char> {
    Some(match root {
        "comps" => 'c',
        "assets" => 'a',
        "folders" => 'f',
        _ => return None,
    })
}

/// The comps, layers, footage items and folders of a document by the id AE gives them.
struct Roots<'d> {
    by_id: HashMap<String, Root<'d>>,
    by_path: HashMap<String, String>,
    /// The ids two have, as in a damaged file: neither can be told.
    twice: Vec<String>,
}

#[derive(Clone)]
struct Root<'d> {
    tree: &'d PrimTree,
    /// Its place in the document: the group, the item, the layers, the layer.
    at: Vec<usize>,
    path: String,
    /// What it is.
    is: String,
}

impl<'d> Roots<'d> {
    fn of(doc: &'d Interchange) -> Self {
        let mut roots = Roots {
            by_id: HashMap::new(),
            by_path: HashMap::new(),
            twice: Vec::new(),
        };
        let mut layers = Vec::new();
        for (g, group) in doc.prims.iter().enumerate() {
            if group.name == "project" {
                let is = String::new();
                roots.add("project".into(), group, vec![g], "/project".into(), is);
            }
            let Some(letter) = letter(&group.name) else {
                continue;
            };
            for (i, item) in group.children.iter().enumerate() {
                let path = format!("/{}/{}", group.name, item.name);
                let Some(id) = id(item) else { continue };
                let on = format!("{letter}{id}");
                let is = match letter {
                    'a' => format!("{} {}", string(item, "kind").unwrap_or(""), file(item)),
                    _ => String::new(),
                };
                roots.add(on.clone(), item, vec![g, i], path.clone(), is);
                let lists = item.children.iter().enumerate();
                for (l, list) in lists.filter(|(_, c)| letter == 'c' && c.name == "layers") {
                    for (n, layer) in list.children.iter().enumerate() {
                        let path = format!("{path}/layers/{}", layer.name);
                        layers.push((on.clone(), layer, vec![g, i, l, n], path));
                    }
                }
            }
        }
        for (comp, layer, at, path) in layers {
            let Some(id) = id(layer) else { continue };
            let source = crate::aep::write::reference(layer, "source");
            let source = source.and_then(|p| roots.by_path.get(p));
            let source = source.map_or("", String::as_str);
            let kind = string(layer, "kind").unwrap_or("");
            let is = format!("{kind} {source} {comp}");
            roots.add(format!("l{id}"), layer, at, path, is);
        }
        for on in &roots.twice {
            roots.by_id.remove(on);
        }
        roots
    }

    fn add(&mut self, on: String, tree: &'d PrimTree, at: Vec<usize>, path: String, is: String) {
        self.by_path.insert(path.clone(), on.clone());
        let root = Root { tree, at, path, is };
        if self.by_id.insert(on.clone(), root).is_some() {
            self.twice.push(on);
        }
    }

    /// What `path` is on, and the names from there on.
    fn on<'p>(&self, path: &'p str) -> Option<(&str, &'p str)> {
        let ends = path.match_indices('/').map(|(i, _)| i).chain([path.len()]);
        let ends: Vec<usize> = ends.collect();
        ends.into_iter().rev().find_map(|end| {
            let on = self.by_path.get(&path[..end])?;
            Some((on.as_str(), path[end..].trim_start_matches('/')))
        })
    }
}

/// The name of the file of `item`.
fn file(item: &PrimTree) -> &str {
    let path = string(item, "file:original").or(string(item, "file:relative"));
    path.and_then(|p| p.rsplit(['/', '\\']).next())
        .unwrap_or("")
}

struct Packer<'d> {
    /// The project as it was written.
    ours: Roots<'d>,
    /// The same as it is read again.
    back: Roots<'d>,
    places: Vec<Place>,
    known: HashMap<String, u32>,
}

/// What a value of the file's attribute `name` is in BAE, and of which attribute there.
fn meaning<'n>(ty: &str, name: &'n str, value: &Value) -> (&'n str, Option<Value>) {
    use crate::mapping;
    if let Some(m) = mapping::setting(ty, name) {
        return (m.attr, m.import(value));
    }
    let path = crate::names::decode(name);
    match path.and_then(|path| mapping::property(ty, &path)) {
        Some(m) => (m.attr, m.conv.import(value)),
        None => (name, Some(value.clone())),
    }
}

/// Whether an attribute in the file is what it is without being there.
fn is_default(ty: &str, name: &str, spec: &AttrSpec) -> bool {
    if !spec.keyframes.is_empty() || spec.expression.is_some() {
        return false;
    }
    let Some(value) = &spec.value else {
        return true;
    };
    if name.ends_with(super::UNLINKED) {
        return *value == Value::Bool(false);
    }
    let (attr, value) = meaning(ty, name, value);
    let def = bae_model::schema::attr_def(&PrimType::new(ty.to_owned()), attr);
    match (def.and_then(|d| d.default.to_value()), value) {
        (Some(default), Some(value)) => near(&default, &value),
        (None, Some(value)) => match value {
            Value::Bool(on) => !on,
            Value::String(s) => s.is_empty(),
            Value::FloatList(l) => l.is_empty(),
            _ => false,
        },
        (_, None) => false,
    }
}

/// Whether BAE takes both for the same when it reads them, though the file has another number:
/// AE has two for the one direction of a path.
fn mean_the_same(ty: &str, name: &str, ours: &AttrSpec, back: &AttrSpec) -> bool {
    let still = |a: &AttrSpec| a.keyframes.is_empty() && a.expression.is_none();
    let of = |a: &AttrSpec| meaning(ty, name, a.value.as_ref()?).1;
    let same = |a: Value, b: Value| near(&a, &b);
    still(ours) && still(back) && of(ours).zip(of(back)).is_some_and(|(a, b)| same(a, b))
}

/// What is another one in the file each time, or said there in another way.
fn is_said_otherwise(name: &str, ours: &AttrSpec, back: Option<&AttrSpec>) -> bool {
    // The ids; the names, of which AE has none for what is called after its source; what BAE
    // keeps of AE's for the next file, or did not read of the last one.
    const OTHERWISE: [&str; 9] = [
        bae_model::AE_ID,
        "ae:id",
        super::write::OWN_ID,
        "ae:parentFolder",
        "folder",
        "match_name",
        "name",
        super::KEPT_SOURCE,
        super::UNREAD,
    ];
    let text = |a: &AttrSpec| match &a.value {
        Some(Value::String(s) | Value::Enum(s)) => Some(s.clone()),
        _ => None,
    };
    let (ours, back) = (text(ours), back.and_then(text));
    match name {
        // Where a file is. The values a pre-comp layer gives go by the order of its comp's list.
        _ if name.starts_with("file:") || name.starts_with(OVERRIDE_PREFIX) => true,
        _ if OTHERWISE.contains(&name) || super::is_kept(name) => true,
        // BAE tells such files by their names.
        "kind" => {
            let by_name = matches!(ours.as_deref(), Some("vector" | "model"));
            by_name && back.as_deref() == Some("footage")
        }
        // AE's name for a list that has none.
        "essential_name" => back.is_none() && ours.is_some_and(|n| NAMELESS.contains(&&*n)),
        // A field of a layer style: AE has it on the layer.
        "target_attr" => ours.is_some_and(|attr| attr.starts_with("param:")),
        _ => false,
    }
}

const NAMELESS: [&str; 3] = ["", "Untitled", "未命名"];

impl<'d> Packer<'d> {
    /// Adds what of the project as it was written is not in the file.
    fn unwritten(&self, out: &mut Vec<Kept>) {
        // (In an order of their own: a project saved twice is the same file.)
        let mut all: Vec<_> = self.ours.by_id.iter().collect();
        all.sort_by(|a, b| a.1.at.cmp(&b.1.at));
        for (on, ours) in all {
            if let Some(back) = self.back.by_id.get(on) {
                compare(
                    &ours.path,
                    ours.tree,
                    back.tree,
                    &|a, b| self.is_same(a, b),
                    out,
                );
            }
        }
    }

    /// Whether a value of ours is that of the file. A reference is, if it is to the same thing:
    /// of items of one name each may have another number in a new file, so its path says little.
    fn is_same(&self, ours: &Value, back: &Value) -> bool {
        match (ours, back) {
            (Value::PrimRef(a) | Value::AssetRef(a), Value::PrimRef(b) | Value::AssetRef(b)) => {
                let on = self.ours.on(a.as_str());
                a == b || on.is_some() && on == self.back.on(b.as_str())
            }
            _ => near(ours, back),
        }
    }

    /// The place of the prim at `path` of the file as it is read again.
    fn place_in_file(&self, path: &str) -> Option<Place> {
        let (on, way) = self.back.on(path)?;
        let root = self.back.by_id.get(on)?;
        let mut tree = root.tree;
        let mut steps = Vec::new();
        for name in way.split('/').filter(|n| !n.is_empty()) {
            let next = tree.children.iter().find(|c| c.name == name)?;
            steps.push(if is_list(next) {
                Step::List(name.to_owned())
            } else {
                let mut same = tree.children.iter().filter(|t| kind(t) == kind(next));
                let of = same.clone().count() as u32;
                let n = same.position(|c| c.name == name)? as u32;
                Step::Nth(kind(next).to_owned(), n, of)
            });
            tree = next;
        }
        Some(Place {
            on: on.to_owned(),
            is: root.is.clone(),
            way: steps,
        })
    }

    /// `spec` of the file with its references by numbers. `None`: one is to nothing.
    fn file_says(&mut self, mut spec: AttrSpec) -> Option<AttrSpec> {
        let keys = spec.keyframes.values_mut().map(|k| &mut k.value);
        for v in spec.value.iter_mut().chain(keys) {
            if let Value::PrimRef(p) | Value::AssetRef(p) = v {
                let place = self.place_in_file(p.as_str())?;
                // (By a key no path of ours is.)
                let n = self.number(&format!("in the file {p}"), place);
                *p = PrimPath::new(&format!("{REFERENCE}{n}")).ok()?;
            }
        }
        Some(spec)
    }

    /// The prim at `path` as it is read again, and its place.
    fn find(&self, path: &str) -> Option<(&'d PrimTree, Place)> {
        let (on, way) = self.ours.on(path)?;
        let (mut ours, root) = (self.ours.by_id.get(on)?.tree, self.back.by_id.get(on)?);
        let mut back = root.tree;
        let mut place = Place {
            on: on.to_owned(),
            is: root.is.clone(),
            way: Vec::new(),
        };
        for name in way.split('/').filter(|n| !n.is_empty()) {
            let next = ours.children.iter().find(|c| c.name == name)?;
            if is_list(next) {
                back = back.children.iter().find(|c| c.name == name)?;
                place.way.push(Step::List(name.to_owned()));
            } else {
                let same = |t: &&PrimTree| kind(t) == kind(next);
                let n = ours.children.iter().filter(same);
                let n = { n }.position(|c| c.name == name)?;
                let theirs: Vec<&PrimTree> = back.children.iter().filter(same).collect();
                back = theirs.get(n)?;
                let of = theirs.len() as u32;
                place
                    .way
                    .push(Step::Nth(kind(next).to_owned(), n as u32, of));
            }
            ours = next;
        }
        Some((back, place))
    }

    /// The number of `place`, which `path` is.
    fn number(&mut self, path: &str, place: Place) -> u32 {
        *self.known.entry(path.to_owned()).or_insert_with(|| {
            self.places.push(place);
            self.places.len() as u32 - 1
        })
    }

    /// `kept` as the file has it; `None`: there is nothing in it for others.
    fn thing(&mut self, kept: Kept) -> Result<Option<Thing>, NoPlace> {
        let Kept { mut of, mut what } = kept;
        match &mut what {
            // A field of a layer style: AE's layer has the styles, the importer makes the prim.
            KeptWhat::Setting { name, .. } => {
                let styles = format!("/{}", bae_model::layer_styles::PRIM);
                if let Some(layer) = of.strip_suffix(&styles) {
                    *name = format!("{STYLE}{name}");
                    of = layer.to_owned();
                }
                if let Some(entry) = name.strip_prefix(OVERRIDE_PREFIX) {
                    *name = format!("{OVERRIDE_PREFIX}{}", listed_name(entry));
                }
            }
            KeptWhat::Prim { tree, .. } => rename_listed(tree),
        }
        let (at, there) = match self.find(&of) {
            Some((there, place)) => (self.number(&of, place), Some(there)),
            // A list there is none of in the file, as all in it are kept here.
            None => {
                let above = of.rsplit_once('/');
                let above = above.and_then(|(above, list)| Some((self.find(above)?.1, list)));
                let (mut place, list) = above.ok_or(NoPlace)?;
                place.way.push(Step::List(list.to_owned()));
                (self.number(&of, place), None)
            }
        };
        let (mut set, mut add) = (None, None);
        match what {
            KeptWhat::Setting {
                name,
                spec,
                instead,
            } => {
                let there = there.ok_or(NoPlace)?;
                // (AE's own file may have it, as it came: a 3D model's animation.)
                let has = there.spec.attrs.get(&name);
                if has.is_some_and(|now| alike(&spec, now, &|a, b| self.is_same(a, b))) {
                    return Ok(None);
                }
                let Some(mut value) = self.for_others(&name, *spec) else {
                    return Ok(None);
                };
                // (JSON in base64 does not get much smaller by itself.)
                let small = match &value.value {
                    Some(Value::Bytes(b)) if b.len() > 1 << 10 => {
                        let small = deflate(b);
                        (small.len() < b.len()).then_some(small)
                    }
                    _ => None,
                };
                let deflated = small.is_some();
                if let Some(small) = small {
                    value.value = Some(Value::Bytes(Bytes::from(small)));
                }
                let instead = instead.into_iter().chain([name.clone()]);
                let instead = instead.filter_map(|name| {
                    let now = there.spec.attrs.get(&name)?.clone();
                    Some((name, self.file_says(now)?))
                });
                set = Some(Setting {
                    value,
                    deflated,
                    instead: instead.collect(),
                    name,
                });
            }
            KeptWhat::Prim { index, tree } => {
                let tree = self.tree_for_others(*tree);
                let index = index as u32;
                add = Some(Added { index, tree });
            }
        }
        Ok(Some(Thing { at, set, add }))
    }

    fn tree_for_others(&mut self, mut tree: PrimTree) -> PrimTree {
        for (name, spec) in std::mem::take(&mut tree.spec.attrs) {
            if let Some(spec) = self.for_others(&name, spec) {
                tree.spec.attrs.insert(name, spec);
            }
        }
        let children = std::mem::take(&mut tree.children).into_iter();
        tree.children = children.map(|c| self.tree_for_others(c)).collect();
        tree
    }

    /// `spec` as anybody may have it: its references by numbers, and nothing that says where
    /// things are on this computer, or whose it is. `None`: it says nothing else.
    fn for_others(&mut self, name: &str, mut spec: AttrSpec) -> Option<AttrSpec> {
        // Which computer a file was seen on, and when. And the number of what is not in the
        // file: AE gives it to something else.
        const LEFT_OUT: [&str; 6] = [
            "file:original",
            "file:mtime",
            "file:revision",
            "ae:id",
            bae_model::AE_ID,
            super::write::OWN_ID,
        ];
        if LEFT_OUT.contains(&name) {
            return None;
        }
        let keys = spec.keyframes.values_mut().map(|k| &mut k.value);
        for v in spec.value.iter_mut().chain(keys) {
            match v {
                Value::PrimRef(p) | Value::AssetRef(p) => {
                    let place = self.find(p.as_str());
                    let n = place.map(|(_, place)| self.number(p.as_str(), place));
                    // (Of something that is not in the file: nothing to refer to.)
                    *p = PrimPath::new(&format!("{REFERENCE}{}", n?)).ok()?;
                }
                // The file's name: it is found by that among the project's footage.
                Value::String(s) if name == "file:relative" => {
                    *s = s.rsplit(['/', '\\']).next().unwrap_or_default().to_owned();
                }
                Value::String(s) => {
                    if let std::borrow::Cow::Owned(clean) = without_local_paths(s) {
                        *s = clean;
                    }
                }
                _ => {}
            }
        }
        Some(spec)
    }
}

/// How a reference begins; then the number of its place.
const REFERENCE: &str = "/_/n";

/// `text` with the name of the file for each path of this computer in it.
fn without_local_paths(text: &str) -> std::borrow::Cow<'_, str> {
    /// Where a computer's own folders are; BAE's paths of prims begin otherwise.
    const FOLDERS: [&str; 11] = [
        "/Users/",
        "/home/",
        "/Volumes/",
        "/private/",
        "/tmp/",
        "/var/",
        "/mnt/",
        "/media/",
        "/opt/",
        "/Applications/",
        "/Library/",
    ];
    let bytes = text.as_bytes();
    // (A letter before it: `https:/`, or in the middle of a path.)
    let begins = |i: usize| i == 0 || !bytes[i - 1].is_ascii_alphanumeric();
    let is_path = |i: usize| {
        let rest = &text[i..];
        let drive = rest.len() > 2
            && bytes[i].is_ascii_alphabetic()
            && bytes[i + 1] == b':'
            && matches!(bytes[i + 2], b'/' | b'\\');
        begins(i)
            && (drive
                || rest.starts_with("\\\\")
                || rest.starts_with("file://")
                || FOLDERS.iter().any(|f| rest.starts_with(f)))
    };
    let (mut out, mut from) = (String::new(), 0);
    let mut at = 0;
    while at < text.len() {
        if !text.is_char_boundary(at) || !is_path(at) {
            at += 1;
            continue;
        }
        let end = text[at..].find(['"', '\'', '\n', '\r', '<', '>', '|', '*', '?']);
        let end = end.map_or(text.len(), |n| at + n);
        let file = text[at..end].rsplit(['/', '\\']).next().unwrap_or("");
        out.push_str(&text[from..at]);
        out.push_str(file);
        (from, at) = (end, end.max(at + 1));
    }
    if from == 0 {
        return text.into();
    }
    out.push_str(&text[from..]);
    out.into()
}

/// A place that was found in the document.
struct Found {
    at: Vec<usize>,
    path: String,
    /// The list there is none of.
    list: Option<String>,
}

/// Puts what `file` has kept back into `doc`, which was read from it, where it still fits.
pub(super) fn restore(doc: &mut Interchange, file: &[u8]) {
    let Some(text) = element(file, NAME) else {
        return;
    };
    let Some(pack) = unpacked(text) else {
        doc.not_placed
            .push("all of it: damaged, too large or later".into());
        return;
    };
    let roots = Roots::of(doc);
    let places: Vec<Option<Found>> = pack.places.iter().map(|p| roots.find(p)).collect();
    let mut budget = LARGEST;
    let mut most_prims = MOST_PRIMS;
    // The effects with a recording of the 3D Camera Tracker.
    let mut tracks: Vec<Vec<usize>> = Vec::new();
    let mut prims: Vec<(Vec<usize>, Option<String>, usize, PrimTree)> = Vec::new();
    for Thing { at, set, add } in pack.things {
        let of = pack.places.get(at as usize).map_or("?", |place| &place.on);
        let place = places.get(at as usize).and_then(Option::as_ref);
        if let Some(Setting {
            name,
            value,
            deflated,
            mut instead,
        }) = set
        {
            let there = place.filter(|p| p.list.is_none());
            let value = there.and_then(|_| value_of(value, deflated, &places, &mut budget));
            let there = there.and_then(|p| prim_at(&mut doc.prims, &p.at));
            let known = instead.iter_mut().all(|(_, a)| refer(a, &places));
            let again = there
                .zip(value)
                .filter(|_| known)
                .is_some_and(|(there, value)| {
                    // (Its bytes, its references and its type are right.)
                    put_back(there, &name, value, &instead)
                });
            if !again {
                doc.not_placed.push(said(of, &name));
            } else if name.starts_with(MEASURED) {
                tracks.extend(place.map(|p| p.at.clone()));
            }
        }
        if let Some(Added { index, mut tree }) = add {
            let whole = is_sound(&tree, 0, &mut most_prims) && references(&mut tree, &places);
            fn tracks_in(t: &mut PrimTree) {
                from_small_file(&mut t.spec.attrs);
                t.children.iter_mut().for_each(tracks_in);
            }
            if whole {
                tracks_in(&mut tree);
            }
            match place.filter(|_| whole) {
                Some(p) => prims.push((p.at.clone(), p.list.clone(), index as usize, tree)),
                None => doc.not_placed.push(said(of, &tree.name)),
            }
        }
    }
    for at in tracks {
        if let Some(effect) = prim_at(&mut doc.prims, &at) {
            from_small_file(&mut effect.spec.attrs);
        }
    }
    // What is deep first, so that a prim that comes in between moves none of the others'
    // places; in one list in their order.
    prims.sort_by(|a, b| {
        let depth = b.0.len().cmp(&a.0.len());
        depth.then_with(|| (&a.0, &a.1, a.2).cmp(&(&b.0, &b.1, b.2)))
    });
    let mut prims = prims.into_iter().peekable();
    while let Some((at, list, index, tree)) = prims.next() {
        let mut added = vec![(index, tree)];
        while let Some((.., index, tree)) =
            prims.next_if(|(other, in_list, ..)| *other == at && *in_list == list)
        {
            added.push((index, tree));
        }
        let Some(mut there) = prim_at(&mut doc.prims, &at) else {
            continue;
        };
        if let Some(list) = list {
            let known = there.children.iter().position(|c| c.name == list);
            let i = known.unwrap_or_else(|| {
                there.children.push(super::container(&list, Vec::new()));
                there.children.len() - 1
            });
            there = &mut there.children[i];
        }
        put_among(&mut there.children, added);
    }
}

/// `what` of `on`, for the log: in a made-up file either may be endless.
fn said(on: &str, what: &str) -> String {
    let short = |s: &str| s.chars().take(80).collect::<String>();
    format!("{}: {}", short(on), short(what))
}

/// Puts `added`, in their order, among `children`: each where it was.
fn put_among(children: &mut Vec<PrimTree>, added: Vec<(usize, PrimTree)>) {
    let mut names: HashSet<String> = children.iter().map(|c| c.name.clone()).collect();
    let mut out = Vec::with_capacity(children.len() + added.len());
    let mut there = std::mem::take(children).into_iter();
    let mut n = 1;
    for (index, mut tree) in added {
        out.extend(there.by_ref().take(index.saturating_sub(out.len())));
        // (AE may have one of its name by now.)
        let name = tree.name.clone();
        while !names.insert(tree.name.clone()) {
            n += 1;
            tree.name = format!("{name}_{n}");
        }
        out.push(tree);
    }
    out.extend(there);
    *children = out;
}

impl Roots<'_> {
    fn find(&self, place: &Place) -> Option<Found> {
        let root = self.by_id.get(&place.on).filter(|r| r.is == place.is)?;
        let (mut at, mut path, mut tree) = (root.at.clone(), root.path.clone(), root.tree);
        let mut list = None;
        for (n, step) in place.way.iter().enumerate() {
            let i = match step {
                Step::List(name) => {
                    let known = tree.children.iter().position(|c| c.name == *name);
                    if known.is_none() && n + 1 == place.way.len() {
                        if !LISTS.contains(&name.as_str()) {
                            return None;
                        }
                        list = Some(name.clone());
                        break;
                    }
                    known?
                }
                // (A layer has a place of its own.)
                Step::Nth(..) if tree.name == "layers" => return None,
                Step::Nth(of_kind, n, of) => {
                    let same = tree.children.iter().enumerate();
                    let same = same.filter(|(_, c)| !is_list(c) && kind(c) == of_kind);
                    let same: Vec<usize> = same.map(|(i, _)| i).collect();
                    if same.len() != *of as usize {
                        return None;
                    }
                    *same.get(*n as usize)?
                }
            };
            tree = &tree.children[i];
            at.push(i);
            path = format!("{path}/{}", tree.name);
        }
        Some(Found { at, path, list })
    }
}

fn prim_at<'t>(prims: &'t mut [PrimTree], at: &[usize]) -> Option<&'t mut PrimTree> {
    let (first, rest) = at.split_first()?;
    let mut tree = prims.get_mut(*first)?;
    for i in rest {
        tree = tree.children.get_mut(*i)?;
    }
    Some(tree)
}

/// `value` with its references in the document, and its bytes as they were.
fn value_of(
    mut value: AttrSpec,
    deflated: bool,
    places: &[Option<Found>],
    budget: &mut u64,
) -> Option<AttrSpec> {
    if deflated {
        let Some(Value::Bytes(small)) = &value.value else {
            return None;
        };
        let bytes = inflate(small, *budget)?;
        *budget -= bytes.len() as u64;
        value.value = Some(Value::Bytes(Bytes::from(bytes)));
    }
    refer(&mut value, places).then_some(value)
}

/// Whether all references of `spec` are to something that is there; they are to that then.
fn refer(spec: &mut AttrSpec, places: &[Option<Found>]) -> bool {
    let keys = spec.keyframes.values_mut().map(|k| &mut k.value);
    spec.value.iter_mut().chain(keys).all(|v| {
        let (Value::PrimRef(p) | Value::AssetRef(p)) = v else {
            return true;
        };
        let n = p.as_str().strip_prefix(REFERENCE);
        let n = n.and_then(|n| n.parse::<usize>().ok());
        let found = n.and_then(|n| places.get(n)?.as_ref());
        let found = found.filter(|f| f.list.is_none());
        match found.and_then(|f| PrimPath::new(&f.path).ok()) {
            Some(there) => {
                *p = there;
                true
            }
            None => false,
        }
    })
}

fn references(tree: &mut PrimTree, places: &[Option<Found>]) -> bool {
    tree.spec.attrs.values_mut().all(|a| refer(a, places))
        && tree.children.iter_mut().all(|c| references(c, places))
}

/// Gives `there` its setting `name` again, if the file still has `instead` of it.
fn put_back(
    there: &mut PrimTree,
    name: &str,
    value: AttrSpec,
    instead: &[(String, AttrSpec)],
) -> bool {
    let attrs = &mut there.spec.attrs;
    let same = instead.iter().all(|(name, then)| {
        let now = attrs.get(name);
        now.is_some_and(|now| alike(now, then, &near))
    });
    // (A value there was none of: it was set in AE since.)
    let others = attrs.contains_key(name) && !instead.iter().any(|(n, _)| n == name);
    let ty = there.spec.prim_type.clone();
    let full = attrs.len() >= MOST_SETTINGS;
    if !same || others || full || !fits(ty.as_ref(), name, &value) {
        return false;
    }
    for (name, _) in instead {
        attrs.remove(name);
    }
    attrs.insert(name.into(), value);
    true
}

/// Adds what `ours`, at `path`, has and `back`, the same prim read from the file, has not.
fn compare(
    path: &str,
    ours: &PrimTree,
    back: &PrimTree,
    is_same: &dyn Fn(&Value, &Value) -> bool,
    out: &mut Vec<Kept>,
) {
    let ty = ours.spec.prim_type.as_ref().map_or("", PrimType::as_str);
    for (name, spec) in &ours.spec.attrs {
        let same = match back.spec.attrs.get(name) {
            Some(there) => alike(spec, there, is_same) || mean_the_same(ty, name, spec, there),
            None => is_default(ty, name, spec),
        };
        if !same && !is_said_otherwise(name, spec, back.spec.attrs.get(name)) {
            out.push(Kept {
                of: path.to_owned(),
                what: KeptWhat::Setting {
                    name: name.to_string(),
                    spec: Box::new(spec.clone()),
                    instead: Vec::new(),
                },
            });
        }
    }
    for (index, c) in ours.children.iter().enumerate() {
        // (AE's layer has its styles: `ae_styles`.)
        if c.name == bae_model::layer_styles::PRIM {
            continue;
        }
        let there = if is_list(c) {
            // (The layers of a comp have ids of their own.)
            if c.name == "layers" || c.children.is_empty() {
                continue;
            }
            back.children.iter().find(|t| t.name == c.name)
        } else {
            let same = |t: &&PrimTree| kind(t) == kind(c);
            let n = ours.children[..index].iter().filter(same).count();
            back.children.iter().filter(same).nth(n)
        };
        match there {
            Some(there) => compare(&format!("{path}/{}", c.name), c, there, is_same, out),
            None if is_list(c) => {
                for (index, tree) in c.children.iter().enumerate() {
                    let tree = Box::new(tree.clone());
                    out.push(Kept {
                        of: format!("{path}/{}", c.name),
                        what: KeptWhat::Prim { index, tree },
                    });
                }
            }
            None => out.push(Kept {
                of: path.to_owned(),
                what: KeptWhat::Prim {
                    index,
                    tree: Box::new(c.clone()),
                },
            }),
        }
    }
}

/// Whether two values are the same, but for what AE rounds off: the last digits of a number,
/// a color to a 255th, a time to a tick.
fn near(a: &Value, b: &Value) -> bool {
    fn numbers(v: &Value) -> Option<(&[f64], f64)> {
        Some(match v {
            Value::Float(v) => (std::slice::from_ref(v), 1e-6),
            Value::Vec2(v) => (v, 1e-6),
            Value::Vec3(v) => (v, 1e-6),
            Value::Color(v) => (v, 0.51 / 255.0),
            Value::FloatList(v) => (v, 1e-6),
            _ => return None,
        })
    }
    let close = |a: &[f64], b: &[f64], by: f64| {
        let near = |(a, b): (&f64, &f64)| (a - b).abs() <= by * a.abs().max(1.0);
        a.len() == b.len() && a.iter().zip(b).all(near)
    };
    match (a, b) {
        (Value::Time(a), Value::Time(b)) => (a.0 - b.0).abs() <= Time::FLICKS_PER_SECOND / 10_000,
        (Value::Int(a), Value::Float(b)) | (Value::Float(b), Value::Int(a)) => {
            close(&[*a as f64], &[*b], 1e-6)
        }
        (Value::FrameRate(a), Value::FrameRate(b)) => (a.as_f64() - b.as_f64()).abs() < 1e-3,
        (Value::Bezier(a), Value::Bezier(b)) => {
            let points =
                |a: &[[f64; 2]], b: &[[f64; 2]]| close(a.as_flattened(), b.as_flattened(), 1e-4);
            a.closed == b.closed
                && a.feather.len() == b.feather.len()
                && points(&a.vertices, &b.vertices)
                && points(&a.in_tangents, &b.in_tangents)
                && points(&a.out_tangents, &b.out_tangents)
        }
        // (AE keeps a text's runs, and its empty ones, in its own way.)
        (Value::TextDocument(_), Value::TextDocument(_)) => true,
        _ => match (numbers(a), numbers(b)) {
            (Some((a, by)), Some((b, _))) => close(a, b, by),
            _ => a == b,
        },
    }
}

/// Whether two are the same, their values by `is_same` ([`near`]).
fn alike(a: &AttrSpec, b: &AttrSpec, is_same: &dyn Fn(&Value, &Value) -> bool) -> bool {
    let values = match (&a.value, &b.value) {
        (Some(a), Some(b)) => is_same(a, b),
        // (An expression alone: the file has a value under it.)
        (None, Some(_)) if a.expression.is_some() => true,
        (a, b) => a.is_none() && b.is_none(),
    };
    values
        && a.expression == b.expression
        && a.keyframes.len() == b.keyframes.len()
        && (a.keyframes.iter().zip(&b.keyframes)).all(|((t, a), (u, b))| {
            near(&Value::Time(*t), &Value::Time(*u)) && is_same(&a.value, &b.value)
        })
}

/// Whether a prim of the type `ty` can have the setting `name` with this value.
fn fits(ty: Option<&PrimType>, name: &str, spec: &AttrSpec) -> bool {
    use bae_model::schema::{check_value, is_animatable};
    let keys = spec.keyframes.values().map(|k| &k.value);
    let right = |v: &Value| check_value(&PrimPath::root(), ty, name, v).is_ok();
    is_name(name)
        && spec.value.iter().chain(keys).all(right)
        && (spec.keyframes.is_empty() || is_animatable(ty, name))
}

/// Whether an attribute can be called so.
fn is_name(name: &str) -> bool {
    let letter = |c: char| c.is_alphanumeric() || matches!(c, '_' | '-' | ':');
    // (AE's property with its Constrain Proportions off.)
    let name = name.strip_suffix(super::UNLINKED).unwrap_or(name);
    !name.is_empty()
        && name.len() <= 256
        && name.chars().all(letter)
        && !name.starts_with(':')
        && !name.ends_with(':')
}

/// Whether `tree` can be a prim of a project: only of BAE's own types, with names and values
/// as they have them, and not without end. `most`: how many more prims there may be.
fn is_sound(tree: &PrimTree, depth: usize, most: &mut usize) -> bool {
    let ty = tree.spec.prim_type.as_ref();
    let mut names = HashSet::new();
    let Some(left) = most.checked_sub(1) else {
        return false;
    };
    *most = left;
    depth < DEEPEST
        && tree.spec.attrs.len() <= MOST_SETTINGS
        && ty.is_none_or(PrimType::is_builtin)
        && tree.spec.references.is_empty()
        && bae_model::validate_name(&tree.name).is_ok()
        && tree.spec.attrs.iter().all(|(name, a)| fits(ty, name, a))
        && (tree.children.iter())
            .all(|c| names.insert(c.name.as_str()) && is_sound(c, depth + 1, most))
}
