# Windows 国服部署与实机验收

当前代码和模型实验已在 Linux 完成；下面的 Windows 国服连接及表现还没有实机验证。请先解压 `RiftDJ-0.3.0-windows.zip`，在运行国服 LOL 的 Windows 电脑上操作。

## 启动基础播放器

1. 安装 Python 3.10 或更高版本，双击 `start_windows.cmd`；浏览器打开 `http://127.0.0.1:8765/`。保持命令行窗口运行。
2. 页面选择“真实接入”，打开国服客户端。如无法自动发现客户端，在设置中填写国服游戏目录或 `LeagueClient/lockfile` 路径。
3. 开启配乐，先检查 BP 阶段，再进入训练模式观察游戏时间和事件面板。浏览器可能要求先点击播放以允许声音。

基础播放器不依赖机器学习环境。测试请以画面中的真实连接状态、实际游戏事件和听到的音乐为准；模拟演示不能作为真实接入的证据。

## 在 Windows 启用音乐情绪模型

源码包已经包含训练好的 `models/emotion_head.npz`，但不包含约 378 MB 的预训练权重。将 Linux 项目中的整个 `models/MERT-v1-95M` 文件夹复制到 Windows 解压目录下的 `models/MERT-v1-95M`；不要复制 Linux 的 `.ml-venv`。

在 Windows PowerShell 中切换至解压后的 `RiftDJ` 目录，安装 Python 3.11 后运行：

```powershell
py -3.11 -m venv .ml-venv
& .\.ml-venv\Scripts\python.exe -m pip install -i https://pypi.tuna.tsinghua.edu.cn/simple -r requirements-ml.txt
& .\.ml-venv\Scripts\python.exe -m pip install torch==2.4.1 --index-url https://mirror.sjtu.edu.cn/pytorch-wheels/cu121/
& .\.ml-venv\Scripts\python.exe -c "import torch; print(torch.__version__, torch.cuda.is_available())"
ffmpeg -version
```

上述 PyTorch 镜像地址按上海交通大学镜像说明构造；实际可用性和 Windows 显卡驱动兼容性尚未在本机验证。若镜像不可用，可按 PyTorch 官方历史版本页面改用 `https://download.pytorch.org/whl/cu121`。若 `ffmpeg -version` 失败，需要安装 FFmpeg 并加入 Windows 的 PATH，重新打开终端后验证。GPU 不可用时可用 CPU 推理，但会更慢。

重新启动 `start_windows.cmd` 后，导入自定义音乐，等待队列完成；查看曲目的“模型预测”标记和情绪值，再检查不同场景曲库保存与播放。分析期间手动修改的情绪值不会被模型覆盖。

## 建议记录的验收证据

- 客户端和对局连接状态、BP 阶段截图。
- 训练模式中一次事件、对应的选曲原因和实际播放情况。
- 自定义曲目分析前后、模型来源标记和场景曲库保存结果。
- 未能自动识别的事件、错误提示、Windows 版本及客户端版本。

注意保护账号信息。模型预测反映音乐的平均情绪，不代表玩家的真实情绪；当前还没有通过用户研究证明其改善游戏体验。
