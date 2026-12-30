"""Chrome's debugging port (what CEP's pages are, too), with nothing but Python."""
import base64, json, os, socket, struct, time, urllib.request


def pages(port):
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/json", timeout=3) as r:
            return json.load(r)
    except (OSError, ValueError):
        return []


class Page:
    def __init__(self, port, match=lambda p: True, seconds=60):
        end = time.time() + seconds
        while True:
            there = [p for p in pages(port) if p.get("webSocketDebuggerUrl") and match(p)]
            if there:
                break
            if time.time() > end:
                raise TimeoutError(f"no page at port {port}; there are {[(p.get('type'), p.get('url')) for p in pages(port)]}")
            time.sleep(0.4)
        self.about = there[0]
        path = self.about["webSocketDebuggerUrl"].split("/", 3)[3]
        self.s = socket.create_connection(("127.0.0.1", port), timeout=120)
        key = base64.b64encode(os.urandom(16)).decode()
        self.s.sendall(f"GET /{path} HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                       f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n".encode())
        head = b""
        while b"\r\n\r\n" not in head:
            more = self.s.recv(1)
            if not more:
                raise ConnectionError(head)
            head += more
        assert b" 101 " in head.split(b"\r\n")[0], head
        self.n, self.events = 0, []

    def _get(self, n):
        out = b""
        while len(out) < n:
            more = self.s.recv(min(65536, n - len(out)))
            if not more:
                raise ConnectionError("the page is gone")
            out += more
        return out

    def _read(self):
        whole = b""
        while True:
            a, b = self._get(2)
            n = b & 127
            if n == 126:
                n = struct.unpack(">H", self._get(2))[0]
            elif n == 127:
                n = struct.unpack(">Q", self._get(8))[0]
            data, kind = self._get(n), a & 15
            if kind == 8:
                raise ConnectionError("the page closed")
            if kind == 9:
                self._send(data, 10)
                continue
            if kind in (0, 1, 2):
                whole += data
                if a & 128:
                    return json.loads(whole)

    def _send(self, data, kind=1):
        n, mask = len(data), os.urandom(4)
        head = bytes([128 | kind]) + (bytes([128 | n]) if n < 126 else bytes([254]) + struct.pack(">H", n) if n < 65536 else bytes([255]) + struct.pack(">Q", n))
        self.s.sendall(head + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(data)))

    def call(self, method, **params):
        self.n += 1
        self._send(json.dumps({"id": self.n, "method": method, "params": params}).encode())
        while True:
            m = self._read()
            if m.get("id") == self.n:
                if "error" in m:
                    raise RuntimeError(f"{method}: {m['error'].get('message')}")
                return m["result"]
            self.events.append(m)
            del self.events[:-50]

    def js(self, expression):
        r = self.call("Runtime.evaluate", expression=expression, awaitPromise=True, returnByValue=True)
        if "exceptionDetails" in r:
            raise RuntimeError(json.dumps(r["exceptionDetails"])[:400])
        return r["result"].get("value")

    def click(self, selector):
        """A real click of the mouse, in the middle of an element of the page."""
        at = self.js(f"(()=>{{const b=document.querySelector({json.dumps(selector)}).getBoundingClientRect();return [b.x+b.width/2,b.y+b.height/2]}})()")
        for kind, more in (("mouseMoved", {}), ("mousePressed", {"button": "left", "clickCount": 1}), ("mouseReleased", {"button": "left", "clickCount": 1})):
            self.call("Input.dispatchMouseEvent", type=kind, x=at[0], y=at[1], **more)
            time.sleep(0.08)

    def picture(self, path):
        data = base64.b64decode(self.call("Page.captureScreenshot", format="png")["data"])
        with open(path, "wb") as f:
            f.write(data)
