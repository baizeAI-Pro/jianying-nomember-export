# 踩坑实录与参数调优（实测环境：Windows 11、剪映专业版、200% DPI、2560×1600 物理屏）

本文记录的都是实际发生并解决过的问题，遇到相似现象可直接对照。

## 1. 导出被会员拦截的现象

- 4K 导出返回 `kExportStatusNeedVip: be find, is not vip`。
- 降到 1080P 重试返回 `export_cancelled`（progress 极小），导出窗口卡在「会员权益：4项」「限时…立即开通」。
- 同一 `requestId` 重试会返回缓存的失败结果；换 `requestId` 可能报 `HTTP 409 export_in_progress`（导出窗口未关闭）。用 computer-use 点击「取消」关闭导出窗口后再改录屏方案。

## 2. DPI 相关的三个连环坑

1. **截图被放大 2 倍**：Windows 200% 缩放（DPI=192）下，未设置 DPI 感知的 PowerShell 里 `GetWindowRect` 返回逻辑坐标（1279×768），`CopyFromScreen` 按虚拟化逻辑区域抓取，再画到 2560×1600 位图上 → 看起来像剪映把视频放大裁切了，实际是截图假象。
   - 解决：所有 Win32 坐标/点击脚本开头调用 `SetProcessDpiAwarenessContext(-4)`；验证截图用 `ffmpeg -f gdigrab -video_size <物理宽>x<物理高>`（gdigrab 抓真实像素）。
2. **点击坐标被放大 2 倍**：未设 DPI 感知时 `SetCursorPos(1285,470)` 落到物理 `(2570,940)`，点在右侧面板而非播放器，Space 没触发播放 → 录到全零静音。
   - 检测：回环录音全零、时间码区域前后两帧差为 0。加 DPI 感知，或纯键盘 `Focus → Home → Space`。
3. **剪映全屏窗口物理尺寸翻倍**：200% 缩放下进全屏预览，窗口物理 rect 变成 `5120×3200`，内容按高度 fit 后在 2560×1600 屏幕上只显示放大后的局部。
   - 解决：`SetWindowPos(fsHwnd, NULL, 0, 0, 2560, 1600, 0x0040)` 改回物理尺寸后，画面立即恢复正常居中满高显示（实测 760×1600 视频区，x=900..1659）。

## 3. 子进程被回收与前台焦点

- Shell 工具调用一结束，后台 `Start-Process` 的子进程会被回收（`screen.mp4` 只有 48 字节、`audio.wav` 只有 1.3s）。
  - 解决：把「启动音频 + 启动 ffmpeg + 按 Space + `WaitForExit`」写在同一个 PowerShell 脚本里，用一条 `Shell` 调用阻塞等待（超时 ≥170s）。
- 不要让焦点在录制中途切到聊天窗口（如 Trae CN）：全屏预览**失焦自动退出**。点击全屏、改窗口尺寸、聚焦、发 Space 都放在同一个脚本里连续做完；鼠标移到 `(2,2)`。
- `SetForegroundWindow` 失败时用 Alt 键技巧：`keybd_event(0x12,0,0)` → `SetForegroundWindow(h)` → `keybd_event(0x12,0,2)`。

## 4. 回环音频的坑（重点）

1. **补静音破坏字节对齐**：
   - 现象：WAV 文件 data 字节数不是 8 的倍数（如 `28,837,434`），ffmpeg 报 `Invalid PCM packet, data has size 2 but at least a size of 8`；解码后有 2 万多个 NaN 和 `3.4e38` 级别的值，AAC 编码报 `Input contains (near) NaN/+-Inf`。
   - 原因：按墙钟补静音时直接写入 `deficit` 字节，而 `deficit` 不是帧字节数（双声道 float32 = 8 字节）的整数倍，导致后续所有字节错位。
   - 修复：`pad = deficit - (deficit % frameSize)`，只补整帧倍数。本 skill 的 `record_loopback.ps1` 已内置修复。
2. **局部插入静音导致的偏移跳变**：
   - 现象：录音开头几段与参考音频相关性只有 0.3–0.4，但 14 秒以后相关系数 0.999（说明时钟无漂移，是开头有插入/丢包段）。
   - 解决：不要用一个固定 `-ss` 硬对齐，用 `align_audio.py` 逐段测偏移、按连续区间拼接并对边界做交叉淡化。
