# 第三方来源与使用条件

- 本项目源代码按根目录 MIT 许可证提供。内置程序合成音乐由本项目生成，按 CC0-1.0 提供。
- `models/emotion_head.npz`（源代码中的 `release_assets/emotion_head.npz`）是使用 DEAM 标注和冻结 MERT 特征训练的回归头。DEAM 数据集手册将数据使用限制为非商业用途；MERT-v1-95M 权重使用 CC BY-NC 4.0。因此**包含或使用该模型的功能仅供非商业使用**，请保留来源与署名；有关派生模型的具体权利及数据许可应由分发者核实。它不应被误认为整体适用 MIT。
- DEAM: Aljanaki, Yang, Soleymani, “Developing a benchmark for emotional analysis of music”, PLOS ONE 12(3), e0173392, 2017. 数据集及手册：https://cvml.unige.ch/databases/DEAM/
- MERT: Li et al., “MERT: Acoustic Music Understanding Model with Large-Scale Self-supervised Training”, ICLR 2024, https://arxiv.org/abs/2306.00107 ; model https://huggingface.co/m-a-p/MERT-v1-95M ; CC BY-NC 4.0 https://creativecommons.org/licenses/by-nc/4.0/ 。一键安装器下载对应模型的固定版本并检查哈希；代码和权重由其原作者提供。
- 可选模型运行环境安装 Python、pip、PyTorch、Transformers、NumPy、safetensors、imageio-ffmpeg 等第三方软件，许可证以安装包随附元数据为准。imageio-ffmpeg 自带 FFmpeg，需遵循其随附 FFmpeg 许可。
- `riftdj/certs/riotgames.pem` 提取自 hasagi-core；保留 `riftdj/certs/HASAGI-LICENSE.txt` 中的 MIT 许可。
- League of Legends、Riot Games 为各自权利人的商标。本项目与 Riot Games 无关联、未经其认可。Riot 对客户端接口的政策和兼容性可能变化，公开分发前请核对 https://developer.riotgames.com/docs/lol 与 https://developer.riotgames.com/policies/general 。
