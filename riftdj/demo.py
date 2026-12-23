"""Explicitly synthetic inputs for trying the player without a running game."""
from copy import deepcopy


SCENARIOS = [
    ("bp", "英雄选择"), ("start", "游戏开场"), ("calm", "平稳发育"),
    ("kill", "完成击杀"), ("danger", "低血量"), ("death", "玩家阵亡"),
    ("objective", "己方拿龙"),
]


class DemoSource:
    def __init__(self):
        self.scenario = "bp"
        self.game_time = 120.0
        self.events = []
        self.event_id = 0

    def select(self, scenario):
        if scenario not in dict(SCENARIOS):
            raise ValueError("未知演示场景。")
        self.scenario = scenario
        self.game_time = 8.0 if scenario == "start" else max(120, self.game_time + 15)
        if scenario in ("kill", "objective"):
            self.event_id += 1
            self.events.append({"EventID": self.event_id,
                                "EventName": "ChampionKill" if scenario == "kill" else "DragonKill",
                                "EventTime": self.game_time, "KillerName": "演示玩家#DEMO",
                                "VictimName": "演示对手#DEMO", "Assisters": []})

    def tick(self):
        self.game_time += 1
        if self.scenario == "bp":
            return None
        stats = {"currentHealth": 180 if self.scenario == "danger" else 0 if self.scenario == "death" else 1200,
                 "maxHealth": 1500}
        data = {"gameData": {"gameTime": self.game_time, "gameMode": "CLASSIC"},
                "activePlayer": {"riotId": "演示玩家#DEMO", "level": 9, "championStats": stats},
                "allPlayers": [{"riotId": "演示玩家#DEMO", "championName": "Ahri", "team": "ORDER",
                                "isDead": self.scenario == "death", "scores": {"kills": 3, "deaths": 1, "assists": 5}},
                               {"riotId": "演示对手#DEMO", "championName": "Lux", "team": "CHAOS"}],
                "events": {"Events": self.events}}
        return deepcopy(data)
