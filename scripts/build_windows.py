"""Build a Windows x64 portable release using Windows Python and PyInstaller."""
from pathlib import Path
import hashlib
import shutil
import subprocess
import sys
import tempfile
import zipfile

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from riftdj import __version__


def main():
    if sys.platform!='win32' or sys.maxsize < 2**32:
        raise SystemExit('请使用 64 位 Windows Python 构建 Windows 发行版。')
    head=ROOT/'release_assets'/'emotion_head.npz'
    if not head.is_file(): raise SystemExit('缺少 release_assets/emotion_head.npz。')
    out=ROOT/'dist';out.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='riftdj-build-') as tmp:
        stage=Path(tmp)
        cmd=[sys.executable,'-m','PyInstaller','--noconfirm','--clean','--onedir',
             '--contents-directory','.', '--name','RiftDJ','--distpath',str(stage/'dist'),
             '--workpath',str(stage/'work'),'--specpath',str(stage/'spec'),str(ROOT/'run.py')]
        subprocess.run(cmd,cwd=ROOT,check=True)
        bundle=stage/'dist'/'RiftDJ'
        shutil.copytree(ROOT/'riftdj'/'static',bundle/'riftdj'/'static')
        shutil.copytree(ROOT/'riftdj'/'certs',bundle/'riftdj'/'certs')
        (bundle/'music').mkdir()
        shutil.copy2(ROOT/'music'/'library.json',bundle/'music'/'library.json')
        for file in (ROOT/'music').glob('*.wav'): shutil.copy2(file,bundle/'music'/file.name)
        (bundle/'ml').mkdir()
        for file in (ROOT/'ml').glob('*.py'): shutil.copy2(file,bundle/'ml'/file.name)
        (bundle/'scripts'/'ml').mkdir(parents=True)
        shutil.copy2(ROOT/'scripts'/'ml'/'predict.py',bundle/'scripts'/'ml'/'predict.py')
        (bundle/'models').mkdir()
        shutil.copy2(head,bundle/'models'/'emotion_head.npz')
        for name in ('LICENSE','THIRD_PARTY_NOTICES.md','发行版使用说明.md'):
            shutil.copy2(ROOT/name,bundle/name)
        (bundle/'一键安装情绪模型.cmd').write_bytes(b'@echo off\r\nchcp 65001 >nul\r\ncd /d "%~dp0"\r\nRiftDJ.exe --install-model\r\necho.\r\npause\r\n')
        target=out/f'RiftDJ-{__version__}-windows-x64.zip'
        with zipfile.ZipFile(target,'w',zipfile.ZIP_DEFLATED,compresslevel=6) as z:
            for file in sorted(bundle.rglob('*')):
                if file.is_file():z.write(file,Path('RiftDJ')/file.relative_to(bundle))
    h=hashlib.sha256()
    with target.open('rb') as f:
        for block in iter(lambda:f.read(1024*1024),b''):h.update(block)
    (out/f'RiftDJ-{__version__}-SHA256SUMS.txt').write_text(f'{h.hexdigest()}  {target.name}\n',encoding='ascii')
    print(f'发行包：{target} ({target.stat().st_size/1024/1024:.1f} MB)')

if __name__=='__main__':main()
