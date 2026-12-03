"""Run the same request handling inside the web browser (used by the online version).

There is no network server here: the page calls handle() directly, so the
submissions never leave the visitor's computer.
"""

import io

from . import server


class _Request(server.Handler):
    def __init__(self, method, path, body):
        data = body.encode("utf-8")
        self.path = path
        self.headers = {"Host": "localhost", "Content-Type": "application/json",
                        "Content-Length": str(len(data))}
        self.rfile = io.BytesIO(data)
        self.result = None
        getattr(self, "do_" + method)()

    def _send(self, status, body, content_type="application/json; charset=utf-8", download=None):
        if isinstance(body, (dict, list)):
            body = server.json.dumps(body)
        self.result = (status, body, content_type, download or "")


def handle(method, path, body=""):
    """Return (status, body, content_type, download_name)."""
    if method not in ("GET", "POST"):
        return (405, '{"error": "Not allowed"}', "application/json", "")
    return _Request(method, path, body).result
