"""rcwalk.py bae.exe out <item>: the lines of the 0.2.7 candidate list for GitHub's Windows, in the real window."""
import glob, gzip, hashlib, io, json, os, re, runpy, struct, subprocess, sys, time, urllib.request, zipfile
sys.path.insert(0, os.path.join(os.getcwd(), "tools", "windows"))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
exe, out, item = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2]), sys.argv[3]
os.makedirs(out, exist_ok=True)
say = lambda *a: print(*a, flush=True)
from PIL import Image, ImageGrab
import use_mouse as m
from bae_window import CTRL, ENTER, ESC, HOME_NEW_PROJECT, Bae, U, click, until, write
from press_keys import Panels, press
import auto_save as A
picture = os.path.join(out, "picture.png"); Image.new("RGB", (120, 90), (255, 140, 0)).save(picture)
problems = []
def ok(good, text):
    say("   ok " if good else "   BAD", text); None if good else problems.append(text)
def step(d, name, do):
    say("==", name); began = time.time()
    try: do()
    except Exception as e: ok(False, f"{name}: {e!r}"[:500]); d.bae.shot("wrong_" + re.sub(r"\W+", "_", name)[:50]); say("   it names:", [n[0] for n in d.panels.read()][:260])
    say(f"   ({time.time() - began:.0f} s)")
def told(d, source):
    text = d.script(source)
    try: return json.loads(text)["output"]["result"]
    except (ValueError, KeyError): return text[:300]
def start(name, settings={}):
    folder = os.path.join(out, name); os.makedirs(folder, exist_ok=True)
    bae = Bae(exe, folder, {"previews.cache_frames_when_idle": False, **settings}, os.environ.get("WALKLOG", "info"))
    until(bae.endpoint, 60, "endpoint"); time.sleep(6); bae.front(); click(*bae.at_points(HOME_NEW_PROJECT)); time.sleep(4)
    bae.prepared(200); bae.front(); d = m.Mouse(bae, picture); d.scene(); until(lambda: d.rects("Blue.*(Duration Bar|持续时间条)$"), 30, "layer"); d.ready(); None if "appearance.language" in settings else d.pace()
    return bae, d
sha = lambda p: hashlib.sha256(open(p, "rb").read()).hexdigest()
def tap(d, name, inside=None, which=-1): d.hand.click(d.middle(name, inside, which)); d.settle(3)
def choose(d, label, wanted):
    """A menu of a dialog: opened by a click, `wanted` clicked in it."""
    l, t, r, b = max(d.rects(f"^{re.escape(label)}$"), key=lambda q: q[0]); field = r - l > 150; d.hand.click(((l + r) / 2 if field else r + 110, (t + b) / 2)); d.settle(3); d.bae.shot("menu_" + re.sub(r"\W+", "_", label)); found = until(lambda: d.rects(f"^{wanted}$"), 10, None); assert found, f"{wanted} is not in {label}: {[n[0] for n in d.panels.read()][-60:]}"
    l, t, r, b = found[-1]; d.hand.click(((l + r) / 2, (t + b) / 2)); d.settle(3)
def answer(d, name):
    """A button of the question over a dialog: the dialog has one of that name too, further down."""
    until(lambda: len(d.rects(f"^{name}$")) > 1, 30, "question over the dialog"); d.settle(2); d.bae.shot("asked"); l, t, r, b = d.rects(f"^{name}$")[0]; d.hand.click(((l + r) / 2, (t + b) / 2)); until(lambda: len(d.rects(f"^{name}$")) < 2, 30, "question gone"); d.settle(2)
def save_as(d, path):
    until(d.bae.dialog, 20, "window for a file"); time.sleep(1.5); press("Ctrl+A"); write(path); time.sleep(0.7); d.bae.shot("file"); press("Enter"); time.sleep(2)

def tab(d):
    """The tab of the comp's panel: a click there takes the keys to it and changes nothing."""
    l, t, r, b = d.rect("^Composition .*Panel Menu$", (300, 80, 1600, 130)); return l - 18, (t + b) / 2
def i10(): sys.argv = ["auto_save.py", exe, out]; runpy.run_path("tools/windows/auto_save.py", run_name="__main__")

def i11():
    aep = os.path.join(out, "eyes.aep"); open(aep, "wb").write(gzip.open("crates/bae-interop-ae/tests/aep/eyes.aep.gz").read()); was = sha(aep)
    s = A.Session(exe, out); d = m.Mouse(s.bae, picture); d.open(aep); say("   opened:", s.title(), s.bae.comps()); s.bae.shot("opened")
    d.script('app.project.items.addComp("CHANGED", 320, 180, 1, 3, 25); 1'); time.sleep(2); say("   changed:", s.title())
    ok(bool(until(s.copies, 110, None)), f"auto-save copied it: {s.copies()}"); copy = (s.copies() or [""])[-1]
    d.script('app.project.items.addComp("CHANGED AGAIN", 320, 180, 1, 3, 25); 1'); ok(bool(until(lambda: len(s.copies()) > 1, 110, None)), "and after the next change"); copy = (s.copies() or [""])[-1]
    s.kill(); ok(sha(aep) == was, "BAE ended by force: the .aep is as it was")
    s = A.Session(exe, out); asked = s.question(); ok(bool(asked), f"the next start asks: {asked}"); ok(bool(asked) and os.path.basename(copy) in asked, f"about the last copy, {os.path.basename(copy)}"); ok(bool(s.seen), "where a person sees it")
    A.press(ENTER); comps = until(lambda: s.bae.comps(), 60, []); time.sleep(4); d = m.Mouse(s.bae, picture)
    names = told(d, 'var s = []; for (var i = 1; i <= app.project.numItems; i++) s.push(app.project.item(i).name); s.join(" / ")'); s.bae.shot("recovered"); say("   the project has:", names, "| title:", s.title())
    ok("CHANGED AGAIN" in names, "the last copy is open, with the last change"); ok("Eyes" in names, "and all of the project"); ok(sha(aep) == was, "the .aep is as it was")
    s.bae.front(); press("Ctrl+S"); time.sleep(4); s.bae.shot("save"); say("   Ctrl+S: a window for a file:", bool(s.bae.dialog()), "| title:", s.title(), "| the .aep as it was:", sha(aep) == was); s.kill()

def old_bae():
    folder = os.path.join(out, "old"); url = "https://github.com/FELIXDAD/BetterEffects/releases/download/v0.2.6/BAE-0.2.6-x86_64-windows.zip"
    zipfile.ZipFile(io.BytesIO(urllib.request.urlopen(url, timeout=120).read())).extractall(folder)
    return next(p for p in glob.glob(folder + "/**/*.exe", recursive=True) if os.path.basename(p).lower() == "bae.exe")
def copies_in(home): return {p: sha(p) for p in glob.glob(home + "/**/*auto-save*.bae*", recursive=True) if os.path.isfile(p)}
def still(files, home, when):
    now = copies_in(home) if isinstance(home, str) else {p: sha(p) for p in files if os.path.isfile(p)}
    gone = [os.path.basename(p) for p, h in files.items() if now.get(p) != h]; ok(bool(files) and not gone, f"{when}: all {len(files)} copies of 0.2.6 are there as they were" + (f", but {gone}" if gone else ""))
def i12a():
    old = old_bae(); s = A.Session(old, out); s.new_project(); s.works("OLD", 2); home = s.bae.home; s.kill(); files = copies_in(home); say("   0.2.6 ended by force; its copies:", [os.path.relpath(p, home) for p in files])
    s = A.Session(exe, out); say("   0.2.7:", s.title()); asked = s.question(); ok(bool(asked), f"0.2.7 asks about the project 0.2.6 had open: {asked}"); ok(bool(s.seen), "where a person sees it"); A.press(ESC); time.sleep(1)
    still(files, home, "not answered"); s.new_project(); s.works("NEW", 5); still(files, home, "after five copies of a new project"); s.kill()
    s = A.Session(exe, out); asked = s.question(); say("   the next start after that:", asked); s.kill(); still(files, home, "at the end")
def i12b():
    old = old_bae(); s = A.Session(old, out); s.new_project(); s.works("OLD", 1); s.bae.front(); mine = os.path.join(out, "mine.bae"); A.press(CTRL, ord("S")); until(s.bae.dialog, 20, "window for a file"); time.sleep(1.5); write(mine); time.sleep(0.7); A.press(ENTER); ok(bool(until(lambda: os.path.isfile(mine), 30, None)), "saved in 0.2.6"); s.works("SAVED", 2)
    s.bae.front(); A.press(CTRL, ord("S")); time.sleep(4); home = s.bae.home; U.PostMessageW(s.bae.window, 0x10, 0, 0); time.sleep(6); s.bae.shot("closing"); say("   0.2.6 closed as usual:", s.bae.process.poll()); s.bae.process.poll() is None and s.kill()
    files = {**copies_in(home), **copies_in(out)}; say("   its copies:", [os.path.relpath(p, out) for p in files])
    s = A.Session(exe, out); asked = s.question(15); ok(not asked, f"0.2.7 asks nothing after an ordinary end: {asked}")
    s.bae.front(); A.press(CTRL, ord("O")); until(s.bae.dialog, 30, "window to open a file"); time.sleep(1.5); write(mine); time.sleep(0.7); A.press(ENTER); ok(bool(until(lambda: s.bae.comps(), 60, None)), f"the project of 0.2.6 opens: {s.title()}"); time.sleep(3)
    s.works("NEW", 5); still(files, None, "after five copies made by 0.2.7"); ok(A.holds(exe, mine, "SAVED"), "the saved project is as 0.2.6 saved it"); s.kill()

SEEN_TIME = 'var c; for (var i = 1; i <= app.project.numItems; i++) if (app.project.item(i).name == "MOUSE") c = app.project.item(i); '
def boxes(window):
    a = Panels(window); found = a.a.ElementFromHandle(window).FindAll(4, a.a.CreatePropertyCondition(30003, 50002)); return {found.GetElement(i).CurrentName: found.GetElement(i).GetCurrentPropertyValue(30086) == 1 for i in range(found.Length)}
def i25():
    bae, d = start("time"); NAME = "Move time to preview time"
    # The Preview panel, high enough for its settings.
    l, t, r, b = d.rect("^Resize Panels · Preview / "); d.hand.drag(((l + r) / 2, (t + b) / 2), ((l + r) / 2, 700)); d.settle(3); bae.shot("panel")
    if not d.rects(f"^{NAME}$"): d.hand.wheel((1760, 400), -20); d.settle(3); bae.shot("scrolled")
    def play(on):
        for _ in range(2):
            if boxes(bae.window).get(NAME) != on: tap(d, f"^{NAME}$")
        ok(boxes(bae.window).get(NAME) == on, f"“{NAME}” is {'on' if on else 'off'}, by a click"); d.ready("", 0.6); at = d.time(); d.hand.click(tab(d)); time.sleep(0.5); bae.shot("before")
        press("Space"); time.sleep(3); shots = []
        for _ in range(3): shots.append(ImageGrab.grab().convert("RGB")); time.sleep(0.9)
        during = d.time(); press("Space"); d.settle(3); after = d.time(); bae.shot("after"); [s.save(os.path.join(out, "time", f"play_{'on' if on else 'off'}_{i}.png")) for i, s in enumerate(shots)]
        say(f"   time before {at:.3f}, while it plays {during:.3f}, after Space {after:.3f}")
        ok(abs(during - at) < 0.001, "the time stays while it plays"); ok(abs(after - at) > 0.03 if on else abs(after - at) < 0.001, "afterwards the time is " + ("where the preview was" if on else "where it was")); 
        # Under the layers, where only the two lines are.
        s, lines = bae.scale(), []
        for im in shots:
            row = [(px, im.getpixel((px, int(950 * s)))) for px in range(int(540 * s), int(1590 * s))]
            lines.append({"blue": [px for px, c in row if c[2] > 180 and c[0] < 110][:3], "red": [px for px, c in row if c[0] > 170 and c[1] < 110 and c[2] < 110][:3]})
        say("   the lines in three pictures while it plays:", lines); ok(len({tuple(l["blue"]) for l in lines}) == 1 and lines[0]["blue"], "the blue one stays"); ok(len({tuple(l["red"]) for l in lines}) > 1, "the red one goes on")
    step(d, "on: afterwards the time is where the preview was", lambda: play(True)); step(d, "off: the time stays where it is", lambda: play(False)); bae.process.kill()

