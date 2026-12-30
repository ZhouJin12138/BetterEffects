// Premiere for walk.py where there is none: mock-premiere.js of the repository with a project that is kept in a file,
// sequences that go out as a real .prproj, pictures of the timeline, and a page that shows it.
//   node fake.js PORT BRIDGES FOOTAGE SAMPLE.prproj
'use strict';
const fs = require('fs'), http = require('http'), path = require('path'), zlib = require('zlib');
const { execFileSync } = require('child_process');
const [port, ...given] = process.argv.slice(2), [bridges, footage, sample] = given.map((p) => path.resolve(p));
const { premiere, TICKS } = require(path.join(bridges, 'pr', 'tests', 'mock-premiere.js'));
const ff = (tool, args) => execFileSync(tool, args, { maxBuffer: 1 << 28 });
const long = (file) => Number(ff('ffprobe', ['-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', file]).toString().trim());
const pr = premiere({ root: footage, anyFile: true, long });
const app = pr.app, plainOpen = app.openDocument;
const seconds = (s) => ({ seconds: s, ticks: String(Math.round(s * TICKS)) });

function blank() { const keep = app.project; plainOpen('/Check.prproj'); const s = app.project.activeSequence; app.project = keep; return outfit(s); }
function outfit(s) {
    // (What Premiere 26.0.2 saved of this very sequence, with the footage where it is here.)
    s.exportAsProject = (file) => {
        let text = zlib.gunzipSync(fs.readFileSync(sample)).toString('utf8');
        text = text.replace(/D:\\footage\\/g, () => footage.replace(/\//g, '\\') + '\\');
        text = text.replace(/<Name>Check<\/Name>/g, () => `<Name>${s.name}</Name>`);
        fs.writeFileSync(file, zlib.gzipSync(Buffer.from(text, 'utf8')));
        return true;
    };
    return s;
}
function add(p, s) { p.sequences[p.sequences.numSequences] = s; p.activeSequence = s; return s; }
function items(p) { const out = []; const go = (b, bins) => b.all.forEach((i) => (i.all ? go(i, [...bins, i.name]) : out.push([i, bins]))); go(p.rootItem, []); return out; }
function dress(p) {
    p.createNewSequenceFromClips = (name) => { const s = blank(); s.name = name; for (const t of [...s.video, ...s.audio]) { for (const c of t.all) { c.projectItem = items(p)[0][0]; c.name = c.projectItem.name; } }
        // (The second one of the sample begins a second into its film.)
        s.video[0].all[1].from = 1; return add(p, s); };
    p.save = () => {
        const tracks = (all) => all.map((t) => t.all.map((c) => ({ media: c.projectItem.media, name: c.name, start: c.start.seconds, end: c.end.seconds, off: c.disabled, from: c.from })));
        const s = p.activeSequence;
        fs.writeFileSync(p.path, JSON.stringify({ name: s.name, playhead: s.getPlayerPosition().seconds, video: tracks(s.video), audio: tracks(s.audio), items: items(p).map(([i, bins]) => [i.media, i.name, bins]) }));
        return true;
    };
    p.closeDocument = () => { app.project = null; return true; };
    return p;
}
const plainNew = app.newProject;
app.newProject = (file) => { plainNew(file); dress(app.project); app.project.path = file; return true; };
app.openDocument = (file) => {
    const kept = JSON.parse(fs.readFileSync(file, 'utf8'));
    app.newProject(file);
    const p = app.project;
    for (const [media, name, bins] of kept.items) {
        let b = p.rootItem;
        for (const n of bins) { b = b.all.find((i) => i.name === n) || b.createBin(n); }
        p.importFiles([media], true, b, false); b.all[b.all.length - 1].name = name;
    }
    const s = blank(); s.name = kept.name;
    add(p, s);
    app.enableQE();
    const qe = pr.context.qe.project.getActiveSequence();
    for (const [kind, all] of [['video', s.video], ['audio', s.audio]]) {
        while (all.length < kept[kind].length) { qe.addTracks(kind === 'video' ? 1 : 0, 0, kind === 'video' ? 0 : 1); }
        all.forEach((t, i) => {
            t.all.length = 0;
            for (const c of kept[kind][i] || []) {
                t.overwriteClip(items(p).find(([x]) => x.media === c.media)[0], String(Math.round(c.start * TICKS)));
                Object.assign(t.all[t.all.length - 1], { name: c.name, start: seconds(c.start), end: seconds(c.end), disabled: c.off, from: c.from });
            }
        });
    }
    s.setPlayerPosition(String(Math.round(kept.playhead * TICKS)));
    return true;
};
app.quit = () => { setTimeout(() => process.exit(0), 200); };

/* What the timeline shows at a time: every clip that is on, one over the other. */
function frame(file, at) {
    const s = app.project.activeSequence, layers = [];
    for (const t of s.video) { for (const c of t.all) { if (!c.disabled && c.start.seconds <= at + 1e-6 && at < c.end.seconds - 1e-6 && fs.existsSync(c.projectItem.media)) { layers.push(c); } } }
    const inputs = [], chain = ['color=black:s=960x540:d=1[b0]'];
    layers.forEach((c, i) => {
        // (The frame that is on at that time; in its own size, in the middle, as Premiere puts it.)
        const from = Math.floor((at - c.start.seconds + (c.from || 0)) * 25 + 1e-4) / 25;
        inputs.push('-ss', String(Math.max(0, from)), '-i', c.projectItem.media);
        chain.push(`[${i}:v]setpts=PTS-STARTPTS,scale=iw/2:ih/2,format=yuva444p[l${i}]`, `[b${i}][l${i}]overlay=(W-w)/2:(H-h)/2:eof_action=pass[b${i + 1}]`);
    });
    ff('ffmpeg', ['-hide_banner', '-loglevel', 'error', '-y', ...inputs, '-filter_complex', chain.join(';'), '-map', `[b${layers.length}]`, '-frames:v', '1', '-f', 'image2', file]);
}
const enable = app.enableQE;
app.enableQE = () => {
    enable();
    const of = pr.context.qe.project.getActiveSequence;
    pr.context.qe.project.getActiveSequence = () => {
        const q = of();
        q.CTI.timecode = String(app.project.activeSequence.getPlayerPosition().seconds);
        q.exportFramePNG = (at, file) => frame(/\.png$/.test(file) ? file : file + '.png', Number(at));
        return q;
    };
    app.enableQE = () => {};
};

const PAGE = `<!doctype html><meta charset=utf-8><title>${process.env.TITLE || '假 Premiere（时间轴）'}</title><style>
body{margin:0;background:#1c1c1c;color:#ccc;font:12px "Microsoft YaHei",sans-serif;overflow:hidden}#m{height:52vh;display:block;margin:10px auto;background:#000}
.t{position:relative;height:30px;margin:2px 8px 2px 44px;background:#262626}.t b{position:absolute;left:-38px;top:7px;font-weight:400}.c{position:absolute;top:1px;height:28px;box-sizing:border-box;border:1px solid #111;border-radius:2px;background:#5b6fb0;color:#fff;overflow:hidden;white-space:nowrap;padding:5px}
.a .c{background:#3f8f6a}.off{opacity:.3}.on{outline:2px solid #fff}.bae{background:#c2621f!important}#p{position:absolute;top:0;bottom:0;width:1px;background:#4aa3ff}</style>
<img id=m><div id=t></div><script>let last='';async function go(){try{const s=await(await fetch('/show')).json();const L=Math.max(30,...s.clips.map(c=>c.end))+1;const row=(k,i)=>'<div class="t '+(k=='audio'?'a':'')+'"><b>'+(k=='audio'?'A':'V')+(i+1)+'</b>'+s.clips.filter(c=>c.kind==k&&c.track==i).map(c=>'<div class="c '+(c.off?'off ':'')+(c.selected?'on ':'')+(/ 素材[\\\\/]Premiere/.test(c.media)?'bae':'')+'" style="left:'+c.start/L*100+'%;width:'+(c.end-c.start)/L*100+'%">'+c.name+' · '+c.media.split(/[\\\\/]/).pop()+'</div>').join('')+'<div id=p style="left:'+s.playhead/L*100+'%"></div></div>';
let h='';for(let i=s.video-1;i>=0;i--)h+=row('video',i);for(let i=0;i<s.audio;i++)h+=row('audio',i);t.innerHTML=h;const now=JSON.stringify([s.clips,s.playhead]);if(now!=last){last=now;m.src='/picture?'+Date.now()}}catch(e){t.textContent='没有打开的工程'}setTimeout(go,300)}go()</script>`;
let picture = null;
http.createServer((q, r) => {
    const head = { 'Access-Control-Allow-Origin': '*', 'Cache-Control': 'no-store' };
    let body = '';
    q.on('data', (d) => { body += d; }).on('end', () => {
        try {
            if (q.url === '/eval') {
                // (The panel's own functions are loaded with it, as its manifest says.)
                let said;
                try { said = String(pr.eval(body)); } catch (e) { said = 'EvalScript error.'; console.log(e.stack); }
                r.writeHead(200, head); r.end(said); return;
            }
            if (q.url === '/read') {
                let out; try { out = { err: 0, data: fs.readFileSync(body, 'utf8') }; } catch (e) { out = { err: 3, data: '' }; }
                r.writeHead(200, head); r.end(JSON.stringify(out)); return;
            }
            if (q.url === '/show') { const now = pr.eval('BAEWalk.call("state")'); r.writeHead(200, head); r.end(now); return; }
            if (q.url === '/blank') { r.writeHead(200, { ...head, 'Content-Type': 'text/html' }); r.end('<!doctype html><title>blank</title>'); return; }
            if (q.url.startsWith('/picture')) {
                const f = path.join(footage, 'shown.png'); frame(f, app.project.activeSequence.getPlayerPosition().seconds);
                r.writeHead(200, { ...head, 'Content-Type': 'image/png' }); r.end(fs.readFileSync(f)); return;
            }
            r.writeHead(200, { ...head, 'Content-Type': 'text/html; charset=utf-8' }); r.end(PAGE);
        } catch (e) { if (!r.headersSent) { r.writeHead(500, head); } r.end(String(e.message)); }
    });
}).listen(Number(port), '127.0.0.1', () => console.log('there'));
