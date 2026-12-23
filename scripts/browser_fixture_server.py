"""Isolated browser-test service; never writes into the user's music collection."""
from pathlib import Path
from tempfile import TemporaryDirectory
import argparse
import shutil
import sys
import threading

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from riftdj.server import Application, Server


class FixtureClient:
    def poll_lcu(self): return {"connected": False, "message": "隔离浏览器测试实例"}
    def poll_live(self): return {"connected": False, "message": "隔离浏览器测试实例"}, None


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8766)
    args = parser.parse_args()
    (ROOT / ".work").mkdir(exist_ok=True)
    with TemporaryDirectory(prefix="library-browser-", dir=ROOT / ".work") as directory:
        root = Path(directory)
        shutil.copytree(ROOT / "music", root / "music", ignore=shutil.ignore_patterns("user"))
        app = Application(root=root, client=FixtureClient())
        server = Server(("127.0.0.1", args.port), app)
        worker = threading.Thread(target=app.run, daemon=True)
        worker.start()
        print(f"Isolated browser fixture: http://127.0.0.1:{args.port}", flush=True)
        try: server.serve_forever()
        except KeyboardInterrupt: pass
        finally: app.stop.set(); server.server_close(); worker.join(timeout=3)


if __name__ == "__main__": main()