def i25b():
    """After the stop nothing is touched: does the window come to show it by itself?"""
    bae, d = start("time"); NAME = "Move time to preview time"; l, t, r, b = d.rect("^Resize Panels · Preview / "); d.hand.drag(((l + r) / 2, (t + b) / 2), ((l + r) / 2, 700)); d.settle(3); s = bae.scale()
    def lines(name):
        im = ImageGrab.grab().convert("RGB"); im.save(os.path.join(out, "time", name + ".png")); row = [(px, im.getpixel((px, int(950 * s)))) for px in range(int(540 * s), int(1590 * s))]
        return {"blue": [px for px, c in row if c[2] > 180 and c[0] < 110][:3], "red": [px for px, c in row if c[0] > 170 and c[1] < 110 and c[2] < 110][:3]}
    def play(on, how):
        while boxes(bae.window).get(NAME) != on: tap(d, f"^{NAME}$")
        d.ready("", 0.6); d.hand.click(tab(d)); time.sleep(1); press("Space"); time.sleep(4); say(f"   {how}, plays:", lines(f"{how}_plays"), f"{d.time():.3f}")
        if how.startswith("cached"): press("Space"); time.sleep(6); say("      after the first Space (it plays what is cached):", lines(f"{how}_cached"), f"{d.time():.3f}")
        press("Space"); began = time.time()
        for wait in (0.5, 2, 5, 10): time.sleep(max(0, began + wait - time.time())); say(f"      {wait} s after Space, nothing touched:", lines(f"{how}_{wait}"))
        say("      the time is", f"{d.time():.3f}"); x, y = d.hand.at; d.hand.go((x + 30, y + 200)); time.sleep(3); got = lines(f"{how}_mouse"); say("      the pointer moved:", got); at = d.time(); say("      the time is", f"{at:.3f}"); ok(not got["red"], "the red line is gone after the stop"); ok(abs(at - 0.6) > 0.03 if on else abs(at - 0.6) < 0.001, "the time is where it belongs")
    step(d, "on", lambda: play(True, "on")); step(d, "off", lambda: play(False, "off")); step(d, "off, cached first", lambda: play(False, "cached_off")); step(d, "on, cached first", lambda: play(True, "cached_on")); bae.process.kill()

def i26():
    colors = [(220, 0, 0), (0, 200, 0), (0, 0, 220), (220, 220, 0)]; folder = os.path.join(out, "gif"); os.makedirs(folder, exist_ok=True); ims = [Image.new("RGB", (160, 120), c) for c in colors]; ims[0].save(os.path.join(folder, "anim.gif"), save_all=True, append_images=ims[1:], duration=200, loop=0)
    bae, d = start("g"); d.folder = out
    def drop():
        m.from_explorer(d, (160, 600), "gif", "anim"); d.settle(4); info = told(d, 'var s = []; for (var i = 1; i <= app.project.numItems; i++) { var it = app.project.item(i); if (/anim/.test(it.name)) s.push(it.name + " " + it.width + "x" + it.height + " " + it.duration.toFixed(3) + " s " + it.frameRate + " fps still " + it.mainSource.isStill); } s.join(" / ")'); say("   the project has:", info); ok("anim.gif" in info and "160x120 0.8" in info, "a GIF dragged from the Explorer is an item of 4 frames")
    def play():
        d.script('var g, k; for (var i = 1; i <= app.project.numItems; i++) if (/anim/.test(app.project.item(i).name)) g = app.project.item(i); k = app.project.items.addComp("GIF", 160, 120, 1, 0.8, 5); k.layers.add(g); k.openInViewer(); k.time = 0; 1'); d.settle(4); l, t, r, b = d.rect("^Composition$", m.VIEWER); at = (int((l + r) / 2) + 24, int((t + b) / 2) + 18); still = []
        for f in range(4): d.script(f'app.project.activeItem.time = {f} / 5; 1'); d.settle(3); still.append(ImageGrab.grab().convert("RGB").getpixel(at))
        say("   its frames one by one:", still); near = lambda c: next((i for i, w in enumerate(colors) if all(abs(a - b) < 40 for a, b in zip(c, w))), None); ok([near(c) for c in still] == [0, 1, 2, 3], "each frame has its color")
        d.hand.click(d.middle("^Composition$", m.VIEWER)) ; press("Space"); time.sleep(2); seen = set(); end = time.time() + 6
        while time.time() < end: seen.add(near(ImageGrab.grab().convert("RGB").getpixel(at)))
        press("Space"); say("   while it plays:", seen); ok({0, 1, 2, 3} <= seen, "it plays: all four colors are seen"); bae.shot("played")
    step(d, "dropped", drop); step(d, "played", play); bae.process.kill()

def look(d, x, y): time.sleep(2); d.settle(4); return ImageGrab.grab().convert("RGB").getpixel(tuple(int(v) for v in d.comp(x, y)))
def queue(d):
    """The comp in the render queue, the queue in front."""
    d.ready(); d.hand.click(tab(d)); press("Ctrl+Alt+M") if False else d.menu("Composition", "Add to Render Queue"); d.settle(4)
def output(d, path, set_up, n=None):
    """Output Module Settings by its link, `set_up` in it, OK; where to; rendered; the file."""
    queue(d); link = d.rects("· Output Module$")[-1]; d.hand.click(((link[0] + link[2]) / 2, (link[1] + link[3]) / 2)); d.settle(4); d.bae.shot("module"); set_up(); d.bae.shot("module_set"); tap(d, "^OK$"); until(lambda: not d.rects("^Post-Render Action:$|^Output Color Space:$"), 30, "settings closed"); d.settle(2); to = d.rects("· Output To$")[-1]; d.hand.click(((to[0] + to[2]) / 2, (to[1] + to[3]) / 2)); save_as(d, path); d.settle(3); d.bae.shot("queued"); l, t, r, b = max(d.rects("^Render$"), key=lambda q: q[0]); d.hand.click(((l + r) / 2, (t + b) / 2)); time.sleep(5); d.bae.shot("renders")
    base = re.sub(r"\[#+\]", "*", path); end = time.time() + 240; size = -1
    while time.time() < end:
        time.sleep(4); files = glob.glob(base); now = sum(map(os.path.getsize, files))
        if files and now == size and now > 0: break
        size = now
    d.bae.shot("rendered"); return sorted(glob.glob(base))
def i27():
    bae, d = start("ocio"); d.script('var c, p; for (var i = 1; i <= app.project.numItems; i++) { var it = app.project.item(i); if (it.name == "MOUSE") c = it; if (it.name == "Picture") p = it; } var l = c.layers.add(p); l.name = "Photo"; l.property("Transform").property("Position").setValue([200, 150]); 1'); d.view = None; d.settle(4); colors = {}
    def engine():
        colors["Adobe"] = look(d, 160, 125); d.menu("File", "Project Settings"); tap(d, "^Color$"); bae.shot("color_page"); choose(d, "Color Engine:", "OCIO color managed"); said = until(lambda: [n[0] for n in d.panels.read() if "Another color engine" in n[0]], 30, None); ok(bool(said), f"it asks: {(said or [])[:1]}")
        answer(d, "Cancel"); ok(bool(d.rects("^Color management is off\\.$")), "Cancel: the engine is the one before"); choose(d, "Color Engine:", "OCIO color managed"); answer(d, "OK"); ok(bool(d.rects("^Color management is on, by OCIO\\.$")), "OK: OCIO"); bae.shot("ocio_page")
        choose(d, "OCIO Configuration:", "ACES 1.3 CG v1\\.0"); bae.shot("ocio_config"); tap(d, "^OK$"); d.settle(5); d.view = None; colors["OCIO"] = look(d, 160, 125); bae.shot("ocio_view"); say("   the picture before and with OCIO:", colors); ok(colors["Adobe"] != colors["OCIO"], "the picture changes")
        press("Ctrl+Z"); d.settle(4); colors["undone"] = look(d, 160, 125); ok(colors["undone"] == colors["Adobe"], f"Ctrl+Z: as before {colors['undone']}"); press("Ctrl+Shift+Z"); d.settle(4); ok(look(d, 160, 125) == colors["OCIO"], "Ctrl+Shift+Z: OCIO again")
    def footage():
        d.hand.click(d.row("Picture")); d.settle(2); d.menu("File", "Interpret Footage", "Main"); until(lambda: d.rects("^Main Options$"), 20, "dialog"); tap(d, "^Color$", (690, 180, 1230, 290), 0); until(lambda: d.rects("^Override Media Color Space:$"), 20, "color tab"); bae.shot("footage_color"); l, t, r, b = max(d.rects("^Override Media Color Space:$"), key=lambda q: q[0]); d.hand.click(((l + r) / 2 if r - l > 200 else r + 110, (t + b) / 2)); d.settle(3); names = [n[0] for n in d.panels.read()]; bae.shot("footage_menu"); say("   offered:", [n for n in names if re.search("ACES|sRGB|Raw|Linear", n)][:40]); pick = next(n for n in names if re.search(r"ACEScg|Linear", n)); l, t, r, b = d.rects(f"^{re.escape(pick)}$")[-1]; d.hand.click(((l + r) / 2, (t + b) / 2)); d.settle(2); tap(d, "^OK$"); d.settle(4); colors["taken for " + pick] = look(d, 160, 125); bae.shot("footage_view"); say("  ", colors); ok(colors["taken for " + pick] != colors["OCIO"], f"footage taken for {pick}: the picture changes"); press("Ctrl+Z"); d.settle(4); ok(look(d, 160, 125) == colors["OCIO"], "Ctrl+Z: as before")
    def module():
        got = {}
        for name in ("Working Color Space", "ACES/sRGB"):
            def set_up():
                choose(d, "Format:", "PNG Sequence"); tap(d, "^Color$", None, 0); until(lambda: d.rects("^Output Color Space:$"), 20, "color tab"); bae.shot("module_color")
                if name != "Working Color Space": choose(d, "Output Color Space:", re.escape(name))
            files = output(d, os.path.join(out, f"png_{len(got)}_[#####].png"), set_up); assert files, "nothing was rendered"; im = Image.open(files[0]).convert("RGB"); got[name] = im.getpixel((160, 125)); say("   ", name, len(files), "files,", im.size, got[name])
        view = look(d, 160, 125); say("   the composition's panel shows", view); ok(got["ACES/sRGB"] != got["Working Color Space"], "the output color space changes the file"); ok(all(abs(a - b) <= 3 for a, b in zip(got["ACES/sRGB"], colors["OCIO"])), f"“ACES/sRGB” comes out as the panel shows it {colors['OCIO']}")
    step(d, "the engine", engine); step(d, "footage", footage); step(d, "output module", module); bae.process.kill()

def i27c():
    """Once more with the configuration that comes first, each color read when the window has come to show it."""
    bae, d = start("ocio"); d.script('var c, p; for (var i = 1; i <= app.project.numItems; i++) { var it = app.project.item(i); if (it.name == "MOUSE") c = it; if (it.name == "Picture") p = it; } var l = c.layers.add(p); l.name = "Photo"; l.property("Transform").property("Position").setValue([200, 150]); 1'); d.view = None; time.sleep(8); d.settle(6); at = tuple(int(v) for v in d.comp(160, 125)); grab = lambda: ImageGrab.grab().convert("RGB").getpixel(at)
    def shown(want, what, seconds=40):
        """Until `want` of the color is so, twice in a row."""
        begun = time.time(); end, last, first = begun + seconds, None, None
        while time.time() < end:
            now = grab()
            if want(now) and first is None: first = time.time() - begun
            if want(now) and now == last: break
            last = now; time.sleep(.5)
        ok(want(now) and now == last, f"{what}: {now}, seen after {first if first is None else round(first, 1)} s, nothing touched meanwhile"); return now
    c = {}
    def engine():
        c["plain"] = shown(lambda v: v == (255, 140, 0), "Adobe's engine, no working space: as in the file"); d.menu("File", "Project Settings"); tap(d, "^Color$"); choose(d, "Color Engine:", "OCIO color managed"); answer(d, "OK"); bae.shot("page"); tap(d, "^OK$"); c["ocio"] = shown(lambda v: v != c["plain"] and v != (29, 29, 29), "OCIO, ACES 1.2"); bae.shot("view")
        press("Ctrl+Z"); shown(lambda v: v == c["plain"], "Ctrl+Z"); press("Ctrl+Shift+Z"); shown(lambda v: v == c["ocio"], "Ctrl+Shift+Z")
    def footage():
        d.hand.click(d.row("Picture")); d.settle(2); d.menu("File", "Interpret Footage", "Main"); until(lambda: d.rects("^Main Options$"), 20, "dialog"); tap(d, "^Color$", (690, 180, 1230, 290), 0); until(lambda: d.rects("^Override Media Color Space:$"), 20, "color tab"); d.settle(2); l, t, r, b = max(d.rects("^Override Media Color Space:$"), key=lambda q: q[0]); before = {n[0] for n in d.panels.read()}; d.hand.click(((l + r) / 2 if r - l > 200 else r + 110, (t + b) / 2)); d.settle(3); new = [n for n in d.panels.read() if n[0] not in before]; bae.shot("footage_menu"); pick = next(n for n in new if "ACEScg" in n[0]); say("   picked:", pick[0]); d.hand.click(((pick[1] + pick[3]) / 2, (pick[2] + pick[4]) / 2)); d.settle(2); bae.shot("footage_set"); tap(d, "^OK$"); until(lambda: not d.rects("^Override Media Color Space:$"), 30, "the dialog is gone"); d.settle(3); bae.shot("footage_view"); say("   right after OK:", grab()); shown(lambda v: v not in (c["ocio"], (29, 29, 29), (35, 40, 42)), f"the footage taken for {pick[0]}"); press("Ctrl+Z"); shown(lambda v: v == c["ocio"], "Ctrl+Z")
    def module():
        def set_up(): choose(d, "Format:", "PNG Sequence"); tap(d, "^Color$", None, 0); until(lambda: d.rects("^Output Color Space:$"), 20, "color tab"); choose(d, "Output Color Space:", "ACES/sRGB"); bae.shot("module_color")
        files = output(d, os.path.join(out, "png_[#####].png"), set_up); assert files, "nothing was rendered"; got = Image.open(files[0]).convert("RGB").getpixel((160, 125)); ok(all(abs(a - b) <= 2 for a, b in zip(got, c["ocio"])), f"“ACES/sRGB”: the file has {got}, the composition's panel {c['ocio']}")
    step(d, "the engine", engine); os.environ.get("I27") == "all" and step(d, "output module", module); step(d, "footage", lambda: (d.ready(), footage())); bae.process.kill()

