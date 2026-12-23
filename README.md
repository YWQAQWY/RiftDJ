# RiftDJ · 峡谷配乐师

**0.4.0-beta.1** · 根据英雄联盟 BP、对局阶段及事件自动匹配本地音乐的 Windows 桌面配乐助手。支持自定义场景曲库、事件和选曲原因展示，以及可选的机器学习音乐情绪分析。

> 目前为测试版：Windows 可执行程序已在 Wine 兼容环境中验证基础功能，但尚未在 Windows 国服客户端完成真实对局验收。模拟演示不能证明真实接入有效。

## 下载与使用

1. 在本仓库的 **Releases** 页面下载 `RiftDJ-0.4.0-beta.1-windows-x64.zip`，完整解压到用户可写目录，例如 `文档\RiftDJ`。
2. 双击解压目录中的 `RiftDJ.exe`。保持程序窗口打开，在自动打开的浏览器页面点击 **开启配乐**。基础功能无需安装 Python、Node.js 或 GPU。
3. 选择 **模拟演示** 可以先试听；真实使用时切回 **真实接入**，打开英雄联盟国服并进入 BP 或对局。
4. 如客户端未被自动发现，在页面设置中填写游戏安装目录或 `LeagueClient/lockfile` 路径。账号密码无需输入。
5. 可在网页中导入本地音乐，并分别设置 BP、开场、击杀等场景的曲库。关闭网页或程序窗口会停止播放。

可选：双击 `一键安装情绪模型.cmd`，下载模型和本地 CPU 推理环境。安装需要网络、约 1 GB 下载流量及额外磁盘空间，使用国内镜像并对部分资源提供官方源回退；具体耗时取决于网络。安装完成后刷新网页，导入音乐可后台分析情绪，也可以随时手动设置。**模型相关功能仅供非商业使用**，分发前还应核实相关派生模型的许可；详见 [第三方来源与使用条件](THIRD_PARTY_NOTICES.md)。

解压目录中的 `music/user/` 和 `config.local.json` 保存个人曲库及配置。升级前请备份，并迁移至新版本的对应位置；不要把个人音乐或配置上传到公开仓库。模型安装在 `.ml-runtime/` 和 `models/MERT-v1-95M/`，不会修改系统 Python。

真实连接使用本机客户端接口，不读取游戏账号密码；客户端接口不是稳定的第三方公共接口，可能随客户端更新而变化。详细步骤与边界见 [Windows 国服验收](WINDOWS_验收.md) 和发行包内的 [使用说明](发行版使用说明.md)。

## 已实现的行为

| 输入 | 配乐行为 |
| --- | --- |
| 客户端大厅、匹配 | 低强度等待配乐 |
| BP / 英雄选择 | BP 主题，面板显示禁用或选择阶段 |
| 游戏加载、重连 | 蓄势主题 |
| 刚开局接入（游戏时间小于 40 秒） | 开场主题 |
| 无显著事件 | 平稳发育主题 |
| 自己击杀、多杀 | 积极、高能量主题 |
| 当前生命低于 25% | 紧张主题；恢复至 35% 后解除，避免反复触发 |
| 玩家阵亡 | 低能量休整主题，优先于击杀配乐 |
| 己方拿龙、先锋、推塔、团灭对手 | 确认归属后响应突破主题 |
| 短时间内多次场上击杀 | 推断交锋活跃，不声称精确识别团战 |
| 结算或连接中断 | 中性过渡，不把断线当成获胜 / 失败 |

首版不包含 MVP/SVP、连胜连败、每日登录或回归、独立短音效、胜负结算主题。

## 播放与决策

- 页面读取的是**选曲决策**；播放器状态单独显示。必须首次点击开启声音；暂停后仍继续同步事件。
- 所有曲目循环播放，切换时交叉淡化 2.4 秒，音量可调。关闭页面停止播放，Ctrl+C 停止本地服务。
- 普通切换冷却 12 秒；击杀 / 交锋等显著事件冷却 4 秒；新阶段、阵亡、首次低血量可立即响应。
- 在适用于当前阶段的曲目里，按情绪正负程度与能量的加权欧氏距离选取，并对近期重复曲目加入惩罚。原因面板展示目标、候选距离和冷却情况。
- 当前曲目与候选曲目可能不同：冷却期间维持当前曲目，原因面板会说明。
- 事件按 ID、类型和时间去重；初次接入 / 重连时，超过 8 秒的旧事件不触发切歌。
- 连接失效 5 秒后撤下过期玩家状态；本地服务断开超过 8 秒，面板暂停音乐。
- 多个面板同时打开时，后开启声音的页面接管播放器，避免重复播放。浏览器须支持 BroadcastChannel。

