// ParentControl sync server — Cloudflare Workers + D1 edition.
// Same API as the Python server.py version, so the Android app works
// unchanged; only the server address in Settings differs.
// Free plan: 100,000 requests/day, D1 5 GB — no credit card, no sleep.
//
// D1 binding name must be: DB
// Tables are created automatically on first request.

const SCHEMA = [
  `CREATE TABLE IF NOT EXISTS devices(
     id INTEGER PRIMARY KEY AUTOINCREMENT, role TEXT, device_name TEXT,
     link_code TEXT, created_at INTEGER)`,
  `CREATE TABLE IF NOT EXISTS events(
     id INTEGER PRIMARY KEY AUTOINCREMENT, link_code TEXT, type TEXT,
     app TEXT, sender TEXT, text TEXT, lat REAL, lng REAL, created_at INTEGER)`,
  `CREATE TABLE IF NOT EXISTS commands(
     id INTEGER PRIMARY KEY AUTOINCREMENT, link_code TEXT, action TEXT,
     target TEXT, kind TEXT, status TEXT DEFAULT 'pending', created_at INTEGER)`,
];

let schemaReady = false;
async function ensureSchema(db) {
  if (schemaReady) return;
  for (const sql of SCHEMA) await db.prepare(sql).run();
  schemaReady = true;
}

function send(obj, status = 200) {
  return new Response(JSON.stringify(obj), {
    status,
    headers: {
      "Content-Type": "application/json; charset=utf-8",
      "Access-Control-Allow-Origin": "*",
      "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
      "Access-Control-Allow-Headers": "Content-Type",
    },
  });
}

async function newCode(db) {
  for (let i = 0; i < 20; i++) {
    const code = String(Math.floor(100000 + Math.random() * 900000));
    const row = await db
      .prepare("SELECT 1 AS x FROM devices WHERE link_code=?")
      .bind(code)
      .first();
    if (!row) return code;
  }
  return String(Math.floor(100000 + Math.random() * 900000));
}

export default {
  async fetch(request, env) {
    const db = env.DB;
    const url = new URL(request.url);
    const path = url.pathname;
    const code = url.searchParams.get("link_code") || "";

    if (request.method === "OPTIONS") return send({});

    await ensureSchema(db);

    if (request.method === "GET") {
      if (path === "/health") {
        return send({
          ok: true,
          service: "parentcontrol-sync",
          time: Math.floor(Date.now() / 1000),
        });
      }
      if (path === "/api/events") {
        if (!code) return send({ error: "link_code required" }, 400);
        const since = parseInt(url.searchParams.get("since_id") || "0", 10) || 0;
        const { results } = await db
          .prepare(
            "SELECT * FROM events WHERE link_code=? AND id>? ORDER BY id ASC LIMIT 200"
          )
          .bind(code, since)
          .all();
        return send({ events: results });
      }
      if (path === "/api/commands") {
        if (!code) return send({ error: "link_code required" }, 400);
        const { results } = await db
          .prepare(
            "SELECT * FROM commands WHERE link_code=? AND status='pending' ORDER BY id ASC"
          )
          .bind(code)
          .all();
        return send({ commands: results });
      }
      if (path === "/api/status") {
        if (!code) return send({ error: "link_code required" }, 400);
        const dev = await db
          .prepare("SELECT COUNT(*) AS n FROM devices WHERE link_code=?")
          .bind(code)
          .first();
        const ev = await db
          .prepare("SELECT COUNT(*) AS n FROM events WHERE link_code=?")
          .bind(code)
          .first();
        const pend = await db
          .prepare(
            "SELECT COUNT(*) AS n FROM commands WHERE link_code=? AND status='pending'"
          )
          .bind(code)
          .first();
        const last = await db
          .prepare(
            "SELECT * FROM events WHERE link_code=? ORDER BY id DESC LIMIT 1"
          )
          .bind(code)
          .first();
        return send({
          link_code: code,
          devices: dev.n,
          events: ev.n,
          pending_commands: pend.n,
          last_event: last || null,
        });
      }
      return send({ error: "not found" }, 404);
    }

    if (request.method === "POST") {
      let data;
      try {
        data = JSON.parse((await request.text()) || "{}");
      } catch (e) {
        return send({ error: "invalid json" }, 400);
      }
      const now = Math.floor(Date.now() / 1000);

      if (path === "/api/register") {
        const role = data.role || "father";
        const name = data.device_name || "";
        const linkCode = data.link_code || (await newCode(db));
        // Idempotent: same role + code re-registers the same device,
        // so the app can safely call register on every poll.
        const row = await db
          .prepare("SELECT id FROM devices WHERE link_code=? AND role=?")
          .bind(linkCode, role)
          .first();
        if (row) {
          return send({ device_id: row.id, link_code: linkCode, role });
        }
        const res = await db
          .prepare(
            "INSERT INTO devices(role, device_name, link_code, created_at) VALUES(?,?,?,?)"
          )
          .bind(role, name, linkCode, now)
          .run();
        return send({
          device_id: res.meta.last_row_id,
          link_code: linkCode,
          role,
        });
      }

      if (path === "/api/link") {
        const linkCode = data.link_code || "";
        const row = await db
          .prepare("SELECT 1 AS x FROM devices WHERE link_code=?")
          .bind(linkCode)
          .first();
        if (!row) return send({ error: "link_code not found" }, 404);
        await db
          .prepare(
            "INSERT INTO devices(role, device_name, link_code, created_at) VALUES(?,?,?,?)"
          )
          .bind("child", data.device_name || "", linkCode, now)
          .run();
        return send({ ok: true, role: "child", link_code: linkCode });
      }

      if (path === "/api/events") {
        const linkCode = data.link_code || "";
        if (!linkCode) return send({ error: "link_code required" }, 400);
        const res = await db
          .prepare(
            "INSERT INTO events(link_code,type,app,sender,text,lat,lng,created_at) VALUES(?,?,?,?,?,?,?,?)"
          )
          .bind(
            linkCode,
            data.type || "",
            data.app || "",
            data.sender || "",
            data.text || "",
            data.lat ?? null,
            data.lng ?? null,
            now
          )
          .run();
        return send({ id: res.meta.last_row_id });
      }

      if (path === "/api/commands") {
        const linkCode = data.link_code || "";
        if (!linkCode) return send({ error: "link_code required" }, 400);
        const res = await db
          .prepare(
            "INSERT INTO commands(link_code,action,target,kind,status,created_at) VALUES(?,?,?,?, 'pending',?)"
          )
          .bind(
            linkCode,
            data.action || "",
            data.target || "",
            data.kind || "",
            now
          )
          .run();
        return send({ id: res.meta.last_row_id });
      }

      if (path.startsWith("/api/commands/") && path.endsWith("/ack")) {
        const cid = parseInt(path.split("/")[3], 10);
        if (Number.isNaN(cid)) return send({ error: "bad id" }, 400);
        await db
          .prepare("UPDATE commands SET status='done' WHERE id=?")
          .bind(cid)
          .run();
        return send({ ok: true });
      }

      return send({ error: "not found" }, 404);
    }

    return send({ error: "not found" }, 404);
  },
};
