"""A desktop nobody sees, on Windows: programs are started there, their windows are pictured and clicked with
messages to them alone. Neither the pointer nor the keyboard nor the screen of whoever sits there is touched."""
import ctypes as C, os, struct, subprocess, sys, threading, time, zlib
from ctypes import wintypes as W

U, K, G = (C.WinDLL(n, use_last_error=True) for n in ("user32", "kernel32", "gdi32"))
P = C.c_void_p
D = C.WinDLL("dwmapi")
D.DwmGetWindowAttribute.argtypes = [P, W.DWORD, P, W.DWORD]
for f, r, a in ((U.CreateDesktopW, P, [W.LPCWSTR, P, P, W.DWORD, W.DWORD, P]), (U.OpenDesktopW, P, [W.LPCWSTR, W.DWORD, W.BOOL, W.DWORD]),
                (U.SetThreadDesktop, W.BOOL, [P]), (U.CloseDesktop, W.BOOL, [P]), (U.EnumDesktopWindows, W.BOOL, [P, P, W.LPARAM]),
                (U.GetDC, P, [P]), (U.ReleaseDC, C.c_int, [P, P]), (U.PrintWindow, W.BOOL, [P, P, W.UINT]), (U.GetWindow, P, [P, W.UINT]), (U.GetTopWindow, P, [P]),
                (G.CreateCompatibleDC, P, [P]), (G.CreateDIBSection, P, [P, P, W.UINT, P, P, W.DWORD]), (G.SelectObject, P, [P, P]), (G.DeleteObject, W.BOOL, [P]), (G.DeleteDC, W.BOOL, [P]),
                (G.BitBlt, W.BOOL, [P, C.c_int, C.c_int, C.c_int, C.c_int, P, C.c_int, C.c_int, W.DWORD]), (U.SetThreadDpiAwarenessContext, P, [P]),
                (U.PostMessageW, W.BOOL, [P, W.UINT, C.c_size_t, C.c_ssize_t]), (U.GetWindowThreadProcessId, W.DWORD, [P, P]), (U.IsWindowVisible, W.BOOL, [P]), (U.IsIconic, W.BOOL, [P]),
                (U.GetWindowRect, W.BOOL, [P, P]), (U.GetWindowTextW, C.c_int, [P, W.LPWSTR, C.c_int]), (U.GetClassNameW, C.c_int, [P, W.LPWSTR, C.c_int]),
                (U.SetWindowPos, W.BOOL, [P, P, C.c_int, C.c_int, C.c_int, C.c_int, W.UINT]), (U.ShowWindow, W.BOOL, [P, C.c_int]), (U.ScreenToClient, W.BOOL, [P, P])):
    f.restype, f.argtypes = r, a


class SI(C.Structure):
    _fields_ = [("cb", W.DWORD), ("r1", W.LPWSTR), ("desktop", W.LPWSTR), ("title", W.LPWSTR), ("n", W.DWORD * 8), ("show", W.WORD), ("r2", W.WORD), ("r3", P), ("i", P), ("o", P), ("e", P)]


class PI(C.Structure):
    _fields_ = [("p", W.HANDLE), ("t", W.HANDLE), ("pid", W.DWORD), ("tid", W.DWORD)]


class BI(C.Structure):
    _fields_ = [("size", W.DWORD), ("w", W.LONG), ("h", W.LONG), ("planes", W.WORD), ("bits", W.WORD), ("n", W.DWORD * 6)]


def png(path, w, h, bgra):
    """`bgra`: rows from the top."""
    rows = bytearray()
    for y in range(h):
        row = bgra[y * w * 4:(y + 1) * w * 4]
        out = bytearray(w * 3)
        out[0::3], out[1::3], out[2::3] = row[2::4], row[1::4], row[0::4]
        rows += b"\0" + out
    chunk = lambda k, d: struct.pack(">I", len(d)) + k + d + struct.pack(">I", zlib.crc32(k + d))
    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(bytes(rows), 3)) + chunk(b"IEND", b""))


