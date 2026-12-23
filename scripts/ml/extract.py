"""Extract one fixed-size feature vector per song with checkpointed progress."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from ml.audio import MertEncoder, handcrafted, load_windows


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--manifest',type=Path,default=ROOT/'ml_runs/deam_manifest.json')
    p.add_argument('--features',choices=['baseline','mert'],required=True)
    p.add_argument('--model-dir',type=Path,default=ROOT/'models/MERT-v1-95M')
    p.add_argument('--device',default='auto',choices=['auto','cpu','cuda'])
    p.add_argument('--output',type=Path,default=ROOT/'ml_runs/features')
    a=p.parse_args()
    records=json.loads(a.manifest.read_text(encoding='utf-8'))['records']
    model_hash='builtin-v1'
    if a.features=='mert':
        weight=a.model_dir/'model.safetensors'
        if not weight.exists(): raise SystemExit('MERT 权重缺失：'+str(weight))
        digest=hashlib.sha256()
        with weight.open('rb') as f:
            for block in iter(lambda:f.read(1024*1024), b''):digest.update(block)
        model_hash=digest.hexdigest()
        expected='b14b62dad1dcd0239c5bfeb372f8d7d8bd26f5ef9fe5c1bbca2ba71124bad277'
        if model_hash!=expected: raise SystemExit('MERT 权重校验失败，请使用指定官方版本。')
        encoder=MertEncoder(a.model_dir,a.device)
        print('MERT device:',encoder.device,flush=True)
    target=a.output/a.features/model_hash[:16];target.mkdir(parents=True,exist_ok=True)
    for i,r in enumerate(records):
        out=target/(str(r['id'])+'.npy')
        if out.is_file():
            try:
                cached=np.load(out,allow_pickle=False)
                expected_size=768 if a.features=='mert' else 36
                if cached.shape==(expected_size,) and np.isfinite(cached).all(): continue
            except (OSError,ValueError,EOFError):
                pass
        try:
            windows=load_windows(r['path'])
            vector=encoder.encode(windows) if a.features=='mert' else handcrafted(windows)
            temporary=out.with_suffix('.npy.tmp')
            with temporary.open('wb') as f:np.save(f,vector,allow_pickle=False)
            temporary.replace(out)
        except Exception as e:
            print(f"ERROR song {r['id']}: {e}",file=sys.stderr,flush=True)
            raise
        if i%25==0:print(f'{a.features}: {i+1}/{len(records)}',flush=True)
    print('features:',target)

if __name__=='__main__':main()
