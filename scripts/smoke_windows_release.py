"""Smoke-test the extracted portable executable on native Windows."""
import json
import subprocess
import tempfile
import time
import urllib.request
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parent.parent


def main():
    archives = list((ROOT / 'dist').glob('RiftDJ-*-windows-x64.zip'))
    if len(archives) != 1:
        raise SystemExit('Expected exactly one Windows release archive.')
    with tempfile.TemporaryDirectory(prefix='riftdj-release-test-') as tmp:
        with ZipFile(archives[0]) as archive:
            archive.extractall(tmp)
        root = Path(tmp) / 'RiftDJ'
        proc = subprocess.Popen([str(root / 'RiftDJ.exe'), '--demo', '--no-browser', '--port', '18765'],
                                cwd=tmp)
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        base = 'http://127.0.0.1:18765'
        try:
            for _ in range(60):
                if proc.poll() is not None:
                    raise RuntimeError('Release executable exited before starting.')
                try:
                    with opener.open(base + '/api/state', timeout=1) as response:
                        state = json.load(response)
                    break
                except OSError:
                    time.sleep(0.5)
            else:
                raise RuntimeError('Release server did not start.')
            assert state['mode'] == 'demo' and state['track']['file']
            with opener.open(base + '/') as response:
                assert response.status == 200 and b'RiftDJ' in response.read()
            request = urllib.request.Request(base + '/music/draft.wav', headers={'Range': 'bytes=0-31'})
            with opener.open(request) as response:
                assert response.status == 206 and len(response.read()) == 32
            assert (root / 'models' / 'emotion_head.npz').is_file()
            assert not (root / '.ml-runtime').exists()
            print('Portable executable, demo state, web UI and audio range: OK')
        finally:
            proc.terminate()
            proc.wait(timeout=15)


if __name__ == '__main__':
    main()