def video_bits(path):
    """An MP4's video: bits a second, and of every second."""
    data = open(path, "rb").read()
    def kids(a, b):
        while a + 8 <= b:
            size, kind = struct.unpack(">I4s", data[a:a + 8]); head = 8
            if size == 1: size, head = struct.unpack(">Q", data[a + 8:a + 16])[0], 16
            if size == 0: size = b - a
            yield kind, a + head, a + size; a += size
    def find(a, b, *path):
        for kind, x, y in kids(a, b):
            if kind == path[0]: return (x, y) if len(path) == 1 else find(x, y, *path[1:])
    moov = find(0, len(data), b"moov")
    for kind, a, b in kids(*moov):
        if kind != b"trak": continue
        h = find(a, b, b"mdia", b"hdlr")
        if data[h[0] + 8:h[0] + 12] != b"vide": continue
        x = find(a, b, b"mdia", b"mdhd")[0]; scale = struct.unpack(">I", data[x + 12:x + 16])[0] if data[x] == 0 else struct.unpack(">I", data[x + 20:x + 24])[0]
        s = find(a, b, b"mdia", b"minf", b"stbl", b"stsz")[0]; same, n = struct.unpack(">II", data[s + 4:s + 12]); sizes = [same] * n if same else list(struct.unpack(f">{n}I", data[s + 12:s + 12 + 4 * n]))
        t = find(a, b, b"mdia", b"minf", b"stbl", b"stts")[0]; k = struct.unpack(">I", data[t + 4:t + 8])[0]; ticks = [e for i in range(k) for c, dt in [struct.unpack(">II", data[t + 8 + 8 * i:t + 16 + 8 * i])] for e in [dt] * c]; secs = sum(ticks) / scale; per = {}; at = 0
        for z, dt in zip(sizes, ticks): per[int(at / scale)] = per.get(int(at / scale), 0) + z * 8; at += dt
        return sum(sizes) * 8 / secs, [round(v / 1e6, 1) for v in per.values()], n
def i28():
    bae, d = start("cbr"); got = {}
    d.script('for (var i = app.project.numItems; i > 0; i--) if (app.project.item(i).name == "MOUSE") app.project.item(i).remove(); var c = app.project.items.addComp("MOUSE", 1280, 720, 1, 3, 25), l = c.layers.addSolid([0.5, 0.5, 0.5], "Noise", 1280, 720, 1); var n = l.property("Effects").addProperty("ADBE Noise"); n.property(1).setValue(60); c.openInViewer(); 1'); d.settle(4); bae.shot("noise")
    def one(kind):
        def set_up():
            choose(d, "Format:", "H\\.264"); tap(d, "^Format Options\\.\\.\\.$", None, 0); until(lambda: d.rects("^CBR$"), 30, "H.264 Options"); bae.shot("options"); tap(d, "^CBR$" if kind == "CBR" else "^VBR, 1 pass$"); rate = max(d.rects("^Target Bitrate \\[Mbps\\]:$"), key=lambda q: q[0]); d.hand.click(((rate[0] + rate[2]) / 2, (rate[1] + rate[3]) / 2)); time.sleep(0.5); press("Ctrl+A"); write("8"); press("Tab"); d.settle(2); bae.shot("options_set"); tap(d, "^OK$"); until(lambda: not d.rects("^CBR$"), 30, "options closed"); d.settle(2); said = [n[0] for n in d.panels.read() if "Target" in n[0] and "Mbps" in n[0]]; say("   the module says:", said); ok(any(kind in s and re.search(r"\b8\b", s) for s in said), f"{kind}, 8 Mbps is in the module's settings")
        files = output(d, os.path.join(out, f"{kind.lower()}.mp4"), set_up); assert files, "nothing was rendered"; rate, per, n = video_bits(files[0]); got[kind] = rate; say(f"   {kind}: {n} frames, {rate / 1e6:.2f} Mbps on the whole; each second: {per}; the queue says:", [x[0] for x in d.panels.read() if re.search("CBR|VBR|bit ?rate|Done", x[0], re.I)][:8])
        if kind == "CBR": ok(abs(rate / 8e6 - 1) < 0.2, f"CBR at 8 Mbps comes out at {rate / 1e6:.2f}")
    def kept():
        """Settings closed with OK and opened again."""
        queue(d); opened = lambda: (lambda q: (d.hand.click(((q[0] + q[2]) / 2, (q[1] + q[3]) / 2)), until(lambda: d.rects("^Format Options\\.\\.\\.$"), 30, "settings"), d.settle(2)))(d.rects("· Output Module$")[-1])
        opened(); choose(d, "Format:", "H\\.264"); tap(d, "^Format Options\\.\\.\\.$", None, 0); until(lambda: d.rects("^CBR$"), 30, "H.264 Options"); tap(d, "^CBR$"); tap(d, "^OK$"); until(lambda: not d.rects("^CBR$"), 30, "options closed"); d.settle(2); tap(d, "^OK$"); until(lambda: not d.rects("^Post-Render Action:$"), 30, "settings closed"); d.settle(2)
        opened(); bae.shot("module_again"); said = [n[0] for n in d.panels.read() if "Mbps" in n[0]]; ok(any("CBR, Target" in s for s in said), f"opened again it is CBR still: {said}"); tap(d, "^Cancel$")
    step(d, "CBR", lambda: one("CBR")); step(d, "VBR", lambda: one("VBR")); step(d, "kept after OK", kept)
    try: bae.process.kill()
    except OSError: pass
