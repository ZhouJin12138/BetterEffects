//! Not for the repository: how much memory the largest things that are still read take (Linux).
#![cfg(target_os = "linux")]
#![allow(warnings, clippy::all, clippy::pedantic)]
use bae_interop_ae::aep;
use std::io::Write;

fn status(what: &str) -> u64 {
    let s = std::fs::read_to_string("/proc/self/status").unwrap();
    let l = s.lines().find(|l| l.starts_with(what)).unwrap();
    l.split_whitespace().nth(1).unwrap().parse::<u64>().unwrap() / 1024
}

#[test]
fn peak() {
    let mut bare = Vec::new();
    std::io::Read::read_to_end(&mut flate2::read::GzDecoder::new(&include_bytes!("aep/proxies.aep.gz")[..]), &mut bare).unwrap();
    let bare = aep::without_kept(bare);
    let many = |one: &str, n: usize| vec![one; n].join(",");
    let v = r#"{"version":1,"places":[],"things":["#;
    let numbers = many("0", 200_000 * 20);
    let attrs: Vec<String> = (0..340_000).map(|i| format!("\"vr:a{i}\":{{\"value\":{{\"type\":\"int\",\"value\":1}}}}")).collect();
    let spaces = " ".repeat((127 << 20) - 100);
    let cases = [
        ("nothing", format!("{v}]}}")),
        ("127 MB of spaces", format!("{v}{spaces}]}}")),
        ("one text of 127 MB", format!("{v}{{\"at\":0,\"set\":{{\"name\":\"{}\",\"value\":{{}}}}}}]}}", "x".repeat((127 << 20) - 200))),
        ("200000 things", format!("{v}{}]}}", many("{\"at\":0}", 200_000))),
        ("200000 places", format!("{{\"version\":1,\"things\":[],\"places\":[{}]}}", many("{\"on\":\"\"}", 200_000))),
        ("20 ways of 200000", format!("{{\"version\":1,\"things\":[],\"places\":[{}]}}", many(&format!("{{\"on\":\"\",\"way\":[{}]}}", many("\"\"", 199_000)), 20))),
        ("a million prims", format!("{v}{{\"at\":0,\"add\":{{\"index\":0,\"tree\":{{\"name\":\"a\",\"children\":[{}]}}}}}}]}}", many("{\"name\":\"a\"}", 1_040_000))),
        ("4 million numbers", format!("{v}{{\"at\":0,\"set\":{{\"name\":\"a\",\"value\":{{\"value\":{{\"type\":\"float_list\",\"value\":[{numbers}]}}}}}}}}]}}")),
        ("4 million numbers, the type last", format!("{v}{{\"at\":0,\"set\":{{\"name\":\"a\",\"value\":{{\"value\":{{\"value\":[{numbers}],\"type\":\"float_list\"}}}}}}}}]}}")),
        ("340000 settings in a prim", format!("{v}{{\"at\":0,\"add\":{{\"index\":0,\"tree\":{{\"name\":\"a\",\"attrs\":{{{}}}}}}}}}]}}", attrs.join(","))),
        ("instead, 5 of 100000", format!("{v}{}]}}", many(&format!("{{\"at\":0,\"set\":{{\"name\":\"a\",\"value\":{{}},\"instead\":[{}]}}}}", many("[\"a\",{\"value\":{\"type\":\"int\",\"value\":1}}]", 100_000)), 5))),
    ];
    for (what, json) in cases {
        let size = json.len() >> 20;
        let mut out = flate2::write::ZlibEncoder::new(Vec::new(), flate2::Compression::new(6));
        out.write_all(json.as_bytes()).unwrap();
        drop(json);
        let text = bae_model::base64_bytes::encode(&out.finish().unwrap());
        let xmp = format!("<x:xmpmeta xmlns:x=\"adobe:ns:meta/\"><rdf:RDF><rdf:Description xmlns:bae=\"http://ns.bae/aep/1.0/\"><bae:kept>{text}</bae:kept></rdf:Description></rdf:RDF></x:xmpmeta>");
        let file = [&bare[..], xmp.as_bytes()].concat();
        drop((text, xmp));
        std::fs::write("/proc/self/clear_refs", "5").unwrap();
        let (before, begun) = (status("VmRSS"), std::time::Instant::now());
        let doc = aep::read_aep(&file, "x.aep").unwrap();
        println!("PEAK {what}: {size} MB of JSON, file {} KB, {} MB more at most, {} ms, left out {} ({})", file.len() >> 10, status("VmHWM").saturating_sub(before), begun.elapsed().as_millis(), doc.not_placed.len(), doc.not_placed.first().map_or("", |s| &s[..s.len().min(40)]));
    }
}
