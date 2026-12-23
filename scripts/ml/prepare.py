"""Create a deterministic song-level split from DEAM static annotations."""
import argparse
import csv
import json
from pathlib import Path
import sys
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--data', required=True, type=Path, help='Directory containing DEAM audio and extracted annotation CSVs')
    parser.add_argument('--output', type=Path, default=ROOT/'ml_runs/deam_manifest.json')
    parser.add_argument('--seed', type=int, default=42)
    args = parser.parse_args()
    annotations = sorted(args.data.rglob('static_annotations_averaged_songs*.csv'))
    if not annotations:
        raise SystemExit('未找到 DEAM static_annotations_averaged_songs*.csv。')
    audio = {}
    for ext in ('*.mp3', '*.wav', '*.flac', '*.ogg'):
        for path in args.data.rglob(ext):
            if path.stem.isdigit():
                key = int(path.stem)
                if key in audio: raise SystemExit(f'重复音频 ID: {key}')
                audio[key] = path.resolve()
    records, seen, missing = [], set(), []
    for file in annotations:
        with file.open(encoding='utf-8-sig', newline='') as f:
            reader = csv.DictReader(f, skipinitialspace=True)
            for raw in reader:
                row = {str(k).strip().lower(): str(v).strip() for k,v in raw.items() if k is not None}
                sid = int(row['song_id'])
                if sid in seen: raise SystemExit(f'重复标注 ID: {sid}')
                seen.add(sid)
                try:
                    vals = [float(row[k]) for k in ('valence_mean','arousal_mean','valence_std','arousal_std')]
                except (KeyError, ValueError): raise SystemExit(f'标注缺失或无效: {sid}')
                if not np.isfinite(vals).all() or any(not 1 <= x <= 9 for x in vals[:2]) or any(x < 0 for x in vals[2:]):
                    raise SystemExit(f'标注超出范围: {sid}')
                if sid not in audio: missing.append(sid); continue
                records.append({'id': sid, 'path': str(audio[sid]), 'labels': vals})
    if len(records) < 30: raise SystemExit('匹配到的歌曲少于 30，不能生成有效划分。')
    records.sort(key=lambda r:r['id'])
    permutation = np.random.default_rng(args.seed).permutation(len(records))
    n_train, n_val = int(len(records)*.7), int(len(records)*.15)
    for group, indexes in [('train',permutation[:n_train]), ('val',permutation[n_train:n_train+n_val]), ('test',permutation[n_train+n_val:])]:
        for i in indexes: records[int(i)]['split'] = group
    result = {'seed': args.seed, 'split': 'song_id 70/15/15; numpy permutation', 'missing_audio': missing, 'records': records}
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'songs':len(records),'missing_audio':len(missing), 'splits':{s:sum(r['split']==s for r in records) for s in ('train','val','test')}}, ensure_ascii=False))

if __name__ == '__main__': main()
