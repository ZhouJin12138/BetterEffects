"""Who gets Ctrl+Space where a window has an input method and where it has none; what a program that asks for the keys itself sees."""
import ctypes as C, os, sys, threading, time
from ctypes import wintypes as W
sys.path.insert(0, os.path.join(os.getcwd(), "tools", "windows"))
import bae_window as B
U, I = B.U, C.WinDLL("imm32"); K = C.WinDLL("kernel32")
U.DefWindowProcW.argtypes = [W.HWND, W.UINT, W.WPARAM, W.LPARAM]; U.DefWindowProcW.restype = C.c_ssize_t
U.CreateWindowExW.restype = W.HWND; U.CreateWindowExW.argtypes = [W.DWORD, W.LPCWSTR, W.LPCWSTR, W.DWORD] + [C.c_int] * 4 + [W.HWND, W.HMENU, W.HINSTANCE, W.LPVOID]
I.ImmAssociateContextEx.argtypes = [W.HWND, C.c_void_p, W.DWORD]; I.ImmGetContext.restype = C.c_void_p; I.ImmGetContext.argtypes = [W.HWND]; I.ImmReleaseContext.argtypes = [W.HWND, C.c_void_p]
I.ImmGetOpenStatus.argtypes = [C.c_void_p]; I.ImmGetConversionStatus.argtypes = [C.c_void_p, C.POINTER(W.DWORD), C.POINTER(W.DWORD)]
PROC = C.WINFUNCTYPE(C.c_ssize_t, W.HWND, W.UINT, W.WPARAM, W.LPARAM)
U.SetTimer.argtypes = [W.HWND, C.c_size_t, W.UINT, C.c_void_p]; U.GetKeyState.restype = C.c_short
log, state = [], {"seen": 0, "ime": None, "down": False}
def proc(w, m, a, b):
    if m in (0x100, 0x101, 0x102, 0x104): log.append({0x100: "down", 0x101: "up", 0x102: "char", 0x104: "sysdown"}[m] + f" {a:#x}")
    if m == 0x10F: log.append("composing")
    if m == 0x113:
        down = U.GetKeyState(0x11) < 0 and U.GetKeyState(0x20) < 0
        state["seen"] += down and not state["down"]; state["down"] = down
        h = I.ImmGetContext(w); c, s = W.DWORD(), W.DWORD()
        if h: I.ImmGetConversionStatus(h, C.byref(c), C.byref(s)); state["ime"] = (I.ImmGetOpenStatus(h), c.value & 1); I.ImmReleaseContext(w, h)
        else: state["ime"] = "none"
        return 0
    return U.DefWindowProcW(w, m, a, b)
keep = PROC(proc)
class Class(C.Structure): _fields_ = [("style", W.UINT), ("proc", PROC), ("x", C.c_int), ("y", C.c_int), ("instance", W.HINSTANCE), ("icon", W.HICON), ("cursor", W.HANDLE), ("brush", W.HBRUSH), ("menu", W.LPCWSTR), ("name", W.LPCWSTR)]
def run(with_ime, ready, box):
    name = "Like%d" % with_ime
    U.RegisterClassW(C.byref(Class(0, keep, 0, 0, None, None, None, None, None, name)))
    w = U.CreateWindowExW(0, name, name, 0x10CF0000, 100, 100, 800, 500, None, None, None, None)
    if not with_ime: I.ImmAssociateContextEx(w, None, 0)
    U.SetTimer(w, 1, 15, None); box.append(w); ready.set(); m = W.MSG()
    while U.GetMessageW(C.byref(m), None, 0, 0) > 0: U.TranslateMessage(C.byref(m)); U.DispatchMessageW(C.byref(m))
for with_ime in (1, 0):
    ready, box = threading.Event(), []; threading.Thread(target=run, args=(with_ime, ready, box), daemon=True).start(); ready.wait(10); w = box[0]
    for _ in range(20):
        U.SetForegroundWindow(w); time.sleep(.2)
        if U.GetForegroundWindow() == w: break
        B.press(0x12)
    B.click(400, 300); chinese = B.use_chinese(w); time.sleep(1)
    what = "with an input method (as After Effects' window)" if with_ime else "without one (as BAE's window while nothing is typed)"
    print("SEEN --", what, "| Pinyin on:", chinese, "| in front:", U.GetForegroundWindow() == w, flush=True)
    for name, keys in (("P", (ord("P"),)), ("Esc", (27,)), ("Ctrl+Space", (0x11, 0x20)), ("P", (ord("P"),)), ("Ctrl+Space", (0x11, 0x20)), ("P", (ord("P"),)), ("Esc", (27,))):
        log.clear(); state["seen"] = 0; before = state["ime"]; B.press(*keys); time.sleep(.8)
        print(f"SEEN    {name}: input method {before} > {state['ime']} | the window got {log} | asking for the keys sees Ctrl+Space: {state['seen']}", flush=True)
    U.ShowWindow(w, 0)
