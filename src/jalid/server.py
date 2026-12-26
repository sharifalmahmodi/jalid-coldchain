"""HTTP API + Arabic RTL operations console (standard library only).

Auth: bearer token from JALID_API_TOKEN when set guards every endpoint
except /health and the read-only console shell (0.5.0; before, /stats and
/api/plans/<id> answered without it). Endpoints: /health /stats /console /api/plan (POST) /api/plans/<id>
/api/jobs (POST). Planning runs JALID on the posted dispatch day.
"""
from __future__ import annotations

import hmac
import json
import os
from urllib.parse import urlsplit
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .domain import InputContractError
from .jalid import JalidConfig, plan_jalid
from .report import arabic_manifest, plan_to_dict
from .request import parse_plan_request
from .store import Store

CONSOLE = """<!DOCTYPE html><html lang="ar" dir="rtl"><head><meta charset="utf-8">
<title>جليد — كونسول تشغيل سلسلة التبريد</title>
<style>body{font-family:sans-serif;background:#0b2233;color:#e8f4f8;margin:2rem}
.card{background:#12344a;border-radius:12px;padding:1.2rem;margin:1rem 0}
h1{color:#7fd4f7}pre{white-space:pre-wrap;line-height:1.9}</style></head>
<body><h1>جليد Jalid — توزيع اللقاحات والأدوية بسلسلة التبريد</h1>
<div class="card"><h2>حالة النظام</h2><pre id="stats">جارٍ التحميل…</pre></div>
<div class="card"><h2>آخر خطة توزيع</h2><pre id="plan">لا توجد خطة بعد — أنشئ واحدة عبر API أو CLI.</pre></div>
<script>
fetch('/stats').then(r=>r.json()).then(d=>{
 document.getElementById('stats').textContent=JSON.stringify(d,null,2);});
</script></body></html>"""


def make_handler(store: Store):
    token = os.environ.get("JALID_API_TOKEN", "")

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):  # quiet; audit table is the record
            pass

        def _send(self, code, body, ctype="application/json"):
            data = body if isinstance(body, bytes) else \
                (body if isinstance(body, str) else json.dumps(body, ensure_ascii=False)).encode()
            self.send_response(code)
            self.send_header("Content-Type", ctype + "; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Referrer-Policy", "no-referrer")
            self.end_headers()
            self.wfile.write(data)

        def _authed(self):
            return not token or hmac.compare_digest(
                self.headers.get("Authorization", ""), f"Bearer {token}")

        def do_GET(self):
            self.path = urlsplit(self.path).path
            if self.path == "/health":
                self._send(200, {"status": "ok", "service": "jalid-coldchain"})
            elif self.path == "/stats":
                if not self._authed():
                    return self._send(401, {"error": "unauthorized"})
                self._send(200, store.stats())
            elif self.path in ("/", "/console"):
                self._send(200, CONSOLE, "text/html")
            elif self.path.startswith("/api/plans/"):
                if not self._authed():
                    return self._send(401, {"error": "unauthorized"})
                try:
                    plan_id = int(self.path.rsplit("/", 1)[1])
                except ValueError:
                    return self._send(400, {"error": "plan id must be an integer"})
                plan = store.get_plan(plan_id)
                self._send(200 if plan else 404, plan or {"error": "not found"})
            else:
                self._send(404, {"error": "not found"})

        def do_POST(self):
            if not self._authed():
                return self._send(401, {"error": "unauthorized"})
            self.path = urlsplit(self.path).path
            try:
                length = int(self.headers.get("Content-Length", 0))
            except ValueError:
                return self._send(400, {"error": "invalid Content-Length"})
            if length < 0:
                return self._send(400, {"error": "invalid Content-Length"})
            if length > 5_000_000:  # discard without storing, then refuse
                remaining = length
                while remaining > 0:
                    chunk = self.rfile.read(min(65536, remaining))
                    if not chunk:
                        break
                    remaining -= len(chunk)
                return self._send(413, {"error": "body too large (max 5MB)"})
            try:
                body = json.loads(self.rfile.read(length) or b"{}")
            except (ValueError, json.JSONDecodeError) as exc:
                return self._send(400, {"error": f"invalid JSON body: {exc}"})
            if self.path == "/api/plan":
                try:
                    req = parse_plan_request(body)
                    plan = plan_jalid(req.depot, req.hub, req.facilities,
                                      req.lots, req.vehicles, req.ambient_at,
                                      JalidConfig(seed=req.seed))
                except InputContractError as exc:
                    return self._send(400, {"error": str(exc)})
                payload = plan_to_dict(plan)
                pid = store.save_plan(req.hub, payload, plan.planned_doses())
                store.audit("api", "plan_created", f"hub={req.hub} plan={pid}")
                self._send(201, {"plan_id": pid, "plan": payload,
                                 "manifest_ar": arabic_manifest(plan)})
            elif self.path == "/api/jobs":
                if not isinstance(body, dict):
                    return self._send(400, {"error": "job body must be an object"})
                jid = store.enqueue(body.get("kind", "plan"), body)
                self._send(202, {"job_id": jid})
            else:
                self._send(404, {"error": "not found"})

    return Handler


def serve(host: str = "0.0.0.0", port: int = 8471, db: str = "jalid.db") -> None:
    server = ThreadingHTTPServer((host, port), make_handler(Store(db)))
    print(f"jalid-coldchain listening on http://{host}:{port}/console")
    server.serve_forever()
