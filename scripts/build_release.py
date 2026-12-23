"""Create a portable source distribution without local configuration or credentials."""
from pathlib import Path
import zipfile

ROOT = Path(__file__).resolve().parent.parent


def main():
    target = ROOT / "dist" / "RiftDJ-0.3.0-windows.zip"
    target.parent.mkdir(exist_ok=True)
    excluded = {".git", ".work", ".venv", ".ml-venv", "dist", "artifacts", "__pycache__", "data", "models", "ml_runs", "deliverables"}
    with zipfile.ZipFile(target, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
        for path in sorted(ROOT.rglob("*")):
            relative = path.relative_to(ROOT)
            if not path.is_file() or any(part in excluded for part in relative.parts):
                continue
            if path.name == "config.local.json" or path.suffix == ".pyc":
                continue
            if relative.parts[:2] == ("music", "user"):
                continue
            archive.write(path, Path("RiftDJ") / relative)
        # The small trained head is portable; the large pretrained model and
        # user data remain separate downloads subject to their source licenses.
        head = ROOT / "models" / "emotion_head.npz"
        if head.is_file():
            archive.write(head, Path("RiftDJ/models/emotion_head.npz"))
    print(target)
    print(f"{target.stat().st_size / 1024 / 1024:.2f} MiB")


if __name__ == "__main__": main()