## 没有游戏时试听

点击 **模拟演示**，再点击 **开启配乐**。依次尝试英雄选择、开场、击杀、低血量、阵亡等按钮。模拟模式会明显显示「非真实对局」，两路真实连接始终不标为已连接。切回真实接入会清空模拟会话。

也可以启动时指定：

```bash
python run.py --demo
```

## 国服连接诊断

源码环境中，在 LOL 客户端开启时执行一次；再进入游戏执行一次：

```powershell
py -3 scripts\diagnose.py
# 或指定安装目录
py -3 scripts\diagnose.py --install-dir "D:\WeGameApps\英雄联盟"
```

报告保存到 `artifacts/connection-diagnostic.json`，只有连接状态、阶段和可读错误，不含令牌、原始进程信息或玩家数据。客户端与对局连接独立：BP 时实时对局接口等待是正常情况；游戏中客户端状态不可用时，实时接口仍可驱动配乐。

若显示证书验证失败，先检查系统日期时间，再从 [Riot 官方文档](https://developer.riotgames.com/docs/lol#game-client-api)获取根证书，替换 `riftdj/certs/riotgames.pem` 后重新启动。程序保持证书链与主机身份验证，不提供关闭 TLS 验证的选项。

**国服客户端和 LCU 接口兼容性需要在实际 Windows 电脑验证。** Riot 不对 LCU 第三方使用提供完整兼容保证。本仓库包含接口实现及本地协议测试；模拟演示、HTTPS 测试和单元测试不能代替真实国服验证。

## 自定义不同场景的曲库

在页面下方「每一个场景，都由你配乐」中管理，无需编辑 JSON 或重启程序。

1. **选择场景**：客户端等待、BP、加载重连、游戏开场、平稳发育、交锋活跃、残血、击杀突破、阵亡休整、对局结束，共 10 个。
2. **选择曲目并保存**：勾选任意内置或导入曲目，点击「保存此场景曲库」。此后该场景只会从指定曲目中匹配；同一首歌可以加入多个场景。
3. **导入音乐**：点击「导入本地音乐」选择一个或多个 WAV、MP3、OGG、M4A、FLAC 文件。单文件最多 50 MB、20 分钟。导入成功会自动加入当前选定场景；文件只复制到本机，原始文件不受影响。不同浏览器的编解码支持有差异，导入前会检查可播放性。
4. **试听与编辑**：每首曲目可以试听；导入曲目还可以改名、调整情绪与能量。试听期间自动配乐暂停，关闭试听恢复之前的播放状态。导入时先使用场景预设；模型可用时会在后台分析并显示预测来源，手动调整始终可用。
5. **删除**：删除导入副本时会从所有场景移除。正在使用的曲目被删除后自动选择可用曲目；原始文件保持不变。内置曲目不可删除，但可以不勾选。
6. **恢复默认**：点击「使用内置推荐」只恢复当前场景。保存空的自定义曲库时会明确显示回退到内置推荐，避免无曲可播。

「尚未保存」表示勾选仍是草稿；每个场景各自保留草稿，切换标签不会丢失。保存与导入后立即生效，重启仍保留。可按曲名 / 标签搜索，或只显示导入曲目。

导入副本和场景配置保存在 `music/user/`（已加入 `.gitignore`）。发布脚本会排除此目录，避免把个人曲目打进共享压缩包。迁移自己的曲库时单独复制整个 `music/user/`；升级程序时保留该目录。

浏览器必须先点击「开启配乐」。当前曲目循环播放，可点击「下一首」切换，手动选择保持到场景变化。选曲原因面板会注明当前使用自定义、默认还是回退曲库。

## 手工配置与音乐情绪模型

曲目文件放在 `music/`，配置在 `music/library.json`。每项包含：

```json
{
  "id": "my-track",
  "title": "配乐名称",
  "subtitle": "一句说明",
  "category": "RIFT / EXPLORATION",
  "file": "my-track.wav",
  "valence": 0.25,
  "arousal": 0.30,
  "stages": ["game"],
  "tags": ["发育", "舒缓"],
  "duration": 24.0,
  "source": "素材来源和许可",
  "emotion_source": "manual"
}
```

`valence` 范围为 [-1, 1]，`arousal` 为 [0, 1]；`stages` 可包含 `client`、`bp`、`game`。改完重启。优先用 WAV，浏览器支持时也可使用 MP3、OGG、M4A、FLAC。

机器学习训练、验证与模型安装说明见 [ML_README.md](ML_README.md)。训练出回归头并安装 MERT 后，导入歌曲可触发后台分析，也可在曲库中点击「分析情绪」。模型缺失时不伪造结果，场景预设值保留并允许手动调整。

合成配乐可完整重建：

```bash
python scripts/generate_music.py
```

## 从源码开发与构建

源码运行需要 Python 3.10 或以上版本。Windows 用户可双击 `start_windows.cmd`，或运行 `py -3 run.py`；Linux 可运行网页与模拟模式。源码仓库中小型训练回归头位于 `release_assets/emotion_head.npz`，手动运行情绪分析时须将其复制到 `models/emotion_head.npz` 并按 [ML_README.md](ML_README.md) 安装依赖。Windows 发行包会自动放置回归头。

在 Windows x64 和 Python 3.11 下构建发行包：

```powershell
py -3.11 -m pip install pyinstaller==6.11.1 pyinstaller-hooks-contrib==2026.11
py -3.11 scripts\build_windows.py
py -3.11 scripts\smoke_windows_release.py
```

发行物及 SHA-256 校验文件在 `dist/`。`.github/workflows/windows-release.yml` 会在推送到 main 或提交 PR 时构建并测试；推送 `v` 开头的标签会在测试通过后自动创建 GitHub 预发布，上传 ZIP 和校验文件。请让标签与 `riftdj/__init__.py` 中的版本一致，并先在 GitHub 仓库设置中允许 Actions 创建 Release。也可运行 `python scripts/build_release.py` 生成不含个人曲库和模型权重的源码 ZIP。

## 开发验证

运行测试仅使用 Python 标准库；4 项 HTTPS 测试需要系统提供 `openssl`，否则明确跳过。

```bash
python -m unittest discover -v
python run.py --no-browser --port 8765
```

可选浏览器验证需要 Node.js、Playwright 和 Chromium；这些不是用户运行程序的依赖。

```bash
# 在本机已有 Playwright 时执行；可用环境变量指定现有库与浏览器
node scripts/browser_smoke.cjs
```

新增曲库浏览器测试在隔离实例中运行，不改动个人曲库：

```bash
# 终端一
python scripts/browser_fixture_server.py --port 8766
# 终端二（需要已配置 Playwright 与浏览器）
node scripts/library_browser_smoke.cjs
```

可配置环境变量：`RIFTDJ_PLAYWRIGHT_PATH`、`RIFTDJ_BROWSER`、`RIFTDJ_URL`。测试覆盖播放器启动、交叉淡化清理、事件去重、真实 / 模拟分离、状态切换和多个窗口宽度。测试过程会切换该服务的输入模式，请在独立测试实例上执行。

```text
run.py                       启动入口
start_windows.cmd            Windows 启动脚本
riftdj/connector.py          只读 LCU / Live Client 接入
riftdj/engine.py             事件解释、优先级、冷却与选曲
riftdj/server.py             本地服务、状态协调与音频传输
riftdj/demo.py               明确标记的合成事件
riftdj/static/               面板、WebAudio 播放器与样式
music/                      合成音频与曲目目录
scripts/diagnose.py          国服接入诊断
scripts/generate_music.py    可复现配乐生成器
tests/                      规则、接入、HTTPS 与本地 HTTP 测试
```

## 来源与许可

- [Riot Live Client Data API 与 LCU 说明](https://developer.riotgames.com/docs/lol)：接口与事件字段参考。
- [官方事件示例](https://static.developer.riotgames.com/docs/lol/liveclientdata_events.json)。
- 公开 Riot 根证书提取自 `@hasagi/core@0.10.2` 的 `riot-games-certificate.js`；上游项目 [hasagi-core](https://github.com/dysolix/hasagi-core)，MIT 许可随附于 `riftdj/certs/HASAGI-LICENSE.txt`。未引用其运行时代码。
- 本项目代码使用 MIT 许可；附带程序合成 WAV 按 CC0-1.0 提供，不包含英雄联盟原声、英雄语音或其他商业歌曲。模型及其数据来源有独立限制，详见 [第三方来源与使用条件](THIRD_PARTY_NOTICES.md)。

RiftDJ is not endorsed by Riot Games and does not reflect the views or opinions of Riot Games or anyone officially involved in producing or managing Riot Games properties. Riot Games and all associated properties are trademarks or registered trademarks of Riot Games, Inc.