class Desk:
    def __init__(self, name, size=(1920, 1080)):
        self.name, self.size = name, size
        self.handle = U.CreateDesktopW(name, None, None, 0, 0x10000000, None)
        assert self.handle, C.get_last_error()
        self.started = {}
        self.pointed = None   # where a click was, and when: a ring there for a moment

    def start(self, command, folder=None, env=None):
        """`command`: a list. The process's number."""
        line = C.create_unicode_buffer(subprocess.list2cmdline(command))
        block = C.create_unicode_buffer("".join(f"{k}={v}\0" for k, v in sorted((env or os.environ).items(), key=lambda x: x[0].upper())) + "\0")
        si, pi = SI(desktop=self.name), PI()
        si.cb = C.sizeof(si)
        K.CreateProcessW.argtypes = [W.LPCWSTR, W.LPWSTR, P, P, W.BOOL, W.DWORD, P, W.LPCWSTR, P, P]
        ok = K.CreateProcessW(None, line, None, None, False, 0x08000400, block, folder, C.byref(si), C.byref(pi))
        assert ok, (command[0], C.get_last_error())
        K.CloseHandle(pi.t)
        self.started[pi.pid] = pi.p
        return pi.pid

    def there(self, f):
        """`f()` in a thread of that desktop."""
        out = []

        def run():
            U.SetThreadDpiAwarenessContext(P(-4))
            assert U.SetThreadDesktop(self.handle), C.get_last_error()
            try:
                out.append((True, f()))
            except BaseException as e:  # noqa: BLE001
                out.append((False, e))
        t = threading.Thread(target=run)
        t.start()
        t.join()
        good, value = out[0]
        if not good:
            raise value
        return value

    def _windows(self):
        """From the front to the back: `(window, process, class, title, (l, t, r, b))`."""
        out, w = [], U.GetTopWindow(None)
        while w:
            if U.IsWindowVisible(w) and not U.IsIconic(w):
                pid, c, t, r = W.DWORD(), C.create_unicode_buffer(100), C.create_unicode_buffer(300), W.RECT()
                U.GetWindowThreadProcessId(w, C.byref(pid))
                U.GetClassNameW(w, c, 100)
                U.GetWindowTextW(w, t, 300)
                U.GetWindowRect(w, C.byref(r))
                if r.right - r.left > 20 and r.bottom - r.top > 20:
                    out.append((w, pid.value, c.value, t.value, (r.left, r.top, r.right, r.bottom)))
            w = U.GetWindow(w, 2)
        return out

    def windows(self):
        return self.there(self._windows)

    def camera(self):
        """Something that gives a picture of the desktop, for one thread of it: `(picture(), close())`."""
        w, h = self.size
        screen = U.GetDC(None)

        def bitmap(w, h):
            bits, bi = P(), BI(40, w, -h, 1, 32)
            dc = G.CreateCompatibleDC(screen)
            b = G.CreateDIBSection(dc, C.byref(bi), 0, C.byref(bits), None, 0)
            assert b, "no bitmap"
            G.SelectObject(dc, b)
            return dc, b, bits
        whole, own = bitmap(w, h), {}

        def picture(only=None):
            C.memset(whole[2], 0x20, w * h * 4)
            for one in reversed(self._windows()):
                l, t, r, b = one[4]
                size = (r - l, b - t)
                if only and one[0] not in only or size[0] > 8000 or size[1] > 8000:
                    continue
                if size not in own:
                    own[size] = bitmap(*size)
                if U.PrintWindow(one[0], own[size][0], 2):
                    # (Around a window are a few pixels nobody sees, for its edge: they come out black.)
                    e = W.RECT()
                    if D.DwmGetWindowAttribute(one[0], 9, C.byref(e), 16) or e.right <= e.left:
                        e = W.RECT(l, t, r, b)
                    G.BitBlt(whole[0], e.left, e.top, e.right - e.left, e.bottom - e.top, own[size][0], e.left - l, e.top - t, 0x00CC0020)
            if self.pointed and time.monotonic() - self.pointed[2] < 0.9:
                x, y, r = int(self.pointed[0]), int(self.pointed[1]), h // 60
                G.SelectObject(whole[0], pen)
                G.SelectObject(whole[0], hollow)
                G.Ellipse(whole[0], x - r, y - r, x + r, y + r)
            return C.string_at(whole[2], w * h * 4)
        G.CreatePen.restype = G.GetStockObject.restype = P
        G.Ellipse.argtypes = [P] + [C.c_int] * 4
        pen, hollow = G.CreatePen(0, max(3, h // 300), 0x20C8FF), G.GetStockObject(5)
        return picture

    def shot(self, path):
        data = self.there(lambda: self.camera()())
        png(path, *self.size, data)
        return data

    def place(self, window, l, t, w, h):
        self.there(lambda: (U.ShowWindow(window, 9), U.SetWindowPos(window, None, l, t, w, h, 0x14)))

    def click(self, window, x, y):
        """At a place of the desktop, told to that window alone."""
        def do():
            p = W.POINT(int(x), int(y))
            U.ScreenToClient(window, C.byref(p))
            at = (p.y & 0xFFFF) << 16 | (p.x & 0xFFFF)
            for m, k in ((0x200, 0), (0x201, 1), (0x202, 0)):
                U.PostMessageW(window, m, k, at)
                time.sleep(0.06)
        self.there(do)


class Film(threading.Thread):
    """What stands on the desktop, as a movie, with ffmpeg."""

    def __init__(self, desk, path, fps=15, ffmpeg="ffmpeg", encoder=("-c:v", "libx264", "-preset", "veryfast", "-crf", "20"), size=None):
        super().__init__(daemon=True)
        self.desk, self.fps, self.over, self.count, self.late = desk, fps, threading.Event(), 0, 0
        w, h = desk.size
        self.to = subprocess.Popen([ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgra", "-s", f"{w}x{h}", "-r", str(fps), "-i", "-",
                                    *(["-vf", f"scale={size[0]}:{size[1]}:flags=lanczos"] if size and size != desk.size else []), *encoder, "-pix_fmt", "yuv420p", "-movflags", "+faststart", path], stdin=subprocess.PIPE, creationflags=0x08000000)
        self.start()

    def run(self):
        U.SetThreadDpiAwarenessContext(P(-4))
        assert U.SetThreadDesktop(self.desk.handle)
        picture, begun = self.desk.camera(), time.monotonic()
        while not self.over.is_set():
            data = picture()
            # (Where a picture takes longer than its time it stands for several.)
            now = int((time.monotonic() - begun) * self.fps) + 1
            self.late += max(0, now - self.count - 1)
            while self.count < now:
                self.to.stdin.write(data)
                self.count += 1
            time.sleep(max(0, begun + self.count / self.fps - time.monotonic()))

    def end(self):
        self.over.set()
        self.join()
        self.to.stdin.close()
        self.to.wait()
        return self.count, self.late
