"""Tests use synthetic data only; they are not reported as DEAM experiments."""
import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from riftdj.library import LibraryStore
from riftdj.server import ROOT
from riftdj.analyzer import Analyzer
from tests.test_library import copy_music

HAS_ML = all(importlib.util.find_spec(name) for name in ('numpy','torch'))


class AnalyzerQueueTests(unittest.TestCase):
    def test_multiple_tracks_are_processed_even_after_a_job_fails(self):
        import threading
        from types import SimpleNamespace
        release = threading.Event()
        started = threading.Event()
        completed = []
        app = SimpleNamespace(lock=threading.RLock(), tracks=[{'id': i, 'custom': True} for i in (1, 2, 3)])
        analyzer = Analyzer(app)
        def work(track):
            completed.append(track['id'])
            if track['id'] == 1:
                started.set()
                release.wait(5)
                raise RuntimeError('simulated error')
            with analyzer.lock:
                analyzer.statuses[track['id']] = {'status': 'done'}
        with patch.object(analyzer, 'availability', return_value=(True, '')), patch.object(analyzer, '_run', side_effect=work):
            analyzer.submit(1)
            self.assertTrue(started.wait(5))
            analyzer.submit(2)
            analyzer.submit(3)
            self.assertEqual(analyzer.snapshot()['tracks'][2]['status'], 'queued')
            with self.assertRaisesRegex(ValueError, '队列'):
                analyzer.submit(2)
            worker = analyzer.worker
            release.set()
            worker.join(5)
        self.assertEqual(completed, [1, 2, 3])
        self.assertEqual(analyzer.statuses[1]['status'], 'error')
        self.assertEqual(analyzer.statuses[3]['status'], 'done')


class PredictionWritebackTests(unittest.TestCase):
    def test_no_overwrite_when_user_changes_during_inference(self):
        from io import BytesIO
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);copy_music(root);store=LibraryStore(root)
            audio=(ROOT/'music/draft.wav').read_bytes()
            track=store.import_audio('测试.wav',BytesIO(audio),len(audio),'bp',17)
            store.edit_track(track['id'],{'valence':-.3,'arousal':.2})
            with self.assertRaisesRegex(ValueError,'用户已修改'):
                store.apply_prediction(track['id'],{'valence':.8,'arousal':.9},track)
            stored=store.snapshot()['tracks'][-1]
            self.assertEqual(stored['valence'],-.3)
            self.assertEqual(stored['emotion_source'],'manual')

    def test_successful_prediction_persists_and_marks_source(self):
        from io import BytesIO
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);copy_music(root);store=LibraryStore(root)
            audio=(ROOT/'music/draft.wav').read_bytes()
            track=store.import_audio('测试.wav',BytesIO(audio),len(audio),'bp',17)
            store.apply_prediction(track['id'],{'valence':.5,'arousal':.8},track)
            stored=LibraryStore(root).snapshot()['tracks'][-1]
            self.assertEqual((stored['valence'],stored['arousal'],stored['emotion_source']),(.5,.8,'mert_deam'))


@unittest.skipUnless(HAS_ML,'requires optional ML dependencies')
class MLPipelineTests(unittest.TestCase):
    def test_audio_preprocessing_and_deterministic_handcrafted_features(self):
        import numpy as np
        from ml.audio import load_windows,handcrafted
        windows=load_windows(ROOT/'music/draft.wav')
        self.assertEqual(windows.shape,(3,120000))
        feat=handcrafted(windows)
        self.assertEqual(feat.shape,(36,))
        self.assertTrue(np.isfinite(feat).all())
        np.testing.assert_allclose(feat,handcrafted(windows))

    def test_end_to_end_training_on_synthetic_vectors(self):
        import numpy as np
        from ml.model import predict_npz
        rng=np.random.default_rng(42)
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);baseline=root/'baseline';mert=root/'mert';out=root/'out'
            baseline.mkdir();mert.mkdir()
            records=[]
            for i in range(45):
                split='train' if i<31 else 'val' if i<38 else 'test'
                records.append({'id':i,'split':split,'labels':[float(2+i%7),float(2+(i*3)%7),1.,1.]})
                np.save(baseline/f'{i}.npy',rng.normal(size=36).astype('f4'))
                np.save(mert/f'{i}.npy',rng.normal(size=768).astype('f4'))
            manifest=root/'manifest.json';manifest.write_text(json.dumps({'records':records}))
            cmd=[sys.executable,str(ROOT/'scripts/ml/train.py'),'--manifest',str(manifest),'--baseline-features',str(baseline),'--mert-features',str(mert),'--output',str(out)]
            result=subprocess.run(cmd,capture_output=True,text=True,timeout=180)
            self.assertEqual(result.returncode,0,result.stderr)
            metrics=json.loads((out/'metrics.json').read_text())
            self.assertEqual(metrics['split_counts'],{'train':31,'val':7,'test':7})
            self.assertEqual(len(metrics['runs']),9)
            prediction=predict_npz(out/'emotion_head.npz',np.load(mert/'0.npy'))
            self.assertTrue(-1<=prediction['valence']<=1)
            self.assertTrue(0<=prediction['arousal']<=1)
            import csv
            chosen=metrics['chosen_by_validation']
            name=chosen['model']+('_'+str(chosen['seed']) if 'seed' in chosen else '')+'_predictions.csv'
            with (out/name).open(newline='',encoding='utf-8') as stream:
                first=next(csv.DictReader(stream))
            np.testing.assert_allclose([prediction['raw_valence'],prediction['raw_arousal']],
                                       [float(first['pred_valence']),float(first['pred_arousal'])],rtol=1e-5,atol=1e-6)


if __name__=='__main__':unittest.main()
