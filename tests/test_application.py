from concurrent.futures import ThreadPoolExecutor
import unittest
from unittest.mock import patch
from riftdj.server import Application
from tests.helpers import live


class FakeClient:
    def poll_lcu(self):
        return {"connected": True, "message": "fixture", "phase": "ChampSelect", "bp": {"timer": {"phase": "BAN_PICK"}}}
    def poll_live(self):
        return {"connected": False, "message": "fixture"}, None


class ApplicationTests(unittest.TestCase):
    def test_real_bp_connection_pipeline(self):
        app = Application(client=FakeClient())
        with ThreadPoolExecutor(max_workers=2) as executor: app.poll_once(executor)
        state = app.snapshot()
        self.assertEqual(state["mode"], "live")
        self.assertTrue(state["connections"]["lcu"]["connected"])
        self.assertEqual(state["mood"], "bp")

    def test_live_game_takes_precedence_over_lcu(self):
        client = FakeClient()
        client.poll_live = lambda: ({"connected": True, "message": "fixture"}, live())
        app = Application(client=client)
        with ThreadPoolExecutor(max_workers=2) as executor: app.poll_once(executor)
        self.assertEqual(app.snapshot()["phase"], "InProgress")

    def test_demo_never_claims_real_connection(self):
        app = Application(client=FakeClient())
        app.action({"action": "mode", "mode": "demo"})
        with ThreadPoolExecutor(max_workers=2) as executor: app.poll_once(executor)
        state = app.snapshot()
        self.assertFalse(state["connections"]["lcu"]["connected"])
        self.assertFalse(state["connections"]["live"]["connected"])
        self.assertEqual(state["mood"], "bp")

    def test_demo_inputs_are_rejected_in_live_mode(self):
        app = Application(client=FakeClient())
        with self.assertRaises(ValueError): app.action({"action": "scenario", "scenario": "kill"})

    def test_mode_change_clears_player_and_events(self):
        app = Application(client=FakeClient())
        app.engine.feed_live(live())
        app.action({"action": "mode", "mode": "demo"})
        self.assertEqual(app.snapshot()["player"], {})
        self.assertIsNone(app.snapshot()["game_time"])

    def test_bp_connection_loss_does_not_leave_stale_bp_state(self):
        client = FakeClient()
        app = Application(client=client)
        with ThreadPoolExecutor(max_workers=2) as executor:
            app.poll_once(executor)
            client.poll_lcu = lambda: {"connected": False, "message": "fixture disconnect"}
            with patch("riftdj.server.time.monotonic", return_value=app.last_lcu_success + 6):
                app.poll_once(executor)
        self.assertEqual(app.snapshot()["phase"], "Disconnected")
        self.assertEqual(app.snapshot()["player"], {})

    def test_outstanding_live_poll_does_not_overwrite_mode_change(self):
        client = FakeClient()
        app = Application(client=client)
        def switch_mode():
            app.action({"action": "mode", "mode": "demo"})
            return {"connected": True, "message": "old response", "phase": "ChampSelect"}
        client.poll_lcu = switch_mode
        with ThreadPoolExecutor(max_workers=2) as executor: app.poll_once(executor)
        state = app.snapshot()
        self.assertEqual(state["mode"], "demo")
        self.assertFalse(state["connections"]["lcu"]["connected"])


if __name__ == "__main__": unittest.main()
