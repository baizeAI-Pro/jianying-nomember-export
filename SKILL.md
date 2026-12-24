---
name: jianying-nomember-export
description: Export 剪映专业版 timelines without VIP by recording fullscreen preview and loopback audio then encoding with ffmpeg. Use when 剪映导出提示会员/VIP 或 kExportStatusNeedVip. Do not use when normal export works.
---

# 剪映免会员导出（全屏预览录制 + 本地编码）

剪映工程已剪好但导出被会员拦截（`kExportStatusNeedVip`、导出窗口显示「会员权益」）时，用「全屏预览高清录屏 + 系统音频回环 + 本地 ffmpeg 编码」拿到成片，不修改剪映草稿、不充会员。可顺带做高清放大锐化和「留白文字」字幕。

## 适用条件与边界

- Windows + 剪映专业版桌面版，工程已打开在编辑器且时间线剪好。
- 本机有 `ffmpeg`（含 libx264/aac）与 Python 3（带 `numpy`、`Pillow`）。脚本内置 `scripts/ffmpeg_path.py` 自动定位顺序：`--ffmpeg` 参数 > `FFMPEG_BIN` 环境变量 > `PATH` > WinGet 默认安装目录，通常无需手动传路径。
- 画质上限受原始素材制约：本流程解决的是「预览/录屏不够清晰、字糊」的问题（更高采样像素 + 原画画质 + 轻度锐化 + 高码率），不能把 300×632 的素材变成原生 4K 拍摄质感。

## 依赖说明

- 音频用 `scripts/record_loopback.ps1`（已内置 `scripts/lib/NAudio.Core.dll`、`NAudio.Wasapi.dll`，NAudio 为 MIT 许可）。
- 若只需要成片、不需要字幕，跳过第 5 步的 `--captions` 即可（仍建议保留视频放大锐化参数）。

## 标准流程（务必按顺序执行）

### 0. 前置检查

先确认剪映确实因会员无法导出（避免白做）：导出若报 `kExportStatusNeedVip` 或弹出「会员权益 / 立即开通」窗口，点「取消」关掉导出窗口（不要点开通），转本流程。记下成片时长 `D`（例如 56.933s）。

### 1. 提升预览画质并提高屏幕分辨率（失败自动退回原生分辨率）

1. 把剪映主窗口最大化，确认预览播放器右下角画质为 **「原画」**（不是「流畅」；可点击该按钮在菜单中选「原画画质」）。
2. 用内置脚本切分辨率（**不要手写 C# DEVMODE 结构体**，手写字段偏移极易错位报 `DISP_CHANGE_BADMODE`）：

```powershell
pwsh -NoProfile -ExecutionPolicy Bypass -File <SKILL_DIR>/scripts/switch_resolution.ps1 -Action Set -Width 2560 -Height 1600
```

- 返回 JSON 里的 `actual.width/height` 是**切换后真实物理分辨率**，`original` 是用户原分辨率（脚本自动把原分辨率存到 `%TEMP%\jianying_nomember_orig_display.json`，重复切换不会覆盖）。
- 若显卡/显示器不支持 `2560×1600`：脚本会**自动退回原生/原始分辨率**并返回 `fallback_used: true`（仍返回退出码 0），**不要报错终止任务**，直接用 `actual.width` 和 `actual.height` 继续下面的流程即可。
- 退回原生分辨率后的注意事项：第 3 步给 `record_preview.ps1` 传 `-Width <actual.width> -Height <actual.height>`（脚本内部也会再自动核对一次实际物理分辨率，不符会自动纠正）；第 2 步用 computer-use 按当时真实截图找 ⛶（computer-use 返回的是实际屏幕截图，不受分辨率影响）；第 4 步 `analyze_recording.py` 会自动测量实际的裁剪框和起点，**不需要手算任何坐标**。

3. 播放头归零：聚焦主窗口后按 `Home`（剪映主窗口时间线响应 `Home`）。

### 2. 进入全屏预览（首选 computer-use，不推荐盲点坐标）

**首选路径（实测最稳）**：用 computer-use 点击 ⛶ 进入全屏，再把全屏窗口句柄传给脚本：

