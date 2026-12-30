//! A camera track in a file that is to stay small (`camera_points::for_small_file`).

use bae_anim::camera_points::{
    LINK, Link, SOLUTION, Sample, Samples, check, for_small_file, from_small_file, measured_attr,
};
use bae_model::{AttrMap, AttrSpec, Value};

/// Numbers that look measured, the same ones each time.
struct Noise(u64);
impl Noise {
    /// Between -1 and 1.
    fn next(&mut self) -> f32 {
        self.0 = self.0.wrapping_mul(6364136223846793005).wrapping_add(1);
        ((self.0 >> 33) as f32 / (1u64 << 31) as f32) * 2.0 - 1.0
    }
}

/// `frames` of a camera that pans: 1200 points in each, some lost and others found.
fn measured(frames: u32) -> Vec<Vec<Sample>> {
    let mut noise = Noise(7);
    let points: Vec<[f32; 3]> = (0..1200 + frames * 6)
        .map(|_| {
            let [x, y, near] = [noise.next(), noise.next(), noise.next()];
            [x * 960.0, y * 540.0, 1.5 + near]
        })
        .collect();
    let frame = |f: u32| {
        let shown = f * 6..f * 6 + 1200;
        let mut noise = Noise(u64::from(f) + 99);
        let sample = |id: u32| {
            let [x, y, near] = points[id as usize];
            let t = f as f32;
            // How far, not quite evenly, and to a tenth of a pixel or so.
            let way = 1.7 * t + 20.0 * (t / 37.0).sin();
            let off = [noise.next() * 0.12, noise.next() * 0.12];
            Sample {
                id,
                pixel: [x + way * near + off[0], y + 0.3 * way * near + off[1]],
            }
        };
        shown.map(sample).collect()
    };
    (0..frames).map(frame).collect()
}

#[test]
fn a_track_takes_a_fraction_of_the_room() {
    const FRAMES: u32 = 150;
    let frames = measured(FRAMES);
    let packed = Samples::new(frames.iter().map(Vec::as_slice)).pack();
    let solution = b"{\"frames\": []}".to_vec();
    let link = Link {
        solution: check(&solution),
        measured: Some(check(&packed)),
        first: 0,
        steps: vec![[1, i64::from(FRAMES) - 1]],
        start: 0,
        stretch: 100.0,
        removed: Vec::new(),
    };
    let mut attrs = AttrMap::new();
    let bytes = |b: &[u8]| AttrSpec::with_value(Value::Bytes(b.to_vec().into()));
    attrs.insert(SOLUTION.into(), bytes(&solution));
    attrs.insert(LINK.into(), AttrSpec::with_value(link.value()));
    attrs.insert(measured_attr(&check(&packed)).into(), bytes(&packed));
    for_small_file(&mut attrs);

    // The link names the positions there are now, and all else of it is the same.
    let now = Link::read(attrs[LINK].value.as_ref()).unwrap();
    let id = now.measured.clone().unwrap();
    assert_eq!(attrs.len(), 3);
    let Some(Value::Bytes(small)) = &attrs[&*measured_attr(&id)].value else {
        panic!("no positions")
    };
    assert_eq!(check(small), id);
    let measured = link.measured.clone();
    assert_eq!(Link { measured, ..now }, link);

    let (was, is) = (packed.len(), small.len());
    let minute = |bytes: usize| bytes as f64 * 1500.0 / f64::from(FRAMES) / 1e6;
    println!(
        "a minute of 1200 points at 25 frames a second: {:.1} MB, in steps {:.1} MB",
        minute(was),
        minute(is)
    );
    assert!(is * 3 < was, "{was} to {is}");

    let back = Samples::unpack(small).unwrap();
    assert_eq!(back.frames(), frames.len());
    for (i, frame) in frames.iter().enumerate() {
        for (a, b) in frame.iter().zip(back.frame(i)) {
            let far = (0..2).map(|k| (a.pixel[k] - b.pixel[k]).abs());
            assert!(a.id == b.id && far.fold(0.0, f32::max) <= 1.0 / 32.0);
        }
    }
    // Once is enough.
    let once = attrs.clone();
    for_small_file(&mut attrs);
    assert_eq!(attrs, once);

    // Back in the project it is as every version of BAE reads it.
    from_small_file(&mut attrs);
    let link = Link::read(attrs[LINK].value.as_ref()).unwrap();
    let id = link.measured.unwrap();
    let Some(Value::Bytes(packed)) = &attrs[&*measured_attr(&id)].value else {
        panic!("no positions")
    };
    assert_eq!((attrs.len(), check(packed)), (3, id));
    assert_eq!(Samples::unpack(packed).unwrap(), back);
    assert_eq!(packed[..], back.pack()[..]);
    // Saved once more it is the same file.
    for_small_file(&mut attrs);
    assert_eq!(attrs, once);

    // A damaged one is none.
    let small = small_of(&once);
    for cut in [1, small.len() / 2, small.len() - 5] {
        assert_eq!(Samples::unpack(&small[..cut]), None);
    }
}

fn small_of(attrs: &AttrMap) -> Vec<u8> {
    let link = Link::read(attrs[LINK].value.as_ref()).unwrap();
    match &attrs[&*measured_attr(&link.measured.unwrap())].value {
        Some(Value::Bytes(small)) => small.to_vec(),
        _ => panic!("no positions"),
    }
}
