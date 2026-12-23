"""Dependency-free loopback web server and input polling coordinator."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import argparse
import json
import mimetypes
import secrets
import sys
import threading
import time
from urllib.parse import parse_qs, unquote, urlsplit
import webbrowser

from .connector import LocalClient
from .demo import DemoSource, SCENARIOS
from .engine import MusicEngine
from .library import LibraryStore, MAX_AUDIO_BYTES, load_library as read_builtin_library
from .analyzer import Analyzer

ROOT = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent.parent
STATIC = ROOT / "riftdj" / "static"


def load_library(root=ROOT):
    return read_builtin_library(root)


class Application:
    def __init__(self, root=ROOT, client=None):
        self.root = root
        self.lock = threading.RLock()
        self.stop = threading.Event()
        self.config_path = root / "config.local.json"
        try:
            self.config = json.loads(self.config_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self.config = {"install_path": ""}
        self.library_store = LibraryStore(root)
        self.library_state = self.library_store.snapshot()
        self.tracks = self.library_state["tracks"]
        self.engine = MusicEngine(self.tracks, playlists=self.library_state["playlists"])
        self.analyzer = Analyzer(self)
        self.client = client or LocalClient(root / "riftdj" / "certs" / "riotgames.pem",
                                           self.config.get("install_path", ""))
        self.mode = "live"
        self.demo = DemoSource()
        self.connection = {"lcu": {"connected": False, "message": "等待连接客户端。"},
                           "live": {"connected": False, "message": "等待进入真实对局。"}}
        self.updated_at = None
        self.last_live_success = None
        self.last_lcu_success = None
        self.generation = 0
        self.token = secrets.token_urlsafe(32)
        self.instance_id = secrets.token_hex(8)
        self.engine.log("RiftDJ 已启动", "当前为真实接入模式；导入音乐可使用模型预测或手动设置情绪。", "info")

    def poll_once(self, executor):
        with self.lock:
            generation, mode = self.generation, self.mode
            if mode == "demo":
                self.connection = {"lcu": {"connected": False, "message": "模拟输入，未连接真实客户端。"},
                                   "live": {"connected": False, "message": "模拟输入，非真实对局。"}}
                if self.demo.scenario == "bp":
                    self.engine.set_phase("ChampSelect")
                    self.engine.set_bp({"timer": {"phase": "BAN_PICK"}, "actions": [[{"type": "ban", "isInProgress": True}]]})
                else:
                    self.engine.feed_live(self.demo.tick())
                self.updated_at = time.time()
                return
        lcu_future = executor.submit(self.client.poll_lcu)
        live_future = executor.submit(self.client.poll_live)
        lcu = lcu_future.result()
        live, data = live_future.result()
        with self.lock:
            if generation != self.generation:
                return
            for name, status in (("lcu", lcu), ("live", live)):
                if status["connected"] != self.connection[name]["connected"]:
                    self.engine.log(("客户端" if name == "lcu" else "实时对局") + ("已连接" if status["connected"] else "连接断开"),
                                    status["message"], "connection")
            self.connection = {"lcu": lcu, "live": live}
            if lcu["connected"]:
                self.last_lcu_success = time.monotonic()
            if data:
                # The live data source takes precedence while a game is running.
                if lcu.get("game_id") and self.engine.game_id != lcu["game_id"]:
                    self.engine.set_phase("InProgress", lcu["game_id"])
                self.engine.feed_live(data)
                self.last_live_success = time.monotonic()
            elif lcu["connected"] and lcu.get("phase") not in ("InProgress", "Reconnect"):
                self.engine.set_phase(lcu["phase"], lcu.get("game_id"))
                if lcu.get("bp"):
                    self.engine.set_bp(lcu["bp"])
            elif self.last_live_success and time.monotonic() - self.last_live_success >= 5:
                self.engine.disconnected()
            elif not lcu["connected"] and self.last_lcu_success and time.monotonic() - self.last_lcu_success >= 5:
                self.engine.disconnected()
            elif lcu["connected"] and self.engine.phase != "InProgress":
                self.engine.set_phase(lcu["phase"], lcu.get("game_id"))
            self.updated_at = time.time()

    def run(self):
        with ThreadPoolExecutor(max_workers=2, thread_name_prefix="local-client") as executor:
            while not self.stop.is_set():
                start = time.monotonic()
                try:
                    self.poll_once(executor)
                except Exception:
                    # Do not leak client response payloads, credentials, or raw process metadata.
                    with self.lock:
                        self.connection = {k: {"connected": False, "message": "数据暂不可用，正在重试。"} for k in ("lcu", "live")}
                        self.engine.disconnected()
                self.stop.wait(max(0.1, 1 - (time.monotonic() - start)))

    def snapshot(self):
        with self.lock:
            return {**self.engine.snapshot(), "mode": self.mode, "instance_id": self.instance_id, "connections": deepcopy(self.connection),
                    "updated_at": self.updated_at, "library": deepcopy(self.tracks),
                    "library_revision": self.library_state["revision"],
                    "playlists": deepcopy(self.library_state["playlists"]),
                    "music_scenes": deepcopy(self.library_state["scenes"]),
                    "library_notices": deepcopy(self.library_state["notices"]),
                    "ml": self.analyzer.snapshot(),
                    "settings": {"install_path": self.config.get("install_path", "")},
                    "scenarios": [{"id": k, "label": v} for k, v in SCENARIOS]}

    def reload_library(self):
        with self.lock:
            self.library_state = self.library_store.snapshot()
            self.tracks = self.library_state["tracks"]
            self.engine.configure_library(self.tracks, self.library_state["playlists"])

    def import_audio(self, filename, stream, size, scene, duration):
        track = self.library_store.import_audio(filename, stream, size, scene, duration)
        self.reload_library()
        with self.lock:
            self.engine.log("已导入本地配乐", f"「{track['title']}」已加入指定场景曲库。", "music", self.engine.game_time)
        # Queue imports for sequential analysis when the model is installed.
        if self.analyzer.availability()[0]:
            try:
                self.analyzer.submit(track['id'])
            except ValueError:
                pass
        return track

    def action(self, payload):
        with self.lock:
            action = payload.get("action")
            if action == "mode":
                mode = payload.get("mode")
                if mode not in ("live", "demo"):
                    raise ValueError("无效的数据模式。")
                if self.mode != mode:
                    self.generation += 1
                    self.mode = mode
                    self.engine.reset()
                    self.last_live_success = None
                    self.last_lcu_success = None
                    self.connection = {k: {"connected": False, "message": "等待下次状态同步。"} for k in ("lcu", "live")}
                    self.demo = DemoSource()
                    self.engine.log("已切换为" + ("真实接入" if mode == "live" else "模拟演示"),
                                    "模拟事件与真实事件分开，切换时清空当前会话。", "phase")
            elif action == "scenario":
                if self.mode != "demo":
                    raise ValueError("场景按钮仅在模拟演示模式可用。")
                self.demo.select(payload.get("scenario"))
                self.engine.moment = None
            elif action == "next":
                self.engine.next_track()
            elif action == "playlist":
                self.library_store.save_playlist(payload.get("scene"), payload.get("mode"), payload.get("tracks"))
                self.reload_library()
                self.engine.log("场景曲库已更新", "配乐将按对应场景的曲库设置自动选择。", "music", self.engine.game_time)
            elif action == "track_edit":
                self.library_store.edit_track(payload.get("id"), payload.get("changes"))
                self.reload_library()
            elif action == "track_delete":
                self.library_store.delete_track(payload.get("id"))
                self.reload_library()
                self.engine.log("自定义曲目已删除", "已从所有场景曲库移除，并重新选择可用配乐。", "music", self.engine.game_time)
            elif action == "track_analyze":
                self.analyzer.submit(payload.get("id"))
            elif action == "settings":
                path = str(payload.get("install_path", "")).strip()
                if len(path) > 1024:
                    raise ValueError("目录过长。")
                self.config["install_path"] = path
                self.config_path.write_text(json.dumps(self.config, ensure_ascii=False, indent=2), encoding="utf-8")
                self.client.configured_path = path
                self.client.credentials = None
                self.client.next_discovery = 0
                self.engine.log("已更新客户端安装目录", "等待重新发现本机客户端。", "connection")
            else:
                raise ValueError("未知操作。")


class Server(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, address, app):
        self.app = app
        super().__init__(address, Handler)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def _headers(self, status, mime, length, extra=None):
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(length))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; media-src 'self' blob:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'")
        for key, value in (extra or {}).items():
            self.send_header(key, str(value))
        self.end_headers()

    def _json(self, data, status=200):
        raw = json.dumps(data, ensure_ascii=False).encode()
        self._headers(status, "application/json; charset=utf-8", len(raw))
        self.wfile.write(raw)

    def _valid_host(self):
        return self.headers.get("Host") in (f"127.0.0.1:{self.server.server_port}", f"localhost:{self.server.server_port}")

    def do_GET(self):
        if not self._valid_host():
            return self._json({"error": "仅接受本机访问。"}, 403)
        path = unquote(urlsplit(self.path).path)
        if path == "/api/state":
            return self._json(self.server.app.snapshot())
        if path == "/api/bootstrap":
            return self._json({"token": self.server.app.token})
        if path.startswith("/music/"):
            base, relative = self.server.app.root / "music", path[len("/music/"):]
        else:
            base, relative = STATIC, "index.html" if path == "/" else path.lstrip("/")
        target = (base / relative).resolve()
        if not target.is_relative_to(base.resolve()) or not target.is_file():
            return self._json({"error": "文件不存在。"}, 404)
        # Never serve configuration, certificate credentials, or arbitrary workspace files.
        if base.name == "music" and target.suffix.lower() not in (".wav", ".mp3", ".ogg", ".m4a", ".flac"):
            return self._json({"error": "不支持的媒体格式。"}, 404)
        if base.name == "music":
            with self.server.app.lock:
                known = {(base / t["file"]).resolve() for t in self.server.app.tracks}
            if target not in known:
                return self._json({"error": "曲目不在曲库中。"}, 404)
        size = target.stat().st_size
        begin, end, status = 0, size - 1, 200
        extra = {"Accept-Ranges": "bytes"}
        byte_range = self.headers.get("Range")
        if byte_range:
            try:
                unit, value = byte_range.split("=", 1)
                left, right = value.split("-", 1)
                if unit != "bytes" or "," in value:
                    raise ValueError()
                if left:
                    begin = int(left)
                    end = min(int(right), end) if right else end
                else:
                    suffix = int(right)
                    if suffix <= 0:
                        raise ValueError()
                    begin = max(0, size - suffix)
                if not 0 <= begin <= end < size:
                    raise ValueError()
                status = 206
                extra["Content-Range"] = f"bytes {begin}-{end}/{size}"
            except ValueError:
                self._headers(416, "text/plain", 0, {"Content-Range": f"bytes */{size}"})
                return
        mime = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
        if mime.startswith("text/") or target.suffix == ".js":
            mime += "; charset=utf-8"
        self._headers(status, mime, end - begin + 1, extra)
        with target.open("rb") as stream:
            stream.seek(begin)
            remaining = end - begin + 1
            while remaining > 0:
                block = stream.read(min(65536, remaining))
                try:
                    self.wfile.write(block)
                except (BrokenPipeError, ConnectionResetError):
                    break
                if not block:
                    break
                remaining -= len(block)

    def do_POST(self):
        if not self._valid_host():
            return self._json({"error": "仅接受本机访问。"}, 403)
        origin = self.headers.get("Origin")
        if origin and origin not in (f"http://127.0.0.1:{self.server.server_port}", f"http://localhost:{self.server.server_port}"):
            return self._json({"error": "拒绝跨站操作。"}, 403)
        if not secrets.compare_digest(self.headers.get("X-RiftDJ-Token", ""), self.server.app.token):
            return self._json({"error": "操作令牌无效，请刷新页面。"}, 403)
        parsed = urlsplit(self.path)
        if parsed.path not in ("/api/action", "/api/library/import"):
            return self._json({"error": "接口不存在。"}, 404)
        try:
            length = int(self.headers.get("Content-Length", 0))
            if parsed.path == "/api/library/import":
                if not 16 <= length <= MAX_AUDIO_BYTES:
                    return self._json({"error": "文件为空或超过 50 MB 限制。"}, 413)
                scene = parse_qs(parsed.query).get("scene", [""])[0]
                filename = unquote(self.headers.get("X-Audio-Filename", ""))
                if len(filename) > 512:
                    raise ValueError("文件名过长。")
                self.connection.settimeout(30)
                track = self.server.app.import_audio(filename, self.rfile, length, scene,
                                                     self.headers.get("X-Audio-Duration"))
                return self._json({"ok": True, "track": track}, 201)
            if not 0 < length <= 16384:
                raise ValueError("请求大小无效。")
            payload = json.loads(self.rfile.read(length))
            if not isinstance(payload, dict):
                raise ValueError("请求格式无效。")
            self.server.app.action(payload)
            self._json({"ok": True})
        except (ValueError, TypeError) as error:
            self._json({"error": str(error) or "操作无效，请检查输入。"}, 400)
        except OSError:
            self._json({"error": "本地文件操作失败，请检查目录写入权限或重新上传。"}, 500)


def main():
    parser = argparse.ArgumentParser(description="RiftDJ 本地配乐播放器")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--demo", action="store_true", help="启动明确标记的模拟模式")
    args = parser.parse_args()
    app = Application()
    if args.demo:
        app.action({"action": "mode", "mode": "demo"})
    try:
        server = Server(("127.0.0.1", args.port), app)
    except OSError:
        print("端口已被占用。可用 --port 8766 启动另一端口。")
        return 1
    worker = threading.Thread(target=app.run, daemon=True, name="riftdj-inputs")
    worker.start()
    url = f"http://127.0.0.1:{server.server_port}"
    print(f"RiftDJ 已启动：{url}\n点击网页中的「开启配乐」允许浏览器播放声音。\n按 Ctrl+C 停止服务。")
    if not args.no_browser:
        webbrowser.open(url)
    try:
        server.serve_forever(poll_interval=0.3)
    except KeyboardInterrupt:
        pass
    finally:
        app.stop.set()
        server.server_close()
        worker.join(timeout=8)
    return 0