1. `get_app_state(pid=<剪映pid>, windowId=<主窗口hwnd>, disableDiff=true, disableScreenshot=false)` 拿截图与 `coordinate_root_id`。
2. 在截图上找播放器右下角「⛶ 全屏」图标（原画按钮右边第 3 个图标），换算归一化坐标（`像素x/图宽*1000`、`像素y/图高*1000`）。
3. 调 `click(pid=<pid>, element_id="<coordinate_root_id>", x=<归一化x>, y=<归一化y>, coordinate_space={width:1000,height:1000})`（**click 不接受 windowId 参数**）。
4. 用 `EnumWindows` 找到剪映 PID 下**非主窗口**的铺满全屏（宽高等于 `actual.width`/`actual.height`）窗口句柄 `<fsHwnd>`（主窗口句柄要以打开草稿时的为准：进全屏后 `Process.MainWindowHandle` 会变成全屏窗口句柄）。

**备选路径（不推荐，仅无 computer-use 时）**：用 `ffmpeg -f gdigrab` 截真实像素图量 ⛶ 物理坐标传给 `-ClickX -ClickY`（不要传未设 DPI 感知 PowerShell 的坐标，也不要把像素坐标直接当 computer-use 归一化坐标用）。

### 3. 录制屏幕与回环音频（单次阻塞执行）

首选（已开好全屏预览时）：

```powershell
pwsh -NoProfile -ExecutionPolicy Bypass -File <SKILL_DIR>/scripts/record_preview.ps1 `
  -WorkDir "D:\rec_work" -Width <actual.width> -Height <actual.height> `
  -VideoSeconds 70 -AudioSeconds 75 -PrePlayMs 1500 `
  -SkipFullscreenClick -PreviewHwnd <fsHwnd>
