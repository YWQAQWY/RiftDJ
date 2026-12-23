"""Event interpretation and explainable music selection, independent of the client."""
from collections import deque
from copy import deepcopy
import math
import time


MOODS = {
    "waiting": ("等待客户端", 0.1, 0.18),
    "bp": ("BP · 蓄势", 0.15, 0.58),
    "loading": ("即将进入峡谷", 0.35, 0.65),
    "start": ("峡谷开场", 0.5, 0.68),
    "calm": ("平稳发育", 0.25, 0.3),
    "combat": ("交锋活跃", 0.15, 0.85),
    "danger": ("低血量 · 紧张", -0.5, 0.9),
    "triumph": ("击杀与突破", 0.8, 0.85),
    "death": ("阵亡 · 休整", -0.2, 0.22),
    "ended": ("对局已结束", 0.1, 0.25),
}
PHASES = {
    "None": "客户端空闲", "Lobby": "游戏房间", "Matchmaking": "匹配中",
    "ReadyCheck": "准备确认", "ChampSelect": "英雄选择 / BP",
    "GameStart": "游戏启动", "InProgress": "对局进行中",
    "Reconnect": "等待重连", "WaitingForStats": "等待结算",
    "PreEndOfGame": "对局结束", "EndOfGame": "结算界面",
}


def identities(player):
    return {str(player[k]) for k in ("riotId", "summonerName", "riotIdGameName") if player.get(k)}


