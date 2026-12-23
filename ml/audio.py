"""Shared fixed-window audio loading and feature extraction for train and inference."""
from pathlib import Path
import subprocess
import shutil
import numpy as np

SAMPLE_RATE = 24000
DURATION = 5
NUM_WINDOWS = 3


def load_windows(path, duration=DURATION, count=NUM_WINDOWS):
    """Decode up to 45s mono audio and sample three evenly-spaced 5s windows."""
    ffmpeg = shutil.which('ffmpeg')
    if not ffmpeg:
        try:
            import imageio_ffmpeg
            ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
        except (ImportError, RuntimeError):
            raise ValueError('音频解码失败，请安装 ffmpeg 并检查文件。')
    command = [ffmpeg, '-nostdin', '-v', 'error', '-t', '45', '-i', str(path), '-vn',
               '-ac', '1', '-ar', str(SAMPLE_RATE), '-f', 'f32le', 'pipe:1']
    try:
        result = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                check=True, timeout=90)
    except (OSError, subprocess.SubprocessError) as exc:
        raise ValueError('音频解码失败，请安装 ffmpeg 并检查文件。') from exc
    signal = np.frombuffer(result.stdout, dtype='<f4').copy()
    if len(signal) < SAMPLE_RATE // 2 or not np.all(np.isfinite(signal)):
        raise ValueError('音频过短或包含无效采样。')
    n = duration * SAMPLE_RATE
    if len(signal) < n:
        signal = np.pad(signal, (0, n - len(signal)))
    starts = np.linspace(0, len(signal) - n, count).round().astype(int)
    return np.stack([signal[start:start+n] for start in starts])


def handcrafted(windows):
    """Deterministic low-level spectral features used in a ridge baseline."""
    out = []
    window = np.hanning(1024).astype(np.float32)
    freqs = np.fft.rfftfreq(1024, 1/SAMPLE_RATE)
    for signal in windows:
        frames = np.lib.stride_tricks.sliding_window_view(signal, 1024)[::512]
        power = np.abs(np.fft.rfft(frames * window, axis=1)) ** 2 + 1e-10
        norm = power / power.sum(axis=1, keepdims=True)
        centroid = (norm * freqs).sum(axis=1) / (SAMPLE_RATE/2)
        bandwidth = np.sqrt((norm * (freqs - centroid[:, None]*(SAMPLE_RATE/2))**2).sum(axis=1)) / (SAMPLE_RATE/2)
        rms = np.sqrt(np.mean(frames ** 2, axis=1) + 1e-12)
        zcr = np.mean(np.signbit(frames[:, 1:]) != np.signbit(frames[:, :-1]), axis=1)
        flatness = np.exp(np.mean(np.log(power), axis=1)) / np.mean(power, axis=1)
        logbands = np.stack([np.log(power[:, chunk].mean(axis=1)+1e-10) for chunk in np.array_split(np.arange(power.shape[1]), 40)], axis=1)
        # DCT-II, orthonormal, implemented in NumPy to keep the baseline portable.
        matrix = np.cos(np.pi / 40 * (np.arange(40)[:, None] + .5) * np.arange(13)[None, :])
        matrix *= np.sqrt(2 / 40)
        matrix[:, 0] /= np.sqrt(2)
        cepstra = logbands @ matrix
        features = np.column_stack([rms, zcr, centroid, bandwidth, flatness, cepstra])
        out.append(np.concatenate([features.mean(axis=0), features.std(axis=0)]))
    return np.mean(out, axis=0).astype(np.float32)


class MertEncoder:
    def __init__(self, model_dir, device='auto'):
        import torch
        from transformers import AutoModel, Wav2Vec2FeatureExtractor
        self.torch = torch
        self.device = 'cuda' if device == 'auto' and torch.cuda.is_available() else ('cpu' if device == 'auto' else device)
        if self.device == 'cuda' and not torch.cuda.is_available():
            raise RuntimeError('当前 PyTorch 不支持 CUDA；请安装与本机匹配的 CUDA 版本。')
        path = Path(model_dir).resolve()
        if not (path / 'config.json').is_file() or not (path / 'model.safetensors').is_file():
            raise FileNotFoundError('缺少本地 MERT 模型文件，请按说明下载指定版本。')
        self.processor = Wav2Vec2FeatureExtractor.from_pretrained(str(path), local_files_only=True)
        self.model, info = AutoModel.from_pretrained(str(path), trust_remote_code=True, local_files_only=True,
                                                     use_safetensors=True, output_loading_info=True)
        # Newer PyTorch weight_norm uses parametrizations.original{0,1}; older
        # MERT checkpoints store the same tensors as weight_{g,v}. Never silently
        # run a partially initialized encoder if the library does not translate them.
        prefix = 'encoder.pos_conv_embed.conv.'
        replacements = {prefix + 'parametrizations.weight.original0': prefix + 'weight_g',
                        prefix + 'parametrizations.weight.original1': prefix + 'weight_v'}
        missing, unexpected = set(info['missing_keys']), set(info['unexpected_keys'])
        if missing or unexpected or info.get('mismatched_keys') or info.get('error_msgs'):
            if missing != set(replacements) or unexpected != set(replacements.values()) or info.get('mismatched_keys') or info.get('error_msgs'):
                raise ValueError(f'MERT 权重未完整加载：missing={sorted(missing)}, unexpected={sorted(unexpected)}')
            from safetensors import safe_open
            state = self.model.state_dict()
            with safe_open(path / 'model.safetensors', framework='pt', device='cpu') as weights:
                with torch.no_grad():
                    for target, source in replacements.items():
                        tensor = weights.get_tensor(source)
                        if state[target].shape != tensor.shape:
                            raise ValueError(f'MERT 权重维度不匹配：{source}')
                        state[target].copy_(tensor)
        self.model = self.model.to(self.device).eval()

    def encode(self, windows):
        feats = []
        with self.torch.inference_mode():
            for segment in windows:
                batch = self.processor(segment, sampling_rate=SAMPLE_RATE, return_tensors='pt')
                batch = {k: v.to(self.device) for k, v in batch.items()}
                output = self.model(**batch).last_hidden_state.mean(dim=1)
                feats.append(output[0].float().cpu().numpy())
        embedding = np.mean(feats, axis=0).astype(np.float32)
        if embedding.shape != (768,) or not np.isfinite(embedding).all():
            raise ValueError('MERT 特征无效。')
        return embedding
