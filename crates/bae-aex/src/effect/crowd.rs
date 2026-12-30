//! How many processes of plug-ins there may be, and which one goes when there is one too many.
//!
//! Every effect draws in a process of its own, which stays for its next frame. Nothing counted
//! them: a project with hundreds of plug-ins had hundreds of processes, 130 MB each at 1080p
//! and 200 at 4K, and a computer with 16 GB stood still (two BAEs, 648 of them). An ordinary
//! project does not come to the limit, and nothing changes for it.

use std::sync::atomic::{AtomicU64, Ordering};
use std::time::{Duration, Instant};

use super::{Plugin, State, plugins_open};

/// So many stay whatever they hold, while the computer has memory left.
const FEW: usize = 40;
/// One for so much of the computer's memory, and at most so many.
const EACH: u64 = 256 << 20;
const MOST: usize = 200;
/// A computer that has this part of its memory free needs none of theirs back.
const PLENTY: u64 = 6;
/// Without any memory left those nobody uses go however few there are, but for so many.
const FEWEST: usize = 8;
/// Environment variable with how many processes there may be, for measurements and tests.
pub const PROCESSES_ENV: &str = "BAE_AEX_PROCESSES";

/// How many processes there may be, and what all of them may hold.
#[derive(Clone, Copy, Debug, PartialEq)]
struct Limit {
    few: usize,
    count: usize,
    bytes: u64,
}

/// What there is of them, and how much memory is free.
#[derive(Clone, Copy, Debug, Default, PartialEq)]
struct There {
    count: usize,
    bytes: u64,
    free: Option<u64>,
    /// The computer has none left ([`is_short`]).
    short: bool,
}

/// Why one has to go.
#[derive(Clone, Copy, Debug, PartialEq)]
enum Over {
    /// There are too many.
    Count,
    /// They hold too much.
    Bytes,
    /// The computer has no memory left.
    Short,
}

impl Limit {
    fn of(total: Option<u64>) -> Limit {
        let total = total.unwrap_or(8 << 30);
        Limit {
            few: FEW,
            count: ((total / EACH) as usize).clamp(FEW, MOST),
            bytes: total / 3,
        }
    }

    fn now() -> Limit {
        static NOW: std::sync::OnceLock<Limit> = std::sync::OnceLock::new();
        *NOW.get_or_init(|| {
            let limit = Limit::of(bae_platform::memory::total_bytes());
            let set = std::env::var(PROCESSES_ENV).ok();
            match set.and_then(|n| n.parse::<usize>().ok()).filter(|n| *n > 0) {
                Some(count) => Limit {
                    few: count,
                    count,
                    ..limit
                },
                None => limit,
            }
        })
    }

    /// Whether one of those `there` has to go, with `total` memory in the computer.
    fn over(self, there: There, total: u64) -> Option<Over> {
        let free = there.free.unwrap_or(u64::MAX);
        if there.count > self.count {
            Some(Over::Count)
        } else if there.count > self.few && there.bytes > self.bytes && free < total / PLENTY {
            Some(Over::Bytes)
        } else {
            (there.count > FEWEST && there.short).then_some(Over::Short)
        }
    }
}

/// What it takes until a plug-in draws again once its process is gone: its start, and what its
/// first frame takes more than the next ones (Sapphire half a second, a plug-in with particles
/// all the frames before). Looked at each time it starts.
#[derive(Debug, Default)]
pub(super) struct Again {
    start: Duration,
    /// The calls of the first frame (what it covers, and the frame), and of the next one.
    first: Duration,
    next: Duration,
    calls: u8,
    /// The most that was so far.
    most: Duration,
}

impl Again {
    const FRAME: u8 = 2;

    /// It started, which took so long.
    pub(super) fn started(&mut self, took: Duration) {
        // (Only once the next frame said what a frame takes.)
        let known = self.calls == 2 * Self::FRAME;
        *self = Again {
            start: took,
            most: if known { self.cost() } else { self.most },
            ..Default::default()
        };
    }

