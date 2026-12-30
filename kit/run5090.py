"""On the 5090, around walk.py real: may it begin, what is kept before, what is put back and cleared afterwards.

  run5090.py look      says how things stand, changes nothing
  run5090.py go        the walk (about ten minutes); with --film the recording. Says afterwards what Premiere changed in its profile
  run5090.py compare   the same list again: changed, new, gone, and where our projects are named
  run5090.py restore   puts the changed ones back, only those of the list, and compares again. ONLY after operations' answer
  run5090.py clear     what is ours goes: D:\\AITEMP\\bae-premiere, the panel, the link file. The copy of the profile stays
  run5090.py forget    that copy goes, too: only once the user has opened Premiere again
"""
import ctypes as C, filecmp, glob, json, os, re, shutil, socket, subprocess, sys, time
from ctypes import wintypes as W

E = os.environ.get   # (other places only for the rehearsal)
ROOT = E("BPR_ROOT", r"D:\AITEMP\bae-premiere")
PANEL = os.path.join(os.environ["APPDATA"], "Adobe", "CEP", "extensions", "org.bae.premiere")   # the one folder of ours there
LINK = os.path.join(os.environ["LOCALAPPDATA"], "BAE", "State", "premiere-link.json")
PREMIERE = E("BPR_PREMIERE", r"C:\Program Files\Adobe\Adobe Premiere Pro 2026\Adobe Premiere Pro.exe")
PROFILES = E("BPR_PROFILES", r"D:\05_Documents\Documents\Adobe\Premiere Pro\26.0")
KEPT_IN = E("BPR_KEPT", r"D:\AITEMP\bae-premiere-profile")
KEPT = os.path.join(KEPT_IN, "before")   # Premiere's profile as it was before us
LIST = os.path.join(KEPT_IN, "changed.json")
PORTS = (8871, 8872)   # of our two pages, on 127.0.0.1 only
CACHES = [os.path.join(os.environ["APPDATA"], "Adobe", "Common", n) for n in ("Media Cache", "Media Cache Files", "Peak Files", "Analyzer Cache Files")]
TURN = E("BPR_TURN", r"D:\AITEMP\bae-adobe\turn.txt")
MINE = "BAE 面板连 Premiere（看不见的桌面）"
NOWIN = 0x08000000


