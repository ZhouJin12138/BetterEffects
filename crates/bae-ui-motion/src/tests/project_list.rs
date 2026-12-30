//! The list of the Project panel: its order, and the box that selects.

use super::project_columns::{drawn, drawn_in, texts};
use super::*;
use egui::Modifiers;

fn folders(names: impl IntoIterator<Item = String>) -> Harness {
    let mut h = Harness::new();
    for name in names {
        h.run("folder.create", json!({ "name": name }));
    }
    h
}

fn name_of(h: &Harness, item: &PrimPath) -> String {
    bae_motion::query::display_name_of(&h.stage, item)
}

/// What the list shows, from the top.
fn shown(h: &Harness, panel: &ProjectPanel) -> Vec<String> {
    let items = panel.shown_items(&h.stage, None);
    items.iter().map(|item| name_of(h, item)).collect()
}

/// What is selected, in the order it was.
fn selected(h: &Harness) -> Vec<String> {
    let items = h.session().lock().selected_items.clone();
    items.iter().map(|item| name_of(h, item)).collect()
}

fn button(pos: Pos2, pressed: bool, modifiers: Modifiers) -> Vec<Event> {
    let press = Event::PointerButton {
        pos,
        button: PointerButton::Primary,
        pressed,
        modifiers,
    };
    vec![
        Event::ModifiersChanged(modifiers),
        Event::PointerMoved(pos),
        press,
    ]
}

fn click(h: &Harness, panel: &mut ProjectPanel, at: Pos2) {
    drawn(h, panel, vec![Event::PointerMoved(at)]);
    drawn(h, panel, button(at, true, Modifiers::NONE));
    drawn(h, panel, button(at, false, Modifiers::NONE));
    drawn(h, panel, Vec::new());
}

/// Presses at `from` and goes to `to`; the button is still down.
fn pull(h: &Harness, panel: &mut ProjectPanel, from: Pos2, to: Pos2, mods: Modifiers) {
    drawn(h, panel, vec![Event::PointerMoved(from)]);
    drawn(h, panel, button(from, true, mods));
    for part in [0.3, 0.6, 1.0] {
        let at = Event::PointerMoved(from.lerp(to, part));
        drawn(h, panel, vec![Event::ModifiersChanged(mods), at]);
    }
}

/// [`pull`], and lets go.
fn drag(h: &Harness, panel: &mut ProjectPanel, from: Pos2, to: Pos2, mods: Modifiers) {
    pull(h, panel, from, to, mods);
    drawn(h, panel, button(to, false, mods));
    drawn(h, panel, vec![Event::ModifiersChanged(Modifiers::NONE)]);
}

/// Where the text `text` is.
fn place(shapes: &[egui::epaint::ClippedShape], text: &str) -> Rect {
    let found = texts(shapes, text);
    let whole = found.iter().find(|(t, ..)| t == text);
    whole.unwrap_or_else(|| panic!("no {text} in {found:?}")).1
}

/// A click on a column's title sorts by it, another one the other way round; what is the same
/// there goes by its kind and its name; each column keeps its way (AE 26.2.1).
#[test]
fn a_click_on_a_columns_title_sorts_the_list() {
    let mut h = Harness::new();
    for (name, fps) in [
        ("Shot 10", 24.0),
        ("Shot 2", 30.0),
        ("shot 1", 12.0),
        ("b", 24.0),
    ] {
        let comp = json!({"name": name, "width": 640, "height": 360, "fps": fps});
        h.run("comp.create", comp);
    }
    h.run("folder.create", json!({"name": "Zoo"}));
    let mut panel = ProjectPanel::default();
    drawn(&h, &mut panel, Vec::new());
    let shapes = drawn(&h, &mut panel, Vec::new());
    let by_name = ["b", "shot 1", "Shot 2", "Shot 10", "Zoo"];
    assert_eq!(shown(&h, &panel), by_name);

    let turned: Vec<&str> = by_name.into_iter().rev().collect();
    let by_rate = ["Zoo", "shot 1", "b", "Shot 10", "Shot 2"];
    let by_rate_down: Vec<&str> = by_rate.into_iter().rev().collect();
    for (title, order) in [
        ("Name", &turned[..]),
        ("Name", &by_name),
        ("Name", &turned),
        ("Frame Rate", &by_rate),
        ("Frame Rate", &by_rate_down),
        ("Name", &turned),
        ("Frame Rate", &by_rate_down),
    ] {
        click(&h, &mut panel, place(&shapes, title).center());
        assert_eq!(shown(&h, &panel), order, "{title}");
    }

    // The workspace has it, and it shows in the list at once.
    let sort = panel.save_state().unwrap()["sort"].clone();
    let sort: crate::project_order::Order = serde_json::from_value(sort).unwrap();
    assert!(sort.by == "Frame Rate" && sort.is_descending());
    let item = panel.shown_items(&h.stage, None)[4].clone();
    let name = json!({"type": "string", "value": "Later"});
    h.run(
        "attr.set",
        json!({"path": item, "attr": "name", "value": name}),
    );
    click(&h, &mut panel, place(&shapes, "Name").center());
    click(&h, &mut panel, place(&shapes, "Name").center());
    let renamed = ["b", "Later", "shot 1", "Shot 2", "Shot 10"];
    assert_eq!(shown(&h, &panel), renamed);
}