    /// It answered.
    pub(super) fn called(&mut self, took: Duration) {
        match self.calls {
            n if n < Self::FRAME => self.first += took,
            n if n < 2 * Self::FRAME => self.next += took,
            _ => return,
        }
        self.calls += 1;
    }

    /// It drew the frame it is warmed up with.
    pub(super) fn warmed_up(&mut self, took: Duration) {
        (self.first, self.calls) = (took, Self::FRAME);
    }

    fn cost(&self) -> Duration {
        (self.start + self.first.saturating_sub(self.next)).max(self.most)
    }
}

/// A process that may go.
#[derive(Clone, Copy, Debug)]
struct Candidate {
    /// How long ago it was used last.
    since: Duration,
    /// How long after that it is used again, for one that is used over and over.
    next: Option<Duration>,
    /// [`Again::cost`].
    again: Duration,
    bytes: u64,
}

impl Candidate {
    /// What it is worth to keep it: what its next start takes, by how long that is off. One that
    /// was not used for long will not be for as long; one that every frame uses is used again
    /// once all the others were, so of those the one that has just drawn goes: going by age each
    /// of them would be started in each frame. `bytes`: by what it holds, too.
    fn worth(&self, bytes: bool) -> f64 {
        let off = match self.next {
            Some(next) => next.saturating_sub(self.since),
            None => self.since,
        };
        let worth = self.again.as_secs_f64().max(0.02) / off.as_secs_f64().max(0.01);
        match bytes {
            true => worth / (self.bytes.max(16 << 20) as f64),
            false => worth,
        }
    }

    /// Which goes first: one that nothing uses at the moment before those that are used over and
    /// over (the frames that play, the value the user drags), then the one that is worth less.
    fn goes_before(&self, other: &Candidate, bytes: bool) -> std::cmp::Ordering {
        let used = |c: &Candidate| c.next.is_some();
        let worth = self.worth(bytes).total_cmp(&other.worth(bytes));
        used(self).cmp(&used(other)).then(worth)
    }
}

/// How often what the GPU was given is done with: it may read a frame of a plug-in's until then.
static DONE: AtomicU64 = AtomicU64::new(0);

/// All that the GPU was given so far is done.
pub(super) fn gpu_is_done() {
    DONE.fetch_add(1, Ordering::Release);
}

/// The processes that were told to end and are still there. No more are than [`AT_ONCE`] when
/// another one starts.
static ENDING: AtomicU64 = AtomicU64::new(0);
const AT_ONCE: u64 = 4;

impl State {
    fn candidate(&self, now: Instant, bytes: u64) -> Option<Candidate> {
        let since = now.saturating_duration_since(self.used?);
        // A frame uses it twice, all effects one after another each time: to hear what it
        // covers, and to draw. So the next time is as far off as the one before last was.
        let [last, before, ..] = self.gaps;
        let next = if before.is_zero() { last } else { before };
        // (What asked for idle time goes on by itself.)
        let may = self.runner.is_some() && !self.idle;
        may.then(|| Candidate {
            since,
            next: Some(next).filter(|_| self.in_use(now)),
            again: self.again.cost(),
            bytes,
        })
    }
}

/// What the plug-in's own process holds, if it has one.
fn held(p: &Plugin) -> Option<u64> {
    match p.process.load(Ordering::Relaxed) {
        0 => None,
        pid => bae_platform::process::memory_of_pid(pid),
    }
}

/// The processes there are, one an effect, but for those that end. (Those that render frames
/// ahead are no more than their share of the memory allows, an eighth of it. A window a plug-in
/// opened for the user has a process of its own, which is none of these: it never goes.)
fn there(plugins: &[std::sync::Arc<Plugin>]) -> There {
    let all: Vec<u64> = plugins.iter().filter_map(|p| held(p)).collect();
    There {
        count: all.len(),
        bytes: all.iter().sum(),
        free: bae_platform::memory::available_bytes(),
        short: is_short(),
    }
}

