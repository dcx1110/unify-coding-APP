"""Exercise HTTP admission and the opt-in adapter using synthetic inputs."""

import io
from pathlib import Path
import subprocess
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from app import service


class Request:
    def __init__(self, payload):
        self.stream = io.BytesIO(payload)
        self.output = io.BytesIO()

    def settimeout(self, seconds):
        pass

    def makefile(self, mode, *args):
        return self.stream

    def sendall(self, data):
        self.output.write(data)


class ServiceTests(unittest.TestCase):
    host = "127.0.0.1:8000"
    origin = "http://" + host

    def setUp(self):
        self.link = SimpleNamespace(key="fixture", origin=self.origin,
                                    perform=Mock(return_value={"ok": True}))
        self.server = SimpleNamespace(link=self.link, nonce="nonce")

    def call(self, host=host, origin=origin, key="fixture", path="/rpc", body="{}"):
        headers = [f"POST {path} HTTP/1.1", "Host: " + host, "Origin: " + origin,
                   "X-Unify: " + key, "Content-Type: application/json",
                   f"Content-Length: {len(body)}", "", body]
        request = Request("\r\n".join(headers).encode())
        service.Local(request, ("127.0.0.1", 8001), self.server)
        response = request.output.getvalue()
        self.assertIn(b"Cache-Control: no-store", response)
        self.assertIn(b"frame-ancestors 'none'", response)
        return int(response.split(b" ", 2)[1])

    def test_missing_or_cross_origin_credentials(self):
        for args in [dict(key=""), dict(key="wrong"), dict(path="/"),
                     dict(host="example.org"), dict(origin="null"),
                     dict(origin="http://127.0.0.1:8001"),
                     dict(host=self.host + "\r\nHost: example.org")]:
            self.assertEqual(self.call(**args), 403)
        self.link.perform.assert_not_called()

    def test_invalid_body(self):
        for body in ["", "[]", "{invalid", "null"]:
            self.assertEqual(self.call(body=body), 400)
        self.link.perform.assert_not_called()

    def test_authorized_request(self):
        self.assertEqual(self.call(body='{"op":"inventory"}'), 200)
        self.link.perform.assert_called_once_with({"op": "inventory"})

    def test_local_adapter_requires_an_explicit_pin_and_matching_identity(self):
        with tempfile.TemporaryDirectory() as td, patch.object(service, "STORE", Path(td)), \
                patch.object(service.subprocess, "run") as run:
            self.assertFalse(service.trusted_adapter())
            run.assert_not_called()
            pin = "a" * 40
            (Path(td) / "adapter.cdhash").write_text(pin)
            run.return_value.stderr = "Identifier=another.app\nCDHash=" + pin
            self.assertFalse(service.trusted_adapter())
            run.return_value.stderr = "Identifier=local.agentdeck.standalone\nCDHash=" + pin
            self.assertTrue(service.trusted_adapter())
            run.side_effect = subprocess.CalledProcessError(1, ["codesign"])
            self.assertFalse(service.trusted_adapter())


if __name__ == "__main__":
    unittest.main()
