"""Safe NPZ regression head and shared output normalization."""
import numpy as np


def predict_npz(path, feature):
    with np.load(path, allow_pickle=False) as model:
        x = (np.asarray(feature, dtype=np.float32) - model['mean']) / model['scale']
        architecture = str(model['architecture'])
        if architecture == 'mlp-768-128-2-v1':
            h = np.maximum(x @ model['w1'].T + model['b1'], 0)
            y = h @ model['w2'].T + model['b2']
        elif architecture == 'ridge-768-2-v1':
            y = x @ model['weights'] + model['bias']
        else:
            raise ValueError('不支持的模型版本。')
    if y.shape != (2,) or not np.isfinite(y).all():
        raise ValueError('预测值无效。')
    return {'valence': float(np.clip(y[0], -1, 1)), 'arousal': float(np.clip(y[1], 0, 1)),
            'raw_valence': float(y[0]), 'raw_arousal': float(y[1])}
