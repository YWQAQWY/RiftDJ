"""Predict a single file using a locally installed MERT checkpoint and trained head."""
import argparse
import json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from ml.audio import MertEncoder, load_windows
from ml.model import predict_npz


def main():
    p=argparse.ArgumentParser();p.add_argument('audio',type=Path)
    p.add_argument('--model-dir',type=Path,default=ROOT/'models/MERT-v1-95M')
    p.add_argument('--head',type=Path,default=ROOT/'models/emotion_head.npz')
    p.add_argument('--device',choices=['auto','cpu','cuda'],default='auto');a=p.parse_args()
    if not a.head.is_file():raise FileNotFoundError('缺少训练好的情绪回归模型。')
    encoder=MertEncoder(a.model_dir,a.device)
    prediction=predict_npz(a.head,encoder.encode(load_windows(a.audio)))
    print(json.dumps(prediction,ensure_ascii=False))

if __name__=='__main__':main()
