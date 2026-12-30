"""FX Console is installed (under another name): BAE does not start it, its keys and lists are BAE's, its files stay as they are."""
import hashlib, os, struct, subprocess, sys, time
sys.path.insert(0, os.path.join(os.getcwd(), "tools", "windows"))
exe, out, plugs = map(os.path.abspath, sys.argv[1:4])
its = os.path.join(os.environ["LOCALAPPDATA"], "VideoCopilot"); os.makedirs(its, exist_ok=True)
entry = lambda n, v: struct.pack("<II", n, len(v)) + v
word = lambda n: struct.pack("<i", n)
data = b"VCCHF\0\0\x01" + b"".join([entry(1, word(1)), entry(2, word(1)), entry(3, b"C:/Pictures"), entry(4, b"\0"), entry(5, bytes(8)), entry(7, b""), entry(8, word(-1))] + [entry(n, word(0)) for n in (9, 10, 11, 12)])
open(os.path.join(its, "effects_settings"), "wb").write(data)
open(os.path.join(its, "effects_shortcuts.txt"), "wb").write("模糊 = 高斯模糊\nGLO = Glow\n".encode())
open(os.path.join(its, "effects_search.txt"), "wb").write("-Tint\nsoft = Gaussian Blur\n".encode())
state = lambda: {f: hashlib.sha256(open(os.path.join(its, f), "rb").read()).hexdigest() for f in sorted(os.listdir(its))}
was = state()
os.rename(os.path.join(plugs, "FXConsole.aex"), os.path.join(plugs, "MyTool.aex"))
os.environ.update(BAE_AEX_ONLY_PLUGIN_PATH="1", BAE_AEX_PLUGIN_PATH=plugs)
def runners(q):
    t = subprocess.run(["powershell", "-NoProfile", "-c", f"Get-CimInstance Win32_Process -Filter 'ParentProcessId={q.bae.process.pid}' | % {{ $_.Name + ' ' + $_.ProcessId }}"], capture_output=True, text=True).stdout
    return [l for l in t.splitlines() if "bae-aex-runner" in l]
from quick_apply_keys import CIRCLES, CTRL, ESC, NAME, SHIFT, SPACE, Keys, both, letters, press, until  # noqa: E402
os.makedirs(out, exist_ok=True); q = Keys(exe, out); R = q.results
time.sleep(10); R.add(not runners(q), f"FX Console is installed | processes for plug-ins: {len(runners(q))}")
q.focus(); q.select(CIRCLES); before = q.layers()
R.add(q.open(SHIFT, SPACE), "its keys (Shift+Space) open BAE's"); time.sleep(1); q.bae.shot("taken")
press(ord("1")); after = q.became(both); R.add(both(after) and q.closed(), f"its first number is on 1: {after}"); R.add(q.undone(before), "one undo takes it back")
q.focus(); q.select(CIRCLES); press(CTRL, SPACE); time.sleep(4); R.add(NAME not in q.shown(), "Ctrl+Space, which it does not have there, opens nothing"); press(ESC)
q.focus(); q.select(CIRCLES); q.open(SHIFT, SPACE); letters("soft"); time.sleep(2); rows = q.rows(); q.bae.shot("alias"); R.add(rows[:1] == ["高斯模糊"], f"its alias finds: {rows[:3]}"); press(ESC); q.closed()
R.add(state() == was, "its files are as they were")
from ctypes import wintypes as W  # noqa: E402
import ctypes as C  # noqa: E402
from bae_window import U  # noqa: E402
def theirs():
    pids = [int(l.split()[-1]) for l in runners(q)]; found = []
    def each(w, _):
        p, r = W.DWORD(), W.RECT(); U.GetWindowThreadProcessId(w, C.byref(p)); U.GetWindowRect(w, C.byref(r))
        if p.value in pids and U.IsWindowVisible(w) and r.right - r.left > 100: found.append(w)
        return True
    U.EnumWindows(C.WINFUNCTYPE(W.BOOL, W.HWND, W.LPARAM)(each), 0); return found
q.bae.shot = lambda *_: None
done = q.switch(); there = until(lambda: runners(q), 60, None); time.sleep(5); q.focus(); q.select(CIRCLES); press(SHIFT, SPACE); its = until(theirs, 10, None); ours = NAME in q.shown()
R.add(done and bool(there) and bool(its) and not ours, f"switched off: {done} | FX Console runs: {bool(there)} | its keys open its window: {bool(its)}, BAE's: {ours}")
press(ESC); time.sleep(1); done = q.switch(); gone = until(lambda: not runners(q), 30, None); q.focus(); q.select(CIRCLES); opened = q.open(SHIFT, SPACE); its = theirs(); press(ESC)
R.add(done and bool(gone) and opened and not its, f"switched on: {done} | FX Console has ended: {bool(gone)} | its keys open BAE's window: {opened}, its: {bool(its)}")
R.end(q.bae)
