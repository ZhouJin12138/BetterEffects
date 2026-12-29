# bae_ext.py <bae> <name>: both network extensions in the real BAE (a home of its own, no window of theirs); results to ext.<kind>.<name>.json
import json,os,shutil,subprocess,sys,tempfile,time
W=os.path.dirname(os.path.abspath(__file__)); exe,name=os.path.abspath(sys.argv[1]),sys.argv[2]; out=os.path.join(W,"baerun"); shutil.rmtree(out,ignore_errors=True)
home,temp=os.path.join(out,"home"),os.path.join(out,"temp"); os.makedirs(temp)
for a,b in (("ext","org.bae.netchecks"),("ext2","org.bae.netchecks2")): shutil.copytree(os.path.join(W,a),os.path.join(home,"data","CEP","extensions",b))
if sys.platform=="win32":
    import winreg
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER,r"Software\Adobe\CSXS.12") as k: winreg.SetValueEx(k,"PlayerDebugMode",0,winreg.REG_SZ,"1")
    sys.stdout.reconfigure(encoding="utf-8")
log=open(os.path.join(out,"bae.txt"),"wb"); p=subprocess.Popen([exe,"--log","info"],stdout=log,stderr=log,env={**os.environ,"BAE_HOME":home,"TMPDIR":temp,"TEMP":temp,"TMP":temp,"BAE_CLIPBOARD":"org.bae.x"})
want=[os.path.join(temp,f"bae-net-{k}.json") for k in ("plain","open")]; t=time.time()
try:
    while not all(map(os.path.exists,want)) and p.poll() is None and time.time()-t<150: time.sleep(.5)
finally: p.kill(); p.wait(); log.close()
print(f"{time.time()-t:.0f} s")
for k,f in zip(("plain","open"),want):
    f=f if os.path.exists(f) else f+".part"
    if not os.path.exists(f): print(k,"says nothing"); continue
    r=json.load(open(f,encoding="utf-8")); json.dump(r,open(os.path.join(W,f"ext.{k}.{name}.json"),"w",encoding="utf-8"),ensure_ascii=False,indent=1); a=json.load(open(os.path.join(W,f"ext.{k}.ae.json"),encoding="utf-8"))
    print({n:v for n,v in r.items() if "frame" in n or "sandboxed" in n})
    print("##",k,sum(r.get(n)==a[n] for n in a),"of",len(a))
    for n in a:
        if r.get(n)!=a[n]: print("  ",n,"\n      AE ",json.dumps(a[n],ensure_ascii=False)[:200],"\n      BAE",json.dumps(r.get(n),ensure_ascii=False)[:200])

print(open(os.path.join(out,"bae.txt"),encoding="utf-8",errors="replace").read()[-1500:])
