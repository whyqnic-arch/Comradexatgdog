#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Comrade Chat — servidor oficial do partido.
Rode:  python3 server.py
Depois abra http://localhost:8000 no navegador (ou o IP da máquina na rede).
Os usuarios ficam em users.txt (uma linha por camarada) e o resto em data.json.
Apenas biblioteca padrao do Python. Sem pip, sem dependencias.
"""
import json, os, threading, socket
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

BASE = os.path.dirname(os.path.abspath(__file__))
HTML_FILE = os.path.join(BASE, "ComradeChat.html")
USERS_TXT = os.path.join(BASE, "users.txt")
DATA_JSON = os.path.join(BASE, "data.json")
LOCK = threading.RLock()
COLS = ["profiles", "channels", "messages", "topics", "replies"]
PORT = 8000


def load_users():
    users = {}
    if os.path.exists(USERS_TXT):
        with open(USERS_TXT, encoding="utf-8") as f:
            for line in f:
                parts = line.rstrip("\n").split("\t")
                if len(parts) >= 2 and parts[0]:
                    users[parts[0]] = parts[1]
    return users


def load_data():
    with LOCK:
        if not os.path.exists(DATA_JSON):
            return {c: [] for c in COLS}
        try:
            with open(DATA_JSON, encoding="utf-8") as f:
                d = json.load(f)
        except Exception:
            d = {c: [] for c in COLS}
        for c in COLS:
            if not isinstance(d.get(c), list):
                d[c] = []
        return d


def save_data(d):
    tmp = DATA_JSON + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False)
    os.replace(tmp, DATA_JSON)


def client_ip(handler):
    return handler.client_address[0] if handler.client_address else "?"


class H(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        print("[%s] %s" % (self.address_string(), fmt % args))

    def _send(self, code, body, ctype="application/json; charset=utf-8"):
        data = body.encode("utf-8") if isinstance(body, str) else body
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def _json_body(self):
        try:
            n = int(self.headers.get("Content-Length", 0))
            return json.loads(self.rfile.read(n) or b"{}")
        except Exception:
            return {}

    def do_GET(self):
        path = self.path.split("?")[0]
        if path == "/" or path == "/index.html":
            if os.path.exists(HTML_FILE):
                with open(HTML_FILE, "rb") as f:
                    self._send(200, f.read(), "text/html; charset=utf-8")
            else:
                self._send(404, json.dumps({"ok": False, "error": "ComradeChat.html nao encontrado"}))
        elif path == "/api/ping":
            self._send(200, json.dumps({"ok": True}))
        elif path == "/api/state":
            d = load_data()
            self._send(200, json.dumps(d, ensure_ascii=False))
        elif path == "/api/users.txt":
            if os.path.exists(USERS_TXT):
                with open(USERS_TXT, "rb") as f:
                    self._send(200, f.read(), "text/plain; charset=utf-8")
            else:
                self._send(200, b"", "text/plain; charset=utf-8")
        else:
            self._send(404, json.dumps({"ok": False, "error": "rota invalida"}))

    def do_POST(self):
        path = self.path.split("?")[0]
        b = self._json_body()
        if path == "/api/register":
            u = str(b.get("user", "")).strip().lower()[:20]
            h = str(b.get("hash", ""))[:80]
            if len(u) < 3 or not h:
                return self._send(200, json.dumps({"ok": False, "error": "codinome invalido"}))
            with LOCK:
                users = load_users()
                if u in users:
                    return self._send(200, json.dumps({"ok": False, "error": "codinome ja em uso"}))
                with open(USERS_TXT, "a", encoding="utf-8") as f:
                    f.write("%s\t%s\t%s\n" % (u, h, client_ip(self)))
            print("++ novo camarada registrado: %s (%s)" % (u, client_ip(self)))
            return self._send(200, json.dumps({"ok": True}))
        if path == "/api/login":
            u = str(b.get("user", "")).strip().lower()[:20]
            h = str(b.get("hash", ""))[:80]
            users = load_users()
            if u not in users or users[u] != h:
                return self._send(200, json.dumps({"ok": False, "error": "codinome ou senha incorretos"}))
            return self._send(200, json.dumps({"ok": True}))
        if path == "/api/check":
            u = str(b.get("user", "")).strip().lower()[:20]
            return self._send(200, json.dumps({"ok": u in load_users()}))
        if path == "/api/save":
            col = b.get("col")
            item = b.get("item")
            if col not in COLS or not isinstance(item, dict):
                return self._send(200, json.dumps({"ok": False, "error": "colecao invalida"}))
            for k in list(item.keys()):
                if isinstance(item[k], str) and len(item[k]) > 200000:
                    item[k] = item[k][:200000]
            with LOCK:
                d = load_data()
                if col == "profiles":
                    uid = str(item.get("uid", ""))[:40]
                    found = False
                    for i, p in enumerate(d[col]):
                        if isinstance(p, dict) and p.get("uid") == uid:
                            d[col][i] = item
                            found = True
                            break
                    if not found:
                        d[col].append(item)
                else:
                    iid = str(item.get("id", ""))[:60]
                    if iid and not any(isinstance(x, dict) and x.get("id") == iid for x in d[col]):
                        d[col].append(item)
                if len(d[col]) > 5000:
                    d[col] = d[col][-5000:]
                save_data(d)
            return self._send(200, json.dumps({"ok": True}))
        self._send(404, json.dumps({"ok": False, "error": "rota invalida"}))


def main():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
    except Exception:
        ip = "127.0.0.1"
    print("=" * 56)
    print("  COMRADE CHAT — servidor do partido")
    print("=" * 56)
    print("  No seu PC :  http://localhost:%d" % PORT)
    print("  Na rede   :  http://%s:%d" % (ip, PORT))
    print("  Usuarios  :  %s" % USERS_TXT)
    print("  Dados     :  %s" % DATA_JSON)
    print("  Pare com  :  Ctrl+C")
    print("=" * 56)
    ThreadingHTTPServer(("0.0.0.0", PORT), H).serve_forever()


if __name__ == "__main__":
    main()
