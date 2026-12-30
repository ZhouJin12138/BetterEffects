"""After characters were chosen with Space: who gets the next Enter, in a plain window and in BAE."""
import ctypes as C, os, sys, threading, time
from ctypes import wintypes as W
sys.path.insert(0, os.path.join(os.getcwd(), "tools", "windows"))
import bae_window as B, quick_apply as Q
Q.Bae = lambda exe, out, settings, log: B.Bae(exe, out, settings, "info,bae_shell::shell=trace")
from quick_apply_keys import CIRCLES, CTRL, ENTER, ESC, KEYS, SHIFT, SPACE, Keys, click, ime_state, letters, press, use_chinese
exe, out = map(os.path.abspath, sys.argv[1:3]); U, I = B.U, C.WinDLL("imm32")
def say(*a): print("SEEN", *a, flush=True)
U.DefWindowProcW.argtypes = [W.HWND, W.UINT, W.WPARAM, W.LPARAM]; U.DefWindowProcW.restype = C.c_ssize_t
U.CreateWindowExW.restype = W.HWND; U.CreateWindowExW.argtypes = [W.DWORD, W.LPCWSTR, W.LPCWSTR, W.DWORD] + [C.c_int] * 4 + [W.HWND, W.HMENU, W.HINSTANCE, W.LPVOID]
I.ImmGetContext.restype = C.c_void_p; I.ImmGetContext.argtypes = [W.HWND]; I.ImmReleaseContext.argtypes = [W.HWND, C.c_void_p]; I.ImmGetCompositionStringW.argtypes = [C.c_void_p, W.DWORD, C.c_void_p, W.DWORD]; I.ImmSetOpenStatus.argtypes = [C.c_void_p, W.BOOL]; I.ImmSetConversionStatus.argtypes = [C.c_void_p, W.DWORD, W.DWORD]
PROC = C.WINFUNCTYPE(C.c_ssize_t, W.HWND, W.UINT, W.WPARAM, W.LPARAM); log = []
def text(w, what):
    h = I.ImmGetContext(w); n = I.ImmGetCompositionStringW(h, what, None, 0); b = C.create_unicode_buffer(max(n, 0) // 2 + 1); n > 0 and I.ImmGetCompositionStringW(h, what, b, n); I.ImmReleaseContext(w, h); return b.value if n >= 0 else n
def proc(w, m, a, b):
    if m in (0x100, 0x101): log.append(("down" if m == 0x100 else "up") + f" {a:#x}")
    if m == 0x102: log.append(f"char {a:#x}")
    if m == 0x10D: log.append("start")
    if m == 0x10E: log.append("end")
    if m == 0x400: h = I.ImmGetContext(w); I.ImmSetOpenStatus(h, 1); I.ImmSetConversionStatus(h, 1, 0); I.ImmReleaseContext(w, h); return 0
    if m == 0x10F: log.append(f"composing {text(w, 8)!r}" + (f" result {text(w, 0x800)!r}" if b & 0x800 else "")); return 0
    return U.DefWindowProcW(w, m, a, b)
keep = PROC(proc)
class Class(C.Structure): _fields_ = [("style", W.UINT), ("proc", PROC), ("x", C.c_int), ("y", C.c_int), ("instance", W.HINSTANCE), ("icon", W.HICON), ("cursor", W.HANDLE), ("brush", W.HBRUSH), ("menu", W.LPCWSTR), ("name", W.LPCWSTR)]
box, ready = [], threading.Event()
def run():
    U.RegisterClassW(C.byref(Class(0, keep, 0, 0, None, None, None, None, None, "Ime"))); box.append(U.CreateWindowExW(0, "Ime", "Ime", 0x10CF0000, 100, 100, 800, 500, None, None, None, None)); ready.set(); m = W.MSG()
    while U.GetMessageW(C.byref(m), None, 0, 0) > 0: U.TranslateMessage(C.byref(m)); U.DispatchMessageW(C.byref(m))
threading.Thread(target=run, daemon=True).start(); ready.wait(10); w = box[0]
for _ in range(20):
    U.SetForegroundWindow(w); time.sleep(.2)
    if U.GetForegroundWindow() == w: break
    B.press(0x12)
click(400, 300); chinese = use_chinese(w); time.sleep(1); U.SendMessageW(w, 0x400, 0, 0); time.sleep(.5); say("a plain window | Pinyin on:", chinese, ime_state(w), "| in front:", U.GetForegroundWindow() == w)
for name, key in [(c, ord(c)) for c in "GAOSI"] + [("Space", SPACE), ("Enter", ENTER), ("Enter", ENTER)] + [(c, ord(c)) for c in "GS"] + [("Enter", ENTER), ("Enter", ENTER)]:
    log.clear(); press(key); time.sleep(.6); say(f"   {name}:", log)
U.ShowWindow(w, 0)
q = Keys(exe, out); say("BAE | Pinyin on:", use_chinese(q.bae.window)); path = q.bae.log.name
def since(mark): return [l.split("window event")[1].strip() if "window event" in l else l.strip()[-90:] for l in open(path, encoding="utf-8", errors="replace").read()[mark:].splitlines() if "window event" in l and ("Keyboard" in l or "Ime" in l)]
def console(name, keys):
    q.focus(); q.select(CIRCLES); say(name, "opens:", q.open(*KEYS), ime_state(q.bae.window))
    for n, k in enumerate(keys):
        mark = len(open(path, encoding="utf-8", errors="replace").read()); press(k); time.sleep(3); say(f"   {name} {n} ({k:#x}):", since(mark), "| listed", q.rows()[:2], "| effects", sum(len(e) for _, _, e in q.layers()), "| open", "快速搜索" in q.shown())
    press(ESC); time.sleep(.5); press(ESC); q.closed()
console("characters", [ord(c) for c in "GAOSI"] + [SPACE, ENTER, ENTER, ENTER])
console("characters again", [ord(c) for c in "GAOSI"] + [SPACE, ENTER, ENTER, ENTER])
console("letters", [ord(c) for c in "GS"] + [ENTER, ENTER])
q.bae.process.kill()
