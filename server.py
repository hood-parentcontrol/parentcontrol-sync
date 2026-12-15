#!/usr/bin/env python3
"""
ParentControl sync server — free, no paid subscription, stdlib only.
SQLite + http.server. No external dependencies, so it runs anywhere
Python 3 is available, including Render free tier.

Endpoints (all JSON):
  GET  /health
  POST /api/register   {"role":"father"|"child","device_name":"..."} -> {"device_id","link_code"}
                       Father gets a fresh 6-digit link code. Child may pass
                       "link_code" to join an existing father code.
  POST /api/link      {"link_code":"123456","device_name":"..."} -> {"ok":true,"role":"child"}
  POST /api/events    {"link_code","type","app","sender","text","lat","lng"} -> {"id":N}
                       type: notification|location|app|search|youtube|alert|heartbeat
  GET  /api/events?link_code=...&since_id=0 -> {"events":[...]}
  POST /api/commands  {"link_code","action":"block|unblock","target":"...","kind":"app|site"}
  GET  /api/commands?link_code=... -> {"commands":[...pending...]}
  POST /api/commands/<id>/ack -> {"ok":true}
  GET  /api/status?link_code=... -> {"link_code","devices":N,"events":N,"pending_commands":N,"last_event":...}

Run:  python3 server.py          (PORT env, default 8000)
Data: sync.db in the same folder.
"""
import json
import os
import random
import sqlite3
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

DB = os.environ.get("SYNC_DB") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "sync.db")
PORT = int(os.environ.get("PORT", "8000"))

def db():
    c = sqlite3.connect(DB)
    c.row_factory = sqlite3.Row
    c.execute("""CREATE TABLE IF NOT EXISTS devices(
        id INTEGER PRIMARY KEY AUTOINCREMENT, role TEXT, device_name TEXT,
        link_code TEXT, created_at INTEGER)""")
    c.execute("""CREATE TABLE IF NOT EXISTS events(
        id INTEGER PRIMARY KEY AUTOINCREMENT, link_code TEXT, type TEXT,
        app TEXT, sender TEXT, text TEXT, lat REAL, lng REAL, created_at INTEGER)""")
    c.execute("""CREATE TABLE IF NOT EXISTS commands(
        id INTEGER PRIMARY KEY AUTOINCREMENT, link_code TEXT, action TEXT,
        target TEXT, kind TEXT, status TEXT DEFAULT 'pending', created_at INTEGER)""")
    c.commit()
    return c

def new_code(c):
    for _ in range(20):
        code = "%06d" % random.randint(100000, 999999)
        row = c.execute("SELECT 1 FROM devices WHERE link_code=?", (code,)).fetchone()
        if not row:
            return code
    return "%06d" % random.randint(100000, 999999)

