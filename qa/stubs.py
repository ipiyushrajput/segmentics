"""QA stubs: fixture channels on one origin, and a request counter on :18098.

Run with the backend's interpreter: `backend/.venv/bin/python qa/stubs.py qa/out/stubs.json`.
Every value here is made up.
"""
import json, sys, threading, time
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from tests.fixtures.server import FixtureServer, Route, build_simple_channel, build_demuxed_channel

origin = FixtureServer(); origin.start()
clean = build_simple_channel(origin, variant_count=2, segment_count=6, segment_duration=2.0)
# a second channel on the same origin under another prefix: its first segment is missing
broken_master = origin.url("master.m3u8").replace("master.m3u8", "broken/master.m3u8")
for path, route in list(origin.routes.items()):
    origin.routes["/broken" + path] = route
origin.add("broken/low-seg0.ts", Route(body=b"gone", status=404, content_type="text/plain"))

class Count(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self):
        body = json.dumps({"origin_requests": len(origin.request_log)}).encode()
        self.send_response(200); self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)
counter = ThreadingHTTPServer(("127.0.0.1", 18098), Count)
threading.Thread(target=counter.serve_forever, daemon=True).start()

json.dump({"origin": origin.base_url, "clean": clean, "broken": broken_master}, open(sys.argv[1], "w"))
print("stubs up", origin.base_url, flush=True)
while True: time.sleep(3600)