3. **用外部缓存 BGM 替代**（可选思路）：剪映下载的配乐缓存一般在 `%LOCALAPPDATA%\JianyingPro\User Data\Cache\music\*.mp3`（扩展名可能是 mp3 实际是 AAC 编码容器）。拿到后可用互相关与参考音轨核对是否为本片 BGM（相关系数 >0.9 才是同一首；本次实测该目录里那个文件相关系数仅 0.13，不是本片配乐，**一定要验证再使用**）。

## 5. 播放起点与声画对齐经验值

- 按 Space 后音乐开始约延迟 `0.13–0.3s`，时间线总时长如 `56.933s`。
- 用 `silencedetect=noise=-45dB:d=0.4` 取回环音频第一段 `silence_end` 作为音乐起点 `T_music`；视频播放起点用缩略帧逐帧差分找第一个明显变化帧 `T_video`。
- 若用 `align_audio.py` 参照旧片音频对齐，等价于把成片音频的 t=0 对齐到参考音轨的 t=0，配合视频 `-ss` 取 `T_video` 即可把声画误差控制在几十毫秒内。
- 检验方法：在成片 t=0.5s 处抽帧应仍是片头页（花字标题未消失/刚出现），结尾帧为片尾海报。

## 6. ffmpeg 编码/叠加的坑

1. **PNG 叠加流时长陷阱**：若文案在 `[3.7, 6.6]` 显示，而输入 PNG 只 `-t 3.9`（文案长度+1），输入流在 3.9 秒就结束，`overlay` 进入 `eof_action` 重复最后一帧（此时淡入还没完成），成片只剩残影。
   - 规则：每个文案输入 `-t` 必须给到 `end + 0.5`（配合 `fade=t=in:st=start` / `fade=t=out:st=end-0.35:alpha=1` 与 `enable='between(t,start,end)'`）。
2. **H.264 level 限制**：1080×2274 宏块尺寸为 68×143 = 9724 MB/帧，超出 level 4.2 的 8704 上限 → 报 `frame MB size > level limit`。用 `-level 5.0`（或不显式指定 level）。
3. **`-vsync` 已被新版 ffmpeg 移除**：用 `-fps_mode passthrough`。
4. **清晰度参数经验值**：视频裁剪后用 `scale=1080:2274:flags=lanczos+accurate_rnd+full_chroma_int`，轻度锐化 `unsharp=5:5:0.75:5:5:0.0`（文字边缘更利落且不易出白边），编码 `libx264 -preset medium -crf 16 -profile:v high -level 5.0 -g 60`、音频 `aac -b:a 256k -ar 48000`。成片码率约 11.6Mbps（83MB / 57s），比默认高压缩录屏清楚得多。
5. 若音频写入 16-bit WAV 前有峰值 >1（回环 float 样本可能超幅），按峰值归一化到 `0.87`（约 -1.2dBFS）再写盘，避免 AAC 削波。

## 7. AI 超分（Real-ESRGAN）为什么没用在成片上

实测 Real-ESRGAN ncnn-vulkan 对 `760×1600` 单帧（realesr-animevideov3-x2）约 1.57 秒/帧，1710 帧要约 45 分钟，太慢，本次未用于成片；若用户愿意等且机器有较好 GPU，可作为可选后处理（建议只对裁剪后的低清区域或离线素材做）。

## 8. 交付前回归实测新增经验（来自 skill 打包验证阶段）

- **不要用坐标盲点 ⛶**：右侧面板宽度变化会让 ⛶ 的物理位置偏移（实测出现过 (1763,625) 与 (2130,687) 的差异）。一旦点偏到右侧属性输入框，焦点进入文本框后，后续按的 Space 会被输入框吃掉，导致播放根本不启动（录到静态界面，视频只有几 MB）。用 computer-use 按归一化坐标点击可稳定进入全屏（click 参数只传 `pid, element_id, x, y, coordinate_space`，**不要传 windowId**）。
- **`Process.MainWindowHandle` 会变化**：进入全屏预览后它指向全屏预览窗口句柄，不能再拿它当主窗口句柄。显式传 `-PreviewHwnd` 后脚本不会再聚焦主窗口。
- **fail-fast 优于硬录**：找不到独立全屏预览窗口时 `record_preview.ps1` 直接抛错退出，避免白录 70 秒主界面。
- **健康音频无需 align_audio**：当 `audio_health.healthy=true`（无字节错位）时，`--video-ss video_play_start --audio-ss music_onset` 直接对齐即可；`align_audio.py` 主要用来修「补静音造成的局部错位」或与参考音轨强制对齐。
- **沙箱/工具宿主会回收子进程**：在 Shell 里 `Start-Process` 直接启动剪映，Shell 结束时剪映会被一起杀掉；若需代为启动剪映，用 `explorer.exe "<剪映exe路径>"` 脱离进程树，并在下一个命令里确认进程还在。另外剪映主程序在 `%LOCALAPPDATA%\JianyingPro\Apps\<版本号>\JianyingPro.exe`（`Apps\JianyingPro.exe` 转发器直接带路径参数可能起不来）。