class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, obj, status=200):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self):
        self._send({})

    def do_GET(self):
        u = urlparse(self.path)
        q = parse_qs(u.query)
        code = (q.get("link_code") or [""])[0]
        if u.path == "/health":
            return self._send({"ok": True, "service": "parentcontrol-sync", "time": int(time.time())})
        if u.path == "/api/events":
            if not code:
                return self._send({"error": "link_code required"}, 400)
            since = int((q.get("since_id") or ["0"])[0])
            c = db()
            rows = c.execute("SELECT * FROM events WHERE link_code=? AND id>? ORDER BY id ASC LIMIT 200",
                             (code, since)).fetchall()
            c.close()
            return self._send({"events": [dict(r) for r in rows]})
        if u.path == "/api/commands":
            if not code:
                return self._send({"error": "link_code required"}, 400)
            c = db()
            rows = c.execute("SELECT * FROM commands WHERE link_code=? AND status='pending' ORDER BY id ASC",
                             (code,)).fetchall()
            c.close()
            return self._send({"commands": [dict(r) for r in rows]})
        if u.path == "/api/status":
            if not code:
                return self._send({"error": "link_code required"}, 400)
            c = db()
            dev = c.execute("SELECT COUNT(*) n FROM devices WHERE link_code=?", (code,)).fetchone()["n"]
            ev = c.execute("SELECT COUNT(*) n FROM events WHERE link_code=?", (code,)).fetchone()["n"]
            pend = c.execute("SELECT COUNT(*) n FROM commands WHERE link_code=? AND status='pending'", (code,)).fetchone()["n"]
            last = c.execute("SELECT * FROM events WHERE link_code=? ORDER BY id DESC LIMIT 1", (code,)).fetchone()
            c.close()
            return self._send({"link_code": code, "devices": dev, "events": ev,
                               "pending_commands": pend,
                               "last_event": dict(last) if last else None})
        return self._send({"error": "not found"}, 404)

    def do_POST(self):
        u = urlparse(self.path)
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length else b"{}"
        try:
            data = json.loads(raw.decode("utf-8") or "{}")
        except Exception:
            return self._send({"error": "invalid json"}, 400)
        now = int(time.time())
        c = db()
        if u.path == "/api/register":
            role = data.get("role", "father")
            name = data.get("device_name", "")
            code = data.get("link_code") or new_code(c)
            # Idempotent: same role + code re-registers the same device,
            # so the app can safely call register on every poll.
            row = c.execute("SELECT id FROM devices WHERE link_code=? AND role=?", (code, role)).fetchone()
            if row:
                c.close()
                return self._send({"device_id": row["id"], "link_code": code, "role": role})
            cur = c.execute("INSERT INTO devices(role, device_name, link_code, created_at) VALUES(?,?,?,?)",
                            (role, name, code, now))
            c.commit()
            did = cur.lastrowid
            c.close()
            return self._send({"device_id": did, "link_code": code, "role": role})
        if u.path == "/api/link":
            code = data.get("link_code", "")
            row = c.execute("SELECT 1 FROM devices WHERE link_code=?", (code,)).fetchone()
            if not row:
                c.close()
                return self._send({"error": "link_code not found"}, 404)
            c.execute("INSERT INTO devices(role, device_name, link_code, created_at) VALUES(?,?,?,?)",
                      ("child", data.get("device_name", ""), code, now))
            c.commit()
            c.close()
            return self._send({"ok": True, "role": "child", "link_code": code})
        if u.path == "/api/events":
            code = data.get("link_code", "")
            if not code:
                c.close()
                return self._send({"error": "link_code required"}, 400)
            cur = c.execute("INSERT INTO events(link_code,type,app,sender,text,lat,lng,created_at) VALUES(?,?,?,?,?,?,?,?)",
                            (code, data.get("type", ""), data.get("app", ""), data.get("sender", ""),
                             data.get("text", ""), data.get("lat"), data.get("lng"), now))
            c.commit()
            eid = cur.lastrowid
            c.close()
            return self._send({"id": eid})
        if u.path == "/api/commands":
            code = data.get("link_code", "")
            if not code:
                c.close()
                return self._send({"error": "link_code required"}, 400)
            cur = c.execute("INSERT INTO commands(link_code,action,target,kind,status,created_at) VALUES(?,?,?,?, 'pending',?)",
                            (code, data.get("action", ""), data.get("target", ""), data.get("kind", ""), now))
            c.commit()
            cid = cur.lastrowid
            c.close()
            return self._send({"id": cid})
        if u.path.startswith("/api/commands/") and u.path.endswith("/ack"):
            try:
                cid = int(u.path.split("/")[3])
            except Exception:
                c.close()
                return self._send({"error": "bad id"}, 400)
            c.execute("UPDATE commands SET status='done' WHERE id=?", (cid,))
            c.commit()
            c.close()
            return self._send({"ok": True})
        c.close()
        return self._send({"error": "not found"}, 404)

if __name__ == "__main__":
    db().close()
    print(f"ParentControl sync server on port {PORT} (free, stdlib only)", flush=True)
    ThreadingHTTPServer(("0.0.0.0", PORT), H).serve_forever()
