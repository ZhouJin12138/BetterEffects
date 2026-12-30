"""outsidewalk.py bae.exe out before|after: #3016 (folding while searching) and #3017 (the prompt that connects an agent) in BAE's real window."""
import json, os, re, subprocess, sys, time
sys.path.insert(0, os.path.join(os.getcwd(), "tools", "windows"))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
exe, out, which = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2]), sys.argv[3]
os.makedirs(out, exist_ok=True); os.environ.setdefault("BAE_LANG", "en")
from PIL import Image
from bae_window import Bae, until, write
import use_mouse as m
from use_mouse import RIGHT, press
picture = os.path.join(out, "picture.png"); Image.new("RGB", (120, 90), (255, 140, 0)).save(picture)
say = lambda *a, **k: print(*a, flush=True, **k)
bad = []
def ok(good, text): say("   ok " if good else "   BAD", text); None if good else bad.append(text)
def step(d, name, do):
    say("==", name); began = time.time()
    try: do()
    except Exception as e: ok(False, f"{name}: {e!r}"[:400]); d.bae.shot("wrong_" + re.sub(r"\W+", "_", name)[:40]); say("   it names:", [n[0] for n in d.panels.read()][:200])
    say(f"   ({time.time() - began:.0f} s)")
def clipboard():
    r = subprocess.run(["powershell", "-NoProfile", "-Command", "[Console]::OutputEncoding=[Text.Encoding]::UTF8; Get-Clipboard -Raw"], capture_output=True)
    return r.stdout.decode("utf-8", "replace").strip()

bae = Bae(exe, out, {"previews.cache_frames_when_idle": False, "startup_repair.enable_home_screen": False})
seen_scan = 0
until(bae.endpoint, 90, "endpoint")
d = m.Mouse(bae, picture)
for _ in range(16):
    try: seen_scan += bool(d.rects("^Scanning"))
    except Exception: pass
    time.sleep(.3)
say("the words “Scanning…” while plug-ins are read, looks:", seen_scan)
bae.prepared(240); bae.front(); d.scene(); d.settle()

def header():
    h = d.rect("^Effects & Presets$", RIGHT)
    if not d.rects("^. Animation Presets|^3D Channel|^Blur & Sharpen", RIGHT):
        d.hand.click((h[0] + 60, (h[1] + h[3]) / 2)); d.settle(); h = d.rect("^Effects & Presets$", RIGHT)
    return h
def field(): h = header(); return h[0] + 60, h[3] + 14
def rows():
    y = field()[1] + 8
    return [n for n in sorted(d.panels.read(), key=lambda n: n[2]) if n[1] >= RIGHT[0] * bae.scale() * 0 + header()[0] - 30 and n[2] > y and n[0] and n[0] not in ("Collapse", "Expand")]
def names(): return [n[0] for n in rows()][:45]
def typed(text):
    d.hand.click(field()); time.sleep(.3); press("Ctrl+A"); press("Delete"); (write(text) if text else None); time.sleep(1); d.settle()
def fold(name):
    l, t, r, b = d.rect(f"^{re.escape(name)}$", RIGHT); d.hand.click((l - 10, (t + b) / 2)); d.settle()

def folding():
    fold("Distort"); first = names(); say("   nothing typed, Distort opened:", len(first), first[:12]); bae.shot("browsing"); ok("Bulge" in first, "Distort is open")
    typed("blur"); a = names(); say("   “blur”:", len(a), a[:14]); bae.shot("blur"); ok("Gaussian Blur" in a, "what is found is seen")
    fold("Blur & Sharpen"); b = names(); say("   its category folded:", len(b), b[:14]); bae.shot("blur_folded"); ok(("Gaussian Blur" not in b) == (which == "after"), "folded while searching" if which == "after" else "before: stays open")
    write("x"); time.sleep(.5); typed("gauss"); c = names(); say("   “gauss”:", c[:10]); ok("Gaussian Blur" in c, "another word: open again")
    typed(""); e = names(); say("   nothing typed again:", len(e), e[:12]); bae.shot("browsing_again"); ok("Bulge" in e, "Distort is open as before"); ok("Gaussian Blur" not in e, "Blur & Sharpen is closed as before"); fold("Distort")
