"""Development server for the frontend (Python standard library only).

    python frontend/serve.py            # http://localhost:5173
    python frontend/serve.py 8080       # other port

Unlike `python -m http.server`, it answers unknown paths such as /manage/abc or
/admin/staff with index.html, so the client-side router can handle them.

Remember to set FRONTEND_BASE_URL=http://localhost:5173 in backend/.env: the backend
uses it for CORS and for the links in SMS messages.

In production use any web server with the same fallback, e.g. nginx:
    location / { try_files $uri /index.html; }
"""
import sys
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 5173


class SPAHandler(SimpleHTTPRequestHandler):
    # Windows can map .js to text/plain in the registry; browsers refuse to run
    # ES modules served like that, so set the types explicitly.
    extensions_map = {
        **SimpleHTTPRequestHandler.extensions_map,
        ".js": "text/javascript",
        ".css": "text/css",
        ".html": "text/html",
    }

    def send_head(self):
        path = self.path.split("?", 1)[0].split("#", 1)[0]
        target = (ROOT / path.lstrip("/")).resolve()
        is_real_file = target.is_file() and target.is_relative_to(ROOT)
        if not is_real_file and Path(path).suffix in ("", ".html"):
            self.path = "/index.html"  # let app.js route it
        return super().send_head()

    def end_headers(self):
        # Always fetch the latest files during development.
        self.send_header("Cache-Control", "no-store")
        super().end_headers()


if __name__ == "__main__":
    handler = partial(SPAHandler, directory=str(ROOT))
    with ThreadingHTTPServer(("127.0.0.1", PORT), handler) as server:
        print(f"Frontend: http://localhost:{PORT}  (Ctrl+C to stop)")
        server.serve_forever()