def i28r():
    """The rate itself, with a picture like a shot's: a texture that moves, ten seconds; by the same package's `bae render`."""
    from PIL import ImageFilter, ImageChops
    import random
    w, h = 2000, 1120; random.seed(7); base = Image.new("RGB", (w, h), (120, 110, 100))
    for blur, strength in ((60, 0.5), (12, 0.35), (2, 0.25)): base = Image.blend(base, Image.frombytes("RGB", (w // 4, h // 4), random.randbytes(w // 4 * (h // 4) * 3)).resize((w, h), Image.BICUBIC).filter(ImageFilter.GaussianBlur(blur)), strength)
    shot = os.path.join(out, "texture.png"); base.save(shot); bae, d = start("rate"); mine = os.path.join(out, "rate.bae").replace("\\", "/")
    say("   made:", told(d, 'var f = app.project.importFile(new ImportOptions(new File(' + json.dumps(shot.replace("\\", "/")) + '))), c = app.project.items.addComp("RATE", 1280, 720, 1, 10, 25), l = c.layers.add(f), p = l.property("ADBE Transform Group").property("ADBE Position"); p.setValueAtTime(0, [1000, 560]); p.setValueAtTime(10, [280, 160]); app.project.save(new File(' + json.dumps(mine) + ')); "saved"')); until(lambda: os.path.isfile(mine), 30, "project"); path = next(c for c in bae.comps() if "RATE" in c); time.sleep(2); bae.process.kill(); time.sleep(1)
    for mode in ("cbr", "vbr"):
        to = os.path.join(out, f"rate_{mode}.mp4"); began = time.time(); r = subprocess.run([exe, "render", mine, "--comp", path, "--frames", "all", "--format", "h264", "--bitrate", "2", "--bitrate-mode", mode, "-o", to, "--json"], capture_output=True, text=True, timeout=900); say(f"   {mode}: ended {r.returncode} after {time.time() - began:.0f} s", re.findall(r'"constant_bit_rate":\s*\w+|"warnings":[^\]]*\]', r.stdout), r.stderr[-200:].strip())
        rate, per, n = video_bits(to); say(f"      {n} frames, {rate / 1e6:.2f} Mbps on the whole; each second: {per}"); ok(abs(rate / 2e6 - 1) < 0.15, f"{mode}: 2 Mbps asked for, {rate / 1e6:.2f} given")
# ---- what the issues ask for, with the release ----
NAMES = 'var s = []; for (var i = 1; i <= app.project.numItems; i++) s.push(app.project.item(i).name); s.join(" / ")'
def again(name, project):
    """BAE from anew, `project` opened with Ctrl+O."""
    folder = os.path.join(out, name); os.makedirs(folder, exist_ok=True); b = Bae(exe, folder, {"previews.cache_frames_when_idle": False}); until(b.endpoint, 60, "endpoint"); time.sleep(6); b.front(); d = m.Mouse(b, picture); d.open(project); b.prepared(120); d.settle(4); return b, d
def c_tabs():
    bae, d = start("tabs"); d.script('var w = ["Alpha", "Bravo", "Charlie"]; for (var i = 0; i < 3; i++) { var c = app.project.items.addComp(w[i], 320, 180, 1, 4, 25); c.layers.addSolid([i / 3, 0.5, 0.2], "S", 100, 100, 1); c.openInViewer(); c.time = i + 0.4; } 1'); time.sleep(4); d.settle(5)
    def tabs(d):
        found = {}
        for n in d.panels.read():
            k = next((w for w in ("MOUSE", "Alpha", "Bravo", "Charlie") if n[0] == w or n[0] == "Timeline " + w), None)
            if k and 730 <= n[2] / d.bae.scale() <= 765 and n[3] > n[1]: found.setdefault(k, (n[1], n[2], n[3], n[4]))
        return sorted(found.items(), key=lambda t: t[1][0])
    order = lambda d: [k for k, _ in tabs(d)]; now = lambda d: json.loads(d.selection()).get("comp") or json.loads(d.selection())
    saved = {}
    def drag():
        was = tabs(d); say("   the tabs:", [k for k, _ in was]); ok(len(was) >= 3, "three compositions are open"); a, b = was[0][1], was[-1][1]; bae.shot("tabs"); d.hand.drag(((a[0] + a[2]) / 2, (a[1] + a[3]) / 2), (b[2] + 20 * bae.scale(), (b[1] + b[3]) / 2)); d.settle(4); bae.shot("tabs_dragged"); got = order(d); ok(got == [k for k, _ in was[1:]] + [was[0][0]], f"the first tab dragged behind the last: {got}")
        l, t, r, b = dict(tabs(d))["Bravo"]; d.hand.click(((l + r) / 2, (t + b) / 2)); d.settle(3); say("   Bravo clicked; the comp now:", str(now(d))[:160]); saved["order"] = order(d)
    def reopen(kind):
        path = os.path.join(out, "tabs." + kind).replace("\\", "/"); say("   saved:", told(d, 'app.project.save(new File(' + json.dumps(path) + ')); "saved"')[:120]); time.sleep(3); ok(os.path.isfile(path), f"tabs.{kind} is there")
        b2, d2 = again("tabs_" + kind, os.path.normpath(path)); got = order(d2); b2.shot("tabs_again"); ok(got == saved["order"], f"opened again: {got}, before {saved['order']}"); at = {}
        for w in ("Alpha", "Bravo", "Charlie"): at[w] = told(d2, f'var t; for (var i = 1; i <= app.project.numItems; i++) if (app.project.item(i).name == "{w}") t = app.project.item(i).time; t.toFixed(2)')
        ok(at == {"Alpha": "0.40", "Bravo": "1.40", "Charlie": "2.40"}, f"each at its own time: {at}"); say("   in front:", told(d2, 'app.project.activeItem ? app.project.activeItem.name : "none"')); b2.process.kill()
    step(d, "a tab dragged", drag); step(d, "saved as .bae and opened again", lambda: reopen("bae")); step(d, "saved as .aep and opened again", lambda: reopen("aep")); bae.process.kill()
FX_OF = 'var c, r = []; for (var i = 1; i <= app.project.numItems; i++) if (app.project.item(i).name == "MOUSE") c = app.project.item(i); for (var i = 1; i <= c.numLayers; i++) { var g = c.layer(i).property("ADBE Effect Parade"), n = []; for (var k = 1; g && k <= g.numProperties; k++) n.push(g.property(k).matchName); r.push(c.layer(i).name + ": " + n.join(", ")); } r.join(" / ")'
def c_right():
    bae, d = start("right")
    def do():
        d.ready('c.layer("Red").selected = true'); say("   before:", told(d, FX_OF)); d.hand.click(d.layer("Blue"), "right"); time.sleep(3); bae.shot("menu"); x, y = d.hand.at
        for depth, w in enumerate(("Effect", "Blur & Sharpen", "Gaussian Blur")):
            found = until(lambda: [n for n in d.panels.read() if re.search(f"^{re.escape(w)}( ›|\\t.*)?$", n[0]) and n[3] > n[1] and (n[2] > 60 * bae.scale())], 10, None); assert found, f"no {w} in the menu"; _, l, t, r, b = found[-1]; d.hand.go((l + 30, y) if depth else (x, (t + b) / 2)); x, y = (l + r) / 2, (t + b) / 2; d.hand.click((x, y)); time.sleep(2.5); bae.shot("menu_" + str(depth))
        d.settle(4); got = told(d, FX_OF); ok("Blue: ADBE Gaussian Blur 2" in got, f"a layer that was not selected has the effect: {got}"); press("Ctrl+Z"); d.settle(3); ok("Gaussian" not in told(d, FX_OF), "one Ctrl+Z takes it back")
    step(d, "the right button on a layer, Effect", do); bae.process.kill()
def tone(path, secs, rate=48000):
    import math, wave, array
    f = wave.open(path, "wb"); f.setnchannels(2); f.setsampwidth(2); f.setframerate(rate); a = array.array("h")
    for i in range(int(secs * rate)): v = int(20000 * abs(math.sin(math.pi * i / rate)) * math.sin(2 * math.pi * 330 * i / rate)); a.append(v); a.append(v // 3)
    f.writeframes(a.tobytes()); f.close()
def c_wave():
    song = os.path.join(out, "song.wav"); tone(song, 4); bae, d = start("wave")
    def do():
        say("   made:", told(d, FIND_COMP + 'var f = app.project.importFile(new ImportOptions(new File(' + json.dumps(song.replace("\\", "/")) + '))), l = c.layers.add(f); for (var i = 1; i <= c.numLayers; i++) c.layer(i).selected = false; l.selected = true; l.name')); d.settle(4); d.hand.click(d.layer("song.wav")); time.sleep(0.6); press("L"); time.sleep(0.12); press("L"); time.sleep(3); d.settle(5); bae.shot("waveform"); rows = [n[0] for n in d.panels.read() if "song.wav" in n[0]]; say("   its rows:", rows); ok(any("Waveform" in r for r in rows), "LL shows the row of the waveform"); ok(not any("Transform" in r for r in rows), "and no Transform")
    step(d, "a sound, L twice", do); bae.process.kill()
FIND_COMP = 'var c; for (var i = 1; i <= app.project.numItems; i++) if (app.project.item(i).name == "MOUSE") c = app.project.item(i); '
def ticks(w):
    a = Panels(w); f = a.a.ElementFromHandle(w).FindAll(4, a.a.CreatePropertyCondition(30003, 50002)); return [(f.GetElement(i).CurrentName, f.GetElement(i).GetCurrentPropertyValue(30086) == 1, f.GetElement(i).CurrentBoundingRectangle) for i in range(f.Length)]
def c_replace():
    folder = os.path.join(out, "shots"); os.makedirs(folder, exist_ok=True); [Image.new("RGB", (160, 90), (60 * i, 200, 80)).save(os.path.join(folder, f"shot_{i:04}.png")) for i in range(1, 5)]
    bae, d = start("replace"); INFO = 'var r = []; for (var i = 1; i <= app.project.numItems; i++) { var it = app.project.item(i); if (it.mainSource && it.mainSource.file) r.push(it.name + " still " + it.mainSource.isStill + " " + it.duration.toFixed(3) + " s " + it.width + "x" + it.height); } r.join(" / ")'
    def one(sequence):
        say("   before:", told(d, INFO)); row = [n for n in d.panels.read() if n[1] < 320 and re.search("^(Picture|shot_.*)$", n[0]) and n[3] > n[1]][0]; d.hand.click((row[1] + 60, (row[2] + row[4]) / 2)); d.settle(2); d.menu("File", "Replace Footage", "File"); w = until(bae.dialog, 30, "window to choose a file"); time.sleep(2); write(folder); press("Enter"); time.sleep(3)
        _, l, t, r, b = until(lambda: [x for x in Panels(w).read() if x[0].startswith("shot_0002")], 20, "file")[0]; d.hand.click(((l + r) / 2, (t + b) / 2)); time.sleep(1.5); got = [t for t in ticks(w) if t[0]]; say("   its check boxes:", [(n, on) for n, on, _ in got]); bae.shot("replace"); seq = next(t for t in got if "Sequence" in t[0]); ok(seq[1], f"“{seq[0]}” is there and ticked")
        if not sequence: q = seq[2]; d.hand.click((q.left + 10, (q.top + q.bottom) / 2)); time.sleep(1); ok(not next(t for t in ticks(w) if t[0] == seq[0])[1], "a click takes the tick off")
        press("Enter"); time.sleep(3); d.settle(4); after = told(d, INFO); ok(("still false" in after) == sequence, f"{'the whole sequence' if sequence else 'only this picture'}: {after}"); bae.shot("replaced")
    step(d, "with the tick", lambda: one(True)); step(d, "without", lambda: one(False)); bae.process.kill()
def c_particle():
    bae, d = start("particle")
    def do():
        say("   made:", told(d, 'var c = app.project.items.addComp("P", 400, 300, 1, 4, 25), l = c.layers.addSolid([0, 0, 0], "W", 400, 300, 1); l.property("ADBE Effect Parade").addProperty("CC Particle World"); c.openInViewer(); c.time = 0; for (var i = 1; i <= c.numLayers; i++) c.layer(i).selected = false; l.property("ADBE Effect Parade").property(1).matchName')); time.sleep(8); d.settle(8); bae.shot("frame_0"); l, t, r, b = (int(v) for v in d.rect("^Composition$", m.VIEWER)); im = ImageGrab.grab((l, t, r, b)).convert("RGB"); n = sum(1 for p in im.getdata() if max(p) > 90); say("   bright pixels on frame 0:", n)
        png = told(d, 'var c; for (var i = 1; i <= app.project.numItems; i++) if (app.project.item(i).name == "P") c = app.project.item(i); c.time = 0; c.saveFrameToPng(0, new File(' + json.dumps(os.path.join(out, "p0.png").replace("\\", "/")) + ')); "saved"'); time.sleep(4); f = os.path.join(out, "p0.png"); got = sum(1 for p in Image.open(f).convert("RGB").getdata() if max(p) > 40) if os.path.isfile(f) else None; ok(bool(got), f"particles on the first frame: {got} pixels ({png[:80]})")
        g = told(d, 'var c = app.project.items.addComp("G", 200, 200, 1, 2, 25), s = c.layers.addSolid([1, 0, 0], "s", 50, 50, 1), t = c.layers.addText("A"); s.threeDLayer = true; t.threeDLayer = true; var a = s.property("ADBE Plane Options Group"), b = t.property("ADBE Extrsn Options Group"); (a ? a.name + " " + a.numProperties : "none") + " / " + (b ? b.name + " " + b.numProperties : "none")'); ok("none" not in g and "rror" not in g, f"Geometry Options by script: {g}")
    step(d, "CC Particle World and Geometry Options", do); bae.process.kill()
def c_column():
    bae, d = start("column")
    def do():
        x = lambda: d.rect("^Project Columns · Type$")[0]; was = x(); l, t, r, b = d.rect("^Column Width · Name$"); d.hand.drag(((l + r) / 2, (t + b) / 2), ((l + r) / 2 + 60, (t + b) / 2)); d.settle(3); bae.shot("wider"); ok(abs(x() - was - 60) <= 3, f"the Name column dragged 60 wider: the next one is {x() - was} further")
    step(d, "the edge of the Name column", do); bae.process.kill()
def c_prores():
    bae, d = start("prores")
    def do():
        d.script('var c = app.project.items.addComp("PR", 320, 180, 1, 1, 25), l = c.layers.addSolid([1, 0.3, 0], "S", 160, 90, 1); l.property("ADBE Transform Group").property("ADBE Opacity").setValue(50); c.openInViewer(); 1'); d.settle(4); d.hand.click(tab(d)); d.menu("Composition", "Add to Render Queue"); d.settle(4); link = d.rects("· Output Module$")[-1]; arrow = [n for n in d.panels.read() if abs((n[2] + n[4]) / 2 - (link[1] + link[3]) / 2) < 8 and n[3] <= link[0] + 2 and n[1] > link[0] - 40 * bae.scale()]; say("   beside the link:", arrow); d.hand.click((link[0] - 14 * bae.scale(), (link[1] + link[3]) / 2)); time.sleep(3); bae.shot("templates"); tap(d, "^High Quality with Alpha$"); d.settle(3); bae.shot("chosen"); to = d.rects("· Output To$")[-1]; d.hand.click(((to[0] + to[2]) / 2, (to[1] + to[3]) / 2)); path = os.path.join(out, "prores.mov"); save_as(d, path); d.settle(3); l, t, r, b = max(d.rects("^Render$"), key=lambda q: q[0]); d.hand.click(((l + r) / 2, (t + b) / 2)); until(lambda: any(n[0] == "Done" or "Exported to" in n[0] for n in d.panels.read()), 200, "end of the render"); time.sleep(2); bae.shot("rendered"); data = open(path, "rb").read() if os.path.isfile(path) else b""; ok(b"ap4h" in data, f"a ProRes 4444 movie of {len(data)} bytes")
    step(d, "High Quality with Alpha", do); bae.process.kill()
def c_menus():
    bae, d = start("menus")
    def names(): return {n[0] for n in d.panels.read()}
    def one(what, *way):
        def do():
            was = names(); d.menu(*way); time.sleep(2); d.settle(3); new = [n for n in names() - was if n]; bae.shot("menu_" + re.sub(r"\W+", "_", way[-1])); say("   new on the screen:", new[:30]); ok(any(re.search(what, n) for n in new), f"{' > '.join(way)} opens"); press("Esc"); d.settle(2)
        step(d, " > ".join(way), do)
    one("Render Settings", "Edit", "Templates", "Render Settings"); one("Output Module", "Edit", "Templates", "Output Module"); one("Simulat|Profile", "View", "Simulate Output", "Custom"); bae.process.kill()
class Mcp:
    """BAE without a window, asked by scripts"""
    def __init__(self, *more, **env):
        self.p = subprocess.Popen([exe, "mcp", *more], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=open(os.path.join(out, "mcp.txt"), "ab"), text=True, encoding="utf-8", env={**os.environ, **env}); self.n = 0
        self.call("initialize", {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "walk", "version": "1"}}); self.p.stdin.write('{"jsonrpc":"2.0","method":"notifications/initialized"}\n'); self.p.stdin.flush()
    def call(self, method, params):
        self.n += 1; self.p.stdin.write(json.dumps({"jsonrpc": "2.0", "id": self.n, "method": method, "params": params}) + "\n"); self.p.stdin.flush()
        while True:
            line = self.p.stdout.readline()
            if not line: return {"ended": self.p.poll()}
            if json.loads(line).get("id") == self.n: m_ = json.loads(line); return m_.get("result", m_.get("error"))
    def js(self, source):
        r = self.call("tools/call", {"name": "script_run", "arguments": {"source": source}}); t = r["content"][0]["text"] if "content" in r else str(r)
        try: o = json.loads(t)["output"]; return o.get("result") if not o.get("error") else "ERR " + o["error"]
        except Exception: return t[:300]
def frames(b, name, times, over=40):
    got = []
    for t in times:
        f = os.path.join(out, f"{name}_{t:.3f}.png"); os.path.exists(f) and os.remove(f); b.js(f'var c; for (var i = 1; i <= app.project.numItems; i++) if (app.project.item(i).name == "{name}") c = app.project.item(i); c.saveFrameToPng({t}, new File({json.dumps(f)})); 1'); until(lambda: os.path.isfile(f) and os.path.getsize(f) > 100, 60, "png"); time.sleep(.3); got.append(sum(1 for q in Image.open(f).convert("RGB").getdata() if max(q) > over))
    return got
def c_part2():
    b = Mcp()
    def comp(name, w, h, fps, fx, more=""): say("   ", b.js(f'var c = app.project.items.addComp("{name}", {w}, {h}, 1, 4, {fps}), l = c.layers.addSolid([0, 0, 0], "W", {w}, {h}, 1), e = l.property("ADBE Effect Parade").addProperty("{fx}"); {more} "{name} made"'))
    comp("P", 400, 300, 25, "CC Particle World"); g = frames(b, "P", [0, .04, .08, .2, 1]); say("   P 400x300 at frames 0 1 2 5 25:", g, "on the Mac 586 1420 2647 8482 46393"); ok(all(g), "particles on every one of the frames")
    comp("Q", 960, 540, 30, "CC Particle World"); g = frames(b, "Q", [0, 1 / 30, .5]); say("   Q 960x540:", g); ok(all(g), "Q too")
    comp("S", 400, 300, 25, "CC Particle Systems II"); say("   Particle Systems II at 0 .2 1:", frames(b, "S", [0, .2, 1]))
    b.js('app.project.bitsPerChannel = 8; 1'); say("   P at 8 bit:", frames(b, "P", [0, .2])); b.js('app.project.bitsPerChannel = 32; 1'); say("   P at 32 bit:", frames(b, "P", [0, .2])); b.p.stdin.close(); b.p.wait(30); say(open(os.path.join(out, "mcp.txt"), encoding="utf-8", errors="replace").read()[-1500:])
def c_part26():
    """the same with BAE 0.2.6 as it was published"""
    global exe
    z = os.path.join(out, "old.zip"); r = json.loads(urllib.request.urlopen(urllib.request.Request("https://api.github.com/repos/FELIXDAD/BetterEffects/releases/tags/v0.2.6", headers={"Authorization": "Bearer " + os.environ["GH_TOKEN"]})).read()); u = next(a["browser_download_url"] for a in r["assets"] if a["name"].endswith("windows.zip")); open(z, "wb").write(urllib.request.urlopen(u).read()); zipfile.ZipFile(z).extractall(os.path.join(out, "old")); exe = next(p for p in glob.glob(out + "/old/**/*.exe", recursive=True) if os.path.basename(p).lower() == "bae.exe"); say(subprocess.run([exe, "--version"], capture_output=True, text=True).stdout); c_part2()
# ---- the pull requests from outside, the same steps before and after ----
def new_on(d, was): return [n for n in d.panels.read() if n[0] and n[0] not in was]
def names_on(d): return {n[0] for n in d.panels.read()}
def put_value(d, source): return told(d, FIND_COMP + source)
def p_search():
    bae, d = start("search"); KNOWN = ("Picture", "solids", "Green", "Red", "Blue", "Folder", "MOUSE", "Lonely", "Spare")
    put_value(d, 'app.project.items.addComp("Lonely", 100, 100, 1, 1, 25); app.project.importFile(new ImportOptions(new File(' + json.dumps(picture.replace("\\", "/")) + '))).name = "Spare"; 1'); d.settle(4)
    rows = lambda: [n[0] for n in sorted(d.panels.read(), key=lambda n: n[2]) if n[1] < 300 * bae.scale() and 270 * bae.scale() < n[2] < 690 * bae.scale() and n[0] in KNOWN and n[3] > n[1]]
    def field(): l, t, r, b = d.rect("^Search$", (0, 215, 322, 250)); return (l + r) / 2, (t + b) / 2
    def typed(text, shot=None): d.hand.click(field()); time.sleep(.4); press("Ctrl+A"); press("Delete"); (write(text) if text else None); time.sleep(1); d.settle(4); say(f"   “{text}”:", rows()); shot and bae.shot(shot)
    def do():
        say("   everything:", rows())
        for text, shot in (("Red", None), ("mou", None), ("Missing Footage", None), ("unus", "unus"), ("Unused", "unused"), ("used", "used"), ("USED", None), ("", None)): typed(text, shot)
        typed("Unused"); put_value(d, 'for (var i = 1; i <= app.project.numItems; i++) if (app.project.item(i).name == "Spare") c.layers.add(app.project.item(i)); 1'); d.settle(4); say("   Spare put into the comp, “Unused” still typed:", rows()); press("Ctrl+Z"); d.settle(4); say("      undone:", rows()); typed("")
    def lens():
        l, t, r, b = d.rect("^Search$", (0, 215, 322, 250)); was = names_on(d); d.hand.click((14 * bae.scale(), (t + b) / 2)); time.sleep(1); d.settle(3); bae.shot("lens"); new = new_on(d, was); say("   the magnifier clicked, new:", [n[0] for n in new]); one = [n for n in new if n[0] == "Unused"]
        if one: _, l, t, r, b = one[0]; d.hand.click(((l + r) / 2, (t + b) / 2)); d.settle(4); say("      Unused chosen:", rows()); typed("")
        press("Esc")
    step(d, "the search", do); step(d, "the magnifier", lens); bae.process.kill()
def p_columns():
    bae, d = start("columns"); heads = lambda: [n[0].split(" · ")[1] for n in sorted(d.panels.read(), key=lambda n: n[1]) if n[0].startswith("Project Columns · ") and n[3] > n[1]]; at = lambda n: d.rect(f"^Project Columns · {n}$"); mid = lambda q: ((q[0] + q[2]) / 2, (q[1] + q[3]) / 2)
    def do():
        say("   at first:", heads()); bae.shot("first"); a, b = at("Type"), at("Size"); d.hand.drag(mid(a), (b[2] - 6, mid(b)[1])); d.settle(4); say("   Type dragged behind Size:", heads()); bae.shot("dragged"); a, b = at("Size"), at("Type"); d.hand.drag(mid(b), (a[0] + 8, mid(a)[1])); d.settle(4); say("   and back:", heads())
        h = d.hand; a, b = at("Type"), at("Size"); h.go(mid(a)); h.press(); time.sleep(3 * h.frame); h.go((b[2] - 6, mid(b)[1]), 12); time.sleep(4 * h.frame); bae.shot("while"); press("Esc"); time.sleep(3 * h.frame); h.release(); d.settle(4); say("   dragged, Esc before it is let go:", heads())
        a = at("Name"); d.hand.drag(mid(a), (mid(a)[0] + 180, mid(a)[1])); d.settle(3); say("   Name dragged (it stays the first):", heads())
    def old():
        x = at("Type")[0]; l, t, r, b = d.rect("^Column Width · Name$"); d.hand.drag(((l + r) / 2, (t + b) / 2), ((l + r) / 2 + 40, (t + b) / 2)); d.settle(3); say("   Name 40 wider: Type is", at("Type")[0] - x, "further"); was = names_on(d); d.hand.click(mid(at("Type")), "right"); time.sleep(2); d.settle(3); say("   the right button on a header, new:", [n[0] for n in new_on(d, was)][:20]); bae.shot("menu"); press("Esc"); d.settle(2)
        order = lambda: [n[0] for n in sorted(d.panels.read(), key=lambda n: n[2]) if n[1] < 300 and 270 < n[2] < 690 and n[0] in ("Picture", "solids", "Folder", "MOUSE")]; say("   rows:", order()); d.hand.click(mid(at("Name"))); d.settle(3); say("   Name clicked:", order()); d.hand.click(d.row("MOUSE")); d.settle(2); say("   MOUSE clicked: chosen", json.loads(d.selection()).get("items") or str(json.loads(d.selection()))[:160]); d.hand.drag(d.row("Picture"), d.row("Folder")); d.settle(4); say("   Picture dragged into Folder:", put_value(d, 'var r = ""; for (var i = 1; i <= app.project.numItems; i++) if (app.project.item(i).name == "Picture") r = app.project.item(i).parentFolder.name; r')); press("Ctrl+Z"); d.settle(3)
    step(d, "the columns' order", do); step(d, "what was there before", old); bae.process.kill()
def p_wheel():
    bae, d = start("wheel"); res = lambda: put_value(d, 'c.resolutionFactor.join("x")'); shown = lambda: [n[0] for n in d.panels.read() if n[2] > 700 * bae.scale() and n[2] < 735 * bae.scale() and 330 * bae.scale() < n[1] < 530 * bae.scale()]
    def do():
        say("   the bar:", shown()); l, t, r, b = next(n[1:] for n in d.panels.read() if n[0].strip("()") in ("Full", "Auto") and n[2] > 690 * bae.scale()); at = ((l + r) / 2, (t + b) / 2)
        for by in (-1, -1, -1, -1, 1, 1, 1, 1, -2, 2): d.hand.wheel(at, by); d.settle(3); say(f"   the wheel {by:+}: 1/{res()}", shown()[:3])
        bae.shot("bar"); d.hand.click(at); time.sleep(1.5); bae.shot("popup"); was = res(); d.hand.wheel(at, -2); d.settle(3); say("   the wheel while its menu is open:", was, "to", res()); press("Esc"); d.settle(2)
    def old():
        big = lambda: next((n[0] for n in d.panels.read() if re.fullmatch(r"[\d.]+ ?%", n[0]) and n[2] > 690 * bae.scale() and n[1] < 420 * bae.scale()), None) or shown(); mag = lambda: shown()[:1]
        say("   magnification:", mag()); d.hand.wheel(d.comp(200, 150), 1); d.settle(4); say("   the wheel over the picture +1:", mag(), res()); d.hand.wheel(d.comp(200, 150), -1); d.settle(4); say("   -1:", mag(), res()); say("   the resolution's menu:"); l, t, r, b = next(n[1:] for n in d.panels.read() if n[0].strip("()") in ("Full", "Auto") and n[2] > 690 * bae.scale()); was = names_on(d); d.hand.click(((l + r) / 2, (t + b) / 2)); time.sleep(1.5); d.settle(2); say("     ", [n[0] for n in new_on(d, was)]); tap(d, "^Half$"); say("   Half chosen: 1/" + str(res())); bae.shot("half")
    step(d, "the wheel over the resolution", do); step(d, "what was there before", old); bae.process.kill()
def p_reset():
    bae, d = start("reset"); val = lambda: put_value(d, 'var r = c.layer("Red"), f = r.property("ADBE Effect Parade").property("ADBE Fill"), b = r.property("ADBE Effect Parade").property(1); [f.property(7).value, b.property(1).value, r.opacity.value, r.property("ADBE Effect Parade").numProperties].join(" ")'); IN = (0, 100, 320, 725)
    def ready(): d.ready('c.layer("Red").selected = true; c.layer("Red").opacity.setValue(40); var p = c.layer("Red").property("ADBE Effect Parade"); p.property("ADBE Fill").property(7).setValue(0.3); p.property(1).property(1).setValue(25);'); d.effect_controls(); d.settle(3)
    def number_beside(name): _, t, _, b = d.rect(f"^{name}$", IN, -1); y = (t + b) / 2; row = [n for n in d.panels.read() if n[2] <= y <= n[4] and 150 * bae.scale() < n[1] < 320 * bae.scale() and n[4] - n[2] < 26 * bae.scale()]; say("      its row:", [n[0] for n in row][:5]); return (row[0][1] + min(row[0][3], row[0][1] + 40 * bae.scale())) / 2, y
    def right(what, at):
        was, v, resets = names_on(d), val(), {tuple(n) for n in d.panels.read() if n[0] == "Reset"}; d.hand.click(at, "right"); time.sleep(2); d.settle(3); new = [n for n in new_on(d, was)] + [n for n in d.panels.read() if n[0] == "Reset" and tuple(n) not in resets]; say(f"   {what}, the right button, new:", [n[0] for n in new][:14]); bae.shot(re.sub(r"\W+", "_", what)); one = [n for n in new if n[0] == "Reset"]
        if one: _, l, t, r, b = one[0]; d.hand.click(((l + r) / 2, (t + b) / 2)); d.settle(4); say("      Reset:", v, "to", val()); press("Ctrl+Z"); d.settle(4); say("      Ctrl+Z:", val())
        else: press("Esc"); d.settle(2); say("      no Reset; the values", v, "are", val())
    def do():
        ready(); say("   Fill opacity, Brightness, layer opacity, effects:", val()); right("the number of Brightness", number_beside("Brightness")); ready(); right("the number of Opacity", number_beside("Opacity")); ready(); right("the name Brightness", d.middle("^Brightness$", IN, -1)); ready(); right("the head of Fill", d.middle("^Fill$", IN)); ready(); right("the layer's opacity in the Timeline", d.number("Red", "T", "Opacity"))
    def old(): ready(); at = number_beside("Brightness"); v = val(); d.hand.drag(at, (at[0] + 30, at[1])); d.settle(4); say("   the number dragged by 30:", v, "to", val()); press("Ctrl+Z"); d.settle(3); d.hand.click(at); time.sleep(1); press("Ctrl+A"); write("12"); press("Enter"); d.settle(4); say("   clicked, 12 typed:", val()); press("Ctrl+Z"); d.settle(3); say("   Ctrl+Z:", val())
    step(d, "a right click on a value", do); step(d, "what was there before", old); bae.process.kill()
def p_cli():
    b = Mcp(); f = os.path.join(out, "blur.bae").replace("\\", "/"); say("   made:", b.js('var c = app.project.items.addComp("B", 320, 180, 1, 1, 25), a = c.layers.addSolid([1,.4,0], "on", 60, 60, 1), n = c.layers.addSolid([0,.6,1], "off", 60, 60, 1); a.position.setValueAtTime(0, [0,50]); a.position.setValueAtTime(1, [320,50]); n.position.setValueAtTime(0, [0,130]); n.position.setValueAtTime(1, [320,130]); a.motionBlur = true; c.motionBlur = false; app.project.save(new File(' + json.dumps(f) + ')); "saved"')); b.p.stdin.close(); b.p.wait(30)
    def soft(path): im = Image.open(path).convert("RGB"); return [sum(1 for x in range(320) if 20 < max(im.getpixel((x, y))) < 235) for y in (50, 130)]
    for more in ([], ["--motion-blur", "current"], ["--motion-blur", "checked"], ["--motion-blur", "on"], ["--motion-blur", "off"], ["--motion-blur", "nonsense"]):
        o = os.path.join(out, "b_" + (more[-1] if more else "none") + "_####.png"); r = subprocess.run([exe, "render", f, "-c", "B", "--frames", "10-11", "-o", o, *more], capture_output=True, text=True, encoding="utf-8", errors="replace"); g = sorted(glob.glob(o.replace("####", "*"))); say("  ", more, "ended", r.returncode, "soft pixels of the layer with the switch and the one without:", soft(g[0]) if g else None, "sha", sha(g[0])[:10] if g else "", "" if r.returncode == 0 else r.stderr.strip()[-260:])
    say("   help:", [l.strip() for l in subprocess.run([exe, "render", "--help"], capture_output=True, text=True, encoding="utf-8").stdout.splitlines() if "blur" in l.lower()])
def p_many():
    """5000 layers: what an edit costs with “Unused” typed and without"""
    bae, d = start("many"); say("   made:", put_value(d, 'var m = app.project.items.addComp("Many", 100, 100, 1, 4, 25), s = c.layer("Red").source; for (var i = 0; i < 5000; i++) { var l = m.layers.add(s); l.enabled = false; } m.numLayers')); d.settle(8)
    def cost(what): t = time.time(); [d.script('var m; for (var i = 1; i <= app.project.numItems; i++) if (app.project.item(i).name == "Many") m = app.project.item(i); m.layer(%d).opacity.setValue(%d); 1' % (k + 1, 20 + k)) for k in range(12)]; d.selection(); say(f"   {what}: {(time.time() - t) / 12 * 1000:.0f} ms an edit")
    def do(): cost("nothing typed"); l, t, r, b = d.rect("^Search$", (0, 215, 322, 250)); d.hand.click(((l + r) / 2, (t + b) / 2)); write("Unused"); d.settle(6); cost("“Unused” typed"); cost("again"); bae.shot("many")
    step(d, "5000 layers", do); bae.process.kill()
def p_fxpanel(): tool(".github/smallwalk.py", "fxpanel")
def p_effects(): tool(".github/smallwalk.py", "effects")
def p_project(): tool(".github/smallwalk.py", "project")
def p_viewer(): tool(".github/smallwalk.py", "viewer")
def c_asm():
    """What Windows' compiler makes of the particles' shader, optimized and not."""
    d_ = "crates/bae-effects/src/categories/simulation/particles/"; w = os.path.join(out, "p.wgsl"); open(w, "w", encoding="utf-8").write("".join(open(d_ + n + ".wgsl", encoding="utf-8").read() for n in ("shared", "motion", "sprites", "surfaces", "classic", "systems", "weather", "world", "draw", "shapes")))
    ver = re.search(r'name = "naga"\nversion = "([^"]+)"', open("Cargo.lock", encoding="utf-8").read())[1]; r = subprocess.run(["cargo", "+stable", "install", "naga-cli", "--version", ver, "--locked", "--root", os.path.join(out, "n")], cwd=out, capture_output=True, text=True, encoding="utf-8", errors="replace"); say(r.returncode, r.stderr[-600:]); naga = os.path.join(out, "n", "bin", "naga.exe"); h = os.path.join(out, "p.hlsl")
    r = subprocess.run([naga, w, h, "--shader-model", "51"], capture_output=True, text=True, encoding="utf-8", errors="replace"); say("naga", r.returncode, r.stdout[-500:], r.stderr[-1500:]); fxc = sorted(glob.glob("C:/Program Files (x86)/Windows Kits/10/bin/*/x64/fxc.exe"))[-1]; say(fxc)
    if os.path.isfile(h): open(os.path.join(out, "hlsl.png"), "w", encoding="utf-8").write(open(h, encoding="utf-8").read())
    for e in ("tally", "arrange", "advance_emitter"):
        for name, flags in (("shipped", ["/Ges"]), ("tested", ["/Ges", "/Od"])): r = subprocess.run([fxc, "/nologo", "/T", "cs_5_1", "/E", e, *flags, "/Fc", os.path.join(out, f"{e}_{name}.asm.png"), h], capture_output=True, text=True, encoding="utf-8", errors="replace"); say(e, name, r.returncode, r.stdout[-300:], r.stderr[-900:])
FIX = "D:/fix"
def c_fixstart():
    """On this machine, beside the walk: the test of the particles compiled as shipped, with the old shader and with the new one."""
    r = subprocess.run([r"C:\Program Files\Git\bin\bash.exe", "-c", f"rm -rf {FIX}; git clone -q --depth 1 -b tmp/sf-fix https://github.com/$GITHUB_REPOSITORY {FIX} && cd {FIX} && git log -1 --format=%h"], capture_output=True, text=True); say(r.stdout, r.stderr[-500:])
    script = f"""cd {FIX}; T='cargo test --locked -p bae-effects --test simulation -- particles_begin_with rain'; cp crates/bae-effects/src/categories/simulation/particles/draw.wgsl new.wgsl; cp .github/old.wgsl crates/bae-effects/src/categories/simulation/particles/draw.wgsl; echo '#### old shader'; $T; cp new.wgsl crates/bae-effects/src/categories/simulation/particles/draw.wgsl; echo '#### new shader'; $T; echo '#### all of it'; cargo test --locked -p bae-effects --test simulation; echo '#### the module of bae-render'; cargo test --locked -p bae-render --lib module; echo '#### END'"""
    subprocess.Popen([r"C:\Program Files\Git\bin\bash.exe", "-c", script], stdout=open(FIX + ".txt", "wb"), stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, creationflags=0x00000208)
def c_fixwait():
    for _ in range(165):
        t = open(FIX + ".txt", encoding="utf-8", errors="replace").read()
        if "#### END" in t: break
        time.sleep(5)
    say("   " + "\n   ".join(l[:400] for l in t.splitlines() if re.match(r"####|test |error|thread|assert|  *(left|right)|failures", l))[-6000:]); say("   last:", t[-300:])
def fx_part(n):
    r = subprocess.run([sys.executable, "-W", "ignore", ".github/shipped_shaders.py", exe, os.path.join(out, "fx"), "--part", f"{n}/4"], capture_output=True, text=True, encoding="utf-8", errors="replace"); say("   " + r.stdout.replace("\n", "\n   "), r.stderr[-1500:])
def c_fx1(): fx_part(1)
def c_fx2(): fx_part(2)
def c_fx3(): fx_part(3)
def c_fx4(): fx_part(4)
def c_edge():
    folder = os.path.join(out, "edge"); zipfile.ZipFile(io.BytesIO(urllib.request.urlopen("https://github.com/user-attachments/files/36886140/BAE-0.2.5-Edge-repro.zip", timeout=60).read())).extractall(folder); aep = next(iter(glob.glob(folder + "/**/Edge.aep", recursive=True))); r = subprocess.run([exe, "render", aep, "-c", "Edge", "--frames", "0-5", "-o", os.path.join(out, "edge_####.png"), "--json"], capture_output=True, text=True, timeout=300); say("   ended", r.returncode, r.stderr[-300:]); got = [Image.open(f).convert("RGB").getpixel((159, 90)) for f in sorted(glob.glob(os.path.join(out, "edge_*.png")))]; say("   at (159, 90):", got, "AE: 0 173 0 173 0 97"); ok([abs(g[0] - w) <= 2 for g, w in zip(got, (0, 173, 0, 173, 0, 97))] == [True] * 6, "the six frames are as AE has them there")
def c_old():
    aep = os.path.join(out, "old.aep"); open(aep, "wb").write(gzip.open("crates/bae-interop-ae/tests/aep/ae18.aep.gz").read()); was = sha(aep); bae, d = again("old", aep); say("   opened:", A.C and told(d, NAMES)); to = os.path.join(out, "comp_only.aep").replace("\\", "/"); said = told(d, 'app.project.items.addComp("BAE_Check", 320, 180, 1, 2, 25); app.project.save(new File(' + json.dumps(to) + ')); "saved"'); time.sleep(3); ok(os.path.isfile(to), f"an empty composition added, saved under a new name: {said[:100]}"); bae.shot("old"); ok(sha(aep) == was, "the old file is as it was"); bae.process.kill()
def tool(script, *more):
    r = subprocess.run([sys.executable, script, exe, out, *more], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=1200); say("\n".join("   " + l[:300] for l in r.stdout.splitlines() if "RESULT" in l or l.startswith(("==", "   "))), r.stderr[-300:]); ok(r.returncode == 0, f"{os.path.basename(script)} ended with {r.returncode}")
def c_import():
    aep = os.path.join(out, "eyes.aep"); open(aep, "wb").write(gzip.open("crates/bae-interop-ae/tests/aep/eyes.aep.gz").read()); tool("tools/windows/import_from_ae.py", aep)
def c_own():
    aep = os.path.join(out, "eyes.aep"); open(aep, "wb").write(gzip.open("crates/bae-interop-ae/tests/aep/eyes.aep.gz").read()); tool("tools/windows/own_folders.py", aep)
def c_space(): tool(".github/smallwalk.py", "space2")
def c_files(): tool(".github/smallwalk.py", "files")

def named_project(d):
    """A comp “Names” with a solid, a camera, a text layer and one whose expressions name them all; what they say."""
    return told(d, 'var p = app.project, c = p.items.addComp("Names", 400, 300, 1, 4, 25), n = p.items.addComp("Inner", 100, 100, 1, 4, 25); c.layers.addSolid([0,1,0], "Plate", 80, 80, 1); c.layers.addText("Hello"); c.layers.add(n); var r = c.layers.addSolid([1,0,0], "Reader", 50, 50, 1); r.opacity.expression = \'comp("Inner").width / 2\'; r.rotation.expression = \'thisComp.layer("Plate").width / 10\'; r.position.expression = \'[thisComp.layer("Hello").opacity, thisComp.layer("Inner").width]\'; for (var i = 1; i <= c.numLayers; i++) c.layer(i).selected = false; c.openInViewer(); c.time = 0; "made"')
SAYS = 'var c; for (var i = 1; i <= app.project.numItems; i++) if (app.project.item(i).name == "Names") c = app.project.item(i); var r, s = [], q = []; for (var i = 1; i <= c.numLayers; i++) { s.push(c.layer(i).name); if (c.layer(i).name == "Reader") r = c.layer(i); } var P = [r.opacity, r.rotation, r.position]; for (var i = 0; i < 3; i++) { P[i].value; q.push(P[i].expression + (P[i].expressionError ? " ERROR" : "")); } s.join(", ") + " | " + q.join(" | ")'
def r_names():
    """Names changed as people do: Enter in the Timeline, Composition Settings, typing in the picture; the expressions go along, one Ctrl+Z brings all back."""
    bae, d = start("names", {}); say("  ", named_project(d)); d.view = None; d.settle(5); first = told(d, SAYS); say("   at first:", first)
    def back(what): press("Ctrl+Z"); d.settle(4); now = told(d, SAYS); ok(now == first, f"{what}, one Ctrl+Z: {'as before' if now == first else now}")
    def in_timeline():
        d.hand.click(d.middle('^Layer \\d+ “Plate”$')); d.settle(2); press("Enter"); time.sleep(.6); press("Ctrl+A"); write("Board"); press("Enter"); d.settle(4); now = told(d, SAYS); bae.shot("enter"); ok('layer("Board")' in now and "ERROR" not in now and "Plate" not in now, f"Enter on a layer: {now}"); back("Enter")
    def in_settings():
        d.script('for (var i = 1; i <= app.project.numItems; i++) if (app.project.item(i).name == "Inner") app.project.item(i).openInViewer(); 1'); d.settle(3); press("Ctrl+K"); time.sleep(1.5); press("Ctrl+A"); write("Within"); bae.shot("settings"); press("Enter"); d.settle(4); now = told(d, SAYS); ok('comp("Within")' in now and 'layer("Within")' in now and "ERROR" not in now, f"Composition Settings: {now}"); back("Composition Settings")
    def typed():
        d.script('for (var i = 1; i <= app.project.numItems; i++) if (app.project.item(i).name == "Names") app.project.item(i).openInViewer(); 1'); d.settle(3); d.hand.click(d.middle('^Layer \\d+ “Hello”$'), times=2); time.sleep(1.5); press("Ctrl+A"); write("World"); time.sleep(1); d.tool("Selection Tool"); d.settle(4); now = told(d, SAYS); bae.shot("typed"); ok('layer("World")' in now and "World" in now.split("|")[0] and "ERROR" not in now, f"typed over the text: {now}")
        for _ in range(6):
            press("Ctrl+Z"); d.settle(3)
            if told(d, SAYS) == first: break
        ok(told(d, SAYS) == first, "Ctrl+Z: as before")
    step(d, "Enter in the Timeline", in_timeline); step(d, "Composition Settings", in_settings); step(d, "typing", typed); bae.process.kill()
def r_long():
    """What the Timeline costs with texts of 5000 characters: twelve edits and the wheel over it, against the same with short ones."""
    bae, d = start("long"); say("  ", told(d, 'var a = "", p = app.project; for (var i = 0; i < 500; i++) a += "十个字的一段文字啊，"; var n = ["Short", "Long"]; for (var k = 0; k < 2; k++) { var c = p.items.addComp(n[k], 400, 300, 1, 4, 25); for (var i = 0; i < 30; i++) { var l = c.layers.addText(k ? a : "短"); l.enabled = false; } } "made"'))
    def cost(name):
        d.script(f'for (var i = 1; i <= app.project.numItems; i++) if (app.project.item(i).name == "{name}") app.project.item(i).openInViewer(); 1'); d.settle(6); t = time.time()
        for k in range(12): d.script(f'app.project.activeItem.layer({k + 1}).opacity.setValue({20 + k}); 1'); d.selection()
        edits = (time.time() - t) / 12 * 1000; l, t_, r, b = d.rect("^Timeline Layer List$"); t = time.time(); d.hand.wheel(((l + r) / 2, (t_ + b) / 2), -8); d.selection(); wheel = (time.time() - t) * 1000; bae.shot(name); say(f"   {name}: an edit {edits:.0f} ms, eight notches of the wheel {wheel:.0f} ms"); return edits, wheel
    def do():
        s, l = cost("Short"), cost("Long"); s2, l2 = cost("Short"), cost("Long"); ok(min(l[0], l2[0]) < 1.5 * min(s[0], s2[0]) + 5 and min(l[1], l2[1]) < 1.5 * min(s[1], s2[1]) + 30, "long names cost no more than half as much again")
    step(d, "long names", do); bae.process.kill()
def r_mouse():
    aep = os.path.join(out, "eyes.aep"); open(aep, "wb").write(gzip.open("crates/bae-interop-ae/tests/aep/eyes.aep.gz").read()); r = subprocess.run([sys.executable, "tools/windows/use_mouse.py", exe, os.path.join(out, "mouse"), aep, "--only", "onto a comp,mountains,into a folder,New Composition,into the timeline"], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=900); say("\n".join("   " + l[:420] for l in r.stdout.splitlines() if "RESULT" in l), r.stderr[-300:]); ok(r.returncode == 0, f"use_mouse.py ended with {r.returncode}")

def r_zh():
    """In Chinese: an item dragged onto a comp in the list, a comp onto itself, a sound onto New Composition; the mountains and = and -."""
    wav = os.path.join(out, "beat.wav"); import wave; w = wave.open(wav, "wb"); w.setnchannels(1); w.setsampwidth(2); w.setframerate(44100); w.writeframes(bytes(2 * 44100 * 5)); w.close()
    bae, d = start("zh", {"appearance.language": "zh-CN"}); bae.shot("zh"); m.Hand.frame = 0.6
    layers = lambda name: told(d, f'var c = null; for (var i = 1; i <= app.project.numItems; i++) if (app.project.item(i).name == "{name}" && app.project.item(i).numLayers !== undefined) c = app.project.item(i); var s = []; for (var i = 1; c && i <= c.numLayers; i++) s.push(c.layer(i).name + (c.layer(i).selected ? "*" : "")); (c ? c.width + "x" + c.height + " " + c.duration.toFixed(2) + ": " : "none") + s.join(",") + " | active " + app.project.activeItem.name')
    def drop():
        d.ready('c.layer("Blue").selected = true'); first = layers("MOUSE"); say("   at first:", first); d.hand.drag(d.row("Picture"), d.row("MOUSE")); d.settle(4); bae.shot("dropped"); now = layers("MOUSE"); ok(": Picture*," in now and "Blue*" not in now, f"Picture onto MOUSE in the list: {now}"); press("Ctrl+Z"); d.settle(3); back = layers("MOUSE"); ok("Picture" not in back, f"Ctrl+Z: {back}")
        d.hand.drag(d.row("MOUSE"), (d.row("MOUSE")[0] + 40, d.row("MOUSE")[1])); d.settle(3); ok("MOUSE" not in layers("MOUSE").split(" | ")[0], f"MOUSE onto itself: {layers('MOUSE')}")
    def sound():
        told(d, 'app.project.importFile(new ImportOptions(new File(' + json.dumps(wav.replace("\\", "/")) + '))).name'); d.settle(3); names = [n[0] for n in d.panels.read()]; button = next(n for n in names if n in ("新建合成", "New Composition")); d.hand.drag(d.row("beat.wav"), d.middle(f"^{button}$", (0, 680, 330, 730))); t = time.time(); made = lambda: next((x for x in (layers("beat.wav"), layers("beat")) if x.startswith("400x300 5.00")), None)
        while time.time() - t < 40 and not made(): time.sleep(1)
        now = made() or layers("beat.wav"); bae.shot("sound"); ok(now.startswith("400x300 5.00") , f"the sound onto {button}, after {time.time() - t:.0f} s: {now}")
        told(d, 'for (var i = 1; i <= app.project.numItems; i++) if (app.project.item(i).name == "MOUSE") app.project.item(i).openInViewer(); 1'); d.settle(3)
    def zoom():
        d.ready(); bars = lambda: [r[0] for r in d.rects("Blue.*(Duration Bar|持续时间条)$")][:1]; say("   the bar is named:", [n[0] for n in d.panels.read() if "Blue" in n[0]][:12]); whole = [r for r in d.rects("Red.*(Duration Bar|持续时间条)$")][0]; w = whole[2] - whole[0]; at = bars(); d.hand.click(d.middle("^放大（时间）$")); d.settle(3); bae.shot("zoomed"); one = bars(); d.hand.click(d.middle("^缩小（时间）$")); d.settle(3); two = bars(); ok(abs((at[0] - one[0]) / w - .05) < .01 and abs(at[0] - two[0]) < 3, f"大山，小山: the start of Blue at {at}, {one}, {two} of {w} wide")
        d.ready(); press("="); d.settle(3); three = bars(); press("-"); d.settle(3); four = bars(); ok(abs(three[0] - one[0]) < 3 and abs(four[0] - at[0]) < 3, f"= and -: {three}, {four}")
        d.hand.go(d.middle("^放大（时间）$")); time.sleep(1.5); bae.shot("tip")
    step(d, "拖进列表里的合成", drop); step(d, "声音拖到新建合成", sound); step(d, "小山", zoom); bae.process.kill()

def r_color():
    """The picker over an effect's color: typed, dragged and let go, Cancel, OK; when the picture shows it, nothing touched meanwhile."""
    bae, d = start("color"); IN = (0, 100, 320, 725); d.ready('c.layer("Red").selected = true'); d.effect_controls(); d.settle(2); d.view = None; d.comp(1, 1); at = tuple(int(v) for v in d.comp(300, 60)); look = lambda: ImageGrab.grab().convert("RGB").getpixel(at)
    fill = lambda: told(d, 'var c; for (var i = 1; i <= app.project.numItems; i++) if (app.project.item(i).name == "MOUSE") c = app.project.item(i); var v = c.layer("Red").property("Effects").property("ADBE Fill").property(3).value; [Math.round(v[0] * 255), Math.round(v[1] * 255), Math.round(v[2] * 255)].join(",")')
    def until_shown(want, what, seconds=30):
        t = time.time()
        while time.time() - t < seconds and not want(look()): time.sleep(.5)
        now = look(); ok(want(now), f"{what}: {now} after {time.time() - t:.1f} s, nothing touched meanwhile"); return now
    near = lambda c: lambda v: all(abs(a - b) <= 6 for a, b in zip(v, c))
    def picker(): _, y = d.middle("^Color$", IN, -1); d.hand.click((d.part((196, 100, 320, 725))[0], y)); until(lambda: d.rects("^Hex Color$"), 20, "picker"); d.settle(3)
    def typed(hex): d.hand.click(d.middle("^Hex Color$")); press("Ctrl+A"); write(hex); press("Tab")
    def do():
        first = look(); say("   at first the picture has", first, "the project", fill()); picker(); typed("00ff80"); until_shown(near((0, 255, 128)), "typed 00FF80"); bae.shot("typed"); say("   the project meanwhile:", fill())
        o = d.rect("^OK$"); s = bae.scale(); a, b = (o[0] - 270 * s, o[1] + 60 * s), (o[0] - 330 * s, o[1] + 110 * s); d.hand.drag(a, b); let = until_shown(lambda v: not near((0, 255, 128))(v) and not near(first)(v), "a place of the field taken and let go"); time.sleep(6); ok(near(let)(look()), f"6 s later it still has that: {look()}"); bae.shot("let_go")
        d.hand.click(d.middle("^Cancel$")); until_shown(near(first), "Cancel"); say("   the project:", fill())
        picker(); typed("0080ff"); d.settle(2); d.hand.click(d.middle("^OK$")); until_shown(near((0, 128, 255)), "0080FF and OK"); say("   the project:", fill()); press("Ctrl+Z"); until_shown(near(first), "one Ctrl+Z"); say("   the project:", fill())
    step(d, "the picker", do); bae.process.kill()

def r_foot2(): r_foot(slow=True)
def r_foot3(): r_foot(slow=True, last=True)
def r_foot(slow=False, last=False):
    """The Footage panel: the points dragged on the ruler, the grip, Esc, one Ctrl+Z each, the spacebar, the two buttons, a comp of what is dropped."""
    seq = os.path.join(out, "seq"); os.makedirs(seq, exist_ok=True)
    for i in range(75): Image.new("RGB", (160, 90), (i * 3, 255 - i * 3, 40)).save(os.path.join(seq, f"take_{i:03d}.png"))
    bae, d = start("foot"); s = bae.scale(); FRAMES = 75
    say("   imported:", told(d, 'var io = new ImportOptions(new File(' + json.dumps(os.path.join(seq, "take_000.png").replace("\\", "/")) + ')); io.sequence = true; var f = app.project.importFile(io); f.mainSource.conformFrameRate = 25; f.name + " " + f.duration'))
    name = told(d, 'var n = ""; for (var i = 1; i <= app.project.numItems; i++) if (/^take/.test(app.project.item(i).name)) n = app.project.item(i).name; n'); say("   it is called", name)
    show = lambda: (told(d, 'for (var i = 1; i <= app.project.numItems; i++) if (/^take/.test(app.project.item(i).name)) app.project.item(i).openInViewer(); 1'), time.sleep(1), d.settle(4))
    comp = lambda: told(d, 'var c; for (var i = 1; i <= app.project.numItems; i++) if (app.project.item(i).name == "MOUSE") c = app.project.item(i); var s = []; for (var i = 1; i <= c.numLayers; i++) { var l = c.layer(i); s.push(l.name + (l.selected ? "*" : "") + " " + l.startTime.toFixed(2) + " " + l.inPoint.toFixed(2) + "-" + l.outPoint.toFixed(2)); } s.join(" | ")')
    def marks():
        text = bae.tool("stage_describe", root="/", detail="full", max_chars=200000); found = [re.search(a + r": (f?)(\d+(?:\.\d+)?)", text) for a in ("footage:in", "footage:out")]
        return [round(float(f.group(2)) / (25 if f.group(1) else 1), 3) if f else None for f in found]
    show(); bae.shot("open"); y = d.middle("^Set In Point to Current Time$")[1] - 23 * s; L, _, R, _ = d.part((321, 0, 1600, 1)); say("   the ruler is at", y, "from", L, "to", R, "; names:", [n[0] for n in d.panels.read() if "Point" in n[0] or "Edit" in n[0]])
    press_in = lambda: (d.hand.click(d.middle("^Set In Point to Current Time$")), d.settle(3)); press_out = lambda: (d.hand.click(d.middle("^Set Out Point to Current Time$")), d.settle(3)); axis = {}
    def head_x():
        strip = ImageGrab.grab((int(L), int(y - 11 * s), int(R), int(y - 11 * s + 3))).convert("RGB"); w = strip.size[0]; px = list(strip.getdata()); xs = [n % w for n, (r, g, b) in enumerate(px) if abs(r - 64) < 26 and abs(g - 150) < 26 and abs(b - 243) < 26]
        run, best = [], []  # (The widest: the frame of the panel with the keys is as blue, one point wide.)
        for x in sorted(set(xs)): run = run + [x] if run and x == run[-1] + 1 else [x]; best = run if len(run) > len(best) else best
        return int(L) + (best[0] + best[-1]) / 2 + .5 if len(best) > 3 else None
    def calibrate():
        a, b = L + (R - L) * .3, L + (R - L) * .7
        d.hand.click((a, y)); press_in(); xa = head_x() or a; d.hand.click((b, y)); press_out(); xb = head_x() or b; i, o = marks(); say("   the points are", i, o, "the indicator was at", xa, xb); assert i and o, "no points"
        # (Where the indicator is, not where the click was: it goes to the nearest frame.)
        axis["k"] = (xb - xa) / (o - .04 - i); axis["at"] = lambda t: xa + (t - i) * axis["k"]; axis["i"], axis["o"] = i, o; bae.shot("points"); ok(.7 < i < 1.1 and 1.9 < o < 2.3, f"{{ and }} at 30 % and 70 %: {i}, {o}")
    near = lambda v, want, by=.05: v is not None and abs(v - want) <= by
    def drags():
        at = axis["at"]; i, o = axis["i"], axis["o"]; d.hand.click((at(2.7), y)); d.settle(2)
        d.hand.drag((at(i), y), (at(.4), y)); d.settle(3); now = marks(); bae.shot("in_dragged"); ok(near(now[0], .4) and near(now[1], o), f"the left end dragged to 0.4: {now}"); press("Ctrl+Z"); d.settle(3); ok(marks() == [i, o], f"one Ctrl+Z: {marks()}")
        d.hand.drag((at(o), y), (at(2.4), y)); d.settle(3); now = marks(); ok(near(now[1], 2.4) and near(now[0], i), f"the right end dragged to 2.4: {now}"); press("Ctrl+Z"); d.settle(3); ok(marks() == [i, o], f"one Ctrl+Z: {marks()}")
        middle = (i + o) / 2; d.hand.drag((at(middle), y), (at(middle + .3), y)); d.settle(3); now = marks(); bae.shot("both_dragged"); ok(near(now[0], i + .3) and near(now[1], o + .3), f"the grip dragged by 0.3: {now}"); press("Ctrl+Z"); d.settle(3); ok(marks() == [i, o], f"one Ctrl+Z: {marks()}")
        h = d.hand; h.go((at(i), y)); h.press(); time.sleep(3 * h.frame); h.go((at(.3), y), 12); time.sleep(4 * h.frame); bae.shot("while_dragged"); press("Esc"); time.sleep(3 * h.frame); h.release(); d.settle(3); ok(marks() == [i, o], f"Esc before it is let go: {marks()}"); bae.shot("esc")
    def head():
        x = head_x(); return round((x - axis["at"](0)) / axis["k"], 2) if x else None
    def plays():
        i, o = axis["i"], axis["o"]; at = axis["at"]
        def seen(t, seconds):
            d.hand.click((at(t), y)); d.settle(2); began = time.time()
            while slow and time.time() - began < 25 and not near(head(), t, .03): time.sleep(.3)
            first = head(); press("Space"); seconds = seconds * 4 if slow else seconds; begun = time.time(); r = []
            while time.time() - begun < seconds: r.append(head()); time.sleep(.03)
            press("Space"); d.settle(2); say(f"   from {t}: the indicator is at {first}, then", r[:: max(1, len(r) // 40)]); return [v for v in r if v is not None]
        r = seen((i + o) / 2 + .2, 4); ok(len(set(r)) > 3 and min(r) >= i - .06 and max(r) <= o + .04, f"played from between them: {min(r)} to {max(r)} of {i} to {o}"); bae.shot("played")
        r = seen(.2, 5); ok(min(r) < i - .3 and max(r) <= o + .04, f"from before them: {min(r)} to {max(r)}")
        r = seen(o + .3, 5); back = [v for v in r if v < o]; ok(max(r) > o + .4 and back and min(r) >= i - .06, f"from after them: up to {max(r)}, then again from {min(back or [9])}")
    def buttons():
        i, o = axis["i"], axis["o"]; first = comp(); say("   at first:", first)
        for title in ("Overlay Edit", "Ripple Insert Edit"):
            show(); d.hand.go(d.middle(f"^{title}$")); time.sleep(1.2); bae.shot("tip_" + title[:4]); d.hand.click(d.middle(f"^{title}$")); d.settle(4); now = comp(); bae.shot(title.replace(" ", "_")); top = now.split(" | ")[0]; begins = float(top.split()[-1].split("-")[0]); ends = float(top.split()[-1].split("-")[1])
            ok(top.startswith(name + "*") and near(ends - begins, o - i) and near(begins, .6), f"{title}: {now}"); press("Ctrl+Z"); d.settle(4); ok(comp().replace("*", "") == first.replace("*", ""), f"one Ctrl+Z: {comp()}")
    def dropped():
        was = told(d, 'var s = []; for (var i = 1; i <= app.project.numItems; i++) s.push(app.project.item(i).name); s.join("|")').split("|"); d.hand.drag(d.row(re.escape(name)), d.middle("New Composition", (0, 680, 330, 730))); d.settle(5); now = told(d, 'var s = []; for (var i = 1; i <= app.project.numItems; i++) s.push(app.project.item(i).name); s.join("|")').split("|"); new = list(now); [new.remove(n) for n in was if n in new]; bae.shot("new_comp"); ok(new == ["take"], f"dropped on New Composition: {new}")
    def after_work_area():
        told(d, m.FIND + "c.openInViewer(); c.workAreaStart = 0.4; c.workAreaDuration = 0.8; c.time = 2; 1"); d.settle(4); t = lambda: float(told(d, m.FIND + "c.time"))
        until(lambda: d.rects("^Composition .*Panel Menu$", (300, 80, 1600, 130)), 40, None); time.sleep(4 if slow else 0); d.hand.click(tab(d)); d.settle(2); d.settle(8 if slow else 2); first = t(); press("Space"); time.sleep(12 if slow else 1.3); press("Space"); d.settle(8 if slow else 3); now = t(); bae.shot("after_work_area"); ok(near(first, 2) and now > 2.02, f"the spacebar with the indicator at {first}, after the work area: it is at {now} after {12 if slow else 1.3} s")
    last or step(d, "{ and }", calibrate)
    if slow: last or step(d, "the spacebar", plays); step(d, "from after the work area", after_work_area); bae.process.kill(); return
    if "at" in axis: step(d, "dragged on the ruler", drags); step(d, "the spacebar", plays); step(d, "the two buttons", buttons)
    step(d, "a comp of it", dropped); step(d, "from after the work area", after_work_area); bae.process.kill()

def r_esc():
    aep = os.path.join(out, "eyes.aep"); open(aep, "wb").write(gzip.open("crates/bae-interop-ae/tests/aep/eyes.aep.gz").read()); r = subprocess.run([sys.executable, "tools/windows/use_mouse.py", exe, os.path.join(out, "mouse"), aep, "--only", "column's title,New Composition,into the composition"], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=900); say("\n".join("   " + l for l in r.stdout.splitlines()[-40:])); ok(r.returncode == 0, "use_mouse.py")

def r_view():
    """#3064: a view turned with the orbit tool goes along when 3D layers are pre-composed with the real keys: the picture stays, in the comp and in the new one."""
    bae, d = start("view"); NAME = "V3"
    say("   made:", told(d, 'var c = app.project.items.addComp("V3", 400, 300, 1, 4, 25); for (var i = 0; i < 3; i++) { var l = c.layers.addSolid([i == 0 ? 1 : 0, i == 1 ? 1 : 0, i == 2 ? 1 : 0], "S" + i, 80, 80, 1); l.threeDLayer = true; l.property("Transform").property("Position").setValue([120 + 80 * i, 150, -60 + 60 * i]); } c.openInViewer(); c.time = 0; c.numLayers')); time.sleep(3); d.settle(8)
    view = lambda: re.findall(r"default_camera:[a-z_]+: [^;|]*", bae.tool("stage_describe", root="/", detail="full", max_chars=200000))
    box = [int(v) for v in d.part((330, 130, 1590, 690))]; look = lambda: ImageGrab.grab(box).convert("RGB")
    rough = lambda: bool(d.rects("Preview .simplified.", (300, 60, 1920, 760)))
    def real(what):
        t = time.time()
        while time.time() - t < 100 and rough(): time.sleep(2)
        time.sleep(1.5); say(f"   {what}: the real picture after {time.time() - t:.0f} s, still the rough one: {rough()}")
    def differ(a, b): from PIL import ImageChops as I; h = I.difference(a, b).convert("L").histogram(); return sum(h[12:])
    def do():
        at_first = look(); d.tool("Orbit Around Cursor Tool"); mid = ((box[0] + box[2]) / 2, (box[1] + box[3]) / 2); d.hand.drag(mid, (mid[0] + 140, mid[1] + 70)); time.sleep(3); d.tool("Selection Tool"); d.hand.go((box[0] + 5, box[3] + 30)); d.settle(8); turned = look(); was = view(); bae.shot("turned"); ok(len(was) > 0 and differ(at_first, turned) > 400, f"the view is turned: {was}, {differ(at_first, turned)} pixels are others")
        d.hand.click(d.middle("^Timeline Layer List$")); d.settle(3); press("Ctrl+A"); d.settle(3); picked = look(); press("Ctrl+Shift+C"); time.sleep(3); d.settle(6); bae.shot("dialog"); press("Enter"); time.sleep(3); d.hand.click(d.middle("^Timeline Layer List$")); d.settle(3); press("F2"); d.settle(8); told(d, 'var c = app.project.activeItem; for (var i = 1; i <= c.numLayers; i++) c.layer(i).selected = false; 1'); d.settle(6); real("pre-composed"); after = look(); now = view(); bae.shot("precomposed"); n = differ(turned, after); ok(len(now) == 2 * len(was) and now[:len(was)] == now[len(was):], f"both comps have the view: {now}"); ok(n < 60, f"the picture after Pre-compose: {n} pixels are others than before")
        inner = told(d, 'var r = ""; for (var i = 1; i <= app.project.numItems; i++) { var c = app.project.item(i); if (c.numLayers === 3 && c.name != "V3") { c.openInViewer(); r = c.name + " with " + c.numLayers; } } r'); time.sleep(3); d.settle(8); bae.shot("inside_at_first"); real("inside"); d.settle(8); inside = look(); bae.shot("inside"); n = differ(turned, inside); ok(n < 60, f"the new comp, {inner}, opened: {n} pixels are others")
        press("Ctrl+Z"); time.sleep(2); d.settle(6); back = view(); told(d, 'for (var i = 1; i <= app.project.numItems; i++) if (app.project.item(i).name == "V3") app.project.item(i).openInViewer(); 1'); time.sleep(3); d.settle(8); n = differ(turned, look()); layers = told(d, 'var n = 0; for (var i = 1; i <= app.project.numItems; i++) if (app.project.item(i).name == "V3") n = app.project.item(i).numLayers; n'); bae.shot("undone"); ok(back == was and n < 60 and str(layers) == "3", f"one Ctrl+Z: {layers} layers, {back}, {n} pixels are others")
    step(d, "a turned view and Pre-compose", do); bae.process.kill()

def r_open():
    """#3075: comp.openInViewer() in a user's script brings the comp to the front; in an AI's it does not."""
    bae, d = start("open"); front = lambda: "comp" if d.rects("^Composition .*Panel Menu$", (300, 80, 1600, 130)) else ("footage" if d.rects("^Footage .*Panel Menu$", (300, 80, 1600, 130)) else "?")
    code = 'for (var i = 1; i <= app.project.numItems; i++) if (app.project.item(i).name == "MOUSE") app.project.item(i).openInViewer();'
    file = os.path.join(out, "open.jsx"); open(file, "w").write(code)
    def do():
        d.hand.click(d.row("Picture"), times=2); until(lambda: front() == "footage", 30, None); bae.shot("footage"); ok(front() == "footage", f"a double click on the picture: {front()} is in front")
        told(d, code + " 1"); time.sleep(6); d.settle(6); bae.shot("by_an_ai"); ok(front() == "footage", f"opened by an AI's script: {front()} is in front")
        d.menu("File", "Scripts", "Run Script File"); save_as(d, file); until(lambda: front() == "comp", 30, None); d.settle(4); bae.shot("by_the_user"); ok(front() == "comp", f"opened by the user's script: {front()} is in front")
    step(d, "comp.openInViewer()", do); bae.process.kill()
(globals()[item.replace("q_", "p_", 1)] if item[:2] in ("c_", "p_", "q_", "r_") else {"i28r": i28r, "i10": i10, "i11": i11, "i12a": i12a, "i12b": i12b, "i25": i25, "i25b": i25b, "i26": i26, "i27": i27, "i27b": i27, "i27c": i27c, "i28": i28}.get(item))()
if item != "i10": say("RESULT", item, "failed:", len(problems), problems)
