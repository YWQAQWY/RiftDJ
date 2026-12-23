from pathlib import Path
from tempfile import TemporaryDirectory
import http.client
import json
import threading
import unittest
from urllib.parse import quote

from riftdj.server import Application, ROOT, Server
from tests.test_application import FakeClient
from tests.test_library import copy_music


class LibraryHTTPTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.root = Path(self.temp.name)
        copy_music(self.root)
        self.app = Application(root=self.root, client=FakeClient())
        self.server = Server(("127.0.0.1", 0), self.app)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.audio = (ROOT / "music/draft.wav").read_bytes()

    def tearDown(self):
        self.server.shutdown(); self.server.server_close(); self.thread.join(); self.temp.cleanup()

    def request(self, path, body=None, headers=None):
        connection = http.client.HTTPConnection("127.0.0.1", self.server.server_port)
        try:
            connection.request("POST" if body is not None else "GET", path, body=body,
                               headers={"X-RiftDJ-Token": self.app.token, **(headers or {})})
            response = connection.getresponse()
            return response.status, response.read()
        finally:
            connection.close()

    def upload(self):
        status, raw = self.request("/api/library/import?scene=bp", self.audio,
                                   {"X-Audio-Filename": quote("中文配乐.wav"), "X-Audio-Duration": "17.14"})
        self.assertEqual(status, 201)
        return json.loads(raw)["track"]

    def test_import_save_edit_delete_pipeline(self):
        track = self.upload()
        self.assertEqual(track["title"], "中文配乐")
        self.assertEqual(self.request(track["url"])[0], 200)
        payload = {"action": "playlist", "scene": "death", "mode": "custom", "tracks": [track["id"]]}
        self.assertEqual(self.request("/api/action", json.dumps(payload).encode())[0], 200)
        payload = {"action": "track_edit", "id": track["id"], "changes": {"title": "修改后的音乐"}}
        self.assertEqual(self.request("/api/action", json.dumps(payload).encode())[0], 200)
        restarted = Application(root=self.root, client=FakeClient())
        self.assertEqual(restarted.snapshot()["library"][-1]["title"], "修改后的音乐")
        payload = {"action": "track_delete", "id": track["id"]}
        self.assertEqual(self.request("/api/action", json.dumps(payload).encode())[0], 200)
        self.assertEqual(self.request(track["url"])[0], 404)
        self.assertEqual(self.app.snapshot()["playlists"]["death"]["tracks"], [])

    def test_cross_origin_import_rejected(self):
        status, _ = self.request("/api/library/import?scene=bp", self.audio[:32],
                                  {"Origin": "https://example.com", "X-Audio-Filename": "test.wav", "X-Audio-Duration": "17"})
        self.assertEqual(status, 403)
        self.assertFalse((self.root / "music/user").exists())

    def test_unknown_scene_rejected_without_files(self):
        status, raw = self.request("/api/library/import?scene=unknown", self.audio[:32],
                                    {"X-Audio-Filename": "test.wav", "X-Audio-Duration": "17"})
        self.assertEqual(status, 400)
        self.assertIn("未知配乐场景", json.loads(raw)["error"])
        self.assertFalse((self.root / "music/user").exists())

    def test_unregistered_audio_not_served(self):
        (self.root / "music/orphan.wav").write_bytes(self.audio)
        self.assertEqual(self.request("/music/orphan.wav")[0], 404)


if __name__ == "__main__": unittest.main()