class MusicEngine:
    def __init__(self, tracks, clock=time.monotonic, playlists=None):
        self.tracks = tracks
        self.playlists = playlists or {}
        self.clock = clock
        self.reset()

    def reset(self):
        self.events = deque(maxlen=80)
        self.event_sequence = 0
        self.phase = "None"
        self.game_time = None
        self.game_id = None
        self.player = {}
        self.target = "waiting"
        self.reason = "启动程序，等待客户端或对局数据。"
        self.track_id = None
        self.revision = 0
        self.last_switch = -10000.0
        self.recent_tracks = deque(maxlen=3)
        self.seen_events = set()
        self.live_initialized = False
        self.moment = None
        self.last_health = None
        self.last_kill_times = deque(maxlen=10)
        self.cooldown = 12.0
        self.decision = {}
        self.manual_selection = None
        self._choose(force=True)

    def log(self, title, detail="", kind="info", game_time=None):
        self.event_sequence += 1
        self.events.appendleft({"id": self.event_sequence, "title": title, "detail": detail,
                                "kind": kind, "game_time": game_time, "at": time.time()})

    def set_phase(self, phase, game_id=None):
        phase = phase if isinstance(phase, str) else "None"
        new_game = bool(game_id and self.game_id and game_id != self.game_id)
        if new_game or (phase == "ChampSelect" and self.phase != phase):
            self._reset_match()
        if game_id:
            self.game_id = game_id
        if phase == self.phase:
            return
        self.phase = phase
        if phase not in ("InProgress", "Reconnect", "GameStart", "EndOfGame", "PreEndOfGame", "WaitingForStats"):
            self.player = {}
        self.log(PHASES.get(phase, phase), "客户端阶段发生变化。", "phase")
        if phase == "ChampSelect":
            mood, why = "bp", "进入英雄选择阶段，选择有节奏、适度紧张的 BP 配乐。"
        elif phase in ("GameStart", "Reconnect"):
            mood, why = "loading", "客户端正在启动对局或重连，使用蓄势配乐。"
        elif phase == "InProgress":
            mood, why = "calm", "已进入对局，等待实时事件更新。"
        elif phase in ("EndOfGame", "PreEndOfGame", "WaitingForStats"):
            mood, why = "ended", "对局进入结算；首版不推断胜负。"
        else:
            mood, why = "waiting", "当前处于客户端或匹配阶段，使用低强度配乐。"
        self._set_target(mood, why, force=True)

    def _reset_match(self):
        self.seen_events.clear()
        self.live_initialized = False
        self.game_time = None
        self.player = {}
        self.moment = None
        self.last_health = None
        self.last_kill_times.clear()

    def set_bp(self, session):
        timer = session.get("timer") or {}
        actions = [a for group in (session.get("actions") or []) for a in group
                   if a.get("isInProgress")]
        kind = "禁用" if any(a.get("type") == "ban" for a in actions) else "选择"
        self.player = {"champion": "英雄选择中", "bp_phase": timer.get("phase", ""),
                       "bp_action": kind}
        why = f"BP 阶段：{kind}英雄。选择中等偏高能量的配乐，保留切换冷却以避免频繁打断。"
        self._set_target("bp", why)

    def _moment(self, mood, why, priority, seconds):
        now = self.clock()
        if not self.moment or self.moment[3] <= now or priority >= self.moment[2]:
            self.moment = (mood, why, priority, now + seconds)

    def feed_live(self, data):
        game_time = float((data.get("gameData") or {}).get("gameTime", 0))
        if self.game_time is not None and game_time < self.game_time - 5:
            self._reset_match()
            self.log("检测到新对局", "游戏计时重新开始，已清空事件去重状态。", "phase")
        if self.phase != "InProgress":
            self.set_phase("InProgress")
        self.game_time = game_time
        active = data.get("activePlayer") or {}
        all_players = data.get("allPlayers") or []
        mine = identities(active)
        me = next((p for p in all_players if identities(p) & mine), {})
        mine |= identities(me)
        teams = {name: p.get("team") for p in all_players for name in identities(p)}
        my_team = me.get("team")
        stats = active.get("championStats") or {}
        maximum = float(stats.get("maxHealth") or 0)
        health = max(0, min(1, float(stats.get("currentHealth") or 0) / maximum)) if maximum else None
        dead = bool(me.get("isDead"))
        previously_dead = bool(self.player.get("dead"))
        score = me.get("scores") or {}
        self.player = {"champion": me.get("championName", "玩家信息待同步"),
                       "health": health, "dead": dead, "level": active.get("level"),
                       "kills": score.get("kills", 0), "deaths": score.get("deaths", 0),
                       "assists": score.get("assists", 0)}
        if not self.live_initialized:
            self.log("对局输入开始同步", "只响应最近事件，较早的历史事件不会触发切歌。", "connection", game_time)
            if game_time < 40:
                self._moment("start", "游戏刚刚开始，播放开场配乐。", 30, 18)
        for event in (data.get("events") or {}).get("Events", []):
            key = (event.get("EventID"), event.get("EventName"), event.get("EventTime"))
            if key in self.seen_events:
                continue
            self.seen_events.add(key)
            event_time = float(event.get("EventTime") or 0)
            # Includes reconnects and starting the app halfway through a match.
            if not -1 <= game_time - event_time <= 8:
                continue
            name = event.get("EventName")
            killer, victim = event.get("KillerName"), event.get("VictimName")
            friendly = my_team is not None and teams.get(killer) == my_team
            if name == "ChampionKill":
                self.last_kill_times.append(game_time)
                if victim in mine:
                    self.log("你已阵亡", "降低配乐能量，进入休整。", "death", event_time)
                    self._moment("death", "收到玩家阵亡事件，转入低强度休整配乐。", 90, 10)
                elif killer in mine:
                    self.log("你完成击杀", "提高配乐的积极程度与能量。", "positive", event_time)
                    self._moment("triumph", "收到玩家击杀事件，选择积极、高能量的音乐。", 65, 12)
                elif len([t for t in self.last_kill_times if game_time - t < 12]) >= 2:
                    self.log("近期击杀密集", "推断交锋活跃；并非精确的团战识别。", "combat", event_time)
                    self._moment("combat", "短时间内发生多次击杀，推断交锋强度升高。", 45, 12)
                else:
                    self.log("场上发生击杀", "记录事件，暂不打断当前音乐。", "info", event_time)
            elif name == "Multikill" and killer in mine:
                self.log(f"你完成 {event.get('KillStreak', 2)} 连杀", "保持高能量配乐。", "positive", event_time)
                self._moment("triumph", "检测到玩家多杀，延长积极、高能量配乐。", 70, 16)
            elif name in ("DragonKill", "BaronKill", "HeraldKill", "TurretKilled"):
                label = {"DragonKill": "小龙", "BaronKill": "大龙", "HeraldKill": "峡谷先锋", "TurretKilled": "防御塔"}[name]
                if friendly:
                    self.log(f"己方拿下{label}", "切换至突破主题配乐。", "positive", event_time)
                    self._moment("triumph", f"己方获得{label}目标，选择积极的突破主题。", 60, 12)
                else:
                    self.log(f"{label}事件", "无法确认己方归属或目标由对方获得，仅记录。", "info", event_time)
            elif name == "Ace":
                self.log("场上发生团灭", "仅在确认归属时触发积极配乐。", "combat", event_time)
                if my_team and event.get("AcingTeam") == my_team:
                    self._moment("triumph", "己方团灭对手，播放积极、高能量配乐。", 70, 16)
        self.live_initialized = True
        death_event_present = any(e.get("EventName") == "ChampionKill" and e.get("VictimName") in mine
                                  and -1 <= game_time - float(e.get("EventTime") or 0) <= 8
                                  for e in (data.get("events") or {}).get("Events", []))
        if dead and not previously_dead and not death_event_present:
            self.log("检测到玩家阵亡", "来自玩家 isDead 状态，转入休整配乐。", "death", game_time)
        if not dead and health is not None and health < 0.25 and self.target != "danger":
            self.log("进入低血量状态", f"来自玩家血量字段：当前生命值 {health:.0%}。", "combat", game_time)
        elif not dead and health is not None and health >= 0.35 and self.target == "danger":
            self.log("生命状态恢复", "生命值恢复至 35% 以上，解除低血量主题。", "info", game_time)
        if dead:
            mood, why = "death", "当前玩家处于阵亡状态，维持低能量休整配乐。"
        elif health is not None and (health < 0.25 or (self.target == "danger" and health < 0.35)):
            mood, why = "danger", f"当前生命值为 {health:.0%}，进入低于 25% 后保持至恢复 35%，避免阈值附近反复切换。"
        elif self.moment and self.moment[3] > self.clock():
            mood, why = self.moment[:2]
        else:
            mood, why = "calm", "近期没有需要响应的显著事件，回到平稳发育配乐。"
        urgent = mood in ("danger", "death") and mood != self.target
        self._set_target(mood, why, force=urgent)
        self.last_health = health

    def disconnected(self):
        if self.phase not in ("Disconnected", "None"):
            self.phase = "Disconnected"
            self.player = {}
            self._set_target("waiting", "实时对局连接中断，等待重连；不推断对局胜负。", force=True)
            self.log("输入连接中断", "保留事件去重记录，等待客户端或对局重连。", "connection")

    def _set_target(self, mood, reason, force=False):
        if mood != self.target:
            self.manual_selection = None
        self.target, self.reason = mood, reason
        self._choose(force=force)

    def configure_library(self, tracks, playlists):
        previous_playlist = self.playlists.get(self.target)
        previous_track = next((t for t in self.tracks if t["id"] == self.track_id), None)
        updated_track = next((t for t in tracks if t["id"] == self.track_id), None)
        active_changed = previous_playlist != playlists.get(self.target) or previous_track != updated_track
        self.tracks, self.playlists = tracks, playlists
        if active_changed:
            self.manual_selection = None
        self._choose(force=active_changed)

    def _choose(self, force=False, skip=False):
        now = self.clock()
        _, v, a = MOODS[self.target]
        stage = "bp" if self.target == "bp" else "client" if self.target in ("waiting", "ended") else "game"
        playlist = self.playlists.get(self.target, {})
        custom_pool = [t for t in self.tracks if t["id"] in playlist.get("tracks", [])]
        custom_mode = playlist.get("mode") == "custom"
        if custom_mode and custom_pool:
            eligible = custom_pool
            pool_source = "custom"
            pool_reason = f"使用「{MOODS[self.target][0]}」自定义曲库（{len(eligible)} 首）。"
        else:
            eligible = [t for t in self.tracks if not t.get("custom") and stage in t["stages"]]
            pool_source = "fallback" if custom_mode else "default"
            pool_reason = "场景自定义曲库为空，回退到内置推荐。" if custom_mode else "使用内置推荐曲库。"
        if skip:
            eligible = [t for t in eligible if t["id"] != self.track_id] or eligible
        def rank(t):
            distance = math.hypot(t["valence"] - v, 1.25 * (t["arousal"] - a))
            repeat = 0.07 if t["id"] in self.recent_tracks and t["id"] != self.track_id else 0
            return distance + repeat
        if not eligible:
            self.decision = {"status": "empty", "explanation": "当前阶段没有可用曲目。"}
            return
        best = min(eligible, key=rank)
        if not skip and self.manual_selection == (self.target, self.track_id):
            best = next((t for t in eligible if t["id"] == self.track_id), best)
        remaining = max(0, self.switch_interval() - (now - self.last_switch))
        change = best["id"] != self.track_id
        current_in_pool = any(t["id"] == self.track_id for t in eligible)
        held = change and remaining > 0 and not force and current_in_pool
        self.decision = {"status": "cooldown" if held else "matched",
                         "pool_source": pool_source, "pool_count": len(eligible),
                         "candidate": best["title"], "distance": round(rank(best), 3),
                         "explanation": pool_reason + f"目标情绪 ({v:+.2f}, {a:.2f})；候选曲目「{best['title']}」的加权距离 {rank(best):.3f}。"
                         + (" 切歌冷却中，继续播放当前曲目。" if held else " 已综合情绪距离和近期重复惩罚。")}
        if change and not held:
            if self.track_id:
                self.recent_tracks.append(self.track_id)
            self.track_id = best["id"]
            self.last_switch = now
            self.revision += 1

    def next_track(self):
        self._choose(force=True, skip=True)
        self.manual_selection = (self.target, self.track_id)
        self.log("手动切换下一首", "在当前阶段的候选曲目中重新选择。", "music", self.game_time)

    def switch_interval(self):
        # Significant event cues must be able to respond before their cue expires.
        return 4.0 if self.target in ("triumph", "combat", "danger", "death") else self.cooldown

    def snapshot(self):
        self._choose()
        track = next((t for t in self.tracks if t["id"] == self.track_id), None)
        label, v, a = MOODS[self.target]
        return deepcopy({"phase": self.phase, "phase_label": PHASES.get(self.phase, "等待连接"),
                         "game_time": self.game_time if self.phase != "Disconnected" else None, "player": self.player,
                         "mood": self.target, "mood_label": label, "reason": self.reason,
                         "target": {"valence": v, "arousal": a}, "track": track,
                         "track_revision": self.revision, "decision": self.decision,
                         "cooldown_remaining": round(max(0, self.switch_interval() - (self.clock() - self.last_switch)), 1),
                         "events": list(self.events)})
