---
name: jianying-nomember-export
description: Export 剪映专业版 timelines without VIP on Windows macOS and Linux by recording fullscreen preview and system loopback audio then encoding with ffmpeg. Use when 剪映导出提示会员/VIP 或 kExportStatusNeedVip on Windows macOS or Linux. Do not use when normal export works.
---

# 剪映免会员导出（全屏预览录制 + 系统回环音频 + 本地编码 · 跨平台版）

剪映工程已剪好但导出被会员拦截（`kExportStatusNeedVip`、导出窗口显示「会员权益」）时，用「全屏预览高清录屏 + 系统音频回环 + 本地 ffmpeg 编码」拿到成片，不修改剪映草稿、不充会员。可顺带做高清放大锐化和「留白文字」字幕。

本技能支持 **Windows / macOS / Linux** 三大桌面平台：Windows 走已实测的 PowerShell + NAudio WASAPI 链路；macOS 与 Linux 走 Python 跨平台编排器（分别使用原生 ScreenCaptureKit / PulseAudio monitor 采集数字回环音频，avfoundation / x11grab 采集屏幕），后续测量、对齐、字幕与编码步骤全平台一致。

## 一、平台路由与适用边界（先读这里）

| 项目 | Windows | macOS | Linux |
| --- | --- | --- | --- |
| 适用客户端 | 剪映专业版 Windows 桌面版（原生官方客户端） | 剪映专业版 Mac 版（原生官方客户端） | 剪映专业版**无官方原生 Linux 客户端**；可用于 Wine 运行的剪映 / CapCut，或任意兼容的全屏预览/播放器窗口（`--app-name` 自定义匹配窗口标题正则） |
| 屏幕采集 | `gdigrab`（`record_preview.ps1`） | `avfoundation`（`Capture screen`） | `x11grab`（X11 桌面）；Wayland 会话用 `--video-input-override` 指定 PipeWire/portal 输入源 |
| 系统音频回环 | NAudio `WASAPI Loopback`（`record_loopback.ps1`） | **ScreenCaptureKit 原生系统音频**（macOS 13+，`macos_sck_audio.swift` 自动编译，**免装 BlackHole**）；备选 AVFoundation 音频设备（如 BlackHole 2ch） | PulseAudio `.monitor` 源（`pactl` 自动选 `<默认sink>.monitor`，兼容 PipeWire-Pulse） |
| 窗口/播放控制 | computer-use 点击 ⛶ + Win32 `EnumWindows` | computer-use / 系统截图点击 ⛶，或 `--click-x/--click-y`；脚本通过 `osascript`（System Events）聚焦、发 `Home`/`Space` | `wmctrl` 发现窗口、`xdotool` 聚焦与发 `Home`/`space` |
| 分辨率切换 | `switch_resolution.py` 自动调 `switch_resolution.ps1`（Win32 DEVMODE） | `switch_resolution.py`（有 `displayplacer` 可切 HiDPI 模式，否则返回原生 Retina 分辨率并 `fallback_used: true`，**退出码 0 不中断**） | `switch_resolution.py`（X11 `xrandr` 切换，不支持的模式或 Wayland 自动回退原生分辨率并返回 `fallback_used: true`） |
| 前置权限/依赖 | PowerShell 5.1+（或 pwsh），默认扬声器未静音 | **必须授权**：屏幕录制与系统录音（Screen & System Audio Recording）+ 辅助功能（Accessibility）；Xcode Command Line Tools（提供 `swiftc`，用于原生 SCK 录音；若缺 swiftc 需 BlackHole） | `ffmpeg`（含 `x11grab`、`pulse`、`libx264`、`aac`）、`pactl`（`pulseaudio-utils` 或 `pipewire-pulse`）、X11 下 `wmctrl`、`xdotool`；用户系统音量未静音 |

通用条件：草稿已在编辑器打开且剪好；本机有 `ffmpeg`（含 `libx264`、`aac`）与 Python 3（`numpy`、`Pillow`，可 `pip install -r <SKILL_DIR>/requirements.txt`）。`scripts/ffmpeg_path.py` 自动定位 ffmpeg（支持 PATH、Homebrew `/opt/homebrew/bin`、WinGet 目录、`FFMPEG_BIN` 环境变量）。画质上限受原始素材制约（不能把低清素材变成原生 4K 拍摄质感）。

