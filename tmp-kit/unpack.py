#!/usr/bin/env python3
# unpack.py <mounted dmg> <folder> [part of a path]: the files of an InstallBuilder package, without running it (read: pages of cookfs, the index behind them)
import glob,struct,sys,zlib,bz2,os,re,lzma
f=sys.argv[1] if sys.argv[1].endswith('.exe') else glob.glob(sys.argv[1]+'/*.app/Contents/Resources/installbuilder')[0]; b=open(f,'rb').read(); E=[m.start() for m in re.finditer(rb'JL\x1a\x00',b)][-1]
end=E; tail=b[end-16:end]; isz,n=struct.unpack('>II',tail[:8]); comp=tail[8]; sig=tail[9:]; print('signature',sig,'index',isz,'pages',n,'comp',comp)
def un(p):
    k=p[0]; d=p[1:]
    if k==0: return d
    if k==1: return zlib.decompressobj(-15).decompress(d)
    if k==2: return bz2.decompress(d[4:])
    raise SystemExit(f'compression {k} {p[:16].hex()}')
i0=end-16-isz; idx=un(b[i0:i0+isz]) if isz else b''; sizes=struct.unpack('>%dI'%n,b[i0-4*n:i0]); start=i0-20*n-sum(sizes); print('start',start,'index',idx[:8])
offs=[start]; 
for s in sizes: offs.append(offs[-1]+s)
page=lambda k: un(b[offs[k]:offs[k+1]])
# index: "CFS2.200", then a directory: count, entries: name length, name, 0, mtime (8), blocks (4; -1 a folder), blocks * (page, offset, size)
p=8; files={}
def u32():
    global p; v=struct.unpack('>I',idx[p:p+4])[0]; p+=4; return v
def walk(path):
    global p
    for _ in range(u32()):
        l=idx[p]; name=idx[p+1:p+1+l].decode('utf-8'); p+=1+l+1; p+=8; c=u32()
        if c==0xffffffff: walk(path+name+'/')
        else: files[path+name]=[(u32(),u32(),u32()) for _ in range(c)]
walk('')
print(len(files),'files'); want=sys.argv[3] if len(sys.argv)>3 else None; out=sys.argv[2]; done=0; cache={}
base={}
for k in files: base.setdefault(re.sub(r'___bitrockBigFile(\d+)$','',k),[]).append(k)
for k,parts in base.items():
    if want and want not in k: continue
    parts.sort(key=lambda x:(int((re.search(r'___bitrockBigFile(\d+)$',x) or [0,'0'])[1])))
    d=os.path.join(out,k); assert '..' not in k; os.makedirs(os.path.dirname(d),exist_ok=True)
    with open(d,'wb') as o:
        for q in parts:
            for pg,of,sz in files[q]:
                if pg not in cache: cache={pg:page(pg)}
                o.write(cache[pg][of:of+sz])
    done+=1
print(done,'written'); 
if not want: print('\n'.join(sorted(base))[:3000])
