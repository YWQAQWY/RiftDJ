from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
import shutil
import unittest
from unittest.mock import patch

from riftdj.engine import MusicEngine
from riftdj.library import LibraryStore, MAX_AUDIO_BYTES
from riftdj.server import ROOT
from tests.helpers import Clock, live


def copy_music(root):
    shutil.copytree(ROOT / "music", root / "music", ignore=shutil.ignore_patterns("user"))


class LibraryTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        copy_music(self.root)
        self.store = LibraryStore(self.root)
        self.audio = (ROOT / "music/draft.wav").read_bytes()

    def add_track(self, scene="bp", name="我的音乐.wav"):
        return self.store.import_audio(name, BytesIO(self.audio), len(self.audio), scene, 17.143)

    def test_import_is_persistent_and_scoped_to_one_scene(self):
        track = self.add_track()
        restarted = LibraryStore(self.root).snapshot()
        self.assertIn(track["id"], restarted["playlists"]["bp"]["tracks"])
        self.assertNotIn("calm", restarted["playlists"])
        self.assertTrue((self.root / "music" / track["file"]).is_file())
        self.assertEqual(restarted["tracks"][-1]["title"], "我的音乐")

    def test_same_track_can_belong_to_multiple_scenes(self):
        track = self.add_track()
        self.store.save_playlist("calm", "custom", [track["id"]])
        state = self.store.snapshot()
        self.assertEqual(state["playlists"]["calm"]["tracks"], state["playlists"]["bp"]["tracks"])

    def test_filename_cannot_control_storage_path(self):
        track = self.add_track(name="../../outside.wav")
        self.assertTrue(track["file"].startswith("user/user-"))
        self.assertEqual(track["title"], "outside")
        self.assertFalse((self.root / "outside.wav").exists())

    def test_invalid_audio_does_not_leave_files_or_manifest(self):
        with self.assertRaises(ValueError):
            self.store.import_audio("fake.wav", BytesIO(b"this is not a wave file"), 23, "bp", 10)
        self.assertEqual(self.store.custom, [])
        self.assertEqual(list(self.store.directory.iterdir()), [])

    def test_oversized_audio_is_rejected_before_reading(self):
        with self.assertRaises(ValueError):
            self.store.import_audio("huge.mp3", BytesIO(), MAX_AUDIO_BYTES + 1, "bp", 10)
        self.assertFalse(self.store.directory.exists())

    def test_incomplete_upload_is_cleaned_up(self):
        with self.assertRaises(ValueError):
            self.store.import_audio("short.wav", BytesIO(self.audio[:30]), len(self.audio), "bp", 10)
        self.assertEqual(list(self.store.directory.iterdir()), [])

    def test_edit_preserves_audio_and_updates_metadata(self):
        track = self.add_track()
        self.store.edit_track(track["id"], {"title": "新的曲名", "valence": -.5, "arousal": .2})
        actual = LibraryStore(self.root).snapshot()["tracks"][-1]
        self.assertEqual(actual["title"], "新的曲名")
        self.assertEqual(actual["valence"], -.5)
        self.assertEqual((self.root / "music" / actual["file"]).read_bytes(), self.audio)

    def test_invalid_emotion_values_do_not_corrupt_metadata(self):
        track = self.add_track()
        before = self.store.manifest.read_bytes()
        for value in (float("nan"), float("inf"), 2, True):
            with self.assertRaises(ValueError): self.store.edit_track(track["id"], {"valence": value})
        self.assertEqual(self.store.manifest.read_bytes(), before)

    def test_delete_removes_all_memberships_and_imported_copy(self):
        track = self.add_track()
        self.store.save_playlist("calm", "custom", [track["id"]])
        self.store.delete_track(track["id"])
        state = LibraryStore(self.root).snapshot()
        self.assertEqual(len(state["tracks"]), 9)
        self.assertTrue(all(track["id"] not in p["tracks"] for p in state["playlists"].values()))
        self.assertFalse((self.root / "music" / track["file"]).exists())
        self.assertTrue((ROOT / "music/draft.wav").is_file())

    def test_builtins_cannot_be_deleted(self):
        with self.assertRaises(ValueError): self.store.delete_track("draft")
        self.assertTrue((self.root / "music/draft.wav").is_file())

    def test_failed_save_leaves_previous_configuration_unchanged(self):
        self.store.save_playlist("bp", "custom", ["draft"])
        before = self.store.manifest.read_bytes()
        with patch("riftdj.library.os.replace", side_effect=OSError("fixture")):
            with self.assertRaises(OSError): self.store.save_playlist("bp", "custom", ["quiet"])
        self.assertEqual(self.store.manifest.read_bytes(), before)
        self.assertEqual(self.store.playlists["bp"]["tracks"], ["draft"])

    def test_missing_imported_file_falls_back_without_crashing(self):
        track = self.add_track()
        (self.root / "music" / track["file"]).unlink()
        state = LibraryStore(self.root).snapshot()
        engine = MusicEngine(state["tracks"], playlists=state["playlists"])
        engine.set_phase("ChampSelect")
        self.assertEqual(engine.snapshot()["decision"]["pool_source"], "fallback")
        self.assertTrue(state["notices"])

    def test_scene_selection_does_not_leak_between_game_scenes(self):
        track = self.add_track(scene="danger")
        state = self.store.snapshot()
        engine = MusicEngine(state["tracks"], playlists=state["playlists"])
        engine.feed_live(live(health=200))
        self.assertEqual(engine.snapshot()["track"]["id"], track["id"])
        engine.feed_live(live(health=800))
        engine.configure_library(state["tracks"], state["playlists"])
        self.assertNotEqual(engine.snapshot()["track"]["id"], track["id"])

    def test_curated_scene_can_use_any_builtin(self):
        self.store.save_playlist("bp", "custom", ["quiet"])
        state = self.store.snapshot()
        engine = MusicEngine(state["tracks"], playlists=state["playlists"])
        engine.set_phase("ChampSelect")
        self.assertEqual(engine.snapshot()["track"]["id"], "quiet")
        self.assertEqual(engine.snapshot()["decision"]["pool_source"], "custom")

    def test_deleting_current_track_immediately_falls_back(self):
        track = self.add_track()
        state = self.store.snapshot()
        engine = MusicEngine(state["tracks"], playlists=state["playlists"])
        engine.set_phase("ChampSelect")
        self.assertEqual(engine.track_id, track["id"])
        self.store.delete_track(track["id"])
        state = self.store.snapshot()
        engine.configure_library(state["tracks"], state["playlists"])
        self.assertEqual(engine.snapshot()["decision"]["pool_source"], "fallback")
        self.assertIsNotNone(engine.snapshot()["track"])

    def test_manual_next_is_not_undone_by_state_polling(self):
        clock = Clock()
        engine = MusicEngine(self.store.snapshot()["tracks"], clock=clock)
        engine.set_phase("ChampSelect")
        engine.next_track()
        choice = engine.track_id
        clock.advance(30)
        self.assertEqual(engine.snapshot()["track"]["id"], choice)

    def test_other_scene_settings_do_not_interrupt_manual_selection(self):
        clock = Clock()
        state = self.store.snapshot()
        engine = MusicEngine(state["tracks"], clock=clock)
        engine.set_phase("ChampSelect")
        engine.next_track()
        choice = engine.track_id
        self.store.save_playlist("death", "custom", ["quiet"])
        state = self.store.snapshot()
        engine.configure_library(state["tracks"], state["playlists"])
        clock.advance(30)
        self.assertEqual(engine.snapshot()["track"]["id"], choice)


if __name__ == "__main__": unittest.main()