## 二、前置环境检查（0 步之前先做一次）

1. 确认剪映确实因会员无法导出（报 `kExportStatusNeedVip` 或弹「会员权益 / 立即开通」），点「取消」关掉导出窗口（不要点开通）。记下成片时长 `D`（例如 48.000s）。
2. 依赖自检（只读不录制）：
   ```bash
   python <SKILL_DIR>/scripts/record_audio.py --validate-only --out /tmp/check.wav
   python <SKILL_DIR>/scripts/switch_resolution.py --validate-only
   ```
3. **macOS 权限与 SCK 录音检查**（重要）：
   - 打开「系统设置 → 隐私与安全性 → **屏幕录制与系统录音**」，勾选运行命令的终端 App（Terminal / iTerm）或宿主 Agent App（如 TRAE）；再到「**辅助功能**」勾选同一宿主 App（用于点击、聚焦与发送空格/Home 键）。改完权限后**重启该终端/宿主 App**。
   - 首次执行 ScreenCaptureKit 录音时若系统弹出「允许录制此电脑的屏幕与音频？」请点允许。
   - 确认有 `swiftc`（`xcode-select --install` 安装命令行工具）。若不想装命令行工具，可 `brew install blackhole-2ch` 并在「音频 MIDI 设置」把扬声器与 BlackHole 2ch 配成「多输出设备」后给录音加 `--backend avfoundation --device "BlackHole 2ch"`。
   - macOS Retina 默认原生像素（如 2560×1440 / 3024×1964）本身已足够清晰，`switch_resolution.py` 自动回退时**不要当成错误中断**，直接用返回的 `actual.width/height`。
4. **Linux 检查**：确认当前会话类型（`echo $XDG_SESSION_TYPE`）。`x11` 下确保安装 `wmctrl xdotool pulseaudio-utils` 且 `pactl list short sources` 有 `.monitor`；若为 `wayland` 且 `xrandr`/`x11grab` 不可用，先用系统录屏/portal 工具或 PipeWire 输入源验证 `--video-input-override`，必要时退回原生屏幕录制。

## 三、标准七步流程（按顺序执行）

### 1. 提升预览画质并设置屏幕分辨率（失败自动退回，绝不中断）

1. 把剪映主窗口最大化，确认预览播放器右下角画质为 **「原画」**（不是「流畅」）。
2. 用统一 Python 包装脚本切分辨率（全平台同一条命令，Windows 自动调用 `.ps1`）：

```bash
python <SKILL_DIR>/scripts/switch_resolution.py --action Set --width 2560 --height 1600
```

- 返回单行 JSON：`actual.width/height` 是切换后真实可用分辨率；`original` 是用户原分辨率（自动持久化，重复 Set 不会覆盖原值）。
- 若返回 `fallback_used: true`（不支持 2560×1600、macOS 原生 Retina 保持原分辨率、Wayland 下 xrandr 不可用等）：**属正常保护行为，不要报错终止任务**，后续录制直接使用 `actual.width` / `actual.height`（或让 `record_preview_cross.py` 自动读取桌面尺寸）。

### 2. 进入全屏预览（先进入全屏，再启动录制）

**铁律：必须先确认已进入铺满屏幕的预览画面，绝不直接录编辑器主界面。**

- **Windows（首选 computer-use + 句柄）**：
  1. 聚焦主窗口按 `Home` 让播放头归零。
  2. `get_app_state(pid=<剪映pid>, windowId=<主窗口hwnd>, disableDiff=true, disableScreenshot=false)` 拿截图与 `coordinate_root_id`，在播放器右下角点 ⛶ 全屏图标（`click` 传归一化坐标，不接受 windowId）。
  3. 用 `EnumWindows` 找到剪映 PID 下**非主窗口**且宽高等于 `actual.width×actual.height` 的 `<fsHwnd>`（进全屏后 `Process.MainWindowHandle` 可能变成全屏窗口句柄，主窗口句柄要以打开草稿时的为准）。
  4. 走下面的 Windows `record_preview.ps1` 录制。