# (#3016, the folding, is walked with #3102.)
def around():
    typed("tint"); d.ready('c.layer("Red").selected = true'); typed("tint"); l, t, r, b = d.rect("^Tint$", RIGHT); d.hand.click(((l + r) / 2, (t + b) / 2), times=2); d.settle(); got = d.script(m.FIND.split("\n")[0] + 'c.layer("Red").property("Effects").numProperties')[-60:]
    say("   Tint clicked twice, effects of Red:", got); bae.shot("applied"); press("Ctrl+Z"); d.settle(); typed("")

def prompt():
    d.menu("Window", "Agent Activity"); d.settle(); time.sleep(1); bae.shot("agent"); there = d.rects("^Copy Prompt$")
    if which == "before": return ok(not there, "before: no such button")
    at = bae.endpoint(); l, t, r, b = there[0]; subprocess.run(["powershell", "-NoProfile", "-Command", "Set-Clipboard -Value 'nothing yet'"]); d.hand.click(((l + r) / 2, (t + b) / 2)); time.sleep(.6); bae.shot("copied"); said = bool(d.rects("^Prompt Copied$")); text = clipboard()
    say("   on the clipboard:", text.replace(os.environ.get("USERPROFILE", "~~"), "%USERPROFILE%")[:900]); ok(said, "the button says that it is copied"); ok(at["token"] not in text, "no token in it"); port = re.search(r":(\d+)", at["url"])[1]; ok(port not in text, "no port in it")
    ok("Picture" not in text and "MOUSE" not in text, "nothing of the project in it"); server = json.loads(text[text.rindex("\n") + 1:]); ok(server["args"] == ["mcp", "--attach"], f"what is started: {server['args']}")
    env = dict(os.environ, **server.get("env", {})); say("   env in it:", sorted(server.get("env", {})))
    p = subprocess.Popen([server["command"], *server["args"]], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env)
    def ask(n, method, params):
        p.stdin.write((json.dumps({"jsonrpc": "2.0", "id": n, "method": method, "params": params}) + "\n").encode()); p.stdin.flush(); return json.loads(p.stdout.readline())
    a = ask(1, "initialize", {"protocolVersion": "2025-03-26", "capabilities": {}, "clientInfo": {"name": "walk", "version": "1"}}); p.stdin.write(b'{"jsonrpc":"2.0","method":"notifications/initialized"}\n'); p.stdin.flush()
    b = ask(2, "tools/call", {"name": "stage_describe", "arguments": {}}); text = json.dumps(b); say("   an agent started so says:", str(a)[:160], "|", text[:300]); ok("MOUSE" in text or "comps" in text, "it reads the project that is open"); p.kill()
def off():
    if which == "before": return
    box = d.rects("^Allow Agents to Connect"); l, t, r, b = box[0]; d.hand.click((l + 8, (t + b) / 2)); time.sleep(2); bae.shot("agent_off"); subprocess.run(["powershell", "-NoProfile", "-Command", "Set-Clipboard -Value 'still this'"])
    from bae_window import click
    there = [n for n in d.panels.read() if n[0] == "Copy Prompt"]; ok(bool(there), "the button is there, MCP off")
    if there: _, l, t, r, b = there[0]; d.hand.click(((l + r) / 2, (t + b) / 2)); time.sleep(.8); ok(clipboard() == "still this", "MCP off: a click copies nothing"); bae.shot("agent_off_clicked")
step(d, "the prompt", prompt); step(d, "MCP off", off)
say("NOT WELL:" if bad else "all well", *bad, sep="\n  - " if bad else " "); bae.process.kill()
