"""Regression tests for the release installer and frozen interpreter selection."""
import hashlib
import os
from pathlib import Path
import tempfile
import unittest
from unittest import mock
import zipfile

from riftdj.analyzer import Analyzer
from riftdj import model_setup


class ReleaseSetupTests(unittest.TestCase):
    def test_unsafe_archive_is_rejected_before_extracting(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            archive = root / 'input.zip'
            with zipfile.ZipFile(archive, 'w') as z:
                z.writestr('safe.txt', 'safe')
                z.writestr('../outside.txt', 'unsafe')
            target = root / 'output'
            target.mkdir()
            with self.assertRaises(ValueError):
                model_setup.safe_unzip(archive, target)
            self.assertEqual(list(target.iterdir()), [])
            self.assertFalse((root / 'outside.txt').exists())

    def test_installer_preserves_existing_runtime_and_invalid_model(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            models = root / 'models'
            models.mkdir()
            (models / 'emotion_head.npz').write_bytes(b'head')
            runtime = root / '.ml-runtime'
            runtime.mkdir()
            sentinel = runtime / 'keep.txt'
            sentinel.write_text('user data')
            with self.assertRaisesRegex(ValueError, '运行环境已存在'):
                model_setup.install(root)
            self.assertEqual(sentinel.read_text(), 'user data')
            runtime.rename(root / 'backup')
            model = models / 'MERT-v1-95M'
            model.mkdir()
            (model / 'config.json').write_text('user file')
            with self.assertRaisesRegex(ValueError, '不完整或校验不符'):
                model_setup.install(root)
            self.assertEqual((model / 'config.json').read_text(), 'user file')

    def test_model_verification_detects_changes(self):
        with tempfile.TemporaryDirectory() as tmp:
            model = Path(tmp)
            (model / 'file').write_bytes(b'valid')
            digest = hashlib.sha256(b'valid').hexdigest()
            with mock.patch.dict(model_setup.MODEL_FILES, {'file': digest}, clear=True):
                self.assertTrue(model_setup.model_ok(model))
                (model / 'file').write_bytes(b'changed')
                self.assertFalse(model_setup.model_ok(model))

    def test_frozen_app_never_uses_its_own_exe_as_python(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, {}, clear=True), \
             mock.patch.object(model_setup.sys, 'frozen', True, create=True):
            app = mock.Mock(root=Path(tmp))
            analyzer = Analyzer(app)
            self.assertIsNone(analyzer.python_executable())
            runtime = Path(tmp) / '.ml-runtime'
            runtime.mkdir()
            (runtime / 'python.exe').touch()
            self.assertEqual(analyzer.python_executable(), str(runtime / 'python.exe'))


if __name__ == '__main__':
    unittest.main()
