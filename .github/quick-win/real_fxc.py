"""The real FX Console in BAE: that only ours opens beside it, and what it does itself with an input method. Text only, no pictures of it."""
import ctypes as C, os, subprocess, sys, time
from ctypes import wintypes as W
sys.path.insert(0, os.path.join(os.getcwd(), "tools", "windows"))
import bae_window as B
from quick_apply_keys import CIRCLES, CTRL, ESC, KEYS, NAME, Keys, both, click, ime_state, letters, press, until, use_chinese
exe, out, plugs = map(os.path.abspath, sys.argv[1:4]); U = B.U
os.environ.update(BAE_AEX_ONLY_PLUGIN_PATH="1", BAE_AEX_PLUGIN_PATH=plugs)
def say(*a): print("SEEN", *a, flush=True)
def runners(q):
    t = subprocess.run(["powershell", "-NoProfile", "-c", f"Get-CimInstance Win32_Process -Filter 'ParentProcessId={q.bae.process.pid}' | % {{ $_.Name + ' ' + $_.ProcessId }}"], capture_output=True, text=True).stdout
    return [int(l.split()[-1]) for l in t.splitlines() if "bae-aex-runner" in l]
def theirs(pids):
    found = []
    def each(w, _):
        p, r = W.DWORD(), W.RECT(); U.GetWindowThreadProcessId(w, C.byref(p)); U.GetWindowRect(w, C.byref(r))
        if p.value in pids and U.IsWindowVisible(w) and r.right - r.left > 100: found.append(w)
        return True
    U.EnumWindows(C.WINFUNCTYPE(W.BOOL, W.HWND, W.LPARAM)(each), 0); return found
def begin(name, **settings):
    folder = os.path.join(out, name); os.makedirs(folder, exist_ok=True); q = Keys(exe, folder, **settings); q.bae.shot = lambda *_: None
    pids = until(lambda: runners(q), 60, None) or []; time.sleep(5); say("--", name, "| its process is there:", bool(pids)); return q, pids
q, pids = begin("its_own", **{"startup_repair.console_own_window": True})
def look(what, then=None):
    before = ime_state(q.bae.window); press(*KEYS); w = until(lambda: theirs(pids), 6, None) or []; time.sleep(.5)
    front = U.GetForegroundWindow(); ours = NAME in q.shown()
    say(f"{what} | FX Console opens: {bool(w)}, in front: {front in w}, ours: {ours} | input method {before} > {ime_state(front) if front else None}")
    if then and w: then(w)
    for _ in range(3):
        if not theirs(pids): break
        press(ESC); time.sleep(.6)
    say(f"   after Esc: closed {not theirs(pids)} | input method {ime_state(q.bae.window)}")
def again(w):
    f = U.GetForegroundWindow(); a = ime_state(f); press(*KEYS); time.sleep(1); b = ime_state(f); say(f"   pressed again while it is open: its windows {len(theirs(pids))} | input method {a} > {b}"); press(*KEYS); time.sleep(1.5); say(f"   and a third time: its windows {len(theirs(pids))} | input method {ime_state(U.GetForegroundWindow())}")
q.select(CIRCLES); q.focus(); look("English keyboard", again)
at = q.field()
if at: click(*at); letters("blur"); time.sleep(1); look("English keyboard, in a text field of BAE's"); press(CTRL, ord("A")); press(8)
q.focus(); say("Pinyin on:", use_chinese(q.bae.window))
for n in range(2): q.select(CIRCLES); q.focus(); look("Pinyin, the timeline", again if n else None)
if at: click(*at); time.sleep(1); look("Pinyin, in a text field of BAE's"); say("   the field afterwards", ime_state(q.bae.window))
q.bae.process.kill()
