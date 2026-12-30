"""BAE's panel in Premiere, from the first click to a project that is opened again, on a desktop nobody sees (Windows).

  walk.py fake --bae BAE.EXE --out OUT --bridges REPO/bridges --sample premiere_check.prproj [--film]
  walk.py real --bae BAE.EXE --out OUT --premiere "…/Adobe Premiere Pro.exe" [--film]

The same steps for both: the panel is put in by BAE's own menu, connects, takes a clip to BAE, a change there comes back by
itself, the open comp goes onto the timeline with its sound, the project is saved, closed and opened again. After each a
picture, how long it took, and what is so. `fake`: mock-premiere.js in Edge's window. Exit code 1 where one is not as it should be.
"""
import argparse, ctypes as C, glob, gzip, json, os, re, shutil, subprocess, sys, time, urllib.request
from ctypes import wintypes as W

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from cdp import Page, pages  # noqa: E402
from desk import Desk, Film, U, P as PTR  # noqa: E402

TICKS = 254016000000
BUNDLE = "org.bae.premiere"
PANEL, WALK, EDGE = 8871, 8872, 9333
PRIVATE = re.compile(r"sign.?in|log.?in|licen|creative cloud|subscri|trial|登录|许可|授权|试用|订阅|付费|购买", re.I)
YES = re.compile(r"^(确定|是|继续|ok|yes|continue)( *\([a-z]\))?$", re.I)
WAITS = re.compile(r"^(OS_|DroverLord|导入文件|打开项目|保存项目|正在|编码|import(ing)? files?|open(ing)? project|sav(e|ing) project|encoding|exporting|导出)", re.I)
NOWIN = 0x08000000


class Stop(Exception):
    """Something that only a person may decide, or that is not as agreed: nothing more is done."""


def free_gb():
    class M(C.Structure):
        _fields_ = [("n", W.DWORD), ("load", W.DWORD)] + [(k, C.c_ulonglong) for k in "abcdefg"]
    m = M(C.sizeof(M))
    C.windll.kernel32.GlobalMemoryStatusEx(C.byref(m))
    return m.d / 2**30  # what can still be committed


