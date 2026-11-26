"""Serve the Wiki and its versioned read-only query API locally."""

import argparse
import json
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlsplit

from build import DIST, serialize, summary


class WikiHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(DIST), **kwargs)

    def respond(self, payload, status=200):
        body = serialize(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        url = urlsplit(self.path)
        endpoint = url.path
        if not endpoint.startswith("/api/v1/") or endpoint == "/api/v1/snapshot.json":
            return super().do_HEAD() if self.command == "HEAD" else super().do_GET()
        snapshot = json.loads((DIST / "api/v1/snapshot.json").read_text(encoding="utf-8"))
        if endpoint == "/api/v1/catalog":
            return self.respond({k: v for k, v in snapshot.items() if k not in ("entries", "sources")})
        if endpoint in ("/api/v1/sources", "/api/v1/coverage"):
            return self.respond({"items": snapshot[endpoint.rsplit("/", 1)[-1]]})
        if endpoint.startswith("/api/v1/entries/"):
            identifier = unquote(endpoint.removeprefix("/api/v1/entries/"))
            found = next((e for e in snapshot["entries"] if e["id"] == identifier), None)
            if not found:
                return self.respond({"error": "entry_not_found"}, 404)
            return self.respond(found)
        if endpoint != "/api/v1/entries":
            return self.respond({"error": "endpoint_not_found"}, 404)
        query = parse_qs(url.query)

        def get(key, default=""):
            return query.get(key, [default])[0]

        try:
            offset, limit = int(get("offset", "0")), int(get("limit", "50"))
            if offset < 0 or not 1 <= limit <= 200:
                raise ValueError
        except ValueError:
            return self.respond({"error": "invalid_pagination"}, 400)
        term = get("q").strip().casefold()
        expected = {"seasonId": get("season", snapshot["activeSeason"]),
                    "categoryId": get("category"), "verification": get("verification")}
        matches = [e for e in snapshot["entries"] if all(not v or e[k] == v for k, v in expected.items())
                   and (not term or term in serialize(summary(e)).casefold() or term in serialize(e["facts"]).casefold())]
        return self.respond({"total": len(matches), "offset": offset, "limit": limit,
                             "items": [summary(e) for e in matches[offset:offset + limit]]})


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    if not (DIST / "index.html").is_file():
        parser.error("Run python scripts/build.py first.")
    with ThreadingHTTPServer(("127.0.0.1", args.port), WikiHandler) as server:
        print(f"http://127.0.0.1:{server.server_port}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