- **macOS**：
  1. 聚焦剪映窗口并按 `Home`（或点播放进度开头）归零。
  2. 用 computer-use 点击播放器右下角 ⛶ 进入全屏（macOS 剪映可能进入 macOS 原生全屏 Space 或窗口内全屏，均可，只要预览铺满显示器屏幕区域）。
  3. 若不用 computer-use，可给 `record_preview_cross.py` 传 `--click-x <⛶屏幕像素x> --click-y <⛶屏幕像素y>`（未加 `--skip-fullscreen-click` 时脚本会点击该坐标进入全屏，然后按 Home + Space）；**更稳妥的做法是先用 computer-use 进入全屏并截屏确认已全屏**，再用录制参数 `--skip-fullscreen-click`（默认即跳过点击）。
  4. 默认 `--app-name` 正则匹配 `剪映|JianyingPro|CapCut|预览|Preview`；若窗口标题不含这些词（例如自定义工作区名），用 `--app-name "<窗口标题关键词>"` 指定。

- **Linux**：
  - Wine 剪映 / CapCut：确认窗口标题后用 `--app-name "Wine|JianyingPro|<窗口标题>"`（`wmctrl -lG` 先查看真实窗口标题），用 computer-use 或传 `--click-x/--click-y` 点击 ⛶ 全屏，或显式传 `--window-id <0x...>`。
  - 通用播放器/预览窗口：同样指定 `--app-name` 与 `--window-id`。
  - 脚本默认强校验窗口几何（宽 ≥ 屏幕 95%、高 ≥ 屏幕 92%、左上角接近 0,0），不匹配会直接报错中止、绝不录主界面废片（仅在用户明确要求时才用 `--allow-non-fullscreen`）。

### 3. 录制屏幕与系统回环音频（单次阻塞执行，给足超时）

**Windows**（首选已开好全屏预览，传 `<fsHwnd>`）：

```powershell
pwsh -NoProfile -ExecutionPolicy Bypass -File <SKILL_DIR>/scripts/record_preview.ps1 `
  -WorkDir "<录屏目录，如 D:\rec_work 或 $HOME/rec_work>" -Width <actual.width> -Height <actual.height> `
  -VideoSeconds 70 -AudioSeconds 75 -PrePlayMs 1500 `
  -SkipFullscreenClick -PreviewHwnd <fsHwnd>
```

**macOS / Linux**（统一跨平台 Python 编排器）：

```bash
python <SKILL_DIR>/scripts/record_preview_cross.py \
  --work-dir "$HOME/rec_work" \
  --video-seconds 70 --audio-seconds 75 --pre-play-ms 1500 \
  --app-name "剪映|JianyingPro|CapCut|预览|Preview" \
  --skip-fullscreen-click
