<p align="center">
  <img src="docs/images/hero-banner.png" alt="剪映免会员导出 Jianying No-Member Export — Windows / macOS / Linux" width="100%" />
</p>

<p align="center">
  <a href="https://github.com/baizeAI-Pro/jianying-nomember-export/actions/workflows/ci.yml"><img src="https://github.com/baizeAI-Pro/jianying-nomember-export/actions/workflows/ci.yml/badge.svg" alt="Cross-Platform CI & Quality Eval" /></a>
  <img src="https://img.shields.io/badge/license-MIT-blue.svg" alt="License MIT" />
  <img src="https://img.shields.io/badge/platform-Windows%20%7C%20macOS%20%7C%20Linux-brightgreen.svg" alt="Platform Windows macOS Linux" />
  <img src="https://img.shields.io/badge/python-3.9%2B-3776AB.svg" alt="Python 3.9+" />
  <img src="https://img.shields.io/badge/audio-WASAPI%20%7C%20ScreenCaptureKit%20%7C%20PulseAudio-8b5cf6.svg" alt="Loopback Audio" />
  <img src="https://img.shields.io/badge/FFmpeg-libx264%20%2B%20AAC-007808.svg" alt="FFmpeg" />
  <img src="https://img.shields.io/badge/format-Agent%20Skill%20(SKILL.md)-f59e0b.svg" alt="Agent Skill" />
</p>

<h1 align="center">剪映免会员导出（Jianying No-Member Export）· 跨平台版</h1>

<p align="center">
  <b>支持 Windows · macOS · Linux：当剪映专业版工程已经剪好、却因会员权益无法导出时，用「全屏预览高清录屏 + 系统音频回环 + 本地 FFmpeg 编码」拿到干净成片。</b><br/>
  不修改剪映草稿、不充值会员、不走剪映导出接口，支持音画自动对齐、智能裁剪与可选「留白文字」字幕叠加。
</p>

> **English Summary**: A cross-platform Agent Skill (`SKILL.md`) and Python/PowerShell/Swift toolkit for **Windows, macOS, and Linux**. It exports finished Jianying Pro (剪映专业版) timelines blocked by VIP paywalls (`kExportStatusNeedVip`) — and general fullscreen video preview windows — without modifying drafts or bypassing binaries. It records fullscreen preview with FFmpeg (`gdigrab` / `avfoundation` / `x11grab`) and captures pristine system audio via **WASAPI Loopback** (Windows/NAudio), **native ScreenCaptureKit audio** (macOS 13+, no virtual sound card required; BlackHole fallback), or **PulseAudio monitor sources** (Linux/PipeWire-Pulse compatible), then aligns A/V precisely and encodes locally with `libx264` (CRF 16) and AAC. Includes a weighted task-evaluation suite and 3-OS GitHub Actions CI.

---

## 目录

