import http.server,socketserver,time,hashlib,base64,struct,zlib
def png():
    def c(t,d): return struct.pack('>I',len(d))+t+d+struct.pack('>I',zlib.crc32(t+d))
    return b'\x89PNG\r\n\x1a\n'+c(b'IHDR',struct.pack('>IIBBBBB',2,2,8,2,0,0,0))+c(b'IDAT',zlib.compress((b'\0'+b'\xff\0\0'*2)*2))+c(b'IEND',b'')
class H(http.server.BaseHTTPRequestHandler):
    def log_message(s,*a): open('web.log','a').write(repr((s.command,s.path,s.headers.get('Origin'),s.headers.get('User-Agent')))+'\n')
    def out(s,b,t='text/plain; charset=utf-8',cors=False):
        s.send_response(200); s.send_header('Content-Type',t); s.send_header('Content-Length',str(len(b))); s.send_header('X-Own','seen')
        if cors: s.cors()
        s.end_headers(); s.wfile.write(b)
    def cors(s): s.send_header('Access-Control-Allow-Origin','*'); s.send_header('Access-Control-Allow-Headers','*, Authorization, Content-Type')
    def do_OPTIONS(s):
        if s.path.startswith('/cors'): s.send_response(204); s.cors(); s.end_headers()
        else: s.send_error(501)
    def do_POST(s): s.out(s.rfile.read(int(s.headers['Content-Length'])),cors=s.path.startswith('/cors'))
    def do_GET(s):
        p=s.path
        if p=='/plain': s.out('plain grü'.encode())
        elif p=='/cors': s.out(b'cors',cors=True)
        elif p in('/sse','/corssse'):
            s.send_response(200); s.send_header('Content-Type','text/event-stream'); 
            if p[1]=='c': s.cors()
            s.end_headers()
            for i in range(2): s.wfile.write(b'data: %d\n\n'%i); s.wfile.flush(); time.sleep(.4)
        elif p=='/page': s.out(b'<body><script>parent.postMessage("hello "+location.host,"*")</script>','text/html')
        elif p=='/framed': s.out(b"""<body><script>
(async () => {
  const said = {};
  try { said.reads = await (await fetch("http://localhost:18767/plain")).text(); } catch (e) { said.reads = "kept away"; }
  try { said.put = await (await fetch("http://localhost:18767/plain", { method: "PUT", headers: { "X-A": "1" } })).status; } catch (e) { said.put = "kept away"; }
  try { said.page = parent.document ? "reached" : "kept away"; } catch (e) { said.page = "kept away"; }
  try { said.node = typeof parent.require; } catch (e) { said.node = "kept away"; }
  parent.postMessage({ framed: said }, "*");
})();</script>""",'text/html')
        elif p=='/script.js': s.out(b'window.fromServer="ran"','text/javascript')
        elif p=='/pic.png': s.out(png(),'image/png')
        elif p=='/ws':
            k=base64.b64encode(hashlib.sha1((s.headers['Sec-WebSocket-Key']+'258EAFA5-E914-47DA-95CA-C5AB0DC85B11').encode()).digest()).decode()
            s.connection.sendall(f'HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Accept: {k}\r\n\r\n'.encode())
            h=s.rfile.read(2); n=h[1]&127; m=s.rfile.read(4); d=bytes(c^m[i&3] for i,c in enumerate(s.rfile.read(n))); s.connection.sendall(bytes([0x81,len(d)+3])+b'to '+d); s.rfile.read(2); s.close_connection=True
        else: s.send_error(404)
class S(socketserver.ThreadingMixIn,http.server.HTTPServer): daemon_threads=True; allow_reuse_address=True
S(('127.0.0.1',18767),H).serve_forever()