class Walk:
    own_names = ("样片_海岸.mov", "样片_树林.mov", "样片_傍晚.mov")

    def __init__(self, a):
        self.a, self.t0, self.steps, self.marks, self.failed, self.n = a, time.time(), [], [], 0, 0
        self.real = a.mode == "real"
        self.out = os.path.abspath(a.out)
        os.makedirs(self.out, exist_ok=True)
        self.s = a.scale
        self.desk = Desk(a.desk, (int(1920 * self.s), int(1080 * self.s)))
        self.film = None
        self.pids = {}

    def say(self, *a):
        line = f"{time.time() - self.t0:6.1f} " + " ".join(map(str, a))
        print(line, flush=True)
        with open(os.path.join(self.out, "said.txt"), "a", encoding="utf-8") as f:
            f.write(line + "\n")

    def mark(self, what):
        if self.film:
            self.marks.append((round(time.monotonic() - self.film_t, 2), what))

    def shot(self, name):
        self.n += 1
        raw = os.path.join(self.out, f"{self.n:02}_{name}")
        try:
            self.desk.shot(raw + ".png")
        except Exception as e:  # noqa: BLE001
            self.say("no picture:", e)
        if getattr(self, "panel", None):
            try:
                self.panel.picture(raw + "_panel.png")
            except Exception as e:  # noqa: BLE001
                self.say("no picture of the panel:", e)

    def step(self, name, good, took, text=""):
        self.failed += not good
        self.steps.append({"step": name, "ok": bool(good), "seconds": None if took is None else round(took, 1), "said": text})
        self.say("RESULT", "ok " if good else "BAD", name, "" if took is None else f"{took:.1f} s", text)
        self.shot(name)
        self.write_down()
        return good

    def write_down(self):
        with open(os.path.join(self.out, "result.json"), "w", encoding="utf-8") as f:
            json.dump({"steps": self.steps, "marks": self.marks}, f, ensure_ascii=False, indent=1)

    def until(self, there, seconds, every=0.25):
        """What `there` gives once it gives something, and after how long."""
        t = time.time()
        while True:
            self.watch()
            got = there()
            if got:
                return got, time.time() - t
            if time.time() - t > seconds:
                return None, time.time() - t
            time.sleep(every)

    # --- BAE ---------------------------------------------------------------------------------

    def start_bae(self):
        self.home = os.path.join(self.out, "home")
        os.makedirs(os.path.join(self.home, "config"), exist_ok=True)
        with open(os.path.join(self.home, "config", "preferences.json"), "w") as f:
            json.dump({"kind": "bae-preferences", "version": 1, "data": {"memory_cpu.performance_level_asked": True, "general.check_for_updates": False}}, f)
        env = dict(os.environ, BAE_HOME=self.home, BAE_LANG="zh-CN")
        t = time.time()
        self.bae = self.desk.start([os.path.abspath(self.a.bae), "--log", "info"], os.path.dirname(os.path.abspath(self.a.bae)), env)
        self.pids["bae"] = self.bae
        self.bae_window, _ = self.until(lambda: self.window(self.bae, "Window Class"), 90)
        assert self.bae_window, "no window of BAE"
        self.session, self.calls = None, 0
        self.until(self.endpoint, 60)
        self.say("BAE is there after", round(time.time() - t, 1), "s")

    def window(self, pid, kind=None, title=None):
        for w in self.desk.windows():
            if w[1] == pid and (kind is None or kind in w[2]) and (title is None or title in w[3]) and w[4][2] - w[4][0] > 150:
                return w[0]
        return None

    def endpoint(self):
        for f in glob.glob(os.path.join(self.home, "**", "mcp-endpoint.json"), recursive=True):
            try:
                at = json.load(open(f, encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if at["pid"] == self.bae:
                return at
        return None

    def ask(self, method, params):
        at = self.endpoint()
        self.calls += 1
        body = {"jsonrpc": "2.0", "method": method, "params": params}
        if not method.startswith("notifications/"):
            body["id"] = self.calls
        head = {"Authorization": "Bearer " + at["token"], "Content-Type": "application/json", "Accept": "application/json, text/event-stream"}
        if self.session:
            head["Mcp-Session-Id"] = self.session
        with urllib.request.urlopen(urllib.request.Request(at["url"], json.dumps(body).encode(), head), timeout=90) as r:
            self.session = r.headers.get("Mcp-Session-Id") or self.session
            data = r.read()
        return json.loads(data) if data.strip() else None

    def tool(self, name, **arguments):
        if not self.session:
            self.ask("initialize", {"protocolVersion": "2025-03-26", "capabilities": {}, "clientInfo": {"name": "walk", "version": "1"}})
            self.ask("notifications/initialized", {})
        got = self.ask("tools/call", {"name": name, "arguments": arguments})
        return "".join(c.get("text", "") for c in got.get("result", got).get("content", [])) or json.dumps(got)

    def script(self, source):
        """In BAE, as one undo step."""
        got = self.tool("script_run", source=source)
        if '"error":' in got and not re.search(r'"error": ?null', got):
            self.say("BAE's script:", got[:500])
        return got

    def menu(self, text):
        """BAE's own menu: the entry's number, told to the window, as Windows does on a click."""
        U.GetMenu.restype = U.GetSubMenu.restype = PTR
        U.GetMenu.argtypes, U.GetSubMenu.argtypes = [PTR], [PTR, C.c_int]
        U.GetMenuItemCount.argtypes, U.GetMenuItemID.argtypes, U.GetMenuItemID.restype = [PTR], [PTR, C.c_int], W.UINT
        U.GetMenuStringW.argtypes = [PTR, W.UINT, W.LPWSTR, C.c_int, W.UINT]

        def look():
            seen = []

            def go(m, path):
                for i in range(max(0, U.GetMenuItemCount(m))):
                    b = C.create_unicode_buffer(300)
                    U.GetMenuStringW(m, i, b, 300, 0x400)
                    name = b.value.split("\t")[0].replace("&", "")
                    sub = U.GetSubMenu(m, i)
                    seen.append(path + [name])
                    if sub:
                        found = go(sub, path + [name])
                        if found:
                            return found
                    elif text in name:
                        return path + [name], U.GetMenuItemID(m, i)
                return None
            found = go(U.GetMenu(self.bae_window), [])
            if found:
                U.PostMessageW(self.bae_window, 0x111, found[1], 0)
            return found, len(seen)
        return self.desk.there(look)

    def press(self, button):
        """A click on a button of the panel, with a ring around it in the film."""
        x, y, dpr = self.panel.js(f"""(()=>{{const b=document.querySelector('{button}').getBoundingClientRect(),w=window,d=w.devicePixelRatio,e=(w.outerWidth-w.innerWidth)/2;
          return [w.screenX+Math.max(0,e)+b.x+b.width/2,w.screenY+Math.max(0,w.outerHeight-w.innerHeight-e)+b.y+b.height/2,d]}})()""")
        self.desk.pointed = (x * dpr, y * dpr, time.monotonic())
        time.sleep(0.4 if self.film else 0)
        self.panel.click(button)

    def key(self, window, vk):
        self.desk.there(lambda: (U.PostMessageW(window, 0x100, vk, 1), time.sleep(0.05), U.PostMessageW(window, 0x101, vk, 0xC0000001)))

    # --- Premiere ----------------------------------------------------------------------------

    def host(self, code):
        if self.real:
            return str(self.runner.js(f"new Promise(r => __adobe_cep__.evalScript({json.dumps(code)}, r))"))
        with urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:8877/eval", code.encode()), timeout=120) as r:
            return r.read().decode()

    def pr(self, what, **a):
        said = self.host(f"BAEWalk.call({json.dumps(what)}, {json.dumps(a)})")
        if said.startswith("WALK_ERROR") or said in ("EvalScript error.", "undefined", ""):
            raise RuntimeError(f"Premiere, {what}: {said}")
        return json.loads(said)

    def clips(self, kind="video", bae=None):
        all_of = [c for c in self.pr("state")["clips"] if c["kind"] == kind]
        own = re.compile(r" 素材[\\/]Premiere[\\/]")
        return [c for c in all_of if bae is None or bool(own.search(c["media"])) == bae]

    def title(self):
        return self.panel.js("document.getElementById('status-title').textContent + ' | ' + document.getElementById('status-detail').textContent")

    def said(self):
        """What Premiere answered the panel since the last time, for the calls that change something."""
        return self.panel.js("(()=>{const a=window.__said||[];window.__said=[];return a})()")

    def listen(self):
        self.say("listening to the panel:", self.panel.js("""(()=>{const c=window.__adobe_cep__,o=c.evalScript;window.__said=[];
          try{c.evalScript=function(s,f){return o.call(c,s,function(r){const m=/BAEPremiere\\.call\\("(place|take|cover|swap)"/.exec(s);if(m)window.__said.push([m[1],String(r).slice(0,600)]);if(f)f(r)})}}catch(e){return String(e)}return c.evalScript!==o})()"""))

    def watch(self):
        """Premiere's windows: one that asks is answered where it may be, and ends it all where it may not."""
        if not self.real or "premiere" not in self.pids:
            return
        now = time.time()
        if now - getattr(self, "watched", 0) < 1.5:
            return
        self.watched = now
        if free_gb() < self.a.least:
            raise Stop(f"only {free_gb():.0f} GB can still be committed")
        # (Nobody else is on this desktop: what is not BAE's comes with Premiere, also from a process of its own.)
        there = [w for w in self.desk.windows() if w[1] != self.bae and w[3]]
        names = [f"{w[3]} [{w[2]}]" for w in there]
        if names != getattr(self, "names", None):
            self.names = names
            self.say("Premiere's windows:", " / ".join(names))
        for w in there:
            if w[2] != "#32770" and w[3].startswith("Adobe Premiere") or WAITS.search(w[3]):
                continue
            texts, button = self.desk.there(lambda: self.inside(w[0]))
            whole = w[3] + " " + " ".join(texts)
            if PRIVATE.search(whole):
                self.shot("private")
                raise Stop("a window about an account or a licence: " + whole[:300])
            if w[2] == "#32770" and button and now - self.asked.get(w[0], 0) > 4:
                self.asked[w[0]] = now
                self.say("answered:", whole[:300], "->", button[1])
                self.shot("window")
                self.desk.there(lambda: U.PostMessageW(button[0], 0xF5, 0, 0))

    def inside(self, window):
        texts, button = [], []
        U.SendMessageTimeoutW.argtypes = [PTR, W.UINT, C.c_size_t, W.LPWSTR, W.UINT, W.UINT, PTR]
        U.EnumChildWindows.argtypes = [PTR, PTR, W.LPARAM]

        def each(w, _):
            b = C.create_unicode_buffer(1000)
            U.SendMessageTimeoutW(w, 0x0D, 1000, b, 2, 300, None)
            t = b.value.strip()
            if t:
                texts.append(t)
                if YES.match(t.replace("&", "")):
                    button.append((w, t))
            return True
        U.EnumChildWindows(window, C.cast(C.WINFUNCTYPE(W.BOOL, W.HWND, W.LPARAM)(each), PTR), 0)
        return texts, button[0] if button else None

    def start_premiere(self):
        self.asked = {}
        if self.real:
            t = time.time()
            self.pids["premiere"] = self.desk.start([self.a.premiere], os.path.dirname(self.a.premiere))
            there, took = self.until(lambda: pages(WALK), 300, 1)
            if not there:
                self.shot("premiere")
                raise Stop("Premiere is open, but our page in it did not start")
            self.runner = Page(WALK, lambda p: "walk.html" in p.get("url", ""))
            self.only_here()
            self.say("pages at our port:", [p.get("url", "")[-60:] for p in pages(WALK)])
            self.say(f"Premiere is there after {time.time() - t:.0f} s")
        else:
            self.fake = subprocess.Popen(["node", os.path.join(HERE, "fake.js"), "8877", self.a.bridges, self.footage, self.a.sample], stdout=open(os.path.join(self.out, "fake.txt"), "w"), stderr=subprocess.STDOUT)
            edge = next(p for p in (r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe", r"C:\Program Files\Microsoft\Edge\Application\msedge.exe") if os.path.exists(p))
            self.edge = [edge, f"--remote-debugging-port={EDGE}", f"--user-data-dir={self.out}\\edge", "--no-first-run", "--no-default-browser-check", "--disable-features=Translate,msEdgeTranslate", "--lang=zh-CN"]
            self.pids["edge"] = self.desk.start(self.edge + ["--app=http://127.0.0.1:8877/timeline"])
            self.until(lambda: pages(EDGE), 60)
        for file in [os.path.join(HERE, "walk.jsx")]:
            there, _ = self.until(lambda: self.quietly(lambda: self.host("1+1") == "2") or not self.real and self.fake.poll() is not None and "gone", 120, 1)
            assert there is True, "Premiere does not answer scripts"
            self.say("walk.jsx:", self.host(open(file, encoding="ascii").read()))
        self.say("Premiere", self.pr("about"))

    def only_here(self):
        """Nobody but this computer reaches the ports of our pages."""
        table = subprocess.run(["netstat", "-ano", "-p", "TCP"], capture_output=True, creationflags=NOWIN).stdout.decode("mbcs", "replace")
        at = sorted({m[1] for m in re.finditer(rf"^\s*TCP\s+(\S+:(?:{PANEL}|{WALK}))\s+\S+:0\s", table, re.M)})
        self.say("our ports listen at", at)
        if not at or any(not a.startswith("127.0.0.1:") for a in at):
            raise Stop(f"our pages' ports are open to others: {at}")

    def open_panel(self):
        folder = os.path.join(self.extensions, BUNDLE)
        if self.real:
            # (What Window > Extensions > BAE does.)
            self.runner.js(f"__adobe_cep__.requestOpenExtension('{BUNDLE}.panel', '')")
            self.panel = Page(PANEL, lambda p: "index.html" in p.get("url", ""), 60)
            self.only_here()
        else:
            self.host(open(os.path.join(folder, "host.jsx"), encoding="ascii").read())
            self.desk.start(self.edge + ["--app=http://127.0.0.1:8877/blank", "--window-size=420,230"])
            self.panel = Page(EDGE, lambda p: p["url"].endswith("/blank"), 40)
            state = os.path.join(self.link_home, "Roaming").replace("\\", "/")
            self.panel.call("Page.enable")
            self.panel.call("Page.addScriptToEvaluateOnNewDocument", source="""
              const say=(to,b)=>fetch('http://127.0.0.1:8877'+to,{method:'POST',body:b});
              window.__adobe_cep__={evalScript:(s,f)=>{say('/eval',s).then(r=>r.text()).then(t=>f&&f(t))},getHostEnvironment:()=>JSON.stringify({appUILocale:'zh_CN',appId:'PPRO'}),getSystemPath:()=>%s};
              window.cep={fs:{readFile:(f)=>{const x=new XMLHttpRequest();x.open('POST','http://127.0.0.1:8877/read',false);x.send(f);return JSON.parse(x.responseText)}}};""" % json.dumps(state))
            self.panel.call("Page.navigate", url="file:///" + os.path.join(folder, "index.html").replace("\\", "/"))
            self.until(lambda: self.panel.js("!!document.getElementById('status-title') && !!window.BaeSync"), 30)
        self.listen()

    # --- what is needed ----------------------------------------------------------------------

    def make_footage(self):
        """Made by foot.sh; three films of five seconds with a chord, and a bell."""
        self.footage = os.path.join(self.out, "footage")
        shutil.copytree(os.path.join(HERE, "kitfoot"), self.footage, dirs_exist_ok=True)
        names = ("clip_a.mov", "clip_b.mov", "clip_c.mov")
        if self.real:
            names = tuple(self.own_names)
            for new, old in zip(names, ("clip_a.mov", "clip_b.mov", "clip_c.mov")):
                shutil.copyfile(os.path.join(self.footage, old), os.path.join(self.footage, new))
        self.files = [os.path.join(self.footage, n).replace("\\", "/") for n in names][: 3 if self.real else 1]

    def average(self, picture, box="iw:ih:0:0"):
        """The mean colour of a part of a picture."""
        got = subprocess.run([self.a.ffmpeg, "-v", "error", "-i", picture, "-vf", f"crop={box},scale=1:1:flags=area", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True, creationflags=NOWIN).stdout
        return list(got[:3])

    def loud(self, file):
        """How loud a movie is at its loudest, in dB."""
        said = subprocess.run([self.a.ffmpeg, "-hide_banner", "-i", file, "-vn", "-af", "volumedetect", "-f", "null", "-"], capture_output=True, creationflags=NOWIN).stderr.decode("utf-8", "replace")
        found = re.search(r"max_volume: (-?[\d.]+) dB", said)
        return float(found[1]) if found else -999.0

    def frame(self, name, seconds):
        """What Premiere's timeline shows at a time."""
        self.pr("playhead", ticks=str(round(seconds * TICKS)))
        time.sleep(1.2 if self.real else 0.3)
        file = os.path.join(self.out, f"frame_{name}.png").replace("\\", "/")
        self.pr("frame", file=file[:-4] if self.real else file)
        return next((f for f in (file, file + ".png") if self.until(lambda: os.path.exists(f), 10)[0]), None)

    def same(self, a, b):
        """How far two pictures are apart, 0 to 255 on average, over nine parts."""
        parts = [f"iw/3:ih/3:{x}*iw/3:{y}*ih/3" for y in range(3) for x in range(3)]
        return [round(sum(abs(p - q) for p, q in zip(self.average(a, box), self.average(b, box))) / 3, 1) for box in parts]

    def places(self):
        s = self.s
        put = lambda w, l, t, r, b: self.desk.place(w, int(l * s), int(t * s), int((r - l) * s), int((b - t) * s))
        put(self.bae_window, 1080, 0, 1920, 1080)
        if self.real:
            main = next((w for w in self.desk.windows() if w[1] != self.bae and w[3].startswith("Adobe Premiere")), None)
            if main:
                put(main[0], 0, 0, 1080, 1080)
            own = next((w for w in self.desk.windows() if w[1] != self.bae and w[3] == "BAE"), None)
            if own:
                put(own[0], 40, 800, 460, 1030)
            self.say("placed: Premiere", bool(main), "panel's own window", bool(own))
        else:
            for w in self.desk.windows():
                if "假 Premiere" in w[3]:
                    put(w[0], 0, 0, 1080, 800)
                elif w[3].startswith("BAE") and "Chrome" in w[2]:
                    put(w[0], 40, 810, 460, 1060)

    # --- the walk ----------------------------------------------------------------------------

    def go(self):
        a = self.a
        self.make_footage()
        self.start_bae()
        # The panel, by BAE's own menu.
        t = time.time()
        found, seen = self.until(lambda: (lambda r: r if r[0] else None)(self.menu("把面板装进 Premiere Pro")), 60, 1)[0] or (None, 0)
        own = os.path.join(self.home, "Adobe", "CEP", "extensions", BUNDLE)
        there, _ = self.until(lambda: os.path.exists(os.path.join(own, "sync.js")) and os.path.exists(os.path.join(own, "META-INF", "signatures.xml")), 20)
        files = sum(len(f) for _, _, f in os.walk(own))
        time.sleep(1.5)
        self.step("installed", bool(there) and files == 8, time.time() - t, f"{' > '.join(found[0]) if found else 'no such menu'}: {files} files")
        self.key(self.bae_window, 0x0D)
        # For Premiere: into its own folder; only there, and only when nothing of that name was there.
        self.extensions = a.extensions or os.path.dirname(own)
        if self.real:
            self.put_extension(own)
        # A project of BAE's with a title that has a sound.
        self.film_ = os.path.join(self.out, "Film.bae")
        js = lambda p: p.replace("\\", "/")
        self.say("BAE's project:", self.script(f"""
          var c = app.project.items.addComp("片头", 1920, 1080, 1, 3, 25);
          var bar = c.layers.addSolid([0.90, 0.38, 0.12], "底条", 1100, 190, 1, 3); bar.property("Position").setValue([960, 540]);
          var s = bar.property("Scale"); s.setValueAtTime(0, [0, 100]); s.setValueAtTime(0.6, [100, 100]);
          var t = c.layers.addText("BAE 直接到 Premiere"); var d = t.property("Source Text").value; d.fontSize = 96; d.fillColor = [1, 1, 1]; d.justification = ParagraphJustification.CENTER_JUSTIFY; t.property("Source Text").setValue(d);
          t.property("Position").setValue([960, 574]); var o = t.property("Opacity"); o.setValueAtTime(0.3, 0); o.setValueAtTime(0.8, 100);
          var w = app.project.importFile(new ImportOptions(new File("{js(self.footage)}/bell.wav"))); c.layers.add(w);
          c.openInViewer(); c.time = 1.5; app.project.save(new File("{js(self.film_)}")); c.numLayers""")[-300:])
        saved, _ = self.until(lambda: os.path.exists(self.film_), 40)
        self.say("saved", bool(saved))
        # (What it prepares after its start is over: without a graphics card that takes minutes.)
        logs = lambda: "".join(open(f, encoding="utf-8", errors="replace").read() for f in glob.glob(os.path.join(self.home, "logs", "*.log")))
        done, took = self.until(lambda: "warm-up done" in logs(), 420, 2)
        self.say("BAE is warm:", bool(done), f"after {took:.0f} s more")
        self.share_link()
        self.start_premiere()
        try:
            self.say("sequence:", self.pr("make", project=js(os.path.join(self.out, "Edit.prproj")), files=self.files, name="样片"))
        except RuntimeError as e:
            if not self.real:
                raise
            self.say(e, "- a project Premiere itself saved instead")
            self.say(self.pr("open", project=js(self.saved_one())))
        self.open_panel()
        time.sleep(2)
        self.places()
        if a.film:
            self.film = Film(self.desk, os.path.join(self.out, "film.mp4"), a.fps, a.ffmpeg, size=(1920, 1080))
            self.film_t = time.monotonic()
        self.mark("start")
        got, took = self.until(lambda: self.title().startswith("已连接"), 30)
        self.step("connected", got, took, self.title())

        # A clip to BAE.
        second = sorted(self.clips(bae=False), key=lambda c: c["start"])[1]
        middle = (second["start"] + second["end"]) / 2
        before = self.frame("before", middle)
        self.pr("select", start=second["ticks"])
        time.sleep(1)
        self.mark("take")
        self.said()
        self.press("#take")
        got, took = self.until(lambda: self.clips(bae=True) or self.title().startswith("没有完成"), 240, 0.5)
        own = self.clips(bae=True)
        self.said_take = self.said()
        self.say("Premiere said:", self.said_take)
        covered = [c["off"] for k in ("video", "audio") for c in self.clips(k, bae=False) if abs(c["start"] - second["start"]) < 0.01 and c["track"] == 0]
        good = len(own) == 1 and own[0]["track"] > second["track"] and abs(own[0]["start"] - second["start"]) < 0.05 and abs(own[0]["end"] - second["end"]) < 0.09 and all(covered) and not own[0]["offline"]
        self.step("edited_in_bae", good, took, f"{self.title()}; above: {[(c['track'], c['start'], c['end'], os.path.basename(c['media'])) for c in own]}; the clip itself off: {covered}")
        if not own:
            return
        taken = self.frame("taken", middle)
        self.step("looks_the_same", taken and before and max(self.same(before, taken)) < 4, None, f"apart by {self.same(before, taken) if taken and before else 'no picture'} of 255")

        # A change in BAE comes by itself.
        self.mark("change")
        old = own[0]["media"]
        t = time.time()
        self.say("BAE's comp:", self.script("""
          var c = app.project.activeItem; var t = c.layers.addText("在 BAE 里加的字"); var d = t.property("Source Text").value;
          d.fontSize = c.width / 11; d.fillColor = [1, 0.95, 0.2]; d.justification = ParagraphJustification.CENTER_JUSTIFY; t.property("Source Text").setValue(d);
          t.property("Position").setValue([c.width / 2, c.height / 2]); c.time = 1; c.name + " " + c.numLayers""")[-160:])
        got, _ = self.until(lambda: [c for c in self.clips(bae=True) if c["media"] != old], 240, 0.3)
        took = time.time() - t
        now = self.clips(bae=True)
        kept = got and [(c["track"], c["start"], c["end"]) for c in now] == [(c["track"], c["start"], c["end"]) for c in own]
        self.say("Premiere said:", self.said())
        changed = self.frame("changed", middle)
        apart = self.same(taken, changed) if taken and changed else [0] * 9
        self.step("changed_by_itself", got and kept and apart[4] > 3 and max(apart[0], apart[2], apart[6], apart[8]) < 3, took,
                  f"{os.path.basename(old)} -> {[os.path.basename(c['media']) for c in now]}, place and length kept: {bool(kept)}; middle apart by {apart[4]}, corners {[apart[i] for i in (0, 2, 6, 8)]}")

        # The open comp onto the timeline, with its sound.
        self.script("""for (var i = 1; i <= app.project.numItems; i++) { var c = app.project.item(i); if (c instanceof CompItem && c.name == "片头") { c.openInViewer(); } } 1""")
        time.sleep(1.5)
        end = max(c["end"] for c in self.clips())
        at = end + 0.4 if not self.real else sorted(self.clips(bae=False), key=lambda c: c["start"])[2]["start"] + 1
        self.pr("playhead", ticks=str(round(at * 25) * TICKS // 25))
        time.sleep(1)
        self.mark("place")
        self.said()
        tracks = {(c["track"], round(c["start"], 2)): os.path.basename(c["media"]) for c in self.clips("audio")}
        self.press("#place")
        got, took = self.until(lambda: [c for c in self.clips(bae=True) if abs(c["start"] - round(at * 25) / 25) < 0.05] or self.title().startswith("没有完成"), 240, 0.5)
        said = self.said()
        self.say("Premiere said:", said)
        picture = [c for c in self.clips(bae=True) if abs(c["start"] - round(at * 25) / 25) < 0.05]
        sound = [c for c in self.clips("audio", bae=True) if abs(c["start"] - round(at * 25) / 25) < 0.05]
        left = {(c["track"], round(c["start"], 2)): os.path.basename(c["media"]) for c in self.clips("audio")}
        unit = next((json.loads(r).get("seconds") for n, r in said if n == "place" and r.startswith("{")), None)
        loud = self.loud(picture[0]["media"]) if picture else -999.0
        good = len(picture) == 1 and len(sound) == 1 and loud > -20 and all(left.get(k) == v for k, v in tracks.items())
        self.step("placed_with_sound", good, took, f"{self.title()}; picture {[(c['track'], c['start'], c['end']) for c in picture]}, sound {[(c['track'], c['start'], c['end']) for c in sound]}, "
                  f"its sound up to {loud} dB; time taken as {'seconds' if unit else 'ticks' if unit is False else '?'}; other sounds untouched: {all(left.get(k) == v for k, v in tracks.items())}")
        self.frame("title", at + 1.5)

        # Saved, closed, opened again.
        self.mark("save")
        listed = lambda: sorted((c["kind"], c["track"], round(c["start"], 2), round(c["end"], 2), c["off"], os.path.basename(c["media"]), c["offline"]) for c in self.pr("state")["clips"])
        before = listed()
        t = time.time()
        project = self.pr("save")["project"]
        self.say(self.pr("close"))
        time.sleep(2)
        self.say(self.pr("open", project=js(project)))
        got, _ = self.until(lambda: (lambda n: n if n == before else None)(self.quietly(listed)), 60, 1)
        after = got or self.quietly(listed)
        self.step("opened_again", got and not any(c[6] for c in after), time.time() - t, f"{len(before)} clips before, {len(after or [])} after, the same: {after == before}")
        # And still connected: a change comes into the project that was opened again.
        old = [c["media"] for c in self.clips(bae=True)]
        t = time.time()
        self.script("""for (var i = 1; i <= app.project.numItems; i++) { var c = app.project.item(i); if (c instanceof CompItem && c.name == "片头") { c.layer("底条").source.mainSource.color = [0.10, 0.45, 0.85]; } } 1""")
        got, _ = self.until(lambda: self.quietly(lambda: [c for c in self.clips(bae=True) if c["media"] not in old]), 240, 0.3)
        self.step("changed_after_opening", got, time.time() - t, f"{[os.path.basename(c['media']) for c in got or []]}")
        self.frame("title_blue", at + 1.5)
        self.mark("end")
        time.sleep(2)
        self.shot("last")

    def quietly(self, f):
        try:
            return f()
        except (RuntimeError, OSError):
            return None

    def share_link(self):
        """The panel looks for BAE's port in the user's own folder; this BAE has a home of its own."""
        own = os.path.join(self.home, "state", "premiere-link.json")
        there, _ = self.until(lambda: os.path.exists(own), 30)
        self.say("BAE listens for the panel:", bool(there))
        if self.real:
            self.link = os.path.join(os.environ["LOCALAPPDATA"], "BAE", "State", "premiere-link.json")
            if os.path.exists(self.link):
                raise Stop("a BAE of the user's listens already: " + self.link)
        else:
            self.link_home = os.path.join(self.out, "appdata")
            self.link = os.path.join(self.link_home, "Local", "BAE", "State", "premiere-link.json")
        self.made = []
        folder = os.path.dirname(self.link)
        while not os.path.isdir(folder):
            self.made.append(folder)
            folder = os.path.dirname(folder)
        os.makedirs(os.path.dirname(self.link), exist_ok=True)
        shutil.copyfile(own, self.link)

    def saved_one(self):
        """premiere_check.prproj, with its footage where it is here."""
        text = gzip.open(self.a.sample).read().decode("utf-8").replace("D:\\footage\\", self.footage + "\\")
        subprocess.run([self.a.ffmpeg, "-v", "error", "-y", "-i", os.path.join(self.footage, "clip_a.mov"), "-frames:v", "1", os.path.join(self.footage, "still.png")], creationflags=NOWIN)
        shutil.copyfile(os.path.join(self.footage, "bell.wav"), os.path.join(self.footage, "tone.wav"))
        to = os.path.join(self.out, "Check.prproj")
        with gzip.open(to, "wb") as f:
            f.write(text.encode("utf-8"))
        return to

    def put_extension(self, own):
        """The panel as BAE put it in, and beside it, in the same folder, a page without a window that does what a hand
        does in Premiere. (With Adobe's debug switch on, as it is on that computer, its signature is not looked at.)"""
        to = os.path.join(self.extensions, BUNDLE)
        if os.path.exists(to):
            raise Stop("there is one of that name already: " + to)
        shutil.copytree(own, to)
        self.put = to
        shutil.rmtree(os.path.join(to, "META-INF"))
        file = os.path.join(to, "CSXS", "manifest.xml")
        s = open(file, encoding="utf-8").read()
        s = s.replace("</ExtensionList>", f'<Extension Id="{BUNDLE}.walk" Version="1.0.0" /></ExtensionList>', 1)
        s = s.replace("</DispatchInfoList>", f"""<Extension Id="{BUNDLE}.walk"><DispatchInfo><Resources><MainPath>./walk.html</MainPath></Resources>
          <Lifecycle><AutoVisible>false</AutoVisible><StartOn><Event>com.adobe.csxs.events.ApplicationActivate</Event><Event>applicationActivate</Event></StartOn></Lifecycle>
          <UI><Type>Custom</Type><Geometry><Size><Height>1</Height><Width>1</Width></Size></Geometry></UI></DispatchInfo></Extension></DispatchInfoList>""", 1)
        open(file, "w", encoding="utf-8", newline="\n").write(s)
        open(os.path.join(to, "walk.html"), "w").write("<!doctype html><title>walk</title>")
        ports = "".join(f'<Extension Id="{BUNDLE}.{n}"><HostList><Host Name="PPRO" Port="{p}"/></HostList></Extension>' for n, p in (("panel", PANEL), ("walk", WALK)))
        open(os.path.join(to, ".debug"), "w").write(f'<?xml version="1.0" encoding="UTF-8"?><ExtensionList>{ports}</ExtensionList>')
        self.say("the panel is in Premiere's folder:", sorted(os.listdir(to)))

    def end(self):
        """All of ours, and nothing else, ends and goes."""
        self.write_down()
        if self.film:
            self.say("film:", self.film.end())
        if self.real and "premiere" in self.pids:
            for f in (lambda: self.pr("close"), lambda: self.pr("quit")):
                try:
                    f()
                except Exception as e:  # noqa: BLE001
                    self.say("Premiere:", str(e)[:200])
        for name, pid in reversed(self.pids.items()):
            wait = 60 if name == "premiere" else 0
            if name == "bae":
                self.desk.there(lambda: U.PostMessageW(self.bae_window, 0x10, 0, 0))
                wait = 8
            t = time.time()
            while time.time() - t < wait and self.alive(pid):
                time.sleep(0.5)
            if self.alive(pid):
                subprocess.run(["taskkill", "/F", "/T", "/PID", str(pid)], capture_output=True, creationflags=NOWIN)
                self.say(name, "ended by force" if wait else "ended")
            else:
                self.say(name, "ended by itself")
        if getattr(self, "fake", None):
            self.fake.kill()
        if getattr(self, "link", None):
            for f in [self.link] + getattr(self, "made", []):
                try:
                    os.remove(f) if os.path.isfile(f) else os.rmdir(f)
                except OSError:
                    pass
        if getattr(self, "put", None):
            for _ in range(20):
                shutil.rmtree(self.put, ignore_errors=True)
                if not os.path.exists(self.put):
                    break
                time.sleep(1)
            self.say("Premiere's folder of extensions now:", sorted(os.listdir(self.extensions)))

    def alive(self, pid):
        code = W.DWORD()
        C.windll.kernel32.GetExitCodeProcess(PTR(self.desk.started[pid]), C.byref(code))
        return code.value == 259


def main():
    p = argparse.ArgumentParser()
    p.add_argument("mode", choices=("fake", "real"))
    for n in ("bae", "out"):
        p.add_argument("--" + n, required=True)
    for n in ("bridges", "sample", "premiere", "extensions"):
        p.add_argument("--" + n)
    p.add_argument("--ffmpeg", default="ffmpeg")
    p.add_argument("--desk", default="bae-premiere")
    p.add_argument("--scale", type=float, default=1.0)
    p.add_argument("--fps", type=int, default=15)
    p.add_argument("--least", type=float, default=30, help="GB that can still be committed, below which it ends")
    p.add_argument("--film", action="store_true")
    a = p.parse_args()
    w = Walk(a)
    try:
        w.go()
    except Stop as e:
        w.say("STOPPED:", e)
        w.failed += 1
    except Exception as e:  # noqa: BLE001
        import traceback
        w.say("BROKE:", traceback.format_exc()[-1500:])
        w.failed += 1
        w.shot("broke")
        del e
    finally:
        w.end()
    print("RESULT", "all as it should be" if not w.failed else f"{w.failed} not as they should be", flush=True)
    os._exit(1 if w.failed else 0)


main()
