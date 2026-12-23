# 音乐情绪识别：训练与复现

当前状态：已在 1802 首 DEAM 曲目上完成特征提取和对照实验，本机已安装 MERT 与按验证集选择的岭回归头。源码和 Windows 发行包包含小型回归头与实验指标摘要；DEAM 音频、MERT 预训练权重和机器学习环境不包含在包中。Windows 用户可使用发行包中的一键安装器安装 CPU 推理环境；模型功能仅限非商业使用。真实 Windows 国服对局仍待验收。模型部署候选范围的事后调整及独立测试限制见下文。

## 数据与环境

- [DEAM 官方数据](https://cvml.unige.ch/databases/DEAM/)：下载音频和标注压缩包并分别解压到 `data/DEAM/`，保留 song ID 音频文件和两个 `static_annotations_averaged_songs*.csv`。
- [MERT-v1-95M](https://huggingface.co/m-a-p/MERT-v1-95M/tree/13d615109e4d983bf62c3425230533842b0c7d1d)：固定版本 `13d615109e4d983bf62c3425230533842b0c7d1d`，将 `config.json`、`preprocessor_config.json`、`configuration_MERT.py`、`modeling_MERT.py`、`model.safetensors` 下载到 `models/MERT-v1-95M/`。权重 SHA-256 为 `b14b62dad1dcd0239c5bfeb372f8d7d8bd26f5ef9fe5c1bbca2ba71124bad277`，提取脚本会检查。该仓库使用自定义模型代码；加载前需审阅并固定代码版本，加载仅使用本地文件。MERT 权重许可为 CC BY-NC 4.0。
- 音频由系统 `ffmpeg` 解码，训练环境使用 Python 3.10–3.11、PyTorch、`requirements-ml.txt`。从 PyTorch 官方安装页面选择适合显卡的版本；无 GPU 可用 CPU，但 MERT 处理会慢。4060 的 8GB 显存可采用单片段推理，实际时间以实测为准。

示意（使用自己的 Python 环境；不覆盖播放器环境）：

```bash
python -m venv .ml-venv
# Linux: source .ml-venv/bin/activate
# Windows: .ml-venv\Scripts\activate
# 先按 pytorch.org 官方页面安装与机器匹配的 torch
python -m pip install -r requirements-ml.txt
python -c "import torch; print(torch.__version__, torch.cuda.is_available())"
```

国内网络可对单次安装指定清华 PyPI 镜像（不修改全局配置），例如 Linux 下：

```bash
python -m pip install -i https://pypi.tuna.tsinghua.edu.cn/simple -r requirements-ml.txt
python -m pip install -i https://pypi.tuna.tsinghua.edu.cn/simple 'torch==2.4.1'
```

具体可用版本和 CUDA 驱动兼容性应以本机实测为准。如果代理影响访问，可对当前命令临时取消代理变量；MERT 权重可从 `hf-mirror.com` 上对应固定版本下载，下载后仍需校验上面的权重 SHA-256 和审阅自定义代码。

## 数据划分和预处理

使用 DEAM 整曲级静态标注，按 song ID 一次性随机划分 70% / 15% / 15%，种子 42。标签 valence 从 1–9 映射到 [-1, 1]、arousal 从 1–9 映射到 [0, 1]。每首歌只生成一行：解码前 45 秒，均匀抽取 3 个 5 秒片段，短音频补零，训练与用户音乐推理使用相同流程。分割在特征提取前确定；训练集拟合标准化，验证集选择超参数与神经网络种子，测试集只报告最终评估。即使使用多窗口也不会让一首歌跨集合。

```bash
python scripts/ml/prepare.py --data data/DEAM
python scripts/ml/extract.py --features baseline
python scripts/ml/extract.py --features mert --device auto
# 日志输出了实际目录，MERT 后缀是模型权重哈希前 16 位：
python scripts/ml/train.py \
  --baseline-features ml_runs/features/baseline/builtin-v1 \
  --mert-features ml_runs/features/mert/b14b62dad1dcd023
```

Windows PowerShell 中将多行命令改为一行。提取每首歌曲后保存独立 `.npy`，中断后可续跑；如替换音频或预处理代码，清理对应缓存后重提取。所有实验使用同一 manifest；测试集不用于调参。

## 实验设计

- 均值基线：输出训练集标签均值。
- 传统基线：均方根能量、过零率、频谱质心、带宽、平坦度和 cepstral 特征的均值 / 标准差 + 岭回归，验证集选择正则系数。
- MERT 冻结特征 + 岭回归。
- MERT 冻结特征 + 128 隐藏单元的 MLP，以 AdamW 最小化 MSE，验证集早停。
- MERT + MLP 标注分歧加权消融：每个输出维度使用 `1/(0.2 + 标准差²)`，训练集均值归一化；与不加权对比。均使用三个种子 11、42、123。

输出 `metrics.json` 和每个方法的逐歌曲预测 CSV：每一维分别报告 MAE、RMSE、Pearson 和换算为 DEAM 1–9 分制的 MAE。部署候选从 MERT 岭回归和各次 MLP 中按验证集平均 MAE 选择；**这个候选范围是在首次测试结果可见后才扩大到岭回归的**，所选模型的测试集成绩不能视为独立盲测估计，需另用新数据评估。随机种子重复衡量训练波动，不等于数据划分重复。歌曲随机划分不保证艺术家无交叉；因此结果不能声称跨艺术家泛化。

训练完成后把 `ml_runs/results/emotion_head.npz` 复制为 `models/emotion_head.npz`。播放器会优先使用项目内 `.ml-venv`；也可以在启动时显式选择 ML Python：

```bash
# Linux
RIFTDJ_ML_PYTHON="$PWD/.ml-venv/bin/python" python run.py
# Windows PowerShell
$env:RIFTDJ_ML_PYTHON = (Resolve-Path .ml-venv\Scripts\python.exe).Path
py -3 run.py
```

导入歌曲时如果模型文件已安装，系统会将曲目加入后台队列，逐首分析；也可手动点击「分析情绪」。分析结果只有在用户没有同时手动修改该曲目情绪值的情况下才会写入，避免覆盖用户的操作。模型预测值限制在播放器坐标范围内；测试指标使用未经截断的输出。推理不调用付费 API，模型文件、音频和数据都存储在本机。

## 来源与研究边界

Aljanaki A, Yang Y-H, Soleymani M. Developing a benchmark for emotional analysis of music. PLOS ONE, 2017, 12(3): e0173392. https://doi.org/10.1371/journal.pone.0173392

Li Y et al. MERT: Acoustic Music Understanding Model with Large-Scale Self-supervised Training. ICLR 2024. https://arxiv.org/abs/2306.00107

Riot Games. League of Legends Game Client API. https://developer.riotgames.com/docs/lol

DEAM 曲目 / MERT 权重各自有许可要求，使用和分发前按其原始页面核对。模型预测音乐所表达的平均情绪，不代表玩家实际心情，也不能证明游戏体验提升。事件到目标情绪的映射与最终选曲仍是规则驱动，不是强化学习。当前游戏状态推断、模型推理和音乐适配需要真实 Windows 国服再做一次端到端验收。
