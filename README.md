<p align="center">
  <img src="docs/images/hero-banner.png" alt="剪映免会员导出 Jianying No-Member Export — Windows / macOS / Linux" width="100%" />
</p>

<p align="center">
  <a href="README.md">中文</a> · <a href="README_EN.md">English</a>
</p>

<p align="center">
  <a href="https://github.com/baizeAI-Pro/jianying-nomember-export/actions/workflows/ci.yml"><img src="https://github.com/baizeAI-Pro/jianying-nomember-export/actions/workflows/ci.yml/badge.svg" alt="Cross-Platform CI" /></a>
  <a href="https://github.com/baizeAI-Pro/jianying-nomember-export/releases/latest"><img src="https://img.shields.io/github/v/release/baizeAI-Pro/jianying-nomember-export?color=blue&label=release" alt="Release" /></a>
  <img src="https://img.shields.io/badge/license-MIT-green.svg" alt="License MIT" />
  <img src="https://img.shields.io/badge/platform-Windows%20%7C%20macOS%20%7C%20Linux-brightgreen.svg" alt="Platform" />
  <img src="https://img.shields.io/badge/format-Agent%20Skill%20(SKILL.md)-f59e0b.svg" alt="Agent Skill" />
</p>

<h1 align="center">剪映导出弹窗要开会员？一句话让 AI 帮你高清导出成片</h1>

<p align="center">
  <b>剪好的工程卡在「会员权益 / 立即开通」或报错 <code>kExportStatusNeedVip</code> 时，用这个开源 AI Agent Skill：<br/>全屏原画录制 + 系统回环原声采集 + 本地 FFmpeg 高清编码，不充会员、不改草稿、不重装剪映。</b>
</p>

<p align="center">
  <img src="docs/images/before-after.png" alt="剪映导出前后对比：从会员拦截到高清成片" width="100%" />
</p>

> **为什么不用普通录屏软件？** 普通录屏画质压缩、字糊，麦克风外录混进键盘声，录完音画还不同步。本技能采集的是**显卡输出的原画全屏预览**和**操作系统的纯数字音频信号**（WASAPI / ScreenCaptureKit / PulseAudio），再按**内容起点精确对齐音画**后用 `libx264 CRF 16 + AAC 256k` 封装——零环境底噪，实测音画偏差 **0 ms**。
>
> 这是一个给 AI 助手（**TRAE、豆包工作（Doubao Work）、WorkBuddy、Claude Code** 等）安装的技能包（Agent Skill），不是修改剪映的破解补丁，**安全可靠、不碰客户端文件**。

---

## 30 秒快速上手（任选一种安装方式）

本技能已适配 **TRAE（国内/国际版）、豆包（豆包工作）、WorkBuddy、Claude Code** 等主流客户端。

### 方式 A：让 AI 一句话帮你装（TRAE / WorkBuddy / Claude Code 推荐）

直接复制下面这段话发给你的 AI 客户端（**豆包用户请用下方方式 B 界面「上传技能」，更直观省事**）：

```text
请帮我安装这个开源技能：https://github.com/baizeAI-Pro/jianying-nomember-export
把它安装到当前客户端的用户级 skills 目录（目录名保持为 jianying-nomember-export；
如果是 WorkBuddy，请放到 ~/.workbuddy/skills/jianying-nomember-export，Windows 为 %USERPROFILE%\.workbuddy\skills\jianying-nomember-export），
并按 requirements.txt 安装好 Python 依赖。装好后告诉我触发方法。
```

### 方式 B：下载压缩包 / 上传技能 / Git 手动安装

