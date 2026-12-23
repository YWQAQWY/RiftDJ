"""Build a source archive from an explicit allowlist, excluding personal data."""
from pathlib import Path
import sys
import zipfile

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from riftdj import __version__


def main():
    paths = [ROOT / name for name in ('.gitignore', 'LICENSE', 'README.md', 'ML_README.md',
        'THIRD_PARTY_NOTICES.md', 'WINDOWS_验收.md', '发行版使用说明.md',
        'requirements-ml.txt', 'run.py', 'start_windows.cmd')]
    for directory in ('riftdj', 'ml', 'scripts', 'tests', 'music', 'release_assets',
                      'experiments/deam', '.github/workflows'):
        base = ROOT / directory
        if base.exists():
            paths.extend(p for p in base.rglob('*') if p.is_file()
                         and '__pycache__' not in p.parts and 'user' not in p.relative_to(base).parts
                         and p.suffix != '.pyc')
    out = ROOT / 'dist' / f'RiftDJ-{__version__}-source.zip'
    out.parent.mkdir(exist_ok=True)
    with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
        for path in sorted(paths):
            if path.is_file():
                archive.write(path, Path('RiftDJ') / path.relative_to(ROOT))
    print(f'源码包：{out} ({out.stat().st_size / 1024 / 1024:.1f} MB)')


if __name__ == '__main__':
    main()