# 若窗口不在 wmctrl/osascript 默认正则中或 Wayland 特殊输入：
#   加 --window-id <窗口ID>、--click-x/--click-y（未全屏时先点 ⛶）、--video-input-override "-f pipewire ..."
# 若 macOS 走 BlackHole 备选录音：加 --audio-device "BlackHole 2ch"（record_preview_cross 会透传给 record_audio.py 的 device 参数；BlackHole 走 avfoundation 后端请在 record_audio.py 指定或直接用下方说明）
```

> 若 macOS 需要用 BlackHole 设备录音（而非 SCK）：`record_preview_cross.py --audio-device` 透传设备名给 `record_audio.py`（传非数字名称时自动走 AVFoundation BlackHole 匹配分支）。

- **超时要求**：Shell 调用超时 ≥ `max(VideoSeconds, AudioSeconds) + 60` 秒（建议 ≥ 170000 ms）。**所有子进程必须在这一个阻塞命令里活到自然结束**，否则 Shell 结束回收子进程会导致 `screen.mp4` 只有几十字节。
- **录制期间提醒用户不要移动鼠标、不要切换窗口**；脚本会把鼠标移到左上角 `(2,2)/(3,3)`，人为移动仍会入镜。
- 脚本监督 `record_audio.py` 输出 `started <unix_ms>` 后再启动 ffmpeg 录屏，自动发送 `Home` 归零与空格开始播放，最后写出 `screen.mp4`、`loopback.wav` 和 `rec_meta.json`。任一文件过小或超时未退出会自动清理整个子进程组并报错（不静默交付废片）。
- 录完先抽帧检查：首帧是片头、播放中无弹窗遮挡、鼠标不在画面中央；有遮挡或录进主界面立即重录。

### 4. 测量裁剪框、起止对齐点并检查音频（全平台统一）

```bash
python <SKILL_DIR>/scripts/analyze_recording.py --video <rec_work>/screen.mp4 --audio <rec_work>/loopback.wav --out-dir <rec_work>/measure --probe-from 1.0
```

取输出 JSON 中的：
- `video_bbox_whx_y`（`[w,h,x,y]`）或 `crop_filter`（`crop=w:h:x:y`；`overlay_and_export.py` 两种写法都兼容）；
- `video_play_start`（建议的视频 `--video-ss`）；
- `audio.music_onset`（建议的音频 `--audio-ss`）。

检查 `audio_health.healthy`（已兼容 WASAPI/SCK/Pulse 的 float32 与 int16 WAV）：
- 为 `true`：直接用 `loopback.wav`，传 `--video-ss <video_play_start> --audio-ss <music_onset>`，音画分别按各自内容起点对齐（实测同步误差 ±50ms 内）。
- 为 `false`，或后期检查发现局部对不上（录音器补零静音插入导致错位）：用 `align_audio.py` 修复后统一 `--audio-ss 0`：

  **A. 无参考自修复（默认）**：
  ```bash
  python <SKILL_DIR>/scripts/align_audio.py --clean <rec_work>/loopback.wav --duration <D> --out <rec_work>/aligned.wav
  ```
  合成时用 `--audio aligned.wav --audio-ss 0`。自检打印的 `remaining_zero_gaps_ge50ms` 应为 0。

  **B. 有同时间轴参考音频（如上一次导出的成片）**：
  ```bash
  python <SKILL_DIR>/scripts/align_audio.py --clean <rec_work>/loopback.wav --ref <参考音频或mp4> --duration <D> --out <rec_work>/aligned.wav
  ```
  逐段相关系数接近 0.99+ 才算对齐合格。

> **暗画面裁剪框核对（重要）**：亮度统计在大量夜空/暗调场景可能误框出非 16:9 的小框。编码前务必从 `screen.mp4` 用 `-ss <video_play_start>` 抽一张帧肉眼核对裁剪框是否正好框住有效画面（常见标准 16:10 屏幕 16:9 内容裁剪如 `2560:1440:0:80`）。字幕 `--auto-place` 依赖正确裁剪框，框错会连带字幕位置偏。

若录制回环全零/音量极低，说明系统声音没有走到被采集的回环端点：检查系统输出设备是否选对、是否静音、播放是否真的在进行（SCK 下确认屏幕录制与系统录音权限已给当前宿主 App）。

### 5. 设计并验证「留白文字」（可选，全平台通用）

1. 从连续解码帧序列生成时间轴总览图（`ffmpeg -ss <video_ss> -t D -i screen.mp4 -vf "crop=...,fps=2,scale=240:-1" tl_%03d.png`），标注原片文字/UI 位置。
2. 写 `captions.json`（字段见 `references/captions-example.json`）：`start/end` 用成片秒数，`yc` 为胶囊中心纵坐标，`dark: true` 用于深色背景。不遮原片文字与「上滑继续」图标；海报本身很满时不加字。位置不确定可留空 `yc` 加 `--auto-place`。
3. 字体自动选择三平台中文黑体（Windows 微软雅黑/黑体，macOS 苹方/华文黑体，Linux Noto Sans CJK/文泉驿）；若 Linux 提示缺字体，`sudo apt install fonts-noto-cjk` 或显式传 `--font /path/to/CJK.ttf`。
4. 正式编码前先把胶囊 PNG 合成到 2–3 个时间点静态抽帧核对无遮挡，再跑全量编码。

### 6. 本地合成导出（全平台统一命令）

**横屏 16:9 示例**（注意 `--out-w` / `--out-h` 默认是竖屏 `1080×2274`，横屏务必显式传 `--out-w 1920 --out-h 1080`）：

```bash
python <SKILL_DIR>/scripts/overlay_and_export.py \
  --video <rec_work>/screen.mp4 --video-ss <video_play_start> \
  --audio <rec_work>/loopback.wav --audio-ss <music_onset> \
  --duration <D> --crop <cw:ch:cx:cy 或 ana 的 crop_filter> \
  --out-w 1920 --out-h 1080 \
  --out "<输出目录>/成片-高清版.mp4"
