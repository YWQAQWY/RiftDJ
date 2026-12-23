"""Exercise the actual HTTPS transport with a trusted local test certificate."""
import http.server
from pathlib import Path
import shutil
import ssl
import subprocess
import tempfile
import threading
import unittest
from riftdj.connector import ClientError, Credentials, LocalClient
from riftdj.server import ROOT


@unittest.skipUnless(shutil.which("openssl"), "HTTPS fixture requires openssl")
class TransportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        root = Path(cls.temp.name)
        cls.cert = root / "cert.pem"
        key = root / "key.pem"
        subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1",
                        "-keyout", str(key), "-out", str(cls.cert), "-subj", "/CN=127.0.0.1",
                        "-addext", "subjectAltName=IP:127.0.0.1"], check=True, capture_output=True)
        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *_): pass
            def do_GET(self):
                if self.path == "/private" and self.headers.get("Authorization") != "Basic cmlvdDpmYWtl":
                    self.send_response(401); self.end_headers(); return
                data = b'"ChampSelect"' if self.path == "/private" else b'{"gameData":{"gameTime":42}}'
                self.send_response(200); self.send_header("Content-Length", str(len(data))); self.end_headers(); self.wfile.write(data)
        cls.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(cls.cert, key)
        cls.server.socket = context.wrap_socket(cls.server.socket, server_side=True)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown(); cls.server.server_close(); cls.thread.join(); cls.temp.cleanup()

    def test_trusted_https_response_parses(self):
        client = LocalClient(self.cert)
        data = client.request(self.server.server_port, "/live")
        self.assertEqual(data["gameData"]["gameTime"], 42)

    def test_authenticated_lcu_response_parses(self):
        client = LocalClient(self.cert)
        self.assertEqual(client.request(self.server.server_port, "/private", Credentials(1, "fake")), "ChampSelect")

    def test_untrusted_certificate_is_rejected(self):
        client = LocalClient(ROOT / "riftdj/certs/riotgames.pem")
        with self.assertRaises(ClientError) as error: client.request(self.server.server_port, "/live")
        self.assertIn("证书验证失败", str(error.exception))

    def test_expired_credentials_are_cleared(self):
        client = LocalClient(self.cert)
        client.credentials = Credentials(1, "old")
        with self.assertRaises(ClientError): client.request(self.server.server_port, "/private", client.credentials)
        self.assertIsNone(client.credentials)


if __name__ == "__main__": unittest.main()