## 8b. 第二轮加固（分辨率自动退回 + 无参考音频自修复 + 编码提速）

- **切分辨率统一走 `switch_resolution.ps1`**：直接用 220 字节原始缓冲区承接 `EnumDisplaySettings` 枚举出的驱动原生 DEVMODE 并原样提交 `ChangeDisplaySettings`。之前手写 C# `DEVMODE` 结构体多一个 `ushort` 字段就会导致 `sizeof` 变 224（正常 220）并报 `-2`（DISP_CHANGE_BADMODE）。
- **退回原生分辨率闭环**：`switch_resolution.ps1 -Action Set -Width 2560 -Height 1600` 若失败会自动切回原分辨率并返回 `fallback_used: true, actual: {width,height}`。后续只需把 `actual.width/height` 传给 `record_preview.ps1 -Width -Height`（脚本内部还会用 `GetSystemMetrics` 再核对一次物理分辨率自动纠正），裁剪框交给 `analyze_recording.py` 从实际录屏里量，`overlay_and_export.py` 的 `auto_place_yc` 候选区间是在 1080×2274 **输出坐标系**里的，因此也不受源录屏分辨率变化影响。唯一受影响的是原生屏幕越矮，竖屏区域被放大到 2274 高的放大倍率越大，清晰度会比 2560×1600 方案略低。
- **无参考音频自修复原理与边界**：本 Skill 自带 `record_loopback.ps1` 插入的补零块是精确 float32 `0.0`，而真实音乐信号几乎不会出现连续 20ms 的精确零。因此 `align_audio.py`（不传 `--ref`）用阈值 `1e-7` 找零块、以两侧 0.8s 内 RMS > 0.008 判定「夹在活跃音乐中」，精准区分「注入静音」与「片头/片尾自然静音」。局限：它只能删除多插的零静音；若录音器某段缓冲直接丢弃没写盘（非零丢失），自修复无法补回缺失内容，需重录。

- **无参考自修复实测精度**：合成注入 2.35s 前置零静音 + 370/640/420ms 三段插入零块，不传给参考音轨，输出与原始参考轨 9 个测点最大同步误差 **2.0ms**、相关系数 **1.0000**。另在一段 `healthy=true` 的真实回环录音里查出并剔除了一个此前未察觉的 70.9ms 隐藏零块插入——因此 `healthy=true` 只说明「字节无错位/无 NaN」，不代表没有补零时间偏移，发现声画局部对不上时直接跑自修复即可。
- **编码提速实测**：`faster` 对比 `medium`（CRF 16 不变），12s 短片（含字幕渲染固定开销）15.9s→11.9s（快 25%），21s 片段 18.0s→13.7s（快 24%），SSIM=0.9928。正式 57s 成片纯编码部分提速比例会更高一些，但不要对外宣称「快一倍」。

## 9. 本次成功案例的实测参数（可直接作为参考基准）

- 屏幕：2560×1600@60 物理分辨率；剪映预览画质：原画；进入全屏后窗口 rect 用 SetWindowPos 改为 `2560×1600`。
- 视频区：`crop=760:1600:900:0`（宽高比 0.475，与源 300:632 一致）。
- 视频 `-ss 2.14`，音频起点 `music_onset`（本次首次录音为 `2.638`，差约 0.498s，与上一次成功录屏的偏移差 0.4887s 一致）。
- 文字胶囊位置（1080×2274 下 yc）：210/235 顶部天空用于多数段落；夜游/花车段也适合顶部天空（原片文字在其下方）；加冕段（夜空）放在 yc≈1750 避开进度条。
