"""Produce a small connection report without credentials or raw player data."""
from pathlib import Path
import argparse
import json
import platform
import sys

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from riftdj.connector import LocalClient


def main():
    parser = argparse.ArgumentParser(description="RiftDJ 国服接入诊断")
    parser.add_argument("--install-dir", default="")
    args = parser.parse_args()
    client = LocalClient(ROOT / "riftdj/certs/riotgames.pem", args.install_dir)
    lcu = client.poll_lcu()
    live, _ = client.poll_live()
    report = {"platform": platform.system(), "python": platform.python_version(),
              "client_connected": lcu["connected"], "client_message": lcu["message"],
              "phase": lcu.get("phase"), "live_connected": live["connected"], "live_message": live["message"]}
    output = ROOT / "artifacts" / "connection-diagnostic.json"
    output.parent.mkdir(exist_ok=True)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    print("诊断已保存到 artifacts/connection-diagnostic.json；不含认证令牌或原始玩家数据。")


if __name__ == "__main__": main()
