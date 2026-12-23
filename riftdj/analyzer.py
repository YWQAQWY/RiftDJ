"""Background ML inference, isolated from the player and game polling loop."""
from pathlib import Path
from collections import deque
import json
import os
import subprocess
import sys
import threading


class Analyzer:
    def __init__(self, app):
        self.app = app
        self.lock = threading.Lock()
        self.statuses = {}
        self.worker = None
        self.queue = deque()

    def python_executable(self):
        override = os.environ.get('RIFTDJ_ML_PYTHON')
        if override:
            return override
        root = self.app.root
        paths = [root / '.ml-runtime' / 'python.exe',
                 root / '.ml-venv' / ('Scripts/python.exe' if os.name == 'nt' else 'bin/python')]
        for path in paths:
            if path.is_file():
                return str(path)
        return None if getattr(sys, 'frozen', False) else sys.executable

    def availability(self):
        root = self.app.root
        files = [root/'models/emotion_head.npz', root/'models/MERT-v1-95M/config.json',
                 root/'models/MERT-v1-95M/model.safetensors']
        if not all(path.is_file() for path in files):
            return False, '模型尚未安装：发行版可运行“一键安装情绪模型.cmd”；也可手动设置情绪。'
        if not self.python_executable():
            return False, '模型运行环境尚未安装，请运行“一键安装情绪模型.cmd”。'
        return True, '模型文件已安装；推理依赖将在分析时检查。'

    def snapshot(self):
        with self.lock:
            available, message = self.availability()
            return {'available': available, 'message': message, 'tracks': dict(self.statuses)}

    def submit(self, track_id):
        available, message = self.availability()
        if not available:
            raise ValueError(message)
        with self.app.lock:
            track = next((dict(t) for t in self.app.tracks if t['id'] == track_id and t.get('custom')), None)
        if track is None:
            raise ValueError('仅支持分析已导入的曲目。')
        with self.lock:
            if self.statuses.get(track_id, {}).get('status') in ('running', 'queued'):
                raise ValueError('该曲目已在分析队列中。')
            self.statuses[track_id] = {'status': 'queued', 'message': '等待分析音乐情绪。'}
            self.queue.append(track)
            if self.worker is None:
                self.worker = threading.Thread(target=self._drain, daemon=True)
                self.worker.start()

    def _drain(self):
        while True:
            with self.lock:
                if not self.queue:
                    self.worker = None
                    return
                track = self.queue.popleft()
                self.statuses[track['id']] = {'status': 'running', 'message': '正在分析音乐情绪。'}
            try:
                self._run(track)
            except Exception:
                # A damaged or deleted track must not strand subsequent jobs.
                with self.lock:
                    self.statuses[track['id']] = {'status': 'error', 'message': '分析任务意外中断，请重试。'}

    def _run(self, track):
        root = self.app.root
        python = self.python_executable()
        if not python:
            raise ValueError('模型运行环境尚未安装。')
        command = [python, str(root/'scripts/ml/predict.py'), str(root/'music'/track['file'])]
        try:
            result = subprocess.run(command, cwd=str(root), capture_output=True, text=True,
                                    encoding='utf-8', errors='replace', timeout=600)
            if result.returncode:
                error = result.stderr[-1500:]
                if 'No module named' in error:
                    raise ValueError('机器学习运行环境缺少依赖，请按 ML_README.md 安装。')
                if 'ffmpeg' in error.lower():
                    raise ValueError('音频解码失败，请确认 ffmpeg 已安装并在 PATH 中。')
                raise ValueError('模型推理失败，请检查 ML 环境、模型文件与音频格式。')
            prediction = json.loads(result.stdout.strip().splitlines()[-1])
            self.app.library_store.apply_prediction(track['id'], prediction, track)
            self.app.reload_library()
            with self.app.lock:
                self.app.engine.log('音乐情绪分析完成', f"「{track['title']}」已更新为模型预测值。", 'music', self.app.engine.game_time)
            status = {'status': 'done', 'message': '已保存模型预测值。'}
        except (OSError, subprocess.TimeoutExpired, ValueError, IndexError) as exc:
            status = {'status': 'error', 'message': str(exc) or '模型推理失败。'}
        with self.lock:
            self.statuses[track['id']] = status
