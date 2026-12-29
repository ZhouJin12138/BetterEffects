#!/usr/bin/env python3
"""click.py <folder for downloads> <seconds> <page>=<file>=<size>...   (size 0: only look where the button is, click nothing)

Opens each page in a browser of its own (own profile, on a desktop of its own that nobody sees), clicks the page's one button
"Download, Windows" for <file> and waits for it. Fills nothing in, clicks nothing else: where another page comes up, or no file, it stops.
Only the browser it started is ended, by its process id. Standard library only.
"""
import base64, ctypes, json, os, re, shutil, socket, struct, subprocess, sys, time, urllib.request
from ctypes import wintypes as w

into, seconds = os.path.abspath(sys.argv[1]), int(sys.argv[2]); pages = [a.rsplit("=", 2) for a in sys.argv[3:]]
os.makedirs(into, exist_ok=True); profile = os.path.join(os.path.dirname(into), "browser"); shutil.rmtree(profile, ignore_errors=True)
exe = next(p for p in (r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe", r"C:\Program Files\Microsoft\Edge\Application\msedge.exe", r"C:\Program Files\Google\Chrome\Application\chrome.exe") if os.path.exists(p))


class STARTUPINFO(ctypes.Structure):
    _fields_ = [("cb", w.DWORD), ("r", w.LPWSTR), ("desktop", w.LPWSTR), ("title", w.LPWSTR), ("x", w.DWORD), ("y", w.DWORD), ("cx", w.DWORD), ("cy", w.DWORD), ("a", w.DWORD), ("b", w.DWORD), ("c", w.DWORD), ("flags", w.DWORD), ("show", w.WORD), ("n", w.WORD), ("p", ctypes.c_void_p), ("i", w.HANDLE), ("o", w.HANDLE), ("e", w.HANDLE)]


class PROCESS(ctypes.Structure):
    _fields_ = [("process", w.HANDLE), ("thread", w.HANDLE), ("pid", w.DWORD), ("tid", w.DWORD)]


u, k = ctypes.WinDLL("user32", use_last_error=True), ctypes.WinDLL("kernel32", use_last_error=True)
u.CreateDesktopW.restype = w.HANDLE; u.CreateDesktopW.argtypes = [w.LPCWSTR, w.LPCWSTR, ctypes.c_void_p, w.DWORD, w.DWORD, ctypes.c_void_p]
desk = u.CreateDesktopW("bae-rsmb", None, None, 0, 0x10000000, None); assert desk, ctypes.get_last_error()
s, p = STARTUPINFO(), PROCESS(); s.cb = ctypes.sizeof(s); s.desktop = "bae-rsmb"
line = f'"{exe}" --user-data-dir="{profile}" --remote-debugging-port=0 --no-first-run --no-default-browser-check --disable-sync --disable-background-mode --disable-extensions --window-size=1400,1000 about:blank'
assert k.CreateProcessW(None, ctypes.create_unicode_buffer(line), None, None, False, 0, None, None, ctypes.byref(s), ctypes.byref(p)), ctypes.get_last_error()
print("browser", os.path.basename(exe), "process", p.pid, flush=True)


class Page:
    """A page's connection for steering it (RFC 6455, text frames only)."""

    def __init__(self, url):
        host, path = re.match(r"ws://([^/]+)(/.*)", url).groups(); a, b = host.split(":")
        self.s = socket.create_connection((a, int(b)), 20); self.n = 0; self.said = []
        self.s.sendall(f"GET {path} HTTP/1.1\r\nHost: {host}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Key: {base64.b64encode(os.urandom(16)).decode()}\r\nSec-WebSocket-Version: 13\r\n\r\n".encode())
        self.b = b""
        while b"\r\n\r\n" not in self.b: self.b += self.s.recv(4096)
        assert b" 101 " in self.b.split(b"\r\n")[0], self.b[:200]; self.b = self.b.split(b"\r\n\r\n", 1)[1]

    def take(self, n):
        while len(self.b) < n:
            d = self.s.recv(65536); assert d, "the browser is gone"; self.b += d
        d, self.b = self.b[:n], self.b[n:]; return d

    def next(self):
        whole = b""
        while True:
            a, b = self.take(2); n = b & 127
            if n == 126: n = struct.unpack(">H", self.take(2))[0]
            elif n == 127: n = struct.unpack(">Q", self.take(8))[0]
            whole += self.take(n)
            if a & 128: return json.loads(whole) if a & 15 in (0, 1) else {}

    def do(self, method, **params):
        self.n += 1; d = json.dumps({"id": self.n, "method": method, "params": params}).encode(); m = os.urandom(4)
        head = bytes([129]) + (bytes([128 | len(d)]) if len(d) < 126 else bytes([254]) + struct.pack(">H", len(d)) if len(d) < 65536 else bytes([255]) + struct.pack(">Q", len(d)))
        self.s.sendall(head + m + bytes(c ^ m[i & 3] for i, c in enumerate(d)))
        while True:
            r = self.next()
            if r.get("id") == self.n:
                assert "error" not in r, r; return r["result"]
            if r: self.said.append(r)

    def ask(self, js): return self.do("Runtime.evaluate", expression=js, returnByValue=True)["result"].get("value")


WHERE = """(function(){var a=[].slice.call(document.querySelectorAll('a.download-button.windows')).filter(function(b){return b.href.split('/').pop()=='FILE'});if(a.length!=1)return JSON.stringify({buttons:a.length});a[0].scrollIntoView({block:'center'});
var r=a[0].getBoundingClientRect(),x=r.left+r.width/2,y=r.top+r.height/2,t=document.elementFromPoint(x,y);
return JSON.stringify({buttons:1,x:x,y:y,ours:!!t&&a[0].contains(t),over:t?t.outerHTML.slice(0,200):null,href:a[0].href,text:a[0].innerText})})()"""


def tabs(port): return [t for t in json.load(urllib.request.urlopen(f"http://127.0.0.1:{port}/json", timeout=10)) if t["type"] == "page"]


def ended(why): print("STOPPED:", why, flush=True); raise SystemExit(1)


try:
    f = os.path.join(profile, "DevToolsActivePort")
    for _ in range(150):
        if os.path.exists(f) and len(open(f).read().split()) == 2: break
        time.sleep(.2)
    else: ended("the browser did not start")
    port = int(open(f).read().split()[0]); t = tabs(port)[0]; page = Page(t["webSocketDebuggerUrl"])
    page.do("Page.enable"); page.do("Browser.setDownloadBehavior", behavior="allow", downloadPath=into)
    for url, file, size in pages:
        page.do("Page.navigate", url=url); end = time.time() + 60
        while time.time() < end and page.ask("document.readyState") != "complete": time.sleep(.5)
        time.sleep(2); at = json.loads(page.ask(WHERE.replace('FILE', file))); time.sleep(.7); at = json.loads(page.ask(WHERE.replace('FILE', file))); print(url, at, flush=True)
        if at.get("buttons") != 1: ended("not exactly one Windows button")
        if not at["ours"]: ended("something lies over the button")
        if size == "0": continue
        before, here, many = set(os.listdir(into)), page.ask("location.href"), len(tabs(port))
        for kind, n in (("mouseMoved", 0), ("mousePressed", 1), ("mouseReleased", 1)): page.do("Input.dispatchMouseEvent", type=kind, x=at["x"], y=at["y"], button="left" if n else "none", clickCount=n)
        end, new, last = time.time() + seconds, None, -1
        while time.time() < end:
            time.sleep(1); now = [n for n in os.listdir(into) if n not in before]
            if page.ask("location.href") != here or len(tabs(port)) > many: ended("another page came up: " + str([t["url"] for t in tabs(port)]))
            if now and not any(n.endswith((".crdownload", ".tmp")) for n in now): new = now[0]; break
            if not now and time.time() > end - seconds + 30: ended("no download began")
        if not new: ended("not finished in time: " + str({n: os.path.getsize(os.path.join(into, n)) for n in now}))
        got = os.path.getsize(os.path.join(into, new)); print("downloaded", new, got, "as expected" if got == int(size) else f"NOT the size expected ({size})", flush=True)
        if got != int(size): ended("another file than the one on the Mac")
    try: page.do("Browser.close")
    except (AssertionError, OSError): pass
finally:
    if k.WaitForSingleObject(p.process, 8000): subprocess.run(["taskkill", "/PID", str(p.pid), "/T", "/F"], capture_output=True)
    time.sleep(1); left = subprocess.run(["powershell", "-NoProfile", "-Command", f"@(Get-CimInstance Win32_Process | ?{{ $_.Name -match 'msedge|chrome' -and $_.CommandLine -like '*{os.path.basename(os.path.dirname(into))}*browser*' }}).Count"], capture_output=True, text=True).stdout.strip()
    u.CloseDesktop(desk); print("processes of this browser left:", left, flush=True)
