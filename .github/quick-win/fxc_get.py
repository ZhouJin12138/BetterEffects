"""FX Console as its maker gives it away, for this machine alone: the plug-in out of the installer into the folder named."""
import glob, os, struct, subprocess, sys, zipfile
to = os.path.abspath(sys.argv[1]); os.makedirs(to, exist_ok=True); z = os.path.join(to, "..", "fx.zip")
for u in ("https://www.videocopilot.net/dl/saxT2sTajE/", "https://vcproducts.s3.amazonaws.com/free/fxconsole/FXConsole_1.0.7_Installer_Win_2026.zip"):
    subprocess.run(["curl.exe", "-sL", "--max-time", "120", "-A", "Mozilla/5.0", "-o", z, u])
    if zipfile.is_zipfile(z): break
x = os.path.join(to, "..", "fx"); zipfile.ZipFile(z).extractall(x); b = open(glob.glob(x + "/**/*.exe", recursive=True)[0], "rb").read()
pe = struct.unpack_from("<I", b, 0x3C)[0]; n, opt = struct.unpack_from("<H", b, pe + 6)[0], struct.unpack_from("<H", b, pe + 20)[0]
S = [(b[o:o + 8].rstrip(b"\0"),) + struct.unpack_from("<4I", b, o + 8) for o in (pe + 24 + opt + 40 * i for i in range(n))]; r = [s for s in S if s[0] == b".rsrc"][0]; base = r[4]
def walk(o, path):
    a, c = struct.unpack_from("<HH", b, base + o + 12)
    for i in range(a + c):
        nm, off = struct.unpack_from("<II", b, base + o + 16 + 8 * i)
        if off >> 31: yield from walk(off & 0x7FFFFFFF, path + [nm])
        else: yield path + [nm], struct.unpack_from("<II", b, base + off)
for path, (rva, size) in walk(0, []):
    d = b[base + rva - r[2]:][:size]
    if path[0] == 10 and d[:2] == b"MZ": open(os.path.join(to, "FXConsole.aex"), "wb").write(d); print("SEEN the plug-in,", len(d), "bytes")
