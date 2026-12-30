//! Not for the repository: what BAE has of its own in the files After Effects saved (`BAE_FROM_AE`: the folder).
#![allow(warnings, clippy::all, clippy::pedantic)]
use bae_interop_ae::aep;
use bae_model::PrimTree;

fn names(t: &PrimTree) -> String {
    let name = t.spec.attrs.get("name").and_then(|a| a.value.as_ref());
    name.and_then(|v| v.as_str()).unwrap_or(&t.name).to_owned()
}

fn more(path: &str, with: &PrimTree, without: Option<&PrimTree>) {
    let at = format!("{path}/{}", names(with));
    let Some(without) = without else {
        println!("    + {at} ({} settings, {} in it)", with.spec.attrs.len(), with.children.len());
        return;
    };
    for (name, spec) in &with.spec.attrs {
        if without.spec.attrs.get(name) != Some(spec) {
            let v: String = format!("{:?}", spec.value).chars().take(70).collect();
            println!("    {at}: {name} = {v}");
        }
    }
    let mut rest = without.children.iter().peekable();
    for c in &with.children {
        more(&at, c, rest.next_if(|t| t.name == c.name));
    }
}

#[test]
fn what_is_in_them() {
    let Some(dir) = std::env::var_os("BAE_FROM_AE") else { return };
    let mut files: Vec<_> = std::fs::read_dir(dir).unwrap().map(|f| f.unwrap().path()).collect();
    files.sort();
    for file in files.iter().filter(|f| f.extension().is_some_and(|e| e == "aep")) {
        let bytes = std::fs::read(file).unwrap();
        println!("== {} ({} bytes, kept: {})", file.file_name().unwrap().display(), bytes.len(), aep::has_kept(&bytes));
        let with = aep::read_aep(&bytes, "x.aep").unwrap();
        let without = aep::read_aep(&aep::without_kept(bytes), "x.aep").unwrap();
        for (a, b) in with.prims.iter().zip(&without.prims) {
            more("", a, Some(b));
        }
        for n in &with.not_placed {
            println!("    left out: {n}");
        }
    }
}