```

- 默认 `-preset faster -crf 16` + AAC 256k（实测与 `medium` 画质差异极小、编码快约三分之一）；追求极限压缩率加 `--preset medium`。
- 若用了 `aligned.wav`，改为 `--audio <rec_work>/aligned.wav --audio-ss 0`。
- `--captions` 支持 `--font` 与 `--tag-font` 显式指定字体文件。

验收清单（缺一不可）：
- `ffprobe`（或 `ffmpeg -i`）确认分辨率、`30 fps`、时长 ≈ `D`、有 AAC 音轨。
- `volumedetect`（`ffmpeg -i <out.mp4> -af volumedetect -vn -f null -`）确认 `mean_volume` 在 -25 ~ -10dB 左右、无全零静音或削波（`max_volume < 0dB`）。
- 从**成品文件**抽帧（不是源录屏抽帧）检查：文案在各自时间窗内正常出现、无遮挡、无黑帧、首尾内容正确。

### 7. 收尾恢复（全平台同一条命令）

```bash
python <SKILL_DIR>/scripts/switch_resolution.py --action Restore
```

再退出剪映全屏预览（聚焦全屏预览后按 `Esc`；macOS 也可按 `Ctrl+Cmd+F` 或 `Esc`）。向用户说明成片路径、分辨率/码率/大小、加了哪些留白文字、未走剪映会员通道；征得同意后再清理临时录屏目录。

## 四、跨平台常见排错速查

- **macOS 录出来全黑 / avfoundation 找不到屏幕或 SCK 报错权限**：90% 是「屏幕录制与系统录音」权限未授给当前运行的终端/宿主 App。勾选后**必须完全退出并重开宿主 App**。用 `ffmpeg -f avfoundation -list_devices true -i ""`（输出在 stderr）确认能看到 `[N] Capture screen 0`。
- **macOS 键盘点击无反应（Space/Home 无效）**：辅助功能（Accessibility）权限未开启；或全屏窗口不在前台。先用 computer-use 点一下全屏预览画面中央确保聚焦，再执行录制（可传 `--no-play-key` 关闭脚本自动按键，改为录制启动后由 computer-use 手动点播放）。
- **Linux 找不到回环源**：执行 `pactl list short sources`；若没有 `.monitor`，说明 PulseAudio/PipeWire-Pulse 服务未在运行，启动用户级服务（如 `systemctl --user start pipewire-pulse` 或 `pulseaudio --start`）并确认默认输出未静音。
- **Linux Wayland 会话 xrandr/x11grab 失败**：分辨率切换会自动回退（不中断）；录屏若报错，改用 GNOME/KDE 自带录屏或 OBS 录屏生成 `screen.mp4`，音频用 `record_audio.py` 单独录 `loopback.wav`（注意保证两者起始时间尽量接近），后续步骤 4–7 完全相同。或给 `record_preview_cross.py` 传 `--video-input-override`（如 PipeWire 设备参数）。
- **Linux 上没有剪映**：本技能的采集、对齐、字幕、编码链路是通用的，不绑定剪映私有接口——只要有一个能把时间线全屏播放出来的窗口（Wine/CapCut/播放器预览渲染帧），就能用 `--app-name` 完成同等质量导出。

更多 Windows DPI 虚拟化细节、回环错位成因与 ffmpeg 滤镜参数坑见 `references/pitfalls-and-tuning.md`。