/// Whether the computer has no memory left: less than 1 GB, or macOS says that it is short. What
/// is free does not tell that on a Mac: the code of all that runs counts as files, which could go.
fn is_short() -> bool {
    use bae_platform::memory::{Pressure, available_bytes, pressure};
    pressure(available_bytes(), 2 << 30) != Pressure::Normal
}

/// Whether there may be another process that no frame waits for.
pub(super) fn has_room() -> bool {
    let limit = Limit::now();
    let there = there(&plugins_open());
    let more = There {
        count: there.count + 1,
        ..there
    };
    limit.over(more, total()).is_none()
}

fn total() -> u64 {
    bae_platform::memory::total_bytes().unwrap_or(8 << 30)
}

/// `starts` needs a process: others go for it, as many as there are too many. They end by
/// themselves, and are started again when their effects are next asked for.
pub(super) fn make_way(starts: &Plugin) {
    let plugins = plugins_open();
    let there = there(&plugins);
    let (limit, total) = (Limit::now(), total());
    let mean = there.bytes / there.count.max(1) as u64;
    let mut there = There {
        count: there.count + 1,
        bytes: there.bytes + mean,
        ..there
    };
    let mut gone = 0;
    while let Some(over) = limit.over(there, total) {
        let bytes = match over {
            // (Those of the frame would only be started again, over and over, and a computer with
            // little memory be the slowest.)
            Over::Short => let_go_unused(&plugins, over),
            Over::Count | Over::Bytes => let_go(&plugins, starts, over),
        };
        let Some(bytes) = bytes else {
            break;
        };
        gone += 1;
        there.count -= 1;
        there.bytes = there.bytes.saturating_sub(bytes);
        there.free = there.free.map(|free| free + bytes);
    }
    if gone > 0 {
        tracing::debug!(
            "{}: {gone} of {} plug-in processes go for it",
            starts.name,
            there.count + gone
        );
    }
    // (Setting a plug-in down takes some of them two seconds. They are not waited for, but
    // while many are at it.)
    let latest = Instant::now() + Duration::from_secs(3);
    while ENDING.load(Ordering::Acquire) > AT_ONCE && Instant::now() < latest {
        std::thread::sleep(Duration::from_millis(5));
    }
}

/// Some go if there are too many by now: other programs need the memory.
pub(super) fn shrink() {
    let plugins = plugins_open();
    let (limit, total) = (Limit::now(), total());
    let mut there = there(&plugins);
    // (Not those that a frame uses now: it would start them again at once.)
    while let Some(over) = limit.over(there, total)
        && let Some(bytes) = let_go_unused(&plugins, over)
    {
        there.count -= 1;
        there.bytes = there.bytes.saturating_sub(bytes);
        there.free = there.free.map(|free| free + bytes);
    }
}

fn let_go(plugins: &[std::sync::Arc<Plugin>], starts: &Plugin, over: Over) -> Option<u64> {
    choose(plugins, over, |p, _| !std::ptr::eq(p, starts))
}

fn let_go_unused(plugins: &[std::sync::Arc<Plugin>], over: Over) -> Option<u64> {
    let idle = match over {
        // (Who edits stops for a moment now and then.)
        Over::Short => super::OWN_IDLE_CROWDED,
        Over::Count | Over::Bytes => super::OWN_IDLE_NEEDED,
    };
    choose(plugins, over, |_, c| c.next.is_none() && c.since >= idle)
}

