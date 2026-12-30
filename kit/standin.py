"""In Premiere's place for a rehearsal of `run5090.py go` on GitHub: loads our two pages from the folder of extensions the way
Adobe's program does (their ports from .debug, the panel only when the other asks for it), with fake.js behind them."""
import json, os, subprocess, sys, time, xml.etree.ElementTree as X
H = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, H)
from cdp import Page, pages
E = os.path.join(os.environ["APPDATA"], "Adobe", "CEP", "extensions", "org.bae.premiere"); ROOT = os.environ["BPR_ROOT"]
ports = {e.get("Id"): int(e.find("HostList/Host").get("Port")) for e in X.parse(os.path.join(E, ".debug")).getroot()}
manifest = X.parse(os.path.join(E, "CSXS", "manifest.xml")).getroot()
listed = [e.get("Id") for e in manifest.find("ExtensionList")]; told = {e.get("Id"): e.find("DispatchInfo/Resources/MainPath").text for e in manifest.find("DispatchInfoList")}
assert sorted(ports) == sorted(listed) == sorted(told), (ports, listed, told)
# (What a Premiere writes about its windows when it ends.)
open(os.path.join(os.environ["BPR_PROFILES"], "Profile-x", "Layouts", "Workspace.xml"), "w").write("changed by the stand-in"); open(os.path.join(os.environ["BPR_PROFILES"], "Profile-x", "new.txt"), "w").write("new")
foot = max((os.path.join(ROOT, d, "footage") for d in os.listdir(ROOT) if d.startswith("out-")), key=os.path.getmtime)
fake = subprocess.Popen(["node", os.path.join(H, "fake.js"), "8877", os.environ["BPR_BRIDGES"], foot, os.path.join(H, "premiere_check.prproj")], env=dict(os.environ, TITLE="Adobe Premiere Pro 2026 - 替身"), stdout=open(os.path.join(ROOT, "standin.txt"), "w"), stderr=subprocess.STDOUT)
edge = next(p for p in (r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe", r"C:\Program Files\Microsoft\Edge\Application\msedge.exe") if os.path.exists(p)); mine = []
def window(port, url, *more):
    mine.append(subprocess.Popen([edge, f"--remote-debugging-port={port}", f"--user-data-dir={ROOT}\\edge{port}", "--no-first-run", "--no-default-browser-check", "--disable-features=Translate,msEdgeTranslate", "--lang=zh-CN", "--app=" + url, *more]))
INJECT = """const say=(to,b)=>fetch('http://127.0.0.1:8877'+to,{method:'POST',body:b});
window.__adobe_cep__={evalScript:(s,f)=>{say('/eval',s).then(r=>r.text()).then(t=>f&&f(t))},getHostEnvironment:()=>JSON.stringify({appUILocale:'zh_CN',appId:'PPRO'}),getSystemPath:()=>%s,requestOpenExtension:(i)=>{window.__asked=i}};
window.cep={fs:{readFile:(f)=>{const x=new XMLHttpRequest();x.open('POST','http://127.0.0.1:8877/read',false);x.send(f);return JSON.parse(x.responseText)}}};""" % json.dumps(os.environ["APPDATA"].replace("\\", "/"))
def load(name):
    window(ports[name], "http://127.0.0.1:8877/blank", "--window-size=420,230"); p = Page(ports[name], lambda p: p["url"].endswith("/blank")); p.call("Page.enable")
    p.call("Page.addScriptToEvaluateOnNewDocument", source=INJECT); p.call("Page.navigate", url="file:///" + os.path.join(E, told[name]).replace("\\", "/")); return p
time.sleep(4); window(9333, "http://127.0.0.1:8877/timeline")
walk = load("org.bae.premiere.walk"); opened = None
while fake.poll() is None:
    time.sleep(0.4)
    asked = None if opened else walk.js("window.__asked || null")
    if asked:
        import urllib.request
        urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:8877/eval", open(os.path.join(E, "host.jsx"), "rb").read())).read()
        opened = load(asked)
for p in mine: subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], capture_output=True)