- [一、为什么做这个技能？（含适用场景）](#一为什么做这个技能含适用场景)
- [二、三平台原生能力矩阵](#二三平台原生能力矩阵)
- [三、标准七步工作流](#三标准七步工作流)
- [四、核心亮点](#四核心亮点)
- [五、核心原理：音画双源对齐与信箱裁剪](#五核心原理音画双源对齐与信箱裁剪)
- [六、快速开始（安装、权限与触发）](#六快速开始安装权限与触发)
- [七、开发者手动调用速查（分平台）](#七开发者手动调用速查分平台)
- [八、测试与任务质量评估体系](#八测试与任务质量评估体系)
- [九、工程模块与实测基准](#九工程模块与实测基准)
- [十、常见问题与排错](#十常见问题与排错)
- [十一、合规声明与开源许可](#十一合规声明与开源许可)

---

## 一、为什么做这个技能？（含适用场景）

剪映专业版里很多精美的转场、特效、字体或会员功能，在导出时才会弹出「会员权益 / 立即开通」，或接口报错 `kExportStatusNeedVip`。对于已经剪好工程的用户，常见替代方案各有硬伤：

| 常见方案 | 痛点 |
| --- | --- |
| 直接开普通录屏软件 | 分辨率低、帧率不稳、码率压缩狠，暗部糊成一片 |
| 手机/麦克风外录音频 | 混入环境底噪、键盘声，音质差且容易音画漂移 |
| 用非会员替代效果手动替换 | 破坏原本剪辑节奏与视觉风格，返工成本极高 |
| 修改草稿配置或破解客户端 | 有工程损坏与账号安全风险，也涉及合规问题 |

**本技能的思路**：不改变剪映客户端与草稿本身，只把它「屏幕上的原画全屏预览」和「操作系统的数字音频回环输出」这两路干净的原始信号完整录下来，再在本地用专业编码参数重新封装成 MP4。

### 适用与不适用场景

| ✅ 适用场景 | ❌ 不适用场景 |
| --- | --- |
| **Windows** + 剪映专业版桌面版，草稿已剪好并在编辑器中打开 | 剪映本身可以正常导出（无需多此一举） |
| **macOS** + 剪映专业版 Mac 版，已授予屏幕录制与辅助功能权限 | 期望把低清素材「无中生有」变成原生 4K 拍摄质感 |
| **Linux** 上的全屏预览/播放窗口（Wine 剪映、CapCut 或其他全屏播放器；剪映官方暂无原生 Linux 客户端） | 无图形桌面会话的纯服务器（需自行配 Xvfb + PulseAudio 虚拟桌面栈） |
| 导出弹窗出现「会员权益 / 立即开通」或报 `kExportStatusNeedVip` | 正常导出链路可用时强行录制（违背效率原则） |
| 希望保留原片画质与完整原声、避免任何二次会员消费，且能接受录制期间不操作鼠标键盘 | 录制期间需要同时操作电脑干其他事（鼠标与切换窗口会入镜） |

> **画质上限说明**：本流程解决的是「预览采样像素不够、码率压缩、字糊」的问题（更高物理分辨率采样 + 原画画质 + Lanczos 缩放 + 轻度锐化 + CRF 16 高码率）。成片画质上限仍受原始素材分辨率制约。

---

## 二、三平台原生能力矩阵

<p align="center">
  <img src="docs/images/os-support-matrix.png" alt="Windows macOS Linux 三平台能力矩阵" width="100%" />
</p>

| 能力 | Windows | macOS | Linux |
| --- | --- | --- | --- |
| 剪映官方客户端 | ✅ 剪映专业版 Windows 版 | ✅ 剪映专业版 Mac 版 | ⚠️ 官方未发布原生 Linux 剪映（支持 Wine/CapCut 或任意全屏预览窗口） |
| 屏幕采集后端 | FFmpeg `gdigrab`（修正 200% DPI 虚拟化） | FFmpeg `avfoundation`（`Capture screen`） | FFmpeg `x11grab`（X11）；Wayland 支持 `--video-input-override` 接 PipeWire/portal |
| 系统音频回环 | **WASAPI Loopback**（内置 NAudio，float32 采样） | **ScreenCaptureKit 原生音频**（macOS 13+，**无需装虚拟声卡**；备选 AVFoundation + BlackHole） | **PulseAudio `.monitor`**（`pactl` 自动定位默认输出 monitor，兼容 PipeWire-Pulse） |
| 录音启动协议 | `started <unix_ms>` | `started <unix_ms>`（统一封装脚本透传） | `started <unix_ms>`（统一封装脚本输出） |
| 全屏窗口安全校验 | 非主窗口 HWND + 铺满屏幕校验 | `osascript` 枚举窗口几何铺满校验 | `wmctrl -lG` 几何铺满校验（宽 ≥95%、高 ≥92%） |
| 播放/归零控制 | Win32 按键 / computer-use | System Events `key code`（Home 115 / Space 49）或 computer-use | `xdotool`（Home / space） |
| 分辨率切换与回退 | `switch_resolution.ps1`（Win32 DEVMODE），失败自动退回 | `switch_resolution.py`（有 `displayplacer` 切 HiDPI 模式；否则保持原生 Retina 并返回 `fallback_used: true`） | `switch_resolution.py`（`xrandr` 切换；不支持或 Wayland 自动退回原生分辨率） |
| 输出 WAV 格式 | `pcm_f32le` 48 kHz 立体声 | `pcm_f32le` 48 kHz 立体声 | `pcm_f32le` 48 kHz 立体声 |
| 中文胶囊字体 | 微软雅黑 / 黑体 | 苹方 / 华文黑体 / 冬青黑体 | Noto Sans CJK / 文泉驿（`fc-match` 兜底） |

> **关于 Linux 的诚实说明**：Linux 上的**采集、录音、窗口校验、音画对齐、字幕与编码全链路均为原生完整实现**并通过实机测试验证；唯一边界是剪映官方未推出 Linux 原生客户端，因此若要在 Linux 导出剪映草稿，需要通过 Wine 运行剪映/CapCut，或把剪映工程在其他机器导出预览序列后用本地全屏播放器播放录制（脚本不绑定剪映接口，只认全屏画面与系统声音）。

---

## 三、标准七步工作流

<p align="center">
  <img src="docs/images/workflow-pipeline.png" alt="标准七步工作流" width="100%" />
</p>

整套流程由 [`SKILL.md`](SKILL.md) 定义了严格的顺序与安全约束，AI Agent 加载后会自动按以下顺序执行：

1. **前置核验（0）**：确认确实被会员权益拦截，记录目标成片时长 `D`；跑依赖与权限自检。
2. **画质与分辨率设置（1）**：预览画质设为「原画」；运行 `switch_resolution.py --action Set`（Windows 内部调 `.ps1`，macOS/Linux 自动回退原生分辨率时返回退出码 0，不中断）。
3. **进入全屏预览（2）**：播放头归零，用 computer-use（或坐标点击）点 ⛶ 进入全屏预览；脚本录制前强制校验目标窗口几何铺满屏幕，拒绝主界面废片。
4. **双源同步录制（3）**：在**同一个阻塞进程**内启动回环音频录制与 FFmpeg 屏幕采集，收到音频 `started` 信号后触发播放；所有子进程活到自然结束，异常时自动清理整个进程组。Windows 用 `record_preview.ps1`，macOS/Linux 用 `record_preview_cross.py`。
5. **测量与对齐（4）**：`analyze_recording.py` 测量裁剪框、`video_play_start`、`music_onset` 与音频健康度（兼容 float32/int16 WAV）；不健康时用 `align_audio.py` 剔除数字零静音块或参考音频锚定。
6. **可选字幕叠加（5）**：编写 `captions.json`，利用梯度评分自动找最干净横带并生成胶囊字幕，自动选择当前系统中文字体，先静态抽帧核对位置。
7. **本地编码与收尾（6）**：`overlay_and_export.py` 完成 `libx264 CRF 16` + `AAC 256k` 编码，经 `ffprobe`、`volumedetect` 与成品抽帧验收后，`switch_resolution.py --action Restore` 恢复原分辨率并退出全屏。

---

## 四、核心亮点

- **原生跨平台三后端，macOS 免装虚拟声卡**：macOS 内置 Swift `ScreenCaptureKit` 录音器（首次使用自动 `swiftc -O` 编译并缓存到用户缓存目录），直接从系统合成器抓取数字音频，不必再折腾 BlackHole 路由；同时保留 BlackHole 作为显式备选。Linux 自动通过 `pactl` 找到 `<default-sink>.monitor`（天然兼容 PipeWire-Pulse）。
- **绝不录出主界面废片**：Windows 强校验非主窗口全屏 `fsHwnd`；macOS/Linux 通过窗口几何铺满比例强校验。找不到合格全屏预览窗口时**在启动任何录制进程之前就直接报错中止**。
- **进程组生命周期安全与防孤儿**：`record_audio.py` 使用队列+守护线程非阻塞读取 `started`，即使子进程卡死不输出也能在超时内强杀整棵进程树；`record_preview_cross.py` 作为单一监督者阻塞到子进程自然结束，超时/异常按进程组清理。
- **分辨率回退永不硬卡**：不支持 2560×1600、macOS Retina 原生保持、或 Linux Wayland 无 xrandr 时，统一返回退出码 0 和 `fallback_used: true` + 真实 `actual.width/height`，原始分辨率状态文件绝不重复覆盖。
- **数字级音质与双模式音画对齐**：WASAPI / ScreenCaptureKit / PulseAudio monitor 都是纯数字信号，无环境底噪。健康音频分别按画面与声音内容起点对齐；异常音频自动剔除零块或做参考互相关锚定。
- **美观克制的「留白文字」字幕与跨平台字体**：内置圆角胶囊 + 金色标签、淡入淡出与 `--auto-place` 自动避字；自动适配 Windows 雅黑、macOS 苹方、Linux Noto Sans CJK。
- **自带可量化的任务质量评估与三平台 CI**：`evals/run_eval.py` 以 100 分制五维模型 + 关键门禁 + 多轮真实 FFmpeg 端到端互相关实测打分；GitHub Actions 在 `windows-latest`、`macos-15`、`ubuntu-latest` 三系统上自动执行。

---

## 五、核心原理：音画双源对齐与信箱裁剪

<p align="center">
  <img src="docs/images/av-sync-and-crop.png" alt="音画对齐与信箱裁剪原理" width="100%" />
</p>

1. **画面信箱裁剪（Letterbox）**：在 16:10 屏幕（如 2560×1600）全屏播放 16:9 视频时，上下会有深灰色播放器底色边（例如 `crop=2560:1440:0:80`），同时排除左上角 `(2,2)` 停靠的鼠标。
   - *实战经验*：暗调影片用亮度统计自动检测亮部包围盒，可能误测出非 16:9 的小框。**编码前务必抽帧核对画面比例**，必要时手动指定 `--crop`。
2. **音画起点时间差**：音频子进程先启动、ffmpeg 后初始化，屏幕录制的 PTS 起点与 WAV 采样起点存在零点几秒的固定差值。正确做法是：
   - 健康音频：分别给视频和音频传各自在录制文件中的内容起点 `--video-ss` 与 `--audio-ss`。
   - 异常音频（中间插入静音零块）：用 `align_audio.py` 修复后统一 `--audio-ss 0`。

---

## 六、快速开始（安装、权限与触发）

### 1. 各平台环境准备

| 平台 | 必装依赖 | 安装命令示例 |
| --- | --- | --- |
| **Windows** | Windows 10/11、剪映专业版、FFmpeg、Python 3.9+（`numpy`、`Pillow`）、PowerShell 5.1+/7+（可选 computer-use） | `winget install Gyan.FFmpeg` 或 `choco install ffmpeg -y`；`pip install -r requirements.txt` |
| **macOS** | macOS 13+（原生 SCK 录音要求 13.0+）、剪映 Mac 版、FFmpeg、Python 3.9+、Xcode Command Line Tools（`swiftc`） | `xcode-select --install`；`brew install ffmpeg`（Apple Silicon 在 `/opt/homebrew/bin` 自动识别）；`pip install -r requirements.txt`；可选 `brew install displayplacer` |
| **Linux (X11)** | FFmpeg（含 x11grab/pulse/libx264/aac）、`pactl`、`wmctrl`、`xdotool`、Noto CJK 字体、PulseAudio 或 PipeWire-Pulse 运行中 | Debian/Ubuntu：`sudo apt install ffmpeg pulseaudio-utils wmctrl xdotool fonts-noto-cjk`（或装 `pipewire-pulse`）；`pip install -r requirements.txt` |

**macOS 必须授予的两项隐私权限**（非常重要，否则会黑屏、录不到系统声或发不出按键）：
1. 打开 **系统设置 → 隐私与安全性 → 屏幕录制与系统录音（Screen & System Audio Recording）**：勾选你运行脚本的 **终端 App**（Terminal / iTerm）或 **Agent 宿主 App**（如 TRAE）。
2. 打开 **隐私与安全性 → 辅助功能（Accessibility）**：同样勾选上述终端/宿主 App（用于读取窗口几何、聚焦窗口、点击与发送 Home/Space）。
3. 修改权限后**完全退出并重新打开**终端或宿主 App；首次用 ScreenCaptureKit 录音若系统弹出授权确认框，点「允许」。
4. *不想用 ScreenCaptureKit 时的备选方案*：安装 BlackHole 2ch（`brew install blackhole-2ch`），在「音频 MIDI 设置」中创建包含「扬声器 + BlackHole 2ch」的**多输出设备**并设为系统默认输出，录制时给 `record_audio.py` 加 `--backend avfoundation --device "BlackHole 2ch"`（或在 `record_preview_cross.py` 传 `--audio-device "BlackHole 2ch"`，会自动匹配到 AVFoundation 分支）。

**macOS/Linux 通用 `ffmpeg` 定位顺序**：`--ffmpeg` 参数 > `FFMPEG_BIN` 环境变量 > 系统 `PATH` > Homebrew（`/opt/homebrew/bin`、`/usr/local/bin`）、MacPorts（`/opt/local/bin`）> Windows WinGet 目录。

### 2. 安装为 Agent Skill

本仓库根目录直接包含 `SKILL.md`，克隆目录名即为技能名 `jianying-nomember-export`，开箱即用。

| 客户端 | Windows 技能目录 | macOS / Linux 技能目录 |
| --- | --- | --- |
| **TRAE CN（国内版）** | `%USERPROFILE%\.trae-cn\skills\jianying-nomember-export` | `~/.trae-cn/skills/jianying-nomember-export` |
| **TRAE（国际版）** | `%USERPROFILE%\.trae\skills\jianying-nomember-export` | `~/.trae/skills/jianying-nomember-export` |
| **Claude Code** | `%USERPROFILE%\.claude\skills\jianying-nomember-export` | `~/.claude/skills/jianying-nomember-export` |

**macOS / Linux 一键克隆命令**：

```bash
git clone https://github.com/baizeAI-Pro/jianying-nomember-export.git ~/.claude/skills/jianying-nomember-export
# 使用 TRAE CN 则改为：
# git clone https://github.com/baizeAI-Pro/jianying-nomember-export.git ~/.trae-cn/skills/jianying-nomember-export
```

**Windows PowerShell 一键克隆命令**：

```powershell
git clone https://github.com/baizeAI-Pro/jianying-nomember-export.git "$env:USERPROFILE\.trae-cn\skills\jianying-nomember-export"
```

> 也可以直接点击 GitHub 页面的 **Code → Download ZIP**，解压后把整个 `jianying-nomember-export` 文件夹放进对应的 `skills` 目录，确保 `SKILL.md` 位于 `<skills>/jianying-nomember-export/SKILL.md`。安装后**新开一个会话**让 Agent 重新扫描技能列表。

### 3. 在 Agent 中如何触发

打开剪映并确认草稿已打开后，直接对 Agent 说：

- 「剪映导出提示会员/VIP 了，帮我把当前工程用 `jianying-nomember-export` 技能导出来。」
- 「这个工程导出报 `kExportStatusNeedVip`，不用会员，帮我在 Mac / Windows / Linux 上录屏导出成片。」
- 「导出成 1920×1080 横屏，顺便在留白处加上几句文案字幕。」

技能触发描述已内置防误触规则：仅当剪映导出确实因会员受限时启用，正常导出可用时不会触发。

---

## 七、开发者手动调用速查（分平台）

### 步骤 1：切换分辨率（三平台统一 Python 入口）

```bash
python scripts/switch_resolution.py --action Set --width 2560 --height 1600
# 恢复：python scripts/switch_resolution.py --action Restore
```

Windows 也可直接调 PowerShell 原脚本：
```powershell
pwsh -NoProfile -ExecutionPolicy Bypass -File scripts/switch_resolution.ps1 -Action Set -Width 2560 -Height 1600
```

### 步骤 3：录制屏幕与回环音频

**Windows（已开好全屏预览，拿到全屏窗口句柄 `fsHwnd` 后）**：

```powershell
pwsh -NoProfile -ExecutionPolicy Bypass -File scripts/record_preview.ps1 `
  -WorkDir "D:\rec_work" -Width 2560 -Height 1600 `
  -VideoSeconds 70 -AudioSeconds 75 -PrePlayMs 1500 `
  -SkipFullscreenClick -PreviewHwnd <fsHwnd>
```

**macOS / Linux（统一 Python 编排器）**：

```bash
python scripts/record_preview_cross.py \
  --work-dir "$HOME/rec_work" \
  --video-seconds 70 --audio-seconds 75 --pre-play-ms 1500 \
  --app-name "剪映|JianyingPro|CapCut|预览|Preview" \
  --skip-fullscreen-click
```

可选参数：
- `--window-id <ID>`：显式指定窗口 ID（macOS 传窗口序号 `win_index`，Linux 传 `wmctrl -lG` 的 `0x...` 窗口 ID）。
- `--click-x X --click-y Y`（去掉 `--skip-fullscreen-click`）：录制前先点击该屏幕坐标进入全屏。
- `--audio-device "BlackHole 2ch"`（macOS）：改用 AVFoundation BlackHole 设备录音（默认走原生 ScreenCaptureKit）。
- `--video-input-override "-f pipewire -i <node>"`（Linux Wayland）：覆盖默认 `x11grab` 视频输入参数。
- `--allow-non-fullscreen`：仅在用户明确要求时关闭全屏几何强校验（默认关闭，防录主界面）。

单独只录回环音频（如外部已录好屏幕）：

```bash
python scripts/record_audio.py --out "$HOME/rec_work/loopback.wav" --seconds 75
# 平台可选指定：--backend wasapi|sck|avfoundation|pulse，--device 指定源/设备
```

> **录制期间请勿移动鼠标、点击或切换窗口！** 脚本会把鼠标移到左上角 `(2,2)`，人为移动仍可能入镜。

### 步骤 4：测量与音频对齐（全平台通用）

```bash
python scripts/analyze_recording.py \
  --video "$HOME/rec_work/screen.mp4" \
  --audio "$HOME/rec_work/loopback.wav" \
  --out-dir "$HOME/rec_work/measure" \
  --probe-from 1.0
```

- `audio_health.healthy = true`：直接用 `loopback.wav`，参数 `--video-ss <video_play_start>`、`--audio-ss <music_onset>`。
- 需要剔除数字零块时（无参考自修复模式）：

  ```bash
  python scripts/align_audio.py --clean "$HOME/rec_work/loopback.wav" --duration <D> --out "$HOME/rec_work/aligned.wav"
  ```

### 步骤 6：本地合成导出

**横屏 16:9 示例**（注意 `--out-w` / `--out-h` 默认是竖屏 `1080×2274`，横屏务必显式指定）：

```bash
python scripts/overlay_and_export.py \
  --video "$HOME/rec_work/screen.mp4" --video-ss <video_play_start> \
  --audio "$HOME/rec_work/loopback.wav" --audio-ss <music_onset> \
  --duration <D> --crop "<cw:ch:cx:cy>" \
  --out-w 1920 --out-h 1080 \
  --out "$HOME/Desktop/成片-横屏高清版.mp4"
```

`--crop` 同时兼容 `"1280:720:0:140"` 与 `analyze_recording.py` 输出的 `"crop=1280:720:0:140"` 两种写法。

**带「留白文字」字幕**：加上 `--captions path/to/captions.json`（位置不确定时再加 `--auto-place`），参考 [`references/captions-example.json`](references/captions-example.json)：

```json
[
  {
    "start": 2.0,
    "end": 6.5,
    "tag": "CHAPTER 01",
    "text": "山，是大地向上的弧",
    "yc": 820,
    "dark": true
  }
]
```

---

## 八、测试与任务质量评估体系

为保证跨平台改造后三个系统都能**快速、稳定、高质量**完成导出任务，仓库内置了三层测试与一套 100 分制任务评估模型（零额外测试依赖，测试全部基于标准库 `unittest`）。

### 1. 三层测试矩阵

| 层级 | 位置 | 覆盖内容 |
| --- | --- | --- |
| **单元测试（跨平台模拟矩阵）** | `tests/test_platform_io.py`、`test_switch_resolution.py`、`test_record_audio.py`、`test_record_preview_cross.py` | `avfoundation` / `xrandr` / `pactl` / `wmctrl` / `displayplacer` 真实格式解析；Linux/macOS 分辨率切换与失败自动回退、原状态防覆盖；录音命令构造与真实子进程 `started` 超时强杀（验证无孤儿进程）；非全屏窗口**拒绝启动录制**防废片；模拟 macOS/Linux 全流程编排**零 PowerShell 调用** |
| **真实 FFmpeg 端到端测试** | `tests/test_e2e_pipeline.py` | 用 `testsrc2` + `color overlay` 构造带信箱灰边、左上角白鼠标块、2.0s 起播与 3.2s 音频延迟的真实屏幕录像 `screen.mp4` 与延迟回环 `loopback.wav` → 运行真实 `analyze_recording.py` + 中文胶囊 `overlay_and_export.py` → 校验输出分辨率/帧率/时长、volumedetect 电平、裁剪去鼠标效果，并用 FFT 互相关实测成片音画同步误差与内容相关系数 |
| **Linux 真实桌面栈冒烟测试** | `tests/linux_desktop_smoke.py`（CI 自动在 Ubuntu 上跑） | 在 CI 的真实 `Xvfb + Openbox 窗口管理器 + PulseAudio null-sink` 桌面环境中，用 `ffplay` 打开全屏预览窗口、`ffmpeg` 向默认输出播放系统音频，然后调用未打桩的 `record_preview_cross.py`（内部真实 `wmctrl` 找全屏窗口、真实 `x11grab` 录屏、真实 `record_audio.py` Pulse monitor 录音），校验录屏画面非黑且回环录音非全零（RMS > -50 dB） |
| **macOS 工具链真机编译验证** | CI `macos-15` 步骤 | 在真实 macOS Apple Silicon runner 上用系统 `swiftc -O` 完整编译 `scripts/macos_sck_audio.swift` 并校验产物可执行，确保 Swift 源码语法、ScreenCaptureKit/AudioToolbox API 调用在 macOS 上可构建 |

### 2. 任务评估模型（`evals/run_eval.py`）

满分 **100 分**，默认通过标准：**总分 ≥ 90 且全部关键门禁通过**。

| 维度 | 权重 | 关键门禁 | 评分与度量方式 |
| --- | ---: | --- | --- |
| 跨平台功能完整性 | 30 | 是 | 所有脚本编译通过 & 文件齐全（10）；6 个核心脚本 `--help` 全通过（10）；Windows/macOS/Linux 9 组 `--validate-only` 模拟 dry-run 矩阵全通过且 macOS/Linux 命令链不含 PowerShell（10） |
| 录制健壮性与防废片 | 25 | 是 | 运行安全专项单元测试套件（全屏防废片拒绝、状态防覆盖、真实子进程超时清理无孤儿、无 PowerShell 编排），按通过率给分且要求 100% 通过 |
| 音画同步与时序精度 | 25 | 是 | 连续跑 `--repeat N`（默认 3）轮真实 FFmpeg E2E 管线：音画偏差平均 ≤20ms 得满分（逐步扣减），时长误差平均 ≤50ms 得满分；关键门禁要求**每轮**同步误差 ≤80ms、时长误差 ≤120ms、音频相关系数 ≥0.7 |
| 画质与音频电平质量 | 10 | 否 | 输出分辨率/30fps 精确（4 分）、信箱灰边与角落鼠标彻底去除（3 分）、音量均值在 -30~-6dB 且峰值 <0dB 无削波（3 分） |
| 效率与稳定性 | 10 | 零泄漏门禁 | N 轮重复运行成功率 100%（5 分）+ 单次端到端总耗时平均 ≤20s 满分（5 分，含测试素材合成、测量、字幕渲染、编码与互相关校验）；要求仓库工作区零残留文件 |

运行方式：

```bash
# 运行全部单元测试 + 真实 FFmpeg E2E 测试（Windows / macOS / Linux 通用）
python -m unittest discover -s tests -v

# 运行 100 分制任务评估（输出 eval_report.json 与中文 eval_report.md）
python evals/run_eval.py --out-dir eval-results/local --repeat 3
```

CI（[`.github/workflows/ci.yml`](.github/workflows/ci.yml)）在 `windows-latest`、`macos-15`（固定 GA 稳定版 Apple Silicon 镜像）、`ubuntu-latest` 三平台矩阵上自动执行全部测试与评估，报告摘要写入 GitHub Actions Job Summary，原始报告上传为 Actions Artifacts。

### 3. 已验证的跨平台实测结果

以下评估分数与指标来自 GitHub Actions 真实托管 runner 的实测（Workflow Run [`51761525697`](https://github.com/baizeAI-Pro/jianying-nomember-export/actions/runs/51761525697)，每平台 `--repeat 3`）：

| 平台（Runner） | 评估总分 | 单元测试 + 真实 FFmpeg E2E | 音画同步偏差（均值/最大） | 时长误差 | 单次完整 E2E 平均耗时 | 相关系数 | 评估结果 |
| --- | ---: | --- | --- | ---: | ---: | ---: | --- |
| **Windows**（`windows-latest` x64） | **100.0 / 100** | ✅ 通过 | **0.0 ms / 0.0 ms** | 0.0 ms | **3.71 s** | 1.0000 | ✅ 通过 |
| **macOS**（`macos-15` Apple Silicon arm64） | **100.0 / 100** | ✅ 通过 + `swiftc -O` Swift 6.1 原生录音器编译通过 | **0.0 ms / 0.0 ms** | 0.0 ms | **2.98 s** | 1.0000 | ✅ 通过 |
| **Linux**（`ubuntu-latest` x64） | **100.0 / 100** | ✅ 通过 + **真实桌面栈采集冒烟通过** | **0.0 ms / 0.0 ms** | 0.0 ms | **4.37 s** | 0.9998 | ✅ 通过 |

补充说明：
- Linux 桌面栈冒烟在真实 `Xvfb (1600×1000) + Openbox + PulseAudio` 环境下用 `ffplay` 全屏播放窗口完成了一次完整实机采集：录屏像素标准差 **69.34**（非纯黑画面），Pulse monitor 回环录音 RMS **-13.15 dB**（非静音数字原声），全屏窗口几何校验与自动启动播放均工作正常。
- macOS CI 在真实 Apple Silicon Mac 上验证了 SCK 原生音频录音器编译、跨平台采集命令构造与模拟 dry-run、真实 FFmpeg 测量对齐与中文胶囊导出全链路。在物理 Mac 上录制剪映界面仍需按本文第六节授予**屏幕录制与系统录音**、**辅助功能**两项权限。
- 本机（Windows 10 本地环境，含素材构建开销）3 轮 E2E 评估同样取得 **100.0 / 100**、同步偏差 **0.0 ms**。三平台最新运行状态可随时查看 README 顶部的动态 CI 徽章。

---

## 九、工程模块与实测基准

<p align="center">
  <img src="docs/images/modules-and-quality.png" alt="工程模块地图与实测质量基准" width="100%" />
</p>

### 仓库结构

```text
jianying-nomember-export/
├── SKILL.md                          # Agent 技能入口：跨平台路由 + 完整七步 SOP + 权限/排错
├── README.md                         # 项目说明（本文档）
├── requirements.txt                  # Python 依赖（numpy、Pillow）
├── LICENSE                           # MIT 开源许可证
├── THIRD-PARTY-NOTICES.md            # 第三方组件声明（NAudio MIT）
├── .github/workflows/ci.yml          # Windows / macOS / Ubuntu 三平台 CI 与质量评估工作流
├── evals/
│   └── run_eval.py                   # 100 分制五维任务评估（含多轮 E2E 与门禁）
├── tests/
│   ├── test_platform_io.py           # 解析器与命令构造器单元测试
│   ├── test_switch_resolution.py     # 分辨率切换/回退/恢复/防覆盖测试
│   ├── test_record_audio.py          # 回环音频后端选择与真实超时杀进程测试
│   ├── test_record_preview_cross.py  # 全屏防废片、无 PS 编排与超时清理测试
│   ├── test_e2e_pipeline.py          # 真实 FFmpeg E2E + 互相关音画同步测量
│   └── linux_desktop_smoke.py        # Linux Xvfb+Openbox+Pulse 真实采集冒烟
├── docs/
│   └── images/                       # README 说明配图
├── references/
│   ├── captions-example.json         # 留白字幕配置示例
│   └── pitfalls-and-tuning.md        # DPI 虚拟化、回环错位、ffmpeg 滤镜等深度排错手册
└── scripts/
    ├── platform_io.py                # 跨平台解析器、ffmpeg 输入构造与依赖体检（纯标准库）
    ├── switch_resolution.py          # 跨平台分辨率切换/恢复统一入口（Win 自动委托 .ps1）
    ├── switch_resolution.ps1         # Windows Win32 DEVMODE 分辨率管理
    ├── record_preview_cross.py       # macOS/Linux 单进程阻塞录制编排器（全屏几何校验+进程组清理）
    ├── record_preview.ps1            # Windows 单进程阻塞录屏 + 全屏句柄校验 + DPI 尺寸修正
    ├── record_audio.py               # 跨平台回环录音统一入口（SCK/Pulse/WASAPI 封装）
    ├── macos_sck_audio.swift         # macOS 13+ ScreenCaptureKit 原生系统音频采集器（免虚拟声卡）
    ├── record_loopback.ps1           # 基于 NAudio 的 WASAPI Loopback 录音
    ├── analyze_recording.py          # 测量裁剪框、视频起点与音频健康度（兼容 float32/int16 WAV）
    ├── align_audio.py                # 零块自修复与参考音频锚定对齐
    ├── overlay_and_export.py         # Lanczos 缩放、锐化、跨平台 CJK 字幕胶囊与 H.264/AAC 编码
    ├── ffmpeg_path.py                # 跨平台 ffmpeg / ffprobe 自动定位（含 Homebrew 与 WinGet）
    └── lib/
        ├── NAudio.Core.dll           # NAudio v2.2.1（MIT License）
        └── NAudio.Wasapi.dll         # NAudio WASAPI 支持库（MIT License）
```

### 实测基准参考（真实 Windows 桌面剪映工程）

以下数据来自一次真实 Windows 桌面环境下的端到端剪映导出实测（原片 16:9 横屏，播放器设为「原画」）：

| 指标 | 实测结果 |
| --- | --- |
| 屏幕采样分辨率 | 2560 × 1600 |
| 画面裁剪区域 | `crop=2560:1440:0:80`（精确去除上下灰边与角落鼠标） |
| 输出成片规格 | 1920 × 1080，30 fps，时长 48.000 s |
| 编码参数 | H.264 High（`preset faster`, `crf 16`）约 15.4 Mbps + AAC 立体声 256 kbps |
| 音画对齐校验 | 与源音频 6 个时间窗口互相关均为 **1.0000**（无累积漂移） |
| 音量健康检查 | `mean_volume: -14.3 dB`，`max_volume: -0.5 dB`（无削波、非全零静音） |
| 交付文件大小 | 约 89.7 MB |

> 更深层的踩坑细节（如 `-ss` 快速抽取与连续解码的帧差、文案 PNG 输入流时长必须给到 `end + 0.5` 秒防止残影、NALU level 4.2 宏块上限等）见 [`references/pitfalls-and-tuning.md`](references/pitfalls-and-tuning.md)（其中 DPI/Win32 章节主要针对 Windows）。

---

## 十、常见问题与排错

<details>
<summary><b>1. macOS 录出来的 screen.mp4 全黑，或提示找不到 Capture screen？</b></summary>

这是 macOS 隐私权限保护导致。到「系统设置 → 隐私与安全性 → 屏幕录制与系统录音」勾选运行脚本的终端或宿主 App（如 TRAE），然后**完全退出该 App 再重新打开**（只关窗口不退出进程不会刷新权限）。可在终端执行 `ffmpeg -f avfoundation -list_devices true -i ""`（设备列表输出在 stderr）确认能看到 `Capture screen 0`。
</details>

<details>
<summary><b>2. macOS 原生 SCK 录音失败或报权限错误怎么办？</b></summary>

首先确认「屏幕录制与系统录音」权限已授予并重开宿主 App，以及已安装 Xcode 命令行工具（`xcode-select --install` 提供 `swiftc`）。若仍不想使用 SCK，可装 BlackHole 2ch 并配好「多输出设备」，再显式传 `--backend avfoundation --device "BlackHole 2ch"` 给 `record_audio.py`（或 `record_preview_cross.py --audio-device "BlackHole 2ch"`）。`record_audio.py` 在 SCK 失败时若检测到系统已装 BlackHole 也会自动降级。
</details>

<details>
<summary><b>3. macOS 录制时 Space / Home 按键没有触发播放？</b></summary>

说明「辅助功能（Accessibility）」权限未授予宿主 App，或全屏预览窗口不在焦点。授予辅助功能权限后重开宿主 App；也可以用 `--no-play-key` 关闭脚本自动按键，在录制启动后通过 computer-use 手动点击全屏画面中央播放（脚本 `--pre-play-ms` 预留了 1.5 秒起始时间）。
</details>

<details>
<summary><b>4. Linux 下提示找不到回环源（No PulseAudio monitor source）？</b></summary>

执行 `pactl list short sources` 检查。如果命令不存在，安装 `pulseaudio-utils`（或 PipeWire 发行版的 `pipewire-pulse`）。如果列表为空或没有 `.monitor`，说明用户态声音服务未运行：PipeWire 系统运行 `systemctl --user start pipewire pipewire-pulse wireplumber`，传统 PulseAudio 运行 `pulseaudio --start`。同时确认系统默认输出设备未静音、播放时 `pactl list sink-inputs` 能看到活跃音频流。
</details>

<details>
<summary><b>5. Linux 是 Wayland 会话，录屏或切分辨率失败？</b></summary>

Wayland 出于安全隔离禁止应用直接抓取其他窗口像素。本技能的 `switch_resolution.py` 在 xrandr 不可用时自动回退原生分辨率（不会中断）。录屏方面：可以用系统自带录屏/OBS 生成 `screen.mp4`，并用本技能 `record_audio.py` 同时录 `loopback.wav`（后续测量对齐编码步骤完全复用）；若已配置 PipeWire/portal 节点输入，给 `record_preview_cross.py` 传 `--video-input-override` 即可沿用整套自动编排。窗口几何校验在纯 Wayland 无 `wmctrl` 时建议显式传 `--window-id` 与 `--allow-non-fullscreen`（确认你手动全屏后使用）。
</details>

<details>
<summary><b>6. Linux 上能直接安装剪映专业版吗？</b></summary>

剪映官方没有发布原生 Linux 桌面客户端。本技能的 Linux 采集链路适配所有全屏预览窗口：你可以通过 Wine 运行剪映/CapCut（用 `--app-name` 匹配窗口标题），或将草稿导出预览帧序列后在 Linux 用全屏播放器播放后录制。后段的对齐、裁剪、字幕和编码完全不受影响。
</details>

<details>
<summary><b>7. 录出来的 screen.mp4 只有几十字节或几秒后就停了？</b></summary>

通常是 Shell 命令超时或提前返回，导致子进程被宿主回收。请务必把录制作为**单次阻塞命令**运行，并给 Shell 设置足够长的超时（建议 ≥ 170000 ms，且大于 `VideoSeconds`）。Windows 等脚本打印 `RECORD_DONE`，macOS/Linux 等 `record_preview_cross.py` 打印 `rec_meta.json` 内容后再返回。
</details>

<details>
<summary><b>8. 录出来的视频是剪映主界面/桌面，而不是全屏画面？</b></summary>

请先手动或借助 computer-use 点击播放器右下角的 ⛶ 进入全屏预览后再运行录制脚本（推荐加 `--skip-fullscreen-click`）。脚本找不到铺满屏幕的合格窗口时会直接报错，不会强行录主界面（Windows `record_preview.ps1` 同理）。
</details>

<details>
<summary><b>9. 画面放大两倍、只显示左上部分？（Windows）</b></summary>

这是 200% DPI 缩放导致的虚拟化问题。`record_preview.ps1` 已内置 `SetProcessDpiAwarenessContext(-4)` 和 `SetWindowPos` 尺寸修正；如果手动修改了脚本，请确保保留这两段逻辑。
</details>

<details>
<summary><b>10. 成片没有声音（回环录音全零）？</b></summary>

常见原因：
- 系统默认播放设备被静音、音量为 0，或选错输出设备（例如插了耳机但默认输出仍是显示器）；
- 空格播放没有触发成功（焦点不在全屏预览窗口）；
- macOS SCK 未授权「屏幕录制与系统录音」，或 Linux 的 PulseAudio monitor 源对应的不是正在发声的 sink；
- 全屏预览根本没开始播放。播放期间查看系统音量合成器电平是否跳动，检查 `audio_stdout.log` / `audio_stderr.log` 是否成功输出 `started <ms>` 且无 ffmpeg 报错。
</details>

<details>
<summary><b>11. 画面中间某段和声音对不上？</b></summary>

如果 `audio_health.healthy` 为 false 或中段有静音插入，说明录音器发生了补零静音。使用 `align_audio.py` 的「无参考自修复模式」剔除零块；若手头已有对齐好的成片，可用「参考锚定模式」交叉验证逐段相关系数（需接近 0.99+）。若录音丢失了整段非静音数据无法修复，直接重录一次最稳妥。
</details>

---

## 十一、合规声明与开源许可

- **用途边界**：本工具仅用于帮助用户备份、导出自己的合法原创工程或个人合法拥有使用权的素材。请在使用时遵守剪映平台用户协议与相关法律法规；如需使用会员专属模板、字体、音乐或特效进行商业发布，建议通过官方渠道获取对应授权。本项目不鼓励也不支持绕过版权授权进行商业分发。
- **免责说明**：项目按「现状（AS IS）」提供，不保证适用于未来剪映版本更新后的所有客户端构建。录制过程涉及修改屏幕显示分辨率与模拟按键，请确保录制期间电脑处于接通电源状态并暂不操作鼠标键盘。
- **代码许可**：本仓库技能说明与自研脚本（`scripts/*.py`、`scripts/*.ps1`、`scripts/*.swift`、`SKILL.md` 等）采用 [MIT License](LICENSE) 开源。
- **第三方组件**：`scripts/lib/` 下内置的 `NAudio.Core.dll` 与 `NAudio.Wasapi.dll` 来自开源音频库 [NAudio](https://github.com/naudio/NAudio)（v2.2.1），遵循 MIT 许可证，版权归原作者所有（Copyright © Mark Heath 2023）。详见 [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md)。macOS 原生录音器基于 Apple 系统框架 ScreenCaptureKit / AVFoundation；Linux 回环录音使用系统 PulseAudio/PipeWire-Pulse 接口。
- **配图说明**：README 封面主视觉底图由 AI 生成（保留 AI 生成标识）并叠加文字排版；流程图、原理图、三平台矩阵图与模块图均由代码绘制生成。
