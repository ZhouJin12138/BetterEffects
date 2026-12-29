#!/usr/bin/env python3
"""The same scenes in BAE with the maker's own plug-ins, beside After Effects' pictures (made once on a Mac). Standard library only.

kit.py scenes                      the .baez files from their parts (needs no plug-in)
kit.py plugins <zip or exe>...     unpacks installers into plug\\ without running them
kit.py pictures <bae.exe> <name>   renders and compares with ae\\
kit.py speed <bae.exe> <name> [runners]
"""
import glob, json, lzma, os, re, subprocess, sys, time, zipfile, zlib, struct, threading

HERE = os.path.dirname(os.path.abspath(__file__)); os.chdir(HERE)


def scenes():
    for s in ("rev", "edge", "ends", "hd"):
        parts = [(os.path.relpath(f, s).replace(os.sep, "/"), f) for f in glob.glob(s + "/**/*", recursive=True) if os.path.isfile(f)]
        frames = "frameshd" if s == "hd" else "frames"
        if not os.path.isdir(frames): print(s, "left out: no", frames); continue
        with zipfile.ZipFile(s + ".baez", "w", zipfile.ZIP_STORED) as z:
            for f in sorted(os.listdir(frames))[:24 if s == 'hd' else None]: z.write(f"{frames}/{f}", "assets/f/" + f)
            for name, f in sorted(parts): z.write(f, name)
        print(s, os.path.getsize(s + ".baez"))


def plugins(files):
    os.makedirs("plug", exist_ok=True)
    for f in files:
        if f.lower().endswith(".zip"):
            with zipfile.ZipFile(f) as z:
                exe = [n for n in z.namelist() if n.lower().endswith(".exe")][0]; z.extract(exe, "installer")
            f = "installer/" + exe
        print(subprocess.run([sys.executable, "-I", "unpack.py", f, "plug", "/WinCC/"], capture_output=True, text=True).stdout.strip())
    print([f for f in glob.glob("plug/**/*.aex", recursive=True)])


def env(name, runners=None):
    e = dict(os.environ, BAE_HOME=f"{HERE}{os.sep}home-{name}", BAE_CLIPBOARD="org.bae.x", BAE_AEX_ONLY_PLUGIN_PATH="1", BAE_AEX_BEFORE_OWN="1", BAE_AEX_PLUGIN_PATH=HERE + os.sep + "plug")
    if runners: e["BAE_AEX_RUNNERS"] = str(runners)
    os.makedirs(e["BAE_HOME"], exist_ok=True)
    return e


def picture(f):
    b = open(f, "rb").read(); w, h, bits, kind = struct.unpack(">IIBB", b[16:26]); p = 8; d = b""
    while p < len(b):
        n = struct.unpack(">I", b[p:p + 4])[0]
        if b[p + 4:p + 8] == b"IDAT": d += b[p + 8:p + 8 + n]
        p += n + 12
    d = zlib.decompress(d); n = {6: 4, 2: 3}[kind]; s = w * n; assert bits == 8; rows = []; last = bytes(s)
    for y in range(h):
        k = d[y * (s + 1)]; r = d[y * (s + 1) + 1:(y + 1) * (s + 1)]
        if k == 0: pass
        elif k == 2: r = bytes((a + b) & 255 for a, b in zip(r, last))
        else:
            r = bytearray(r)
            for i in range(s):
                a = r[i - n] if i >= n else 0; c = last[i - n] if i >= n else 0; u = last[i]
                if k == 1: v = a
                elif k == 3: v = (a + u) >> 1
                else:
                    q = a + u - c; pa, pb, pc = abs(q - a), abs(q - u), abs(q - c); v = a if pa <= pb and pa <= pc else u if pb <= pc else c
                r[i] = (r[i] + v) & 255
            r = bytes(r)
        rows.append(r); last = r
    d = b"".join(rows)
    if n == 3:
        o = bytearray(b"\xff" * (w * h * 4)); o[0::4], o[1::4], o[2::4] = d[0::3], d[1::3], d[2::3]; d = bytes(o)
    return d


