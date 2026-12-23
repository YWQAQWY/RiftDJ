"""Persistent scene playlists and local audio imports, with no third-party runtime."""
from copy import deepcopy
from pathlib import Path
import json
import math
import os
import secrets
import threading
import wave

from .engine import MOODS

MAX_AUDIO_BYTES = 50 * 1024 * 1024
MAX_DURATION = 20 * 60
AUDIO_EXTENSIONS = {".wav", ".mp3", ".ogg", ".m4a", ".flac"}
SCENE_LABELS = {
    "waiting": "客户端 / 等待", "bp": "BP / 英雄选择", "loading": "加载 / 重连",
    "start": "游戏开场", "calm": "平稳发育", "combat": "交锋活跃",
    "danger": "残血 / 紧张", "triumph": "击杀 / 突破", "death": "阵亡 / 休整",
    "ended": "对局结束",
}


def load_library(root):
    tracks = json.loads((root / "music" / "library.json").read_text(encoding="utf-8"))
    ids = set()
    for track in tracks:
        if track["id"] in ids:
            raise ValueError("曲目 ID 重复。")
        ids.add(track["id"])
        path = (root / "music" / track["file"]).resolve()
        if not path.is_relative_to((root / "music").resolve()) or not path.is_file():
            raise ValueError("音乐文件不存在或路径不在 music 目录内。")
        if not -1 <= track["valence"] <= 1 or not 0 <= track["arousal"] <= 1:
            raise ValueError("曲目情绪坐标不合法。")
        track["url"] = "/music/" + track["file"]
        track["custom"] = False
    return tracks


def valid_number(value, low, high, message):
    if isinstance(value, bool):
        raise ValueError(message)
    try:
        number = float(value)
    except (ValueError, TypeError):
        raise ValueError(message) from None
    if not math.isfinite(number) or not low <= number <= high:
        raise ValueError(message)
    return number


def validate_audio(path, extension):
    with path.open("rb") as stream:
        head = stream.read(16)
    valid = {
        ".wav": head[:4] == b"RIFF" and head[8:12] == b"WAVE",
        ".mp3": head[:3] == b"ID3" or (len(head) > 1 and head[0] == 255 and head[1] & 224 == 224),
        ".ogg": head[:4] == b"OggS",
        ".flac": head[:4] == b"fLaC",
        ".m4a": head[4:8] == b"ftyp",
    }.get(extension, False)
    if not valid:
        raise ValueError("文件内容与音频格式不符，请选择可播放的音频文件。")
    if extension == ".wav":
        try:
            with wave.open(str(path)) as audio:
                if audio.getnframes() <= 0:
                    raise ValueError("音频文件为空。")
                return audio.getnframes() / audio.getframerate()
        except (wave.Error, EOFError):
            # Some browsers decode float/extensible WAV that the stdlib cannot parse.
            return None
    return None