/// A drag by an item's name takes the item; one from a column beside it or from below the list
/// draws a box, which selects the items whose name it touches (AE 26.2.1).
#[test]
fn a_box_selects_the_items_it_touches() {
    let h = folders((1..=12).map(|i| format!("p{i}")));
    let mut panel = ProjectPanel::default();
    drawn(&h, &mut panel, Vec::new());
    let shapes = drawn(&h, &mut panel, Vec::new());
    let name = |i: usize| place(&shapes, &format!("p{i}")).center();
    let kind = place(&shapes, "Type").center().x;
    let beside = |i: usize| pos2(kind, name(i).y);
    let below = |x: f32| pos2(x, name(12).y + 60.0);
    let far = |i: usize| pos2(660.0, name(i).y);
    let p = |of: &[usize]| -> Vec<String> { of.iter().map(|i| format!("p{i}")).collect() };
    let is_dragged = || egui::DragAndDrop::has_any_payload(&h.ctx);
    let none = Modifiers::NONE;

    pull(&h, &mut panel, name(3), name(6), none);
    assert!(is_dragged() && selected(&h) == p(&[3]));
    drawn(&h, &mut panel, button(name(6), false, none));

    // As it grows, and as it gets smaller again.
    pull(&h, &mut panel, beside(3), name(6), none);
    assert!(!is_dragged());
    assert_eq!(selected(&h), p(&[3, 4, 5, 6]));
    drawn(&h, &mut panel, vec![Event::PointerMoved(name(4))]);
    drawn(&h, &mut panel, button(name(4), false, none));
    assert_eq!(selected(&h), p(&[3, 4]));
    // (It is over.)
    drawn(&h, &mut panel, vec![Event::PointerMoved(name(9))]);
    assert_eq!(selected(&h), p(&[3, 4]));

    for (from, to, mods, all) in [
        (below(60.0), name(10), none, p(&[10, 11, 12])),
        // Beside the names it touches nothing.
        (beside(3), beside(6), none, p(&[])),
        (far(2), name(1), none, p(&[1, 2])),
        // More of them; in or out.
        (beside(2), name(4), Modifiers::SHIFT, p(&[1, 2, 3, 4])),
        (beside(3), name(6), Modifiers::COMMAND, p(&[1, 2, 5, 6])),
        (beside(8), beside(9), Modifiers::SHIFT, p(&[1, 2, 5, 6])),
        (below(60.0), below(90.0), none, p(&[])),
    ] {
        drag(&h, &mut panel, from, to, mods);
        assert_eq!(selected(&h), all, "{from:?} {to:?} {mods:?}");
    }

    // As they are listed, from the top, wherever the box began.
    click(&h, &mut panel, place(&shapes, "Name").center());
    drag(&h, &mut panel, beside(3), name(1), none);
    assert_eq!(selected(&h), p(&[12, 11, 10]));
    // A click in a column takes the row, one right of them all is one on nothing.
    click(&h, &mut panel, beside(2));
    assert_eq!(selected(&h), p(&[11]));
    let at = pos2(1390.0, name(4).y);
    drawn_in(&h, &mut panel, 1400.0, vec![Event::PointerMoved(at)]);
    for pressed in [true, false] {
        assert_eq!(selected(&h), p(&[11]));
        let events = button(at, pressed, Modifiers::NONE);
        drawn_in(&h, &mut panel, 1400.0, events);
    }
    assert_eq!(selected(&h), p(&[]));
}

/// Held below the list, the box goes on through what was not to be seen; with 5000 items it
/// does not hold the window.
#[test]
fn a_box_scrolls_through_a_long_list() {
    let h = folders((1..=5000).map(|i| format!("p{i}")));
    let mut panel = ProjectPanel::default();
    let started = std::time::Instant::now();
    drawn(&h, &mut panel, Vec::new());
    let first = started.elapsed();
    let shapes = drawn(&h, &mut panel, Vec::new());
    let kind = place(&shapes, "Type").center().x;
    let from = pos2(kind, place(&shapes, "p3").center().y);
    let mut most = std::time::Duration::ZERO;
    let mut frame = |panel: &mut ProjectPanel, events: Vec<Event>| {
        let started = std::time::Instant::now();
        drawn(&h, panel, events);
        most = most.max(started.elapsed());
    };
    pull(&h, &mut panel, from, pos2(60.0, 895.0), Modifiers::NONE);
    let before = selected(&h).len();
    for _ in 0..200 {
        frame(&mut panel, Vec::new());
    }
    let after = selected(&h);
    assert!(after.len() > before + 100, "{before}, then {}", after.len());
    assert_eq!(after[..2], ["p3", "p4"]);
    // Up again, all the way.
    for _ in 0..400 {
        frame(&mut panel, vec![Event::PointerMoved(pos2(60.0, 20.0))]);
    }
    assert_eq!(selected(&h), ["p1", "p2", "p3"]);
    let header = place(&shapes, "Name").center();
    drawn(
        &h,
        &mut panel,
        button(pos2(60.0, 20.0), false, Modifiers::NONE),
    );
    for events in [
        vec![Event::PointerMoved(header)],
        button(header, true, Modifiers::NONE),
        button(header, false, Modifiers::NONE),
        Vec::new(),
    ] {
        frame(&mut panel, events);
    }
    assert_eq!(shown(&h, &panel)[0], "p5000");
    println!("5000 items: the first frame {first:?}, the slowest of the others {most:?}");
}