```

- **找不到全屏预览窗口时脚本会直接报错中止**，绝不会录出主界面或桌面界面废片。
- Shell 调用超时给 ≥170000ms：**所有子进程必须在这一个阻塞命令里活到自然结束**，否则 Shell 结束时子进程被回收，导致 `screen.mp4` 只有几十字节。
- **录制期间提醒用户不要移动鼠标、不要切换窗口**；鼠标虽已被脚本移到 `(2,2)`，人为移动仍会入镜。
- 脚本自动修复 200% DPI 下全屏窗口物理尺寸翻倍（5120×3200）的坑（用 `SetWindowPos` 改回 `Width×Height`）。
- 录完先抽帧检查：首帧应是片头、播放中无遮挡、鼠标不在画面中；有弹窗/鼠标遮挡/录制中断就立即重录。

### 4. 测量裁剪框、起止对齐点并准备音频

```powershell
python <SKILL_DIR>/scripts/analyze_recording.py --video D:\rec_work\screen.mp4 --audio D:\rec_work\loopback.wav --out-dir D:\rec_work\measure --probe-from 1.0
```

根据输出 JSON 取 `crop_filter`、`video_play_start`（建议的视频 `-ss`）、`audio.music_onset`（建议的音频 `-ss`）。

检查 `audio_health.healthy`（健康检查 + 起点对齐，绝大多数情况够用）：
- 为 `true`：直接 `--video-ss <video_play_start> --audio-ss <music_onset>`（两者分别取画面与声音各自的内容起点，声画自然对齐，无需 `align_audio.py`，实测同步误差在 ±50ms 内）。
- 为 `false`，或后期检查发现局部对不上（录制中发生了补零静音插入导致错位）：用 `align_audio.py` 修复后统一配 `--audio-ss 0`。`--ref` **现在可选**，按有没有参考音频二选一：

  **A. 没有参考音频（默认走这条，全新项目直接用）——无参考自修复模式**：
  ```powershell
  python <SKILL_DIR>/scripts/align_audio.py --clean D:\rec_work\loopback.wav --duration <成片时长D> --out D:\rec_work\aligned.wav
  ```
  原理：录音器补进去的静音是精确数字零，脚本自动定位音乐起点 `clean_start`、剔除夹在活跃音乐中间的零块并做源对源交叉淡化拼接，输出 t=0 即音乐起点（合成时用 `--audio-ss 0`；如想手动指定录音起点可加 `--clean-start <秒>`）。脚本末尾自检会打印剔除的零块数量/总时长与 `remaining_zero_gaps_ge50ms`（应为 0）。若打印剔除块数为 0 但你确信音乐中途有错位，说明该错位不是零块引起的，改用方案 B 或重录。

  **B. 手头有同时间轴参考音频（例如上一次录好的成片 mp4）——参考锚定模式（可交叉验证）**：
  ```powershell
  python <SKILL_DIR>/scripts/align_audio.py --clean D:\rec_work\loopback.wav --ref <参考音频路径> --duration <成片时长D> --out D:\rec_work\aligned.wav
  ```
  脚本会打印与参考音频逐 4 秒的相关系数，**全部接近 0.99+ 才算对齐合格**。若某段相关系数很低，参考音频本身与目标时间轴不一致，换参考音频或改用方案 A。

  注意：无参考自修复只能「把多插进来的静音删掉」，无法把录音器**完全丢掉没录到的音频段**凭空变出来；如果删完零块后时长不够或中段听感跳跃，直接重录一次最稳妥。

若录制时回环全零（成片会没声），说明播放根本没启动（常见原因：点击坐标因 DPI 虚拟化点偏、焦点在别的窗口）：检查 `fg`、设好 DPI 感知、播放后用时间码截图确认时间码在走再录。

### 5. 设计并验证「留白文字」（可选）

1. 从**连续解码**的帧序列（`ffmpeg -ss <video_ss> -t D -i screen.mp4 -vf "crop=...,fps=2,scale=240:-1" tl_%03d.png`）生成时间轴总览图，标注每个时刻原片文字/UI 的位置（注意 `-ss` 单帧抽取在快速滚动处可能与连续播放差几帧，**以连续解码为准**）。
2. 写 `captions.json`（字段见 `references/captions-example.json`）：`start/end` 用成片秒数，`yc` 是胶囊中心纵坐标（0 到输出高度），`dark: true` 用于深色夜空背景。
   - 原则：不遮原片数据文字、不遮「上滑继续」图标；海报/标题本身很满的页面不加字。
   - 不确定位置时留空 `yc` 并加 `--auto-place`，脚本按梯度密度自动挑最干净的横带（默认候选带在脚本里，可通过 `ranges` 覆盖）。
3. 正式编码前，先把 PNG 胶囊合成到 2–3 个时间点抽帧上做静态预览核对位置；确认无遮挡再跑全量编码。

### 6. 合成导出（本地编码，不经剪映导出）

```powershell
python <SKILL_DIR>/scripts/overlay_and_export.py `
  --video D:\rec_work\screen.mp4 --video-ss <video_play_start> `
  --audio D:\rec_work\aligned.wav --audio-ss 0 `
  --duration <D> --crop "<cw:ch:cx:cy>" --out "D:\out\成片-高清版.mp4" `
  --captions D:\rec_work\captions.json
```

- 默认编码参数已优化为 `-preset faster -crf 16`（自检实测 21s 片段端到端比 `medium` 快约 24%、纯编码快约三分之一，SSIM 0.993 画质差异肉眼不可见）。追求极限压缩率可加 `--preset medium`。
- 若没用 `aligned.wav` 而是音频健康直用 `loopback.wav`，把 `--audio` 换成 `loopback.wav` 且 `--audio-ss` 填 `<music_onset>`。

验收清单：
- `ffprobe` 确认分辨率、30fps、时长≈`D`、有 AAC 音轨。
- `volumedetect` 确认 `mean_volume` 在 -20 ~ -12dB 左右、无 `max_volume = 0`（全零）或削波。
- 从**成品文件**抽帧（不是源录屏抽帧）检查：每条文案在其时间窗内正常出现、淡入淡出正常、无黑帧、首尾内容正确。

### 7. 收尾

- 恢复屏幕原始分辨率：运行 `pwsh -NoProfile -ExecutionPolicy Bypass -File <SKILL_DIR>/scripts/switch_resolution.ps1 -Action Restore`（自动读回第 1 步保存的原分辨率）。退出剪映全屏预览（聚焦剪映后按 `Esc`）。
- 向用户说明：成片路径、分辨率/码率/大小、加了哪些留白文字、导出方式未走剪映会员通道；询问后再清理临时录屏目录。

## 深入排错

更多实测参数、DPI 虚拟化细节、回环错位成因和 ffmpeg 滤镜参数坑见 `references/pitfalls-and-tuning.md`。