class LibraryStore:
    def __init__(self, root):
        self.root = Path(root)
        self.directory = self.root / "music" / "user"
        self.manifest = self.directory / "library.json"
        self.lock = threading.RLock()
        self.builtins = load_library(self.root)
        self.custom = []
        self.playlists = {}
        self.revision = 1
        self.notices = []
        if self.manifest.is_file():
            content = json.loads(self.manifest.read_text(encoding="utf-8"))
            for track in content.get("tracks", []):
                file = (self.root / "music" / track["file"]).resolve()
                if not file.is_relative_to(self.directory.resolve()):
                    raise ValueError("自定义曲库路径无效。")
                if file.is_file() and file.suffix.lower() in AUDIO_EXTENSIONS:
                    track["custom"] = True
                    track["url"] = "/music/" + track["file"]
                    self.custom.append(track)
                else:
                    self.notices.append("部分导入文件已丢失，已从候选曲目中移除。")
            for scene, playlist in content.get("playlists", {}).items():
                if scene in MOODS:
                    self.playlists[scene] = self._validate_playlist(playlist)

    def _all_tracks(self):
        return self.builtins + self.custom

    def _validate_playlist(self, playlist):
        if not isinstance(playlist, dict) or playlist.get("mode") not in ("auto", "custom"):
            raise ValueError("曲库模式无效。")
        ids = playlist.get("tracks")
        if not isinstance(ids, list) or any(not isinstance(item, str) for item in ids):
            raise ValueError("曲目列表无效。")
        known = {t["id"] for t in self._all_tracks()}
        return {"mode": playlist["mode"], "tracks": list(dict.fromkeys(t for t in ids if t in known))}

    def _commit(self, custom, playlists):
        self.directory.mkdir(parents=True, exist_ok=True)
        temporary = self.directory / (".library-" + secrets.token_hex(6) + ".tmp")
        content = {"version": 1, "tracks": custom, "playlists": playlists}
        try:
            temporary.write_text(json.dumps(content, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")
            os.replace(temporary, self.manifest)
        finally:
            temporary.unlink(missing_ok=True)
        self.custom, self.playlists = custom, playlists
        self.revision += 1

    def snapshot(self):
        with self.lock:
            return deepcopy({"tracks": self._all_tracks(), "playlists": self.playlists,
                             "revision": self.revision, "notices": self.notices,
                             "scenes": [{"id": key, "label": label, "valence": MOODS[key][1],
                                         "arousal": MOODS[key][2]} for key, label in SCENE_LABELS.items()]})

    def save_playlist(self, scene, mode, track_ids):
        if scene not in MOODS:
            raise ValueError("未知配乐场景。")
        with self.lock:
            known = {t["id"] for t in self._all_tracks()}
            if not isinstance(track_ids, list) or any(not isinstance(t, str) or t not in known for t in track_ids):
                raise ValueError("曲目已不存在，请刷新曲库后重试。")
            playlist = self._validate_playlist({"mode": mode, "tracks": track_ids})
            playlists = deepcopy(self.playlists)
            playlists[scene] = playlist
            self._commit(deepcopy(self.custom), playlists)

    def import_audio(self, filename, stream, size, scene, duration):
        if scene not in MOODS:
            raise ValueError("未知配乐场景。")
        # The browser's original filename is display metadata, never a storage path.
        name = str(filename).replace("\\", "/").rsplit("/", 1)[-1]
        extension = Path(name).suffix.lower()
        if extension not in AUDIO_EXTENSIONS:
            raise ValueError("支持 WAV、MP3、OGG、M4A 和 FLAC。")
        if not 16 <= size <= MAX_AUDIO_BYTES:
            raise ValueError("每个音频文件需小于 50 MB，且不能为空。")
        duration = valid_number(duration, .1, MAX_DURATION, "音频时长需在 0.1 秒至 20 分钟之间。")
        track_id = "user-" + secrets.token_hex(12)
        self.directory.mkdir(parents=True, exist_ok=True)
        destination = self.directory / (track_id + extension)
        temporary = self.directory / (track_id + ".part")
        try:
            remaining = size
            with temporary.open("xb") as out:
                while remaining:
                    block = stream.read(min(65536, remaining))
                    if not block:
                        raise ValueError("文件上传中断，请重试。")
                    out.write(block)
                    remaining -= len(block)
            actual_duration = validate_audio(temporary, extension)
            if actual_duration is not None:
                duration = valid_number(actual_duration, .1, MAX_DURATION, "音频过长或为空。")
            os.replace(temporary, destination)
            _, v, a = MOODS[scene]
            track = {"id": track_id, "title": Path(name).stem[:80] or "未命名曲目",
                     "subtitle": "你的本地配乐", "category": "YOUR MUSIC / LOCAL",
                     "file": "user/" + destination.name, "url": "/music/user/" + destination.name,
                     "valence": v, "arousal": a, "stages": ["client", "bp", "game"],
                     "tags": ["自定义", "本地导入"], "duration": round(duration, 3),
                     "source": "用户本地导入", "emotion_source": "manual", "custom": True}
            with self.lock:
                playlists = deepcopy(self.playlists)
                current = playlists.get(scene, {"mode": "auto", "tracks": []})
                playlists[scene] = {"mode": "custom", "tracks": list(dict.fromkeys(current["tracks"] + [track_id]))}
                self._commit(deepcopy(self.custom) + [track], playlists)
            return track
        except Exception:
            destination.unlink(missing_ok=True)
            raise
        finally:
            temporary.unlink(missing_ok=True)

    def edit_track(self, track_id, changes):
        if not isinstance(changes, dict):
            raise ValueError("曲目信息无效。")
        with self.lock:
            custom = deepcopy(self.custom)
            track = next((t for t in custom if t["id"] == track_id), None)
            if track is None:
                raise ValueError("只能编辑已导入的曲目。")
            title = changes.get("title", track["title"])
            if not isinstance(title, str) or not title.strip() or len(title) > 80:
                raise ValueError("曲目名称需为 1 至 80 个字符。")
            track["title"] = title.strip()
            track["valence"] = valid_number(changes.get("valence", track["valence"]), -1, 1, "情绪值需在 -1 到 1 之间。")
            track["arousal"] = valid_number(changes.get("arousal", track["arousal"]), 0, 1, "能量值需在 0 到 1 之间。")
            track["emotion_source"] = "manual"
            self._commit(custom, deepcopy(self.playlists))

    def apply_prediction(self, track_id, prediction, expected):
        """Do not overwrite user changes made while analysis was running."""
        with self.lock:
            custom = deepcopy(self.custom)
            track = next((t for t in custom if t["id"] == track_id), None)
            if track is None:
                raise ValueError("曲目已删除。")
            if any(track.get(k) != expected.get(k) for k in ("valence", "arousal", "emotion_source")):
                raise ValueError("用户已修改曲目情绪值，未覆盖手动设置。")
            track["valence"] = valid_number(prediction.get("valence"), -1, 1, "模型情绪值无效。")
            track["arousal"] = valid_number(prediction.get("arousal"), 0, 1, "模型能量值无效。")
            track["emotion_source"] = "mert_deam"
            self._commit(custom, deepcopy(self.playlists))

    def delete_track(self, track_id):
        with self.lock:
            track = next((t for t in self.custom if t["id"] == track_id), None)
            if track is None:
                raise ValueError("只能删除已导入的曲目。")
            custom = [t for t in self.custom if t["id"] != track_id]
            playlists = deepcopy(self.playlists)
            for playlist in playlists.values():
                playlist["tracks"] = [t for t in playlist["tracks"] if t != track_id]
            # Commit first: failures must leave existing playlists and files intact.
            self._commit(custom, playlists)
            try:
                (self.root / "music" / track["file"]).unlink(missing_ok=True)
            except OSError:
                # Windows may briefly hold an audio file open. It is no longer served.
                self.notices = ["已从曲库移除；文件正在使用，可在关闭播放器后手动清理 music/user。"]
