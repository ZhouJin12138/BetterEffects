#!/usr/bin/env python3
"""The 197 scenes of tools/windows/shipped_scenes.jsx (blend modes, layer styles, masks, 3D …) by two versions on a computer with a graphics card, compared pixel by pixel. No Pillow, no window, one BAE at a time.

    python scenes.py NAME=new_program NAME=old_program scenes.jsx out_folder

Each version draws all of them twice, the new one first: what a version does not draw alike twice says nothing about the other. Ends with 1 when a scene is not the same, is empty in one, or was not drawn."""
import json, os, struct, subprocess, sys, time, zlib
def pixels(data):
    assert data[:8] == b"\x89PNG\r\n\x1a\n"; at, w, h, kind, raw = 8, 0, 0, None, b""
    while at < len(data):
        n, tag = struct.unpack(">I4s", data[at:at + 8]); part = data[at + 8:at + 8 + n]; at += n + 12
        if tag == b"IHDR": w, h, bits, kind = struct.unpack(">IIBB", part[:10])
        if tag == b"IDAT": raw += part
    each = {0: 1, 2: 3, 4: 2, 6: 4}[kind] * bits // 8; raw = zlib.decompress(raw); row = w * each; out = bytearray(); last = bytearray(row)
    for y in range(h):
        f = raw[y * (row + 1)]; line = bytearray(raw[y * (row + 1) + 1:(y + 1) * (row + 1)])
        for i in range(row):
            a = line[i - each] if i >= each else 0; b = last[i]; c = last[i - each] if i >= each else 0
            if f == 1: line[i] = (line[i] + a) & 255
            elif f == 2: line[i] = (line[i] + b) & 255
            elif f == 3: line[i] = (line[i] + (a + b) // 2) & 255
            elif f == 4:
                p = a + b - c; pa, pb, pc = abs(p - a), abs(p - b), abs(p - c); line[i] = (line[i] + (a if pa <= pb and pa <= pc else b if pb <= pc else c)) & 255
        out += line; last = line
    return w, h, kind, bits, bytes(out)
class Bae:
    def __init__(self, exe, home, log):
        self.p = subprocess.Popen([exe, "--safe-mode", "mcp"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=open(log, "wb"), text=True, encoding="utf-8", env={**os.environ, "BAE_HOME": home}, creationflags=0x4000 if os.name == "nt" else 0); self.n = 0
        self.call("initialize", {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "scenes", "version": "1"}}); self.send({"method": "notifications/initialized"})
    def send(self, m): self.p.stdin.write(json.dumps({"jsonrpc": "2.0", **m}) + "\n"); self.p.stdin.flush()
    def call(self, method, params):
        self.n += 1; self.send({"id": self.n, "method": method, "params": params})
        for line in self.p.stdout:
            a = json.loads(line)
            if a.get("id") == self.n: return a.get("result") or a
        raise SystemExit(f"BAE ended with {self.p.wait()}")
    def script(self, source):
        t = self.call("tools/call", {"name": "script_run", "arguments": {"source": source}})["content"][0]["text"]
        try: said = json.loads(t)["output"]
        except (ValueError, KeyError): return "error: " + t[:200]
        return "error: " + said["error"] if said.get("error") else said.get("result")
def draw(exe, folder, scenes):
    os.makedirs(folder, exist_ok=True); b = Bae(exe, folder + "-home", folder + ".log"); got = {}; b.script(scenes + "\n;1")
    names = b.script("var o = [], p = app.project; for (var i = 1; i <= p.numItems; i++) if (p.item(i) instanceof CompItem) o.push(p.item(i).name); o.join(String.fromCharCode(10));").splitlines()
    for i, name in enumerate(sorted(names)):
        path = os.path.join(folder, f"{i}.png")
        said = b.script(f"var c; for (var i = 1; i <= app.project.numItems; i++) if (app.project.item(i) instanceof CompItem && app.project.item(i).name == {json.dumps(name)}) c = app.project.item(i);\nc.saveFrameToPng(0.5, new File({json.dumps(path)})); 'drawn';")
        end = time.time() + 30; data = b""
        while said == "drawn" and time.time() < end:
            if os.path.exists(path):
                data = open(path, "rb").read()
                if data.endswith(b"IEND\xaeB`\x82"): break
            time.sleep(.01)
        got[name] = pixels(data) if data.endswith(b"IEND\xaeB`\x82") else f"not drawn: {said}"
    b.p.stdin.close(); b.p.wait(60); return got
def main():
    (new, ne), (old, oe) = (a.split("=", 1) for a in sys.argv[1:3]); scenes = open(sys.argv[3], encoding="utf-8").read(); out = os.path.abspath(sys.argv[4]); began = time.time(); r = {}
    for k in (1, 2):
        for v, e in ((new, ne), (old, oe)): r[v, k] = draw(os.path.abspath(e), os.path.join(out, f"{v}-{k}"), scenes); print(f"{time.time()-began:5.0f} s  {v}, round {k}: {len(r[v, k])} scenes", flush=True)
    names = sorted(set(r[new, 1]) | set(r[old, 1])); bad = 0; same = styles = 0
    for n in names:
        a, b = r[new, 1].get(n, "not there"), r[old, 1].get(n, "not there"); wob = [v for v in (new, old) if r[v, 1].get(n) != r[v, 2].get(n)]
        empty = [v for v, p in ((new, a), (old, b)) if not isinstance(p, str) and not any(p[4])]
        if a == b and not isinstance(a, str) and not empty: same += 1; styles += "style" in n.lower(); continue
        if isinstance(a, str) or isinstance(b, str) or a[:4] != b[:4]: how = f"{a if isinstance(a, str) else 'drawn'} | {b if isinstance(b, str) else 'drawn'}"
        else: d = [abs(x - y) for x, y in zip(a[4], b[4])]; how = f"up to {max(d)}, mean {sum(d)/len(d):.3f}"
        bad += 1; print(f"  {n}: {how}" + (f", EMPTY: {', '.join(empty)}" if empty else "") + (f" (not alike twice in {', '.join(wob)})" if wob else ""))
    print(f"{len(names)} scenes, {same} the same to the pixel ({styles} of them layer styles), {bad} not; {time.time()-began:.0f} s"); print("RESULT", "NOT ok" if bad else "ok"); return bool(bad)
if __name__ == "__main__": sys.exit(main())