/// The process that is worth least of those that `may` go is told to end: what it held.
fn choose(
    plugins: &[std::sync::Arc<Plugin>],
    over: Over,
    may: impl Fn(&Plugin, &Candidate) -> bool,
) -> Option<u64> {
    let now = Instant::now();
    let candidate = |p: &Plugin| {
        // (One that draws or answers has its lock.)
        let state = p.state.try_lock()?;
        let candidate = state.candidate(now, held(p)?);
        candidate.filter(|c| may(p, c))
    };
    let by_bytes = over != Over::Count;
    let mut all: Vec<(Candidate, usize)> = (plugins.iter().enumerate())
        .filter_map(|(i, p)| Some((candidate(p)?, i)))
        .collect();
    all.sort_by(|a, b| a.0.goes_before(&b.0, by_bytes));
    // (Between that and now another frame may have taken it.)
    all.into_iter().find_map(|(_, i)| plugins[i].end_own())
}

/// One of `plugins`' processes too many.
#[cfg(test)]
pub(super) fn end_one(plugins: &[std::sync::Arc<Plugin>]) -> Option<u64> {
    choose(plugins, Over::Count, |_, _| true)
}

impl Plugin {
    /// Its own process is told to end, if it does nothing: what it held.
    fn end_own(&self) -> Option<u64> {
        let mut state = self.state.try_lock()?;
        let mut runner = state.runner.take()?;
        state.last_input.forget();
        let memory = state.memory.take();
        drop(state);
        let bytes = held(self).unwrap_or(0);
        self.process.store(0, Ordering::Relaxed);
        self.holds.store(0, Ordering::Relaxed);
        ENDING.fetch_add(1, Ordering::AcqRel);
        let done = DONE.load(Ordering::Acquire);
        let ends = move || {
            runner.end();
            ENDING.fetch_sub(1, Ordering::AcqRel);
            // Its last frame is in memory that is BAE's too, and the GPU may not have read it.
            let latest = Instant::now() + Duration::from_secs(30);
            while DONE.load(Ordering::Acquire) == done && Instant::now() < latest {
                std::thread::sleep(Duration::from_millis(50));
            }
            drop((memory, runner));
        };
        let spawned = std::thread::Builder::new()
            .name("bae-aex-end".into())
            .spawn(ends);
        if spawned.is_err() {
            // (What was to end went with the thread that did not start.)
            ENDING.fetch_sub(1, Ordering::AcqRel);
        }
        Some(bytes)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    const GB: u64 = 1 << 30;

    fn there(count: usize, gb: f64, free: f64) -> There {
        let bytes = |gb: f64| (gb * GB as f64) as u64;
        There {
            count,
            bytes: bytes(gb),
            free: Some(bytes(free)),
            short: free < 1.0,
        }
    }

    /// An ordinary project keeps all of its processes, whatever the computer.
    #[test]
    fn the_limit_goes_by_the_computers_memory() {
        let over = |gb: u64, there| Limit::of(Some(gb * GB)).over(there, gb * GB);
        assert_eq!(over(16, there(40, 8.0, 1.5)), None);
        assert_eq!(over(16, there(41, 5.0, 1.5)), None);
        assert_eq!(over(16, there(41, 5.5, 1.5)), Some(Over::Bytes));
        assert_eq!(over(16, there(65, 1.0, 9.0)), Some(Over::Count));
        // With much memory free a hundred of them stay.
        assert_eq!(over(64, there(100, 25.0, 20.0)), None);
        assert_eq!(over(64, there(100, 25.0, 8.0)), Some(Over::Bytes));
        assert_eq!(over(64, there(201, 2.0, 50.0)), Some(Over::Count));
        assert_eq!(over(8, there(41, 1.0, 5.0)), Some(Over::Count));
        // None left: however few there are, but not the last ones.
        assert_eq!(over(16, there(20, 2.0, 0.9)), Some(Over::Short));
        assert_eq!(over(16, there(FEWEST, 2.0, 0.9)), None);
    }

    /// Which of `all` go first, `n` of them.
    fn first(all: &[Candidate], n: usize, bytes: bool) -> Vec<usize> {
        let mut by: Vec<usize> = (0..all.len()).collect();
        by.sort_by(|a, b| all[*a].goes_before(&all[*b], bytes));
        by.truncate(n);
        by
    }

    #[test]
    fn what_nobody_uses_and_what_starts_soon_goes_first() {
        let ms = Duration::from_millis;
        let one = |since, next: Option<u64>, again, mb: u64| Candidate {
            since: ms(since),
            next: next.map(ms),
            again: ms(again),
            bytes: mb << 20,
        };
        // Nobody used the second for a minute.
        let all = [
            one(1000, None, 50, 100),
            one(60_000, None, 50, 100),
            one(5000, None, 50, 100),
        ];
        assert_eq!(first(&all, 3, false), [1, 2, 0]);
        // A plug-in that takes 20 s to come back stays before one that takes none.
        let all = [one(60_000, None, 20_000, 100), one(20_000, None, 50, 100)];
        assert_eq!(first(&all, 1, false), [1]);
        // Every frame uses all of them, in this order, and takes a second: the one that has
        // just drawn is used last again.
        let all = [
            one(900, Some(1000), 50, 100),
            one(500, Some(1000), 50, 100),
            one(10, Some(1000), 50, 100),
        ];
        assert_eq!(first(&all, 2, false), [2, 1]);
        // For want of memory one that holds much goes before one that holds little.
        let all = [one(9000, None, 50, 60), one(8000, None, 50, 600)];
        assert_eq!(first(&all, 1, false), [0]);
        assert_eq!(first(&all, 1, true), [1]);
    }

    /// It is asked what it covers, and draws 0.3 s later, once the others were asked; the next
    /// frame asks 0.7 s after that.
    #[test]
    fn the_next_use_is_as_far_off_as_the_one_before_last() {
        let ms = Duration::from_millis;
        let began = Instant::now();
        let mut state = State {
            runner: Some(super::super::tests::stand_in()),
            ..Default::default()
        };
        let next = |state: &State, at| state.candidate(began + ms(at), 0).unwrap().next;
        state.note_use(began);
        assert_eq!(next(&state, 10), None);
        for frame in 0..3 {
            state.note_use(began + ms(1000 * frame));
            state.note_use(began + ms(1000 * frame + 300));
        }
        assert_eq!(next(&state, 2310), Some(ms(700)));
        state.note_use(began + ms(3000));
        assert_eq!(next(&state, 3010), Some(ms(300)));
        // Nobody uses it any more.
        assert_eq!(next(&state, 5000), None);
    }

    /// While the user drags a value of one of them, those that nothing uses go, and it stays,
    /// however soon it starts and however long theirs take.
    #[test]
    fn what_the_user_drags_stays() {
        let ms = Duration::from_millis;
        let dragged = Candidate {
            since: ms(30),
            next: Some(ms(120)),
            again: ms(50),
            bytes: 600 << 20,
        };
        let idle = Candidate {
            since: ms(5000),
            next: None,
            again: ms(2000),
            bytes: 60 << 20,
        };
        let mut all = vec![idle; 40];
        all.push(dragged);
        assert!(!first(&all, 40, false).contains(&40));
        assert!(!first(&all, 40, true).contains(&40));
    }

    /// The first frame says what a start costs once the next one says what a frame does.
    #[test]
    fn a_start_costs_what_the_first_frame_takes_more() {
        let ms = Duration::from_millis;
        let mut again = Again::default();
        again.started(ms(50));
        again.called(ms(400));
        again.called(ms(100));
        assert_eq!(again.cost(), ms(550));
        again.called(ms(10));
        again.called(ms(90));
        again.called(ms(5000));
        assert_eq!(again.cost(), ms(450));
        // It starts again, in the middle of a shot: that took longer.
        again.started(ms(50));
        assert_eq!(again.cost(), ms(450));
        again.called(ms(3000));
        assert_eq!(again.cost(), ms(3050));
        // Warmed up, the first call is the next frame's.
        let mut again = Again::default();
        again.started(ms(50));
        again.warmed_up(ms(300));
        again.called(ms(20));
        assert_eq!(again.cost(), ms(330));
    }
}
