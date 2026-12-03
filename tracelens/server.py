"""A small local web server (standard library only)."""

import base64
import binascii
import json
import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from . import engine, lab, loader, report, views

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WEB = os.path.join(ROOT, "web")
SAMPLES = os.path.join(ROOT, "samples")
DECISIONS = os.path.join(ROOT, "decisions.json")
MAX_REQUEST = 60 * 1024 * 1024
STATIC = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/style.css": ("style.css", "text/css; charset=utf-8"),
    "/fonts.css": ("fonts.css", "text/css; charset=utf-8"),
    "/app.js": ("app.js", "application/javascript; charset=utf-8"),
}

_lock = threading.Lock()
_state = {"analysis": None, "threshold": 0.4}


def load_decisions():
    try:
        with open(DECISIONS, encoding="utf-8") as handle:
            data = json.load(handle)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save_decision(key, status, note):
    with _lock:
        data = load_decisions()
        if status or note:
            data[key] = {"status": status, "note": note}
        else:
            data.pop(key, None)
        with open(DECISIONS + ".tmp", "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
        os.replace(DECISIONS + ".tmp", DECISIONS)


def _uploads(entries):
    if not isinstance(entries, list):
        raise ValueError("Invalid upload.")
    if len(entries) > loader.MAX_FILES:
        raise ValueError("Please upload at most %d files." % loader.MAX_FILES)
    documents = []
    for entry in entries:
        try:
            name = str(entry["name"])
            data = base64.b64decode(entry["data"], validate=True)
        except (KeyError, TypeError, binascii.Error):
            raise ValueError("One of the uploaded files arrived damaged.")
        if not os.path.basename(name).startswith((".", "~$")):
            documents.append(loader.load_bytes(name, data))
    return sorted(documents, key=lambda d: d.name.lower())


def run_analysis(body):
    warnings, templates = [], []
    sample = body.get("sample")
    if sample:
        if sample not in ("essays", "code"):
            raise ValueError("Unknown sample set.")
        documents, warnings = loader.load_folder(os.path.join(SAMPLES, sample))
        if sample == "essays":
            templates = loader.load_folder(os.path.join(SAMPLES, "template"))[0]
    elif body.get("files"):
        documents = _uploads(body["files"])
    else:
        documents, warnings = loader.load_folder(str(body.get("folder", "")))
    if body.get("templates"):
        templates = _uploads(body["templates"])
    if not documents:
        raise ValueError("No files to analyse.")
    for template in templates:
        if not template.readable:
            warnings.append("Template '%s' ignored: %s" % (template.name, template.problem))
    options = {"ignore_common": bool(body.get("ignoreCommon", True)),
               "ignore_quotes": bool(body.get("ignoreQuotes", True))}
    return engine.analyse(documents, templates, options, warnings)


def _threshold(value):
    try:
        return min(1.0, max(0.05, float(value) / 100))
    except (TypeError, ValueError):
        return 0.4


class Handler(BaseHTTPRequestHandler):
    server_version = "TraceLens"

    def log_message(self, *args):
        pass

    def _send(self, status, body, content_type="application/json; charset=utf-8", download=None):
        if isinstance(body, (dict, list)):
            body = json.dumps(body)
        data = body.encode("utf-8", "replace")
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-store")
        if download:
            self.send_header("Content-Disposition", 'attachment; filename="%s"' % download)
        self.end_headers()
        self.wfile.write(data)

    def _local(self):
        """Refuse requests that were not addressed to this computer."""
        host = (self.headers.get("Host") or "").split(":")[0]
        return host in ("127.0.0.1", "localhost")

    def _current(self):
        analysis = _state["analysis"]
        if analysis is None:
            raise ValueError("Run an analysis first.")
        return analysis

    def do_GET(self):
        if not self._local():
            return self._send(403, {"error": "Forbidden"})
        url = urlparse(self.path)
        query = {k: v[0] for k, v in parse_qs(url.query).items()}
        try:
            if url.path in STATIC:
                filename, content_type = STATIC[url.path]
                with open(os.path.join(WEB, filename), encoding="utf-8") as handle:
                    return self._send(200, handle.read(), content_type)
            if url.path == "/api/pair":
                analysis = self._current()
                pair = analysis.pair(int(query["a"]), int(query["b"]))
                if pair is None:
                    raise ValueError("Those two files were not compared.")
                return self._send(200, views.pair_view(analysis, pair, load_decisions()))
            if url.path == "/api/doc":
                analysis = self._current()
                index = int(query["i"])
                if not 0 <= index < len(analysis.items):
                    raise ValueError("No such file.")
                return self._send(200, views.doc_view(analysis, index))
            if url.path == "/api/summary":
                return self._send(200, views.summary(self._current(), _threshold(query.get("t")),
                                                     load_decisions()))
            if url.path == "/api/export.csv":
                return self._send(200, "\ufeff" + report.to_csv(self._current(), load_decisions()),
                                  "text/csv; charset=utf-8", "tracelens.csv")
            if url.path == "/api/report.html":
                return self._send(200, report.to_html(self._current(), load_decisions()),
                                  "text/html; charset=utf-8", "tracelens-report.html")
            return self._send(404, {"error": "Not found"})
        except (ValueError, KeyError) as error:
            return self._send(400, {"error": str(error)})
        except Exception as error:
            return self._send(500, {"error": "Unexpected problem: %s" % error})

    def do_POST(self):
        if not self._local():
            return self._send(403, {"error": "Forbidden"})
        # Requiring JSON stops other websites from posting to this local server.
        if not (self.headers.get("Content-Type") or "").startswith("application/json"):
            return self._send(415, {"error": "JSON expected"})
        try:
            length = int(self.headers.get("Content-Length") or 0)
            if not 0 < length <= MAX_REQUEST:
                raise ValueError("The upload is empty or larger than 60 MB.")
            body = json.loads(self.rfile.read(length))
            if not isinstance(body, dict):
                raise ValueError("Invalid request.")
            if self.path == "/api/analyze":
                analysis = run_analysis(body)
                _state["analysis"] = analysis
                return self._send(200, views.summary(analysis, _threshold(body.get("threshold", 40)),
                                                     load_decisions()))
            if self.path == "/api/decision":
                analysis = self._current()
                pair = analysis.pair(int(body["a"]), int(body["b"]))
                if pair is None:
                    raise ValueError("No such pair.")
                status = body.get("status", "")
                if status not in ("", "confirmed", "dismissed", "discuss"):
                    raise ValueError("Unknown decision.")
                save_decision(pair.key, status, str(body.get("note", ""))[:500])
                return self._send(200, {"ok": True})
            if self.path == "/api/lab":
                chosen = body.get("attacks") or []
                return self._send(200, lab.run(str(body.get("text", ""))[:20000], chosen))
            return self._send(404, {"error": "Not found"})
        except (ValueError, KeyError, TypeError) as error:
            return self._send(400, {"error": str(error)})
        except Exception as error:
            return self._send(500, {"error": "Unexpected problem: %s" % error})


def create_server(port=8000):
    """Bind to the first free port starting at `port`. Local computer only."""
    for candidate in range(port, port + 20):
        try:
            server = ThreadingHTTPServer(("127.0.0.1", candidate), Handler, bind_and_activate=False)
            server.allow_reuse_address = False
            server.server_bind()
            server.server_activate()
            return server
        except OSError:
            server.server_close()
    raise OSError("No free port between %d and %d" % (port, port + 19))