def render(bae, name, scene, comp, frames, out, runners=None):
    os.makedirs(out, exist_ok=True)
    c = [bae, "render", scene + ".baez", "-c", comp, "--frames", frames, "-f", "png", "--compression", "none", "--alpha", "premultiplied", "--json", "--log", "error,bae_aex=info,bae_aex::timing=debug", "-o", f"{out}/{comp}_####.png"]
    log = open(f"{out}/{comp}.log", "wb")
    try: p = subprocess.run(c, env=env(name, runners), stdout=subprocess.PIPE, stderr=log, timeout=int(os.environ.get("KIT_SECONDS", 180)))
    except subprocess.TimeoutExpired: print(comp, "NOT READY IN TIME", open(f"{out}/{comp}.log", "rb").read()[-1500:].decode("utf-8", "replace"), flush=True); return None
    finally: log.close()
    try: j = json.loads(p.stdout)
    except ValueError: print(comp, "NO REPORT", p.returncode, p.stdout[:300], open(f"{out}/{comp}.log", "rb").read()[-1200:].decode("utf-8", "replace")); return None
    if p.returncode or j.get("failed_effects"): print("  ", comp, "exit", p.returncode, "failed", str(j.get("failed_effects"))[:300])
    return j


def pictures(bae, name):
    index = json.load(open("ae/index.json"))
    for scene, comps in index.items():
        print("==", scene, "(frame: largest difference of 255, mean; '=' the same in every pixel)")
        for comp, at in comps.items():
            if comp == "plain": continue
            t = time.time(); j = render(bae, name, scene, comp, f"{min(at)}-{max(at)}", f"out-{name}/{scene}")
            if j is None: continue
            said = []
            for n in at:
                f = f"out-{name}/{scene}/{comp}_{n:04}.png"
                if not os.path.exists(f): said.append(f"{n}: none"); continue
                a = lzma.decompress(open(f"ae/{scene}/{comp}_{n}.z", "rb").read()); b = picture(f)
                if a == b: said.append(f"{n}:=" + ("" if any(a[3::4]) else " (empty)")); continue
                d = [abs(x - y) for x, y in zip(a, b)]
                said.append(f"{n}: {max(d)} {sum(d) / len(d):.3f}" + ("" if any(a[3::4]) else " (AE empty)") + ("" if any(b[3::4]) else " (BAE empty)"))
            print(f"{comp:10}", "  ".join(said), f" [{time.time() - t:.1f} s]", flush=True)


def speed(bae, name, runners=None):
    for scene, comp in (("rev", "rsmb"), ("rev", "twix"), ("hd", "rsmb"), ("hd", "twix")):
        if not os.path.exists(scene + ".baez"): continue
        most = {}; end = threading.Event()

        def watch():
            while not end.is_set():
                s = subprocess.run(["powershell", "-NoProfile", "-Command", "Get-Process bae,bae-aex-runner -ErrorAction SilentlyContinue | %{ \"$($_.ProcessName) $($_.WorkingSet64)\" }"], capture_output=True, text=True).stdout.split("\n")
                now = {}
                for l in s:
                    a = l.split()
                    if len(a) == 2: k = now.setdefault(a[0], [0, 0]); k[0] += int(a[1]); k[1] += 1
                for k, v in now.items(): most[k] = max(most.get(k, (0, 0)), tuple(v))
                end.wait(.3)
        w = threading.Thread(target=watch); w.start(); j = render(bae, name, scene, comp, "0-23", f"out-{name}/speed", runners); end.set(); w.join()
        if j:
            f = [x["render_ms"] for x in j["frames"]]; l = open(f"out-{name}/speed/{comp}.log", encoding="utf-8", errors="replace").read()
            print(f"{name} runners {runners or 'auto'} {scene} {comp}: {j['total_ms'] / 1000:.2f} s for {len(f)} frames, {sum(f[8:]) / max(1, len(f[8:])):.1f} ms a frame after the 8th; " + ", ".join(f"{k} {v[1]}x {v[0] >> 20} MB" for k, v in most.items()) + f"; started ahead {len(re.findall('rendered ahead: starting', l))}", flush=True)
        for x in glob.glob(f"out-{name}/speed/*.png"): os.remove(x)


a = sys.argv[1:]
if a[0] == "scenes": scenes()
elif a[0] == "plugins": plugins(a[1:])
elif a[0] == "pictures": pictures(a[1], a[2])
elif a[0] == "speed": speed(a[1], a[2], *a[3:4])
