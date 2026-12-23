from copy import deepcopy


class Clock:
    def __init__(self): self.value = 100.0
    def __call__(self): return self.value
    def advance(self, seconds): self.value += seconds


def live(time=120, health=1000, dead=False, events=None, me=True):
    players = [{"riotId": "Other#CN", "team": "CHAOS", "championName": "Lux"}]
    if me:
        players.append({"riotId": "Player#CN", "team": "ORDER", "championName": "Ahri",
                        "isDead": dead, "scores": {"kills": 2, "deaths": 1, "assists": 3}})
    return deepcopy({"gameData": {"gameTime": time},
                     "activePlayer": {"riotId": "Player#CN", "level": 8,
                                      "championStats": {"currentHealth": health, "maxHealth": 1000}},
                     "allPlayers": players, "events": {"Events": events or []}})


def event(name="ChampionKill", id=1, at=120, killer="Player#CN", victim="Other#CN", **extra):
    return {"EventID": id, "EventName": name, "EventTime": at,
            "KillerName": killer, "VictimName": victim, **extra}