def say(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def running(*names):
    got = subprocess.run(["tasklist", "/FO", "CSV", "/NH"], capture_output=True, creationflags=NOWIN).stdout.decode("mbcs", "replace")
    return [line.split('","')[0].strip('"') + " " + line.split('","')[1] for line in got.splitlines() if any(line.lower().startswith(f'"{n.lower()}') for n in names)]


def idle():
    class L(C.Structure):
        _fields_ = [("n", W.UINT), ("t", W.DWORD)]
    i = L(8, 0)
    C.windll.user32.GetLastInputInfo(C.byref(i))
    return ((C.windll.kernel32.GetTickCount() - i.t) & 0xFFFFFFFF) / 1000


def commit():
    class M(C.Structure):
        _fields_ = [("n", W.DWORD), ("load", W.DWORD)] + [(k, C.c_ulonglong) for k in "abcdefg"]
    m = M(C.sizeof(M))
    C.windll.kernel32.GlobalMemoryStatusEx(C.byref(m))
    return m.d / 2**30


def turn():
    try:
        return open(TURN, encoding="utf-8-sig").read().strip()
    except OSError:
        return ""


def take_turn(on):
    """Only our own line; whoever else is in it stays."""
    lines = [x for x in re.split(r"[；\n]", turn()) if x.strip() and MINE not in x]
    if on:
        lines = [x for x in lines if "空着" not in x] + [f"{MINE} {time.strftime('%H:%M')} 起，约 15 分钟"]
    open(TURN, "w", encoding="utf-8-sig").write(("；".join(lines) or "用完，空着") + "\n")


def used_ports():
    """Which of our ports somebody listens at."""
    out = []
    for port in PORTS:
        with socket.socket() as s:
            s.settimeout(0.5)
            if s.connect_ex(("127.0.0.1", port)) == 0:
                out.append(port)
    return out


def look():
    """What speaks against beginning."""
    against = []
    there = running("Adobe Premiere Pro.exe", "AfterFX.exe")
    if there:
        against.append("Premiere or After Effects is open: " + ", ".join(there))
    if running("bae.exe"):
        against.append("a BAE is open")
    if os.path.exists(PANEL):
        against.append("org.bae.premiere is there already")
    if os.path.exists(LINK):
        against.append("a BAE's link file is there already")
    if used_ports():
        against.append(f"somebody listens at our ports: {used_ports()}")
    if idle() < 180 and "BPR_ROOT" not in os.environ:
        against.append(f"somebody used the mouse or the keyboard {idle():.0f} s ago")
    if commit() < 36 and "BPR_ROOT" not in os.environ:
        against.append(f"only {commit():.0f} GB can be committed")
    t = turn()
    if t and "空着" not in t and MINE not in t:
        against.append("somebody has the turn: " + t)
    if not os.path.exists(PREMIERE):
        against.append("no Premiere")
    say("extensions there:", sorted(os.listdir(os.path.dirname(PANEL))))
    say(f"idle {idle():.0f} s, commit {commit():.0f} GB, D: {shutil.disk_usage('D:').free / 2**30:.0f} GB free, turn: {t}")
    say("may begin" if not against else "NOT NOW: " + "; ".join(against))
    return against


def keep_profile():
    if os.path.isdir(KEPT):
        # (From the first walk of the hour: that one is as the user left it.)
        say("Premiere's profile was kept already, that copy stays")
        return
    shutil.copytree(PROFILES, KEPT)
    say("Premiere's profile kept:", sum(len(f) for _, _, f in os.walk(KEPT)), "files in", KEPT)


def inside(root):
    return {os.path.relpath(os.path.join(b, f), root) for b, _, files in os.walk(root) for f in files}


def compare():
    """What is not as it was before us. Changes nothing."""
    if not os.path.isdir(KEPT):
        say("no copy of the profile: nothing to compare")
        return None
    before, now = inside(KEPT), inside(PROFILES)
    changed = sorted(f for f in before & now if not filecmp.cmp(os.path.join(KEPT, f), os.path.join(PROFILES, f), shallow=False))
    say("profile, changed:", changed or "nothing")
    say("profile, new:", sorted(now - before) or "nothing", "| gone:", sorted(before - now) or "nothing")
    ours = []
    for f in sorted(now):
        try:
            data = open(os.path.join(PROFILES, f), "rb").read()
        except OSError as e:
            say("cannot be read:", f, e)
            continue
        if b"bae-premiere" in data or "bae-premiere".encode("utf-16-le") in data:
            ours.append(f)
    say("our test projects are named in (the list of recent projects is in the Prefs):", ours or "no file")
    json.dump(changed, open(LIST, "w", encoding="utf-8"), ensure_ascii=False)
    return changed


def restore():
    """Only what the last list called changed."""
    if running("Adobe Premiere Pro.exe"):
        say("Premiere is open: nothing put back")
        return 1
    names = json.load(open(LIST, encoding="utf-8"))
    for f in names:
        shutil.copy2(os.path.join(KEPT, f), os.path.join(PROFILES, f))
    say("put back as they were:", names)
    left = compare()
    return bool(left)


def forget():
    shutil.rmtree(KEPT_IN, ignore_errors=True)
    say(KEPT_IN, "is still there" if os.path.exists(KEPT_IN) else "is gone")
    return 0


def ended(seconds=90):
    """Premiere and what it started are gone altogether."""
    t = time.time()
    while time.time() - t < seconds:
        left = running("Adobe Premiere Pro.exe", "CEPHtmlEngine.exe", "dynamiclinkmanager.exe")
        if not left:
            return True
        time.sleep(1)
    say("still there:", left)
    return False


def clear_caches(since):
    """Of our footage only: written since we began, and with our folder or our names in them."""
    ours, gone = re.compile(r"样片_|片头|bae-premiere", re.I), []
    for folder in CACHES:
        for f in glob.glob(os.path.join(folder, "**", "*"), recursive=True):
            try:
                if not os.path.isfile(f) or os.path.getmtime(f) < since:
                    continue
                mine = ours.search(os.path.basename(f))
                if not mine and os.path.getsize(f) < 1 << 20:
                    data = open(f, "rb").read()
                    mine = b"bae-premiere" in data or "bae-premiere".encode("utf-16-le") in data
                if mine:
                    os.remove(f)
                    gone.append(os.path.basename(f))
            except OSError:
                pass
    say("cached of our footage, removed:", len(gone))


def ffmpeg():
    return shutil.which("ffmpeg") or "ffmpeg"


def go():
    if look():
        return 1
    since = time.time()
    keep_profile()
    take_turn(True)
    out = os.path.join(ROOT, time.strftime("out-%H%M"))
    code = 1
    try:
        bae = glob.glob(os.path.join(ROOT, "package", "**", "bae.exe"), recursive=True)[0]
        code = subprocess.call([sys.executable, "-u", os.path.join(ROOT, "kit", "walk.py"), "real", "--bae", bae, "--out", out, "--premiere", PREMIERE, "--extensions", os.path.dirname(PANEL),
                                "--sample", os.path.join(ROOT, "kit", "premiere_check.prproj"), "--scale", E("BPR_SCALE", "1.5"), "--least", E("BPR_LEAST", "30"), "--ffmpeg", ffmpeg(), *(["--film"] if "--film" in sys.argv else [])],
                               env=dict(os.environ, PYTHONUTF8="1"), creationflags=NOWIN, stdout=sys.stdout, stderr=subprocess.STDOUT)
    finally:
        take_turn(False)
        say("Premiere has ended altogether:", ended())
        compare()
        clear_caches(since)
        say("extensions now:", sorted(os.listdir(os.path.dirname(PANEL))), "| Premiere:", running("Adobe Premiere Pro.exe") or "closed", "| turn:", turn())
        say("our panel there:", os.path.exists(PANEL), "| link file there:", os.path.exists(LINK), "| our ports open:", used_ports() or "none")
        say("results:", out)
    return code


def clear():
    if running("Adobe Premiere Pro.exe"):
        say("Premiere is open: nothing cleared")
        return 1
    for path in (PANEL, ROOT, LINK):
        if path == LINK and os.path.exists(LINK):
            say("a link file is there that is not from this walk: left alone")
            continue
        if os.path.exists(path):
            shutil.rmtree(path, ignore_errors=True)
        say(path, "is still there" if os.path.exists(path) else "is gone")
    say("extensions now:", sorted(os.listdir(os.path.dirname(PANEL))), "| our ports open:", used_ports() or "none", "| the profile's copy stays:", os.path.isdir(KEPT))
    return 0


sys.exit({"look": lambda: bool(look()), "go": go, "clear": clear, "compare": lambda: compare() is None, "restore": restore, "forget": forget}[sys.argv[1]]())
