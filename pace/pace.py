#!/usr/bin/env python3
"""pace.py NAME=program NAME=program scenes.jsx out_folder: how long each version takes for 14 scenes, by turns on one computer (no graphics card: the big shader of the layer styles is translated by the processor). Says every scene as it is done."""
import os, platform, subprocess, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import scenes as S, json
ONLY = ["style inner glow", "style satin", "style outer bevel chisel soft", "style pillow emboss smooth", "style drop shadow", "3D style", "style gradient overlay radial", "3D depth of field fast", "3D shadow soft PARALLEL", "blend HARD_MIX", "mask feather points", "matte ALPHA", "motion blur", "adjustment mode"]
def main():
    two = [a.split("=", 1) for a in sys.argv[1:3]]; source = open(sys.argv[3], encoding="utf-8").read(); out = os.path.abspath(sys.argv[4])
    print(platform.processor(), os.environ.get("PROCESSOR_IDENTIFIER", ""), os.cpu_count(), "cores", flush=True); total = {}
    for k, (v, exe) in enumerate(two + two[::-1]):
        folder = os.path.join(out, f"{k}-{v}"); os.makedirs(folder); b = S.Bae(os.path.abspath(exe), folder + "-home", folder + ".log"); b.script(source + "\n;1"); all_ = time.time(); took = []
        for i, name in enumerate(ONLY):
            path = os.path.join(folder, f"{i}.png"); t = time.time()
            said = b.script(f"var c; for (var i = 1; i <= app.project.numItems; i++) if (app.project.item(i) instanceof CompItem && app.project.item(i).name == {json.dumps(name)}) c = app.project.item(i);\nif (c) c.saveFrameToPng(0.5, new File({json.dumps(path)})); c ? 'drawn' : 'no such scene';"); end = time.time() + 60
            while said == "drawn" and time.time() < end and not (os.path.exists(path) and open(path, "rb").read().endswith(b"IEND\xaeB`\x82")): time.sleep(.02)
            took.append(f"{name} {time.time() - t:.1f}" + ("" if said == "drawn" and os.path.exists(path) else f" ({str(said)[:60]})"))
        total.setdefault(v, []).append(time.time() - all_); print(f"{v}, turn {k + 1}: {time.time() - all_:.0f} s | " + "; ".join(took), flush=True); b.p.stdin.close()
        try: b.p.wait(30)
        except subprocess.TimeoutExpired: b.p.kill()
    print("RESULT", {v: [round(t) for t in ts] for v, ts in total.items()})
main()