1. **下载即用包**：前往 [**Releases 最新版**](https://github.com/baizeAI-Pro/jianying-nomember-export/releases/latest) 下载 `jianying-nomember-export-v*.zip`（或点右上角 **Code → Download ZIP** 后解压重命名为 `jianying-nomember-export`）。
   - 如果通过**界面「上传技能」安装（豆包推荐）**：直接上传刚下载的 ZIP 或解压出的技能文件夹即可，无需手动解压改名。
2. 按你的客户端选择放置目录或导入方式：

| AI 客户端 | Windows 放置路径 / 导入方式 | macOS / Linux 放置路径 / 导入方式 |
| --- | --- | --- |
| **豆包（豆包工作）** | **界面导入（推荐）**：`插件·技能·伙伴 → 技能 → 右上角「+ 添加」→ 上传技能`，直接选刚下载的 ZIP 或文件夹。<br>也可手动放入：见下方「豆包专属说明」 | **界面导入（推荐）**：同左操作路径。<br>也可手动放入：见下方「豆包专属说明」 |
| **WorkBuddy** | `%USERPROFILE%\.workbuddy\skills\jianying-nomember-export` | `~/.workbuddy/skills/jianying-nomember-export` |
| **TRAE CN（国内版）** | `%USERPROFILE%\.trae-cn\skills\` | `~/.trae-cn/skills/` |
| **TRAE（国际版）** | `%USERPROFILE%\.trae\skills\` | `~/.trae/skills/` |
| **Claude Code** | `%USERPROFILE%\.claude\skills\` | `~/.claude/skills/` |

3. **一键 Git 克隆命令（任选对应你客户端的一条）**：

```powershell
# Windows PowerShell：WorkBuddy 示例
git clone https://github.com/baizeAI-Pro/jianying-nomember-export.git "$env:USERPROFILE\.workbuddy\skills\jianying-nomember-export"
# TRAE CN 示例（把 .workbuddy 换成 .trae-cn 即可）：
# git clone https://github.com/baizeAI-Pro/jianying-nomember-export.git "$env:USERPROFILE\.trae-cn\skills\jianying-nomember-export"
```

```bash
# macOS / Linux：WorkBuddy 示例（TRAE CN 换成 ~/.trae-cn/skills/，Claude Code 换成 ~/.claude/skills/）
git clone https://github.com/baizeAI-Pro/jianying-nomember-export.git ~/.workbuddy/skills/jianying-nomember-export
```

4. 安装 Python 依赖（`numpy`、`Pillow`）并**新开一个任务/会话**让它识别新技能（豆包界面导入的用户可跳过手动 pip，首次调用时豆包会自动执行依赖自检）：

```bash
pip install numpy Pillow
```

<details>
<summary><b>豆包专属说明：上传技能步骤 + 手动 .user_skills 目录位置</b></summary>

**界面「上传技能」（官方推荐，跨 Windows / Mac 通用）**：
1. 打开豆包客户端，左侧点 **插件·技能·伙伴** → 切到 **技能** 页 → 右上角 **+ 添加** → **上传技能**。
2. 选中从 Releases 下载的 `jianying-nomember-export-v*.zip`（或解压后的 `jianying-nomember-export` 文件夹），其根目录已包含符合规范的 `SKILL.md`。
3. 上传完成后如需修改可在「技能 → 管理」中查看、替换或删除。

**手动放入豆包工作区 `.user_skills` 目录（备选）**：
目录只有在「**豆包工作**」模式选择「**本地电脑**」并**至少跑过一次本地任务**后才会生成（`<profile>` 为本机用户配置名，常见为 `Default` 或 `Profile 1`）：
- 独立「豆包工作」客户端（Windows）：`%LOCALAPPDATA%\DoubaoWork\User Data\<profile>\.doubaowork\agent_mode\workspace\.user_skills\jianying-nomember-export`
- 豆包 App 内置工作模式（Windows）：`%LOCALAPPDATA%\Doubao\User Data\<profile>\.doubao\agent_mode\workspace\.user_skills\jianying-nomember-export`
- 独立「豆包工作」客户端（macOS）：`~/Library/Application Support/DoubaoWork/<profile>/.doubaowork/agent_mode/workspace/.user_skills/jianying-nomember-export`
- 豆包 App 内置工作模式（macOS）：`~/Library/Application Support/Doubao/<profile>/.doubao/agent_mode/workspace/.user_skills/jianying-nomember-export`

放进去后确保 `SKILL.md` 直接位于 `jianying-nomember-export/SKILL.md`（不要多套一层文件夹），然后新建任务或重启客户端加载。
</details>

### 触发：直接对 AI 说一句话

打开剪映并打开你的工程，确认点「导出」时弹窗要会员后：

- **通用话术（TRAE / WorkBuddy / Claude Code）**：
  - 「剪映导出提示会员/VIP 了，用 `jianying-nomember-export` 帮我把当前工程导出来。」
  - 「导成 1920×1080 横屏 MP4，顺便在画面留白处加上字幕。」
- **豆包专属触发**：新建「**新工作任务**」，在对话框输入 **`/` 或 `@`** 后搜索 `jianying`（支持拼音/关键词匹配）并选中本技能，再输入「帮我把当前剪映工程导出成高清 MP4」（不手动选也行，描述清楚需求豆包会自动匹配）。
- **WorkBuddy 提示**：直接点名 `用 jianying-nomember-export 技能导出当前剪映工程` 即可自动加载执行。

> **国内客户端使用前提（重要）**：
> - **豆包**：必须切换到「**豆包工作**」模式并选择「**本地电脑**」环境（普通聊天对话模式、云电脑沙箱里装技能无法直接控制你本机的剪映与屏幕）。
> - **WorkBuddy**：任务执行环境请选择**本机电脑**（而非云端隔离工作区），并在首次执行终端脚本时允许命令运行权限。
> - 首次运行建议在弹出的系统授权框中允许「终端 / PowerShell」控制电脑；macOS 还需提前给豆包或 WorkBuddy 授予「屏幕录制与系统录音」和「辅助功能」权限（见下方权限说明）。

> **AI 会自动完成的事**：提升预览画质为「原画」→ 全屏预览强校验（绝不录到编辑器主界面）→ 同步录制屏幕与系统声音 → 自动对齐音画与去黑边 → 本地高清编码并验收音量/时长 → 恢复你的原屏幕分辨率。

---

## 它是怎么工作的？

<p align="center">
  <img src="docs/images/workflow-pipeline.png" alt="标准七步自动工作流" width="100%" />
</p>

整套流程由 [`SKILL.md`](SKILL.md) 固化为 7 步安全 SOP，AI 加载后严格按顺序执行。相比手动录屏，它解决了 3 个最容易翻车的点：

1. **不录废片**：录制前强制校验目标窗口是否真正铺满全屏，找不到合格全屏预览窗口直接报错中止，绝不把编辑器按钮录进成片。
2. **音质干净**：Windows 用 WASAPI Loopback，macOS 13+ 用原生 ScreenCaptureKit 系统录音（**免装 BlackHole 虚拟声卡**），Linux 用 PulseAudio `.monitor`，全是数字直采。
3. **音画严丝合缝**：分别测量画面与音频各自的内容起点（`--video-ss` / `--audio-ss`）对齐，异常静音块自动剔除修复，拒绝累积漂移。

<details>
<summary><b>查看音画对齐与去黑边裁剪原理图</b></summary>

<p align="center">
  <img src="docs/images/av-sync-and-crop.png" alt="音画双源对齐与信箱画面精确裁剪原理" width="100%" />
</p>
</details>

---

## 核心亮点

- **三平台原生支持**：Windows / macOS / Linux 都有独立原生采集链路，跨平台 CI 自动跑通。
- **Mac 免折腾虚拟声卡**：内置 Swift 编写的 ScreenCaptureKit 原生录音器，无需 BlackHole 复杂路由配置。
- **高清画质输出**：支持自动切高物理分辨率采样（不支持自动回退原分辨率），Lanczos 缩放 + 轻度锐化 + `CRF 16` 高码率输出。
- **可选「留白文字」字幕**：内置圆角胶囊样式与自动避让位置算法，自动适配微软雅黑 / 苹方 / Noto Sans CJK 中文字体。
- **进程安全防孤儿**：录制异常中断时自动清理整棵进程树并恢复分辨率，不留后台残留进程。

---

## 支持平台与依赖准备

| 平台 | 适用客户端 | 必装依赖 | 快速安装依赖命令 |
| --- | --- | --- | --- |
| **Windows** | 剪映专业版 Windows 版 | Python 3.9+、FFmpeg、PowerShell 5.1+ | `winget install Gyan.FFmpeg` 然后 `pip install numpy Pillow` |
| **macOS** | 剪映专业版 Mac 版 | macOS 13+、FFmpeg、Python 3.9+、Xcode Command Line Tools | `xcode-select --install` 然后 `brew install ffmpeg` 和 `pip install numpy Pillow` |
| **Linux** | Wine 剪映 / CapCut 或任意全屏预览窗口（官方暂无原生 Linux 剪映） | FFmpeg、`pactl`、`wmctrl`、`xdotool`、Python 3.9+ | `sudo apt install ffmpeg pulseaudio-utils wmctrl xdotool fonts-noto-cjk` 然后 `pip install numpy Pillow` |

**macOS 用户必做权限授权（否则会黑屏或录不到声音）**：
1. 打开「系统设置 → 隐私与安全性 → **屏幕录制与系统录音**」，勾选运行命令的终端或宿主 AI App（如 TRAE）。
2. 打开「隐私与安全性 → **辅助功能**」，同样勾选上述 App。
3. **完全退出并重启**该终端 / App（只关窗口不会刷新权限）。

<details>
<summary><b>关于适用场景、画质上限与 Linux 的说明</b></summary>

- **什么时候用它**：剪映导出确实因会员受限（弹「会员权益」或 `kExportStatusNeedVip`），且你愿意让电脑自动播放录制几分钟（期间不操作鼠标键盘）。
- **什么时候不用它**：剪映本身能正常导出（直接用原生导出即可）；期望把 720P 素材变成原生 4K 质感（画质上限受原始素材制约）。
- **关于 Linux**：剪映官方没有原生 Linux 桌面客户端，但本技能的采集、录音、对齐、编码全链路支持 Linux 上的任何全屏窗口（Wine 剪映/CapCut、本地播放器全屏播放预览等）。

</details>

---

## 实测质量背书（不是纸上谈兵）

以下结果来自 GitHub Actions 真实三平台 Runner 的端到端实测与评估（100 分制模型 + 关键门禁）：

| 平台 | 评估总分 | 音画同步误差（均值） | 时长误差 | 单次完整导出管线耗时 |
| --- | ---: | ---: | ---: | ---: |
| **Windows** | **100 / 100** | **0.0 ms** | 0.0 ms | 3.71 s（测试管线） |
| **macOS** (Apple Silicon) | **100 / 100** | **0.0 ms** | 0.0 ms | 2.98 s（测试管线） |
| **Linux** (真实桌面栈采集) | **100 / 100** | **0.0 ms** | 0.0 ms | 4.37 s（测试管线） |

真实 Windows 剪映工程实测（48s 原画横屏工程）：输出 **1920×1080 / 30fps / 约 15.4 Mbps**（约 89.7 MB），与源音频多窗口互相关均为 **1.0000**，无累积漂移。复测命令：

```bash
python -m unittest discover -s tests -v
python evals/run_eval.py --out-dir eval-results/local --repeat 3
```

---

## 进阶用法与开发者手动调用

<details>
<summary><b>手动执行录制、对齐、字幕与编码命令（不通过 AI 时参考）</b></summary>

**1. 切换屏幕分辨率（三平台统一入口）**
```bash
python scripts/switch_resolution.py --action Set --width 2560 --height 1600
# 完成后恢复：python scripts/switch_resolution.py --action Restore
```

**2. 录制屏幕与系统回环音频（需已处于全屏预览）**

Windows PowerShell（`fsHwnd` 为全屏预览窗口句柄）：
```powershell
pwsh -NoProfile -ExecutionPolicy Bypass -File scripts/record_preview.ps1 `
  -WorkDir "D:\rec_work" -Width 2560 -Height 1600 `
  -VideoSeconds 70 -AudioSeconds 75 -PrePlayMs 1500 `
  -SkipFullscreenClick -PreviewHwnd <fsHwnd>
```

macOS / Linux：
```bash
python scripts/record_preview_cross.py \
  --work-dir "$HOME/rec_work" \
  --video-seconds 70 --audio-seconds 75 --pre-play-ms 1500 \
  --app-name "剪映|JianyingPro|CapCut|预览|Preview" \
  --skip-fullscreen-click
```

**3. 测量裁剪框与音频起点**
```bash
python scripts/analyze_recording.py \
  --video "$HOME/rec_work/screen.mp4" \
  --audio "$HOME/rec_work/loopback.wav" \
  --out-dir "$HOME/rec_work/measure" \
  --probe-from 1.0
```

**4. 本地合成导出（横屏务必指定 `--out-w 1920 --out-h 1080`）**
```bash
python scripts/overlay_and_export.py \
  --video "$HOME/rec_work/screen.mp4" --video-ss <video_play_start> \
  --audio "$HOME/rec_work/loopback.wav" --audio-ss <music_onset> \
  --duration <D> --crop "<cw:ch:cx:cy>" \
  --out-w 1920 --out-h 1080 \
  --out "$HOME/Desktop/成片-高清版.mp4"
```
加 `--captions references/captions-example.json --auto-place` 可叠加「留白文字」字幕。

完整参数与排错手册见 [`references/pitfalls-and-tuning.md`](references/pitfalls-and-tuning.md) 与 [`SKILL.md`](SKILL.md)。
</details>

<details>
<summary><b>常见问题 FAQ（macOS 黑屏/无声、Linux Wayland、音画错位等）</b></summary>

- **Mac 录出来全黑 / 找不到 Capture screen**：去「屏幕录制与系统录音」勾选终端或宿主 AI App，然后**完全退出并重启** App。
- **Mac 空格键没触发播放**：检查「辅助功能（Accessibility）」权限是否授予同一 App。
- **Mac 想用 BlackHole 替代原生录音**：执行 `brew install blackhole-2ch` 并配置多输出设备后，传 `--audio-device "BlackHole 2ch"`。
- **成片没声音**：确认系统默认扬声器未静音、音量不为 0，且录制期间全屏预览确实在播放（看音量合成器电平是否跳动）。
- **录到的是主界面或画面放大两倍**：先手动点播放器右下角 ⛶ 进入全屏预览再录制（脚本已内置 DPI 200% 修正）。
- **Linux 报 No PulseAudio monitor source**：安装 `pulseaudio-utils`（或 `pipewire-pulse`），确认用户态音频服务在运行。
- **Wayland 下无法自动抓屏**：用系统/OBS 录屏生成 `screen.mp4`，配合 `record_audio.py` 录系统声，再复用本技能的对齐编码脚本。

</details>

---

## 如果它帮到了你

给这个仓库点一颗 **Star ⭐**，能让更多被剪映导出会员弹窗卡住的人搜到它！
遇到问题或有改进想法，欢迎提交 [Issue](https://github.com/baizeAI-Pro/jianying-nomember-export/issues)。

<p align="center">
  <img src="https://api.star-history.com/svg?repos=baizeAI-Pro/jianying-nomember-export&type=Date" alt="Star History Chart" width="70%" />
</p>

---

## 合规声明与开源许可

- **用途边界**：本工具仅用于帮助用户备份、导出**自己的合法原创工程**或**个人合法拥有使用权**的素材。请在使用时遵守剪映平台用户协议与相关法律法规；如需将会员专属模板、字体、音乐或特效用于商业发布，建议通过官方渠道获取授权。本项目不鼓励也不支持绕过版权授权进行商业分发。
- **免责说明**：项目按「现状（AS IS）」提供，不保证适用于未来剪映版本更新后的所有客户端构建。录制过程涉及修改屏幕显示分辨率与模拟按键，请确保录制期间电脑接通电源并暂不操作鼠标键盘。
- **代码许可**：本仓库技能说明与自研脚本采用 [MIT License](LICENSE) 开源。
- **第三方组件**：`scripts/lib/` 内置的 NAudio 组件来自开源音频库 [NAudio](https://github.com/naudio/NAudio)（v2.2.1，MIT License），详见 [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md)。
- **配图说明**：README 封面主视觉底图由 AI 生成（保留 AI 生成标识）并叠加文字排版；流程图、对比图、原理图等均由代码绘制生成。
