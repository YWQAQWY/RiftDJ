"""Install the optional, non-commercial Windows music-emotion runtime locally."""
from pathlib import Path
import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
import urllib.request
import zipfile

PYTHON_SHA = '009d6bf7e3b2ddca3d784fa09f90fe54336d5b60f0e0f305c37f400bf83cfd3b'
PIP_SHA = 'ba0d021a166865d2265246961bec0152ff124de910c5cc39f1156ce3fa7c69dc'
PIP_PATH = 'packages/8a/6a/19e9fe04fca059ccf770861c7d5721ab4c2aebc539889e97c7977528a53b/pip-24.0-py3-none-any.whl'
REVISION = '13d615109e4d983bf62c3425230533842b0c7d1d'
MODEL_FILES = {
    'config.json': 'ea2627c4c7825cd66f3c944b6b966331604c35928174e0100cd4a82829424e32',
    'preprocessor_config.json': 'cc5a5e4a5d3b1a758a5ed984b2eaa15bb0522d811d44a9eed82bfca4baa0dc8f',
    'configuration_MERT.py': 'ae0ec2bab8f59c724ba9878a7c20b67210189536ea62d34a56775968e9decb03',
    'modeling_MERT.py': '6c3ee73cef6f0c30ef494f88d96f891fa6925ffe663fa391b512f4b57abecc6c',
    'model.safetensors': 'b14b62dad1dcd0239c5bfeb372f8d7d8bd26f5ef9fe5c1bbca2ba71124bad277',
}


def sha256(path):
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def download(urls, dest, expected):
    """Try mirror and upstream, checking exact bytes before use."""
    last = None
    for url in urls:
        for direct in (False, True):
            try:
                opener = urllib.request.build_opener(urllib.request.ProxyHandler({}) if direct else urllib.request.ProxyHandler())
                request = urllib.request.Request(url, headers={'User-Agent': 'RiftDJ-Model-Setup/0.4'})
                with opener.open(request, timeout=45) as response, dest.open('wb') as target:
                    h = hashlib.sha256()
                    total = 0
                    next_report = 32 * 1024 * 1024
                    while True:
                        chunk = response.read(1024 * 1024)
                        if not chunk: break
                        total += len(chunk)
                        if total > 1_000_000_000: raise ValueError('下载文件超过大小限制。')
                        h.update(chunk); target.write(chunk)
                        if total >= next_report:
                            print(f'  已下载 {total // (1024 * 1024)} MB', flush=True)
                            next_report += 32 * 1024 * 1024
                if h.hexdigest() != expected: raise ValueError('下载文件校验失败。')
                return
            except (OSError, ValueError) as exc:
                last = exc
                dest.unlink(missing_ok=True)
                print('  下载失败，尝试备用连接。', flush=True)
    raise RuntimeError(f'下载失败，请检查网络：{last}')


def safe_unzip(archive, target):
    with zipfile.ZipFile(archive) as zipped:
        for member in zipped.infolist():
            name = member.filename.replace('\\', '/')
            if name.startswith('/') or ':' in name or '..' in name.split('/'):
                raise ValueError('压缩包包含不安全路径。')
        zipped.extractall(target)


def model_ok(model):
    return all((model/name).is_file() and sha256(model/name) == digest for name, digest in MODEL_FILES.items())


def install(root):
    root = Path(root).resolve()
    target_runtime = root/'.ml-runtime'
    target_model = root/'models'/'MERT-v1-95M'
    head = root/'models'/'emotion_head.npz'
    if not head.is_file(): raise ValueError('缺少发行版自带的 models/emotion_head.npz。')
    if target_runtime.exists(): raise ValueError('模型运行环境已存在；如需重装，请先备份并手动移走 .ml-runtime。')
    if target_model.exists() and not model_ok(target_model):
        raise ValueError('已有 MERT 文件不完整或校验不符；请先备份并手动移走 models/MERT-v1-95M。')
    with tempfile.TemporaryDirectory(prefix='.riftdj-setup-', dir=root) as tmp:
        stage = Path(tmp)
        model = target_model if target_model.exists() else stage/'MERT-v1-95M'
        if not target_model.exists():
            model.mkdir()
            for name, digest in MODEL_FILES.items():
                print(f'下载模型文件 {name}…', flush=True)
                suffix=f'm-a-p/MERT-v1-95M/resolve/{REVISION}/{name}'
                download([f'https://hf-mirror.com/{suffix}', f'https://huggingface.co/{suffix}'], model/name, digest)
        print('下载便携式 Python…', flush=True)
        pyzip=stage/'python.zip'
        download(['https://mirrors.huaweicloud.com/python/3.11.9/python-3.11.9-embed-amd64.zip',
                  'https://www.python.org/ftp/python/3.11.9/python-3.11.9-embed-amd64.zip'], pyzip, PYTHON_SHA)
        runtime=stage/'runtime';runtime.mkdir();safe_unzip(pyzip,runtime)
        (runtime/'python311._pth').write_text('python311.zip\n.\nLib/site-packages\nimport site\n', encoding='utf-8')
        site=runtime/'Lib'/'site-packages';site.mkdir(parents=True)
        print('准备 pip…',flush=True)
        wheel=stage/'pip.whl'
        download([f'https://pypi.tuna.tsinghua.edu.cn/{PIP_PATH}', f'https://files.pythonhosted.org/{PIP_PATH}'],wheel,PIP_SHA)
        safe_unzip(wheel,site)
        python=str(runtime/'python.exe')
        common=[python,'-m','pip','install','--disable-pip-version-check','--timeout','120','--retries','5','--only-binary=:all:']
        print('安装 CPU 版 PyTorch（约数百 MB）…',flush=True)
        subprocess.run(common+['--index-url','https://mirror.sjtu.edu.cn/pytorch-wheels/cpu/',
                               '--extra-index-url','https://pypi.tuna.tsinghua.edu.cn/simple', 'torch==2.4.1+cpu'],check=True)
        print('安装音频分析依赖…',flush=True)
        subprocess.run(common+['-i','https://pypi.tuna.tsinghua.edu.cn/simple',
                               'numpy>=1.26,<2','transformers==4.38.2','safetensors>=0.4,<1',
                               'huggingface-hub>=0.20,<1','imageio-ffmpeg==0.5.1'],check=True)
        print('验证本地音频推理…',flush=True)
        subprocess.run([python,str(root/'scripts/ml/predict.py'),str(root/'music/draft.wav'),
                        '--head',str(head),'--model-dir',str(model),'--device','cpu'],check=True,timeout=300)
        target_model.parent.mkdir(exist_ok=True)
        if not target_model.exists(): model.rename(target_model)
        runtime.rename(target_runtime)
    print('安装完成。返回播放器并刷新页面即可使用情绪分析。',flush=True)


def main():
    if sys.platform != 'win32':
        print('该安装器仅供 Windows 64 位发行版使用。')
        return 1
    root=Path(sys.executable).resolve().parent if getattr(sys,'frozen',False) else Path(__file__).resolve().parent.parent
    print('音乐情绪模型仅用于非商业用途；将下载约 1 GB 依赖和模型。',flush=True)
    try:
        install(root)
        return 0
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        print(f'安装未完成：{exc}',flush=True)
        return 1
