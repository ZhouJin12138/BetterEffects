(function () {
  const fs = require("fs"), os = require("os"), path = require("path"), http = require("http"), out = path.join(os.tmpdir(), "bae-net-" + (/netchecks2/.test(decodeURI(location.href)) ? "open" : "plain") + ".json");
  const P = 18767, H = "http://127.0.0.1:" + P, ev = f => new Promise(f);
  const srv = (f, more) => ev(ok => { const s = http.createServer(f); if (more) more(s); s.listen(0, "127.0.0.1", () => ok(s)); });
  const framed = sandbox => ev(ok => { const f = document.createElement("iframe"); if (sandbox) f.sandbox = sandbox; f.style.display = "none";
    const heard = e => { if (e.data && e.data.framed && e.source === f.contentWindow) { window.removeEventListener("message", heard); f.remove(); ok(e.data.framed); } };
    window.addEventListener("message", heard); f.src = H + "/framed"; document.documentElement.appendChild(f); });
  const C = {
    where: () => [location.protocol, window.isSecureContext, typeof (window.crypto && crypto.subtle), typeof (window.crypto && crypto.randomUUID), typeof navigator.clipboard, typeof WebAssembly, typeof indexedDB, typeof EventSource, typeof Worker, location.origin, /Chrome/.test(navigator.userAgent)],
    "fetch, no CORS": async () => (await fetch(H + "/plain")).text(),
    "fetch localhost, no CORS": async () => (await fetch("http://localhost:" + P + "/plain")).text(),
    "fetch with CORS": async () => (await fetch(H + "/cors")).text(),
    "post JSON, no CORS": async () => (await fetch(H + "/echo", { method: "POST", headers: { "Content-Type": "application/json", Authorization: "Bearer x" }, body: '{"a":1}' })).text(),
    "post JSON, CORS": async () => (await fetch(H + "/corsecho", { method: "POST", headers: { "Content-Type": "application/json", Authorization: "Bearer x" }, body: '{"a":1}' })).text(),
    "headers of an answer, no CORS": async () => { const r = await fetch(H + "/plain"); return [r.status, r.headers.get("x-own"), r.type]; },
    "a stream, no CORS": async () => { const r = (await fetch(H + "/sse")).body.getReader(); let s = "", n = 0; for (;;) { const x = await r.read(); if (x.done) break; s += new TextDecoder().decode(x.value); n++; } return [s, n > 1]; },
    "XHR, no CORS": () => ev(ok => { const x = new XMLHttpRequest; x.open("GET", H + "/plain"); x.onload = () => ok([x.status, x.responseText]); x.onerror = () => ok("error"); x.send(); }),
    "XHR at once, no CORS": () => { const x = new XMLHttpRequest; x.open("GET", H + "/plain", false); x.send(); return [x.status, x.responseText]; },
    WebSocket: () => ev(ok => { const w = new WebSocket("ws://127.0.0.1:" + P + "/ws"), a = []; w.onopen = () => { a.push("open"); w.send("grü"); }; w.onmessage = e => { a.push(e.data); w.close(); }; w.onclose = () => ok(a); w.onerror = () => a.push("error"); }),
    EventSource: () => ev(ok => { const e = new EventSource(H + "/sse"), a = []; e.onmessage = m => { a.push(m.data); if (a.length == 2) { e.close(); ok(a); } }; e.onerror = () => { e.close(); ok(a.concat("error")); }; }),
    "EventSource, CORS": () => ev(ok => { const e = new EventSource(H + "/corssse"), a = []; e.onmessage = m => { a.push(m.data); if (a.length == 2) { e.close(); ok(a); } }; e.onerror = () => { e.close(); ok(a.concat("error")); }; }),
    "a page of the server in a frame": () => ev(ok => { const f = document.createElement("iframe"); addEventListener("message", e => ok(["said", e.data])); f.onload = () => setTimeout(() => ok("loaded, said nothing"), 800); f.src = H + "/page"; document.body.appendChild(f); }),
    "a page of another site in a frame": () => framed(),
    "the same, sandboxed": () => framed("allow-scripts"),
    "a script of the server": () => ev(ok => { const s = document.createElement("script"); s.onload = () => ok(window.fromServer); s.onerror = () => ok("error"); s.src = H + "/script.js"; document.head.appendChild(s); }),
    "a picture of the server into a canvas": () => ev(ok => { const i = new Image; i.onload = () => { const c = document.createElement("canvas"); c.width = c.height = 2; const x = c.getContext("2d"); x.drawImage(i, 0, 0); try { ok([...x.getImageData(0, 0, 1, 1).data]); } catch (e) { ok(e.name); } }; i.onerror = () => ok("error"); i.src = H + "/pic.png"; }),
    "internet, no CORS": async () => { const r = await fetch("https://example.com/"); return [r.status, /Example Domain/.test(await r.text())]; },
    "internet, http": async () => { const r = await fetch("http://example.com/"); return [r.status, /Example Domain/.test(await r.text())]; },
    "server of Node, page fetches": async () => { const s = await srv((q, r) => r.end("node " + q.url)); try { return await (await fetch("http://127.0.0.1:" + s.address().port + "/x")).text(); } finally { s.close(); } },
    "server of Node, WebSocket": async () => {
      const s = await srv(() => {}, s => s.on("upgrade", (q, sock) => { const k = require("crypto").createHash("sha1").update(q.headers["sec-websocket-key"] + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").digest("base64"); sock.write("HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Accept: " + k + "\r\n\r\n"); sock.write(Buffer.from([0x81, 2, 104, 105])); }));
      return ev(ok => { const w = new WebSocket("ws://127.0.0.1:" + s.address().port), a = []; w.onopen = () => a.push("open"); w.onmessage = e => { a.push(e.data); w.close(); s.close(); ok(a); }; w.onerror = () => { s.close(); ok(a.concat("error")); }; });
    },
    "server of Node, no host named": () => ev(ok => { const s = http.createServer((q, r) => r.end("x")); s.on("error", e => ok(e.code || e.message)); s.listen(0, () => { const a = s.address(); http.get({ host: "127.0.0.1", port: a.port }, r => { r.on("data", d => { s.close(); ok([typeof a.port, a.address, a.family, String(d)]); }); }); }); }),
    "server of Node, 0.0.0.0": () => ev(ok => { const s = http.createServer((q, r) => r.end("x")); s.on("error", e => ok(e.code || e.message)); s.listen(0, "0.0.0.0", () => { const a = s.address(); s.close(); ok([a.address]); }); }),
    "net to the internet": () => ev(ok => { const s = require("net").connect(80, "example.com", () => s.write("GET / HTTP/1.0\r\nHost: example.com\r\n\r\n")); s.once("data", d => { s.destroy(); ok(String(d).slice(0, 8)); }); s.on("error", e => ok(e.code || e.message)); }),
    "tls to the internet": () => ev(ok => { const s = require("tls").connect(443, "example.com", { servername: "example.com" }, () => s.write("GET / HTTP/1.0\r\nHost: example.com\r\n\r\n")); s.once("data", d => { s.destroy(); ok(String(d).slice(0, 8)); }); s.on("error", e => ok(e.code || e.message)); }),
    "https to the internet": () => ev(ok => require("https").get("https://example.com/", r => { r.resume(); ok(r.statusCode); }).on("error", e => ok(e.code || e.message))),
    "https.createServer": () => typeof require("https").createServer({}, () => {}).listen,
    "Module._compile": () => { const M = require("module"), m = new M("enc"); m._compile("module.exports = require('path').join('a','b')", path.join(os.tmpdir(), "enc.js")); return m.exports; },
    "require.extensions": () => { const M = require("module"), f = path.join(os.tmpdir(), "x" + (/netchecks2/.test(location.href) ? 2 : 1) + ".bae1"); fs.writeFileSync(f, "cba"); M._extensions[".bae1"] = (m, n) => { m.exports = fs.readFileSync(n, "utf8").split("").reverse().join(""); }; try { return require(f); } finally { fs.unlinkSync(f); delete M._extensions[".bae1"]; } },
    "vm.Script": () => { const vm = require("vm"), s = new vm.Script("1+2", { produceCachedData: true }); return [s.runInThisContext(), Buffer.isBuffer(s.cachedData), s.cachedDataProduced]; },
    "vm bytecode": () => { const vm = require("vm"), a = new vm.Script("(function(){return 6*7})", {}), d = a.createCachedData(), b = new vm.Script("(function(){return 6*7})", { cachedData: d }); return [Buffer.isBuffer(d), b.cachedDataRejected, b.runInThisContext()()]; },
    "v8 flags": () => { require("v8").setFlagsFromString("--no-lazy"); return "done"; },
    "secret text run": () => { const c = require("crypto"), k = c.scryptSync("p", "s", 32), i = Buffer.alloc(16), e = c.createCipheriv("aes-256-cbc", k, i), t = e.update("6*7", "utf8", "hex") + e.final("hex"), d = c.createDecipheriv("aes-256-cbc", k, i); return (0, eval)(d.update(t, "hex", "utf8") + d.final("utf8")); },
    "WebCrypto": async () => { const k = await crypto.subtle.importKey("raw", new Uint8Array(16), "AES-CBC", false, ["encrypt"]); return (await crypto.subtle.encrypt({ name: "AES-CBC", iv: new Uint8Array(16) }, k, new Uint8Array(3))).byteLength; },
    fork: () => ev(ok => { const f = path.join(os.tmpdir(), "bae-fork.js"); fs.writeFileSync(f, "process.send(process.argv[2])"); const p = require("child_process").fork(f, ["hi"]); p.on("message", m => ok(m)); p.on("error", e => ok(e.code || e.message)); p.on("exit", c => setTimeout(() => ok("exit " + c), 300)); }),
    "worker_threads": () => ev(ok => { const w = new (require("worker_threads").Worker)("require('worker_threads').parentPort.postMessage(5)", { eval: true }); w.on("message", ok); w.on("error", e => ok(e.message)); }),
    "Worker of the page": () => ev(ok => { const w = new Worker(URL.createObjectURL(new Blob(["postMessage(6)"]))); w.onmessage = e => ok(e.data); w.onerror = e => ok("error " + e.message); }),
    "a socket in evalScript": () => ev(ok => window.__adobe_cep__.evalScript("var s=new Socket;s.timeout=3;var o=s.open('127.0.0.1:" + P + "','UTF-8');s.write('GET /plain HTTP/1.0\\r\\n\\r\\n');var r=s.read(9999);s.close();o+' '+r.split('\\n\\n')[1]", ok)),
  };
  (async () => {
    const R = {};
    for (const n of Object.keys(C)) {
      try { R[n] = await Promise.race([Promise.resolve().then(C[n]), ev(ok => setTimeout(() => ok("NO ANSWER"), 8000))]); } catch (e) { R[n] = "THREW " + e.name + ": " + e.message; }
      if (R[n] === undefined) R[n] = "undefined";
      fs.writeFileSync(out + ".part", JSON.stringify(R, null, 1));
    }
    fs.renameSync(out + ".part", out);
  })();
})();
