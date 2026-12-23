import json
import http.client
import threading
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from riftdj.server import Application, Server
from tests.test_application import FakeClient


class HTTPTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = Application(client=FakeClient())
        cls.server = Server(("127.0.0.1", 0), cls.app)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.url = f"http://127.0.0.1:{cls.server.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown(); cls.server.server_close(); cls.thread.join()

    def test_state_does_not_expose_authentication(self):
        with urlopen(self.url + "/api/state") as response:
            data = response.read().decode()
        self.assertNotIn('"password"', data)
        self.assertNotIn('"token"', data)
        self.assertNotIn('"Authorization"', data)

    def test_audio_range_support(self):
        request = Request(self.url + "/music/draft.wav", headers={"Range": "bytes=0-43"})
        with urlopen(request) as response:
            self.assertEqual(response.status, 206)
            self.assertEqual(len(response.read()), 44)
            self.assertTrue(response.headers["Content-Range"].startswith("bytes 0-43/"))

    def test_invalid_audio_range(self):
        request = Request(self.url + "/music/draft.wav", headers={"Range": "bytes=999999999-"})
        with self.assertRaises(HTTPError) as error: urlopen(request)
        self.assertEqual(error.exception.code, 416)
        error.exception.close()

    def test_configuration_not_served(self):
        with self.assertRaises(HTTPError) as error: urlopen(self.url + "/music/../config.local.json")
        self.assertEqual(error.exception.code, 404)
        error.exception.close()

    def test_cross_origin_actions_rejected(self):
        request = Request(self.url + "/api/action", data=b'{"action":"next"}',
                          headers={"Origin": "https://example.com", "X-RiftDJ-Token": self.app.token})
        with self.assertRaises(HTTPError) as error: urlopen(request)
        self.assertEqual(error.exception.code, 403)
        error.exception.close()

    def test_unrelated_host_rejected(self):
        connection = http.client.HTTPConnection("127.0.0.1", self.server.server_port)
        try:
            connection.request("GET", "/api/state", headers={"Host": "example.com"})
            response = connection.getresponse()
            self.assertEqual(response.status, 403)
            response.read()
        finally:
            connection.close()

    def test_authorized_local_actions_work(self):
        request = Request(self.url + "/api/action", data=b'{"action":"mode","mode":"demo"}',
                          headers={"X-RiftDJ-Token": self.app.token, "Content-Type": "application/json"})
        with urlopen(request) as response: self.assertTrue(json.load(response)["ok"])
        self.assertEqual(self.app.mode, "demo")


if __name__ == "__main__": unittest.main()
