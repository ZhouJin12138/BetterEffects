"""python open_walk.py runner.exe out plugin.aex seconds: the plug-in's own control clicked in the runner, on this desktop; what windows come, their pictures, what was asked."""
import collections, ctypes as C, os, re, subprocess, sys, time
from ctypes import wintypes as W
U, K, G = C.WinDLL("user32"), C.WinDLL("kernel32"), C.WinDLL("gdi32")
U.SetProcessDpiAwarenessContext.argtypes = [C.c_void_p]; U.SetProcessDpiAwarenessContext(C.c_void_p(-4))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
exe, out, plugin, seconds = sys.argv[1:5]; os.makedirs(out, exist_ok=True); began = time.time()
def say(*a): print(f"{time.time() - began:6.1f}", *a, flush=True)
K.OpenProcess.restype = W.HANDLE; K.CloseHandle.argtypes = [W.HANDLE]; K.QueryFullProcessImageNameW.argtypes = [W.HANDLE, W.DWORD, W.LPWSTR, C.POINTER(W.DWORD)]
def windows():
    found = []
    def each(w, _):
        t, pid = C.create_unicode_buffer(200), W.DWORD(); U.GetWindowTextW(w, t, 200); U.GetWindowThreadProcessId(w, C.byref(pid)); r = W.RECT(); U.GetWindowRect(w, C.byref(r))
        if U.IsWindowVisible(w) and r.right - r.left > 60:
            h = K.OpenProcess(0x1000, False, pid.value); n = C.create_unicode_buffer(400); s = W.DWORD(400); K.QueryFullProcessImageNameW(h, 0, n, C.byref(s)); K.CloseHandle(h)
            found.append((w, os.path.basename(n.value), t.value, r.right - r.left, r.bottom - r.top))
        return True
    U.EnumWindows(C.WINFUNCTYPE(W.BOOL, W.HWND, W.LPARAM)(each), 0); return found
def picture(w, name):
    from PIL import Image
    r = W.RECT(); U.GetWindowRect(W.HWND(w), C.byref(r)); wd, ht = r.right - r.left, r.bottom - r.top
    for f in (G.CreateCompatibleDC, G.CreateCompatibleBitmap, G.SelectObject, U.GetDC): f.restype = C.c_void_p
    s = U.GetDC(None); dc = G.CreateCompatibleDC(C.c_void_p(s)); b = G.CreateCompatibleBitmap(C.c_void_p(s), wd, ht); G.SelectObject(C.c_void_p(dc), C.c_void_p(b)); ok = U.PrintWindow(W.HWND(w), C.c_void_p(dc), 2)
    head = (C.c_uint32 * 10)(40, wd, (-ht) & 0xFFFFFFFF, 1 | 32 << 16, 0, 0, 0, 0, 0, 0); data = C.create_string_buffer(wd * ht * 4); G.GetDIBits(C.c_void_p(dc), C.c_void_p(b), 0, ht, data, head, 0)
    p = Image.frombuffer("RGB", (wd, ht), data, "raw", "BGRX", 0, 1); p.save(os.path.join(out, name + ".png")); m = p.crop((wd // 4, ht // 5, wd * 3 // 4, ht * 3 // 5)).resize((200, 100), 0)
    say("picture", name, wd, ht, "ok", ok, "in the middle:", [(n, c) for n, c in sorted(m.getcolors(40000), reverse=True)[:5]], "colours", len(m.getcolors(40000)))
env = {**os.environ, "BAE_AEX_TRACE": "calls"}
o, e = open(os.path.join(out, "o.txt"), "wb"), open(os.path.join(out, "e.txt"), "wb")
p = subprocess.Popen([exe, "use", "--open", plugin], stdout=o, stderr=e, env=env)
seen, end, n, asked = None, time.time() + float(seconds), 0, 0
while time.time() < end and p.poll() is None:
    now = windows(); short = [x[1:] for x in now]
    if short != seen: say("windows:", short); seen = short
    if re.search("licen|activat|sign in|log ?in|crash", " ".join(x[2] for x in now), re.I): say("STOP: it wants the user"); break
    big = [x for x in now if "mocha" in x[1].lower() and x[3] > 500]
    if big and n < 3 and time.time() - began > 14 + 8 * n: picture(big[0][0], f"mocha{n}"); n += 1
    time.sleep(1)
say("the runner:", p.poll()); big = [x for x in windows() if "mocha" in x[1].lower()]
for x in big: U.PostMessageW(W.HWND(x[0]), 0x10, 0, 0)
time.sleep(4); say("after closing:", [x[1:] for x in windows()], "the runner:", p.poll())
subprocess.run(["taskkill", "/PID", str(p.pid), "/T", "/F"], capture_output=True)
print(open(os.path.join(out, "o.txt"), encoding="utf-8", errors="replace").read()[-1500:])
text = open(os.path.join(out, "e.txt"), encoding="utf-8", errors="replace").read().splitlines()
at = next((i for i, x in enumerate(text) if "Click" in x or "DO_CLICK" in x), 0); calls = [x for x in text if "runner call:" in x]
back = collections.Counter(re.sub(r".*runner call:\s+", "", x).split(",")[0] for x in calls if " -> " in x)
print("lines", len(text), "calls", len(calls), "frames asked", sum("FRAME at" in x for x in text), [x for x in text if "FRAME at" in x][:6])
print("-- not 0:"); [print(k, x) for x, k in back.most_common() if not x.endswith("-> 0x0")][:0]
for x, k in [(x, k) for x, k in back.most_common() if not x.endswith("-> 0x0")][:40]: print(k, x)
print("-- asked:", "; ".join(f"{x.split(' -> ')[0]} x{k}" for x, k in back.most_common(100)))
print("-- others:"); [print(x[:240]) for x in [x for x in text if "runner call:" not in x and "trace:" not in x and "FRAME" not in x][:40]]
