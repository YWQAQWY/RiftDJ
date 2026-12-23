import unittest
from riftdj.engine import MusicEngine
from riftdj.server import load_library
from tests.helpers import Clock, live, event


class EngineTests(unittest.TestCase):
    def setUp(self):
        self.clock = Clock()
        self.engine = MusicEngine(load_library(), self.clock)

    def test_bp_only_uses_bp_tracks(self):
        self.engine.set_phase("ChampSelect")
        state = self.engine.snapshot()
        self.assertEqual(state["mood"], "bp")
        self.assertIn("bp", state["track"]["stages"])

    def test_old_events_do_not_trigger_on_midgame_attach(self):
        self.engine.feed_live(live(time=600, events=[event(at=100)]))
        self.assertEqual(self.engine.target, "calm")
        self.assertFalse(any(e["title"] == "你完成击杀" for e in self.engine.events))

    def test_duplicate_event_is_not_replayed(self):
        data = live(events=[event()])
        self.engine.feed_live(data)
        self.clock.advance(5)
        self.engine.feed_live(data)
        count = sum(e["title"] == "你完成击杀" for e in self.engine.events)
        self.assertEqual(count, 1)

    def test_significant_event_can_switch_before_cue_expires(self):
        self.engine.feed_live(live())
        self.clock.advance(1)
        self.engine.feed_live(live(time=121, events=[event(at=121)]))
        self.assertEqual(self.engine.target, "triumph")
        self.assertEqual(self.engine.snapshot()["decision"]["status"], "cooldown")
        self.clock.advance(4)
        self.assertEqual(self.engine.snapshot()["track"]["id"], "triumph")

    def test_death_overrides_low_health_and_kill(self):
        self.engine.feed_live(live(health=0, dead=True, events=[event()]))
        self.assertEqual(self.engine.target, "death")
        self.assertEqual(self.engine.snapshot()["track"]["id"], "rest")

    def test_health_hysteresis_prevents_oscillation(self):
        self.engine.feed_live(live(health=200))
        revision = self.engine.revision
        self.engine.feed_live(live(health=270))
        self.assertEqual(self.engine.target, "danger")
        self.assertEqual(self.engine.revision, revision)
        self.engine.feed_live(live(health=360))
        self.assertEqual(self.engine.target, "calm")

    def test_health_and_death_state_changes_are_logged_once(self):
        self.engine.feed_live(live(health=200))
        self.engine.feed_live(live(health=200))
        self.assertEqual(sum(e["title"] == "进入低血量状态" for e in self.engine.events), 1)
        self.engine.feed_live(live(health=0, dead=True))
        self.engine.feed_live(live(health=0, dead=True))
        self.assertEqual(sum(e["title"] == "检测到玩家阵亡" for e in self.engine.events), 1)

    def test_team_objective_uses_team_identity(self):
        self.engine.feed_live(live(events=[event("DragonKill")]))
        self.assertEqual(self.engine.target, "triumph")

    def test_opponent_objective_is_not_celebrated(self):
        self.engine.feed_live(live(events=[event("DragonKill", killer="Other#CN")]))
        self.assertEqual(self.engine.target, "calm")

    def test_unknown_player_team_is_not_assumed_friendly(self):
        self.engine.feed_live(live(me=False, events=[event("DragonKill", killer="Unknown")]))
        self.assertEqual(self.engine.target, "calm")

    def test_reconnect_retains_deduplication(self):
        data = live(events=[event()])
        self.engine.feed_live(data)
        self.engine.disconnected()
        self.engine.feed_live(data)
        self.assertEqual(sum(e["title"] == "你完成击杀" for e in self.engine.events), 1)

    def test_new_match_reuses_event_ids_safely(self):
        self.engine.feed_live(live(time=600, events=[event(at=600)]))
        self.engine.set_phase("ChampSelect")
        self.engine.feed_live(live(time=120, events=[event(at=120)]))
        self.assertEqual(sum(e["title"] == "你完成击杀" for e in self.engine.events), 2)

    def test_clock_rollback_resets_match(self):
        self.engine.feed_live(live(time=500, events=[event(at=500)]))
        self.engine.feed_live(live(time=120, events=[event(at=120)]))
        self.assertEqual(sum(e["title"] == "你完成击杀" for e in self.engine.events), 2)

    def test_zero_maximum_health_is_unknown(self):
        data = live(); data["activePlayer"]["championStats"]["maxHealth"] = 0
        self.engine.feed_live(data)
        self.assertIsNone(self.engine.snapshot()["player"]["health"])
        self.assertEqual(self.engine.target, "calm")

    def test_opening_cue_ends(self):
        self.engine.feed_live(live(time=5))
        self.assertEqual(self.engine.target, "start")
        self.clock.advance(20)
        self.engine.feed_live(live(time=25))
        self.assertEqual(self.engine.target, "calm")

    def test_no_victory_inferred_from_disconnection(self):
        self.engine.feed_live(live())
        self.engine.disconnected()
        state = self.engine.snapshot()
        self.assertEqual(state["mood"], "waiting")
        self.assertEqual(state["player"], {})


if __name__ == "__main__": unittest.main()
