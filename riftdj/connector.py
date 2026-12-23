"""Read-only local client access. Credentials never leave this module or enter logs."""
from dataclasses import dataclass, field
from pathlib import Path
import base64
import http.client
import json
import os
import re
import ssl
import subprocess
import sys
import time


class ClientError(Exception):
    pass


@dataclass(repr=False)
class Credentials:
    port: int
    password: str = field(repr=False)
    source: str = "自动发现"


def parse_lockfile(text):
    parts = text.strip().split(":")
    if len(parts) != 5 or parts[4] != "https":
        raise ValueError("客户端 lockfile 格式无效。")
    port = int(parts[2])
    if not 1 <= port <= 65535 or not parts[3]:
        raise ValueError("客户端 lockfile 内容无效。")
    return Credentials(port, parts[3], "安装目录 lockfile")


def parse_command_line(text):
    port = re.search(r'--app-port(?:=|\s+)"?(\d+)', text)
    token = re.search(r'--remoting-auth-token(?:=|\s+)"?([^"\s]+)', text)
    if not port or not token:
        return None
    value = int(port.group(1))
    if not 1 <= value <= 65535:
        return None
    return Credentials(value, token.group(1), "Windows 客户端进程")


def discover_credentials(configured_path=""):
    # Standard Windows process metadata, never process memory or gameplay actions.
    if sys.platform == "win32":
        script = ("[Console]::OutputEncoding=[System.Text.UTF8Encoding]::new(); "
                  "Get-CimInstance Win32_Process -Filter \"Name='LeagueClientUx.exe'\" | "
                  "Select-Object -ExpandProperty CommandLine | ConvertTo-Json -Compress")
        try:
            result = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
                                    capture_output=True, timeout=6, creationflags=0x08000000)
            if result.returncode == 0 and result.stdout.strip():
                lines = json.loads(result.stdout.decode("utf-8-sig"))
                for line in ([lines] if isinstance(lines, str) else lines or []):
                    found = parse_command_line(line or "")
                    if found:
                        return found
        except (OSError, ValueError, subprocess.TimeoutExpired):
            pass
    candidates = []
    if configured_path:
        root = Path(configured_path).expanduser()
        candidates.extend([root] if root.is_file() else [root / "lockfile", root / "LeagueClient" / "lockfile"])
    env_path = os.environ.get("RIFTDJ_LOCKFILE")
    if env_path:
        candidates.append(Path(env_path))
    if sys.platform == "win32":
        for drive in "CDEFGH":
            for folder in ("Riot Games/League of Legends", "WeGameApps/英雄联盟", "腾讯游戏/英雄联盟",
                           "Program Files/Tencent/英雄联盟", "Program Files (x86)/腾讯游戏/英雄联盟"):
                root = Path(f"{drive}:/") / folder
                candidates.extend([root / "lockfile", root / "LeagueClient" / "lockfile"])
    for path in candidates:
        try:
            if path.is_file():
                return parse_lockfile(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, ValueError):
            continue
    return None


class LocalClient:
    def __init__(self, ca_path, configured_path=""):
        self.context = ssl.create_default_context(cafile=str(ca_path))
        # Certificate chain and endpoint identity validation stay enabled.
        self.credentials = None
        self.configured_path = configured_path
        self.next_discovery = 0.0

    def request(self, port, endpoint, credentials=None):
        connection = http.client.HTTPSConnection("127.0.0.1", port, timeout=1.5, context=self.context)
        headers = {"Accept": "application/json"}
        if credentials:
            token = base64.b64encode(("riot:" + credentials.password).encode()).decode()
            headers["Authorization"] = "Basic " + token
        try:
            connection.request("GET", endpoint, headers=headers)
            response = connection.getresponse()
            if response.status == 401:
                self.credentials = None
                self.next_discovery = 0
                raise ClientError("客户端认证已更新，正在重新发现连接。")
            if response.status == 404:
                return None
            if response.status != 200:
                raise ClientError(f"本机接口返回 HTTP {response.status}。")
            raw = response.read(4 * 1024 * 1024)
            return json.loads(raw)
        except ssl.SSLCertVerificationError as e:
            raise ClientError("客户端证书验证失败；请检查系统时间或按说明更新 Riot 根证书。") from e
        except (OSError, http.client.HTTPException, ValueError) as e:
            raise ClientError("本机接口尚未就绪或暂时无法连接。") from e
        finally:
            connection.close()

    def poll_lcu(self):
        if not self.credentials and time.monotonic() >= self.next_discovery:
            self.next_discovery = time.monotonic() + 10
            self.credentials = discover_credentials(self.configured_path)
        if not self.credentials:
            return {"connected": False, "message": "等待 LOL 客户端；国服可在设置中填写安装目录。"}
        c = self.credentials
        try:
            phase = self.request(c.port, "/lol-gameflow/v1/gameflow-phase", c)
            if not isinstance(phase, str):
                return {"connected": False, "message": "客户端阶段接口暂未返回有效数据。"}
            bp = self.request(c.port, "/lol-champ-select/v1/session", c) if phase == "ChampSelect" else None
            # gameId prevents event IDs from leaking across consecutive matches.
            session = self.request(c.port, "/lol-gameflow/v1/session", c) if phase in ("GameStart", "InProgress") else None
            return {"connected": True, "message": f"已通过{c.source}连接", "phase": phase,
                    "bp": bp, "game_id": (session or {}).get("gameData", {}).get("gameId")}
        except ClientError as e:
            self.credentials = None
            return {"connected": False, "message": str(e)}

    def poll_live(self):
        try:
            data = self.request(2999, "/liveclientdata/allgamedata")
            if not isinstance(data, dict) or not isinstance(data.get("gameData"), dict):
                return {"connected": False, "message": "等待进入真实对局。"}, None
            return {"connected": True, "message": "实时对局数据已连接 · 只读"}, data
        except ClientError as e:
            return {"connected": False, "message": str(e)}, None
