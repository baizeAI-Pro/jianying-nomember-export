<p align="center">
  <img src="docs/images/hero-banner.png" alt="剪映免会员导出 Jianying No-Member Export" width="100%" />
</p>

<p align="center">
  <img src="https://img.shields.io/badge/license-MIT-blue.svg" alt="License MIT" />
  <img src="https://img.shields.io/badge/platform-Windows%2010%20%2F%2011-0078d7.svg" alt="Platform Windows" />
  <img src="https://img.shields.io/badge/python-3.9%2B-3776AB.svg" alt="Python 3.9+" />
  <img src="https://img.shields.io/badge/PowerShell-5.1%2B%20%2F%207%2B-5391FE.svg" alt="PowerShell" />
  <img src="https://img.shields.io/badge/FFmpeg-libx264%20%2B%20AAC-007808.svg" alt="FFmpeg" />
  <img src="https://img.shields.io/badge/format-Agent%20Skill%20(SKILL.md)-f59e0b.svg" alt="Agent Skill" />
</p>

<h1 align="center">剪映免会员导出（Jianying No-Member Export）</h1>

<p align="center">
  <b>当剪映专业版工程已经剪好、却因会员权益无法导出时，用「全屏预览高清录屏 + 系统音频回环 + 本地 FFmpeg 编码」拿到干净成片。</b><br/>
  不修改剪映草稿、不充值会员、不走剪映导出接口，支持音画自动对齐、智能裁剪与可选「留白文字」字幕叠加。
</p>

> **English Summary**: An Agent Skill (`SKILL.md`) and Python/PowerShell toolkit for Windows that exports finished Jianying Pro (剪映专业版) timelines blocked by VIP paywalls (`kExportStatusNeedVip`). Instead of modifying drafts or bypassing binaries, it records the fullscreen **原画 (Original Quality)** preview with high-resolution `ffmpeg` screen capture and captures pristine system audio via WASAPI Loopback (NAudio), then aligns audio/video precisely and encodes locally with `libx264` (CRF 16) and AAC. Optional typography overlay capsules are included.

---

## 目录

- [一、为什么做这个技能？](#一为什么做这个技能)
- [二、标准七步工作流](#二标准七步工作流)
- [三、核心亮点](#三核心亮点)
- [四、核心原理：音画双源对齐与信箱裁剪](#四核心原理音画双源对齐与信箱裁剪)
- [五、快速开始（安装与触发）](#五快速开始安装与触发)
- [六、开发者手动调用速查](#六开发者手动调用速查)
- [七、工程模块与实测质量基准](#七工程模块与实测质量基准)
- [八、常见问题与排错](#八常见问题与排错)
- [九、合规声明与开源许可](#九合规声明与开源许可)

---

## 一、为什么做这个技能？

剪映专业版里很多精美的转场、特效、字体或会员功能，在导出时才会弹出「会员权益 / 立即开通」，或接口报错 `kExportStatusNeedVip`。对于已经剪好工程的用户，常见替代方案各有硬伤：

| 常见方案 | 痛点 |
| --- | --- |
| 直接开普通录屏软件 | 分辨率低、帧率不稳、码率压缩狠，暗部糊成一片 |
| 手机/麦克风外录音频 | 混入环境底噪、键盘声，音质差且容易音画漂移 |
| 用非会员替代效果手动替换 | 破坏原本剪辑节奏与视觉风格，返工成本极高 |
| 修改草稿配置或破解客户端 | 有工程损坏与账号安全风险，也涉及合规问题 |

**本技能的思路**：不改变剪映客户端与草稿本身，只把它「屏幕上的原画全屏预览」和「声卡数字输出信号」这两路干净的原始信号完整录下来，再在本地用专业编码参数重新封装成 MP4。

### 适用与不适用场景

| ✅ 适用场景 | ❌ 不适用场景 |
| --- | --- |
| Windows + 剪映专业版桌面版，草稿已剪好并在编辑器中打开 | 剪映本身可以正常导出（无需多此一举） |
| 导出弹窗出现「会员权益 / 立即开通」或报 `kExportStatusNeedVip` | macOS / Linux 系统（当前流程依赖 Win32 与 WASAPI） |
| 希望保留原片画质与完整原声、避免任何二次会员消费 | 期望把低清素材「无中生有」变成原生 4K 拍摄质感 |

> **画质上限说明**：本流程解决的是「预览采样像素不够、码率压缩、字糊」的问题（更高物理分辨率采样 + 原画画质 + Lanczos 缩放 + 轻度锐化 + CRF 16 高码率）。成片画质上限仍受原始素材分辨率制约。

---

## 二、标准七步工作流

<p align="center">
  <img src="docs/images/workflow-pipeline.png" alt="标准七步工作流" width="100%" />
</p>

整套流程由 [`SKILL.md`](SKILL.md) 定义了严格的顺序与安全约束，AI Agent 加载后会自动按以下顺序执行：

1. **前置核验（0）**：先确认确实被会员权益拦截，避免正常导出可完成时白做；记录成片目标时长 `D` 秒。
2. **画质与分辨率提升（1）**：确认预览播放器画质为「原画」；调用 `switch_resolution.ps1` 切换至 `2560×1600`（失败自动退回原生分辨率，绝不硬卡）。
3. **进入全屏预览（2）**：播放头按 `Home` 归零，首选 computer-use 点击播放器 ⛶ 图标进入全屏，定位全屏窗口句柄 `fsHwnd`。
4. **双源同步录制（3）**：在**同一次阻塞命令**内启动 `record_loopback.ps1` 音频子进程与 `ffmpeg -f gdigrab` 录屏，再发送空格开始播放。所有子进程活到自然结束，避免 Shell 结束回收子进程导致录出几十字节的空文件。
5. **测量与对齐（4）**：`analyze_recording.py` 测量画面裁剪参数、`video_play_start`、音频起点与音频健康度；不健康时由 `align_audio.py` 剔除零块或做参考音频锚定。
6. **可选字幕叠加（5）**：需要额外文案时，编写 `captions.json`，利用梯度评分自动寻找画面最干净的横带并生成胶囊字幕，先静态抽帧核对位置。
7. **本地编码与收尾（6）**：`overlay_and_export.py` 完成编码（`libx264 CRF 16` + `AAC 256k`），经 `ffprobe`、`volumedetect` 与成品抽帧验收后，`switch_resolution.ps1 -Action Restore` 恢复屏幕原始分辨率并退出全屏预览。

---

## 三、核心亮点

- **绝不录出主界面废片**：`record_preview.ps1` 对全屏预览窗口句柄做强校验，找不到合格的全屏预览窗口时直接报错中止，宁可不录也不产出带剪辑面板的废片。
- **数字级音质（WASAPI Loopback）**：通过 NAudio 直接从声卡输出端回环采集数字音频，不经过麦克风和空气传播，没有环境杂音。
- **200% DPI 缩放适配**：自动识别高 DPI 下剪映全屏窗口物理尺寸变成 2 倍（如 5120×3200）导致画面被裁切的问题，用 `SetWindowPos` 强制修正回物理屏幕尺寸，并设置 DPI 感知避免坐标虚拟化。
- **音画双模式对齐**：常规情况分别取画面与声音各自的内容起点对齐（实测同步误差 ±50ms 内）；遇到录音器插入数字零静音块时，自动剔除零块并做交叉淡化拼接，或支持参考音频互相关锚定。
- **美观克制的「留白文字」字幕**：内置圆角胶囊 + 金色标签样式、淡入淡出动画，以及基于画面梯度密度的 `--auto-place` 自动避字排版（支持横屏与竖屏）。
- **安全可回滚的分辨率管理**：自动保存用户原始分辨率（含刷新率），切换失败自动退回；导出完成后一键恢复原始显示设置。

---

## 四、核心原理：音画双源对齐与信箱裁剪

<p align="center">
  <img src="docs/images/av-sync-and-crop.png" alt="音画对齐与信箱裁剪原理" width="100%" />
</p>

两个最容易翻车的细节，本技能都有对应的工程化解法：

1. **画面信箱裁剪（Letterbox）**：在 16:10 屏幕（如 2560×1600）全屏播放 16:9 视频时，上下会有深灰色播放器底色边。标准 16:10 下的精确裁剪框是 `2560:1440:0:80`，正好把顶部停靠鼠标 `(2,2)` 的角落也排除在画面之外。
   - *实战经验*：暗调影片用亮度统计自动检测亮部包围盒，可能误测出非 16:9 的小框（如把夜空画面框小）。因此流程里要求**编码前抽帧核对画面比例**。
2. **音画起点时间差**：音频子进程先启动、ffmpeg 后初始化，导致屏幕录制的 PTS 起点与 WAV 采样起点存在约零点几秒的固定差值。直接让两者从 `0s` 对齐会造成音画错位。正确做法是：
   - 健康音频：分别给视频和音频传入各自在录制文件中的内容起点 `--video-ss` 与 `--audio-ss`。
   - 异常音频（中间插入了静音零块）：用 `align_audio.py` 修复后统一 `--audio-ss 0`。

---

## 五、快速开始（安装与触发）

### 1. 环境要求

- **操作系统**：Windows 10 / 11（本机桌面会话，非无桌面云环境）。
- **剪映专业版**：桌面版已安装，目标草稿已在编辑器中打开且时间线剪辑完成。
- **FFmpeg**：包含 `libx264` 与 `aac` 编码器。支持自动定位（`--ffmpeg` 参数 > `FFMPEG_BIN` 环境变量 > `PATH` > WinGet 默认目录）。
- **Python 3**（3.9+），安装依赖：

  ```bash
  pip install numpy pillow
  ```

- **PowerShell**：Windows PowerShell 5.1 或 PowerShell 7+（推荐 `pwsh`）。
- **音频输出**：系统默认播放设备（扬声器/耳机）未被静音（WASAPI Loopback 需要有默认输出端点）。
- **Computer Use（可选但强烈推荐）**：用于精确点击剪映播放器 ⛶ 全屏按钮；无 computer-use 时也可走脚本 `-ClickX -ClickY` 物理像素坐标备选方案。

### 2. 安装为 Agent Skill

本仓库根目录直接包含 `SKILL.md`，克隆目录名即为技能名 `jianying-nomember-export`，开箱即用。

| 客户端 | 全局技能目录 | 一键克隆命令 |
| --- | --- | --- |
| **TRAE CN（国内版）** | `%USERPROFILE%\.trae-cn\skills\jianying-nomember-export` | `git clone https://github.com/baizeAI-Pro/jianying-nomember-export.git "$env:USERPROFILE\.trae-cn\skills\jianying-nomember-export"` |
| **TRAE（国际版）** | `%USERPROFILE%\.trae\skills\jianying-nomember-export` | `git clone https://github.com/baizeAI-Pro/jianying-nomember-export.git "$env:USERPROFILE\.trae\skills\jianying-nomember-export"` |
| **Claude Code** | `%USERPROFILE%\.claude\skills\jianying-nomember-export` | `git clone https://github.com/baizeAI-Pro/jianying-nomember-export.git "$env:USERPROFILE\.claude\skills\jianying-nomember-export"` |

> 也可以直接点击 GitHub 页面的 **Code → Download ZIP**，解压后把整个 `jianying-nomember-export` 文件夹放进对应的 `skills` 目录，确保 `SKILL.md` 位于 `<skills>/jianying-nomember-export/SKILL.md`。
>
> 安装后**新开一个会话**让 Agent 重新扫描技能列表。

### 3. 在 Agent 中如何触发

打开剪映并确认草稿已打开后，直接对 Agent 说：

- 「剪映导出提示会员/VIP 了，帮我把当前工程用 `jianying-nomember-export` 技能导出来。」
- 「这个工程导出报 `kExportStatusNeedVip`，不用会员，帮我录屏导出成片。」
- 「导出成 1920×1080 横屏，顺便在留白处加上几句文案字幕。」

技能触发描述已内置防误触规则：仅当剪映导出确实因会员受限时启用，正常导出可用时不会触发。

---

## 六、开发者手动调用速查

如果你不使用 AI Agent，也可以按 [`SKILL.md`](SKILL.md) 手动执行各脚本。以下是最常用的参数模板：

### 步骤 1：切换分辨率

```powershell
pwsh -NoProfile -ExecutionPolicy Bypass -File scripts/switch_resolution.ps1 -Action Set -Width 2560 -Height 1600
```

### 步骤 3：录制屏幕与回环音频（单次阻塞运行，超时建议 ≥ 170000 ms）

先通过 computer-use 或物理坐标点击进入全屏预览，拿到全屏窗口句柄 `fsHwnd` 后：

```powershell
pwsh -NoProfile -ExecutionPolicy Bypass -File scripts/record_preview.ps1 `
  -WorkDir "D:\rec_work" -Width 2560 -Height 1600 `
  -VideoSeconds 70 -AudioSeconds 75 -PrePlayMs 1500 `
  -SkipFullscreenClick -PreviewHwnd <fsHwnd>
```

> **录制期间请勿移动鼠标、点击或切换窗口！** 脚本会把鼠标移到 `(2,2)`，人为移动仍可能入镜。

### 步骤 4：测量与音频对齐

```powershell
python scripts/analyze_recording.py `
  --video D:\rec_work\screen.mp4 `
  --audio D:\rec_work\loopback.wav `
  --out-dir D:\rec_work\measure `
  --probe-from 1.0
```

- `audio_health.healthy = true`：直接使用 `loopback.wav`，参数 `--audio-ss <music_onset>`（或用互相关进一步精修到毫秒级）。
- 需要剔除数字零块时（无参考自修复模式）：

  ```powershell
  python scripts/align_audio.py --clean D:\rec_work\loopback.wav --duration <D> --out D:\rec_work\aligned.wav
  ```

### 步骤 6：本地合成导出

**横屏 16:9 示例**（注意：`overlay_and_export.py` 的 `--out-w` / `--out-h` 默认是竖屏 `1080×2274`，横屏务必显式指定）：

```powershell
python scripts/overlay_and_export.py `
  --video D:\rec_work\screen.mp4 --video-ss <video_play_start> `
  --audio D:\rec_work\loopback.wav --audio-ss <music_onset> `
  --duration <D> --crop "<cw:ch:cx:cy>" `
  --out-w 1920 --out-h 1080 `
  --out "D:\out\成片-横屏高清版.mp4"
```

**带「留白文字」字幕**：加上 `--captions path\to\captions.json`（位置不确定时再加 `--auto-place`）。字段格式参考 [`references/captions-example.json`](references/captions-example.json)：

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

### 步骤 7：恢复屏幕原始分辨率

```powershell
pwsh -NoProfile -ExecutionPolicy Bypass -File scripts/switch_resolution.ps1 -Action Restore
```

---

## 七、工程模块与实测质量基准

<p align="center">
  <img src="docs/images/modules-and-quality.png" alt="工程模块地图与实测质量基准" width="100%" />
</p>

### 仓库结构

```text
jianying-nomember-export/
├── SKILL.md                          # Agent 技能入口：完整七步 SOP、参数与验收清单
├── README.md                         # 项目说明（本文档）
├── LICENSE                           # MIT 开源许可证
├── THIRD-PARTY-NOTICES.md            # 第三方组件声明（NAudio MIT）
├── docs/
│   └── images/                       # README 说明配图
└── references/
│   ├── captions-example.json         # 留白字幕配置示例
│   └── pitfalls-and-tuning.md        # DPI 虚拟化、回环错位、ffmpeg 滤镜等深度排错手册
└── scripts/
    ├── switch_resolution.ps1         # 切换/查询/恢复物理屏幕分辨率（自动回退保护）
    ├── record_preview.ps1            # 单进程阻塞录屏 + 全屏句柄校验 + DPI 尺寸修正
    ├── record_loopback.ps1           # 基于 NAudio 的 WASAPI Loopback 录音
    ├── analyze_recording.py          # 测量裁剪框、视频起点与音频健康度
    ├── align_audio.py                # 零块自修复与参考音频锚定对齐
    ├── overlay_and_export.py         # Lanczos 缩放、锐化、可选字幕胶囊与 H.264/AAC 编码
    ├── ffmpeg_path.py                # ffmpeg 可执行文件自动定位
    └── lib/
        ├── NAudio.Core.dll           # NAudio v2.2.1（MIT License）
        └── NAudio.Wasapi.dll         # NAudio WASAPI 支持库（MIT License）
```

### 实测基准参考

以下数据来自一次真实 Windows 桌面环境下的端到端导出实测（原片 16:9 横屏，播放器设为「原画」）：

| 指标 | 实测结果 |
| --- | --- |
| 屏幕采样分辨率 | 2560 × 1600 |
| 画面裁剪区域 | `crop=2560:1440:0:80`（精确去除上下灰边与角落鼠标） |
| 输出成片规格 | 1920 × 1080，30 fps，时长 48.000 s |
| 编码参数 | H.264 High（`preset faster`, `crf 16`）约 15.4 Mbps + AAC 立体声 256 kbps |
| 音画对齐校验 | 与源音频 6 个时间窗口互相关均为 **1.0000**（无累积漂移） |
| 音量健康检查 | `mean_volume: -14.3 dB`，`max_volume: -0.5 dB`（无削波、非全零静音） |
| 交付文件大小 | 约 89.7 MB |

> 更深层的踩坑细节（如 `-ss` 快速抽取与连续解码的帧差、文案 PNG 输入流时长必须给到 `end + 0.5` 秒防止残影、NALU level 4.2 宏块上限等）已全部整理在 [`references/pitfalls-and-tuning.md`](references/pitfalls-and-tuning.md) 中。

---

## 八、常见问题与排错

<details>
<summary><b>1. 录出来的 screen.mp4 只有几十字节或几秒后就停了？</b></summary>

通常是 Shell 命令超时或提前返回，导致 `Start-Process` 启动的子进程被宿主回收。请务必把录制作为**单次阻塞命令**运行，并给 Shell 设置足够长的超时（建议 ≥ 170000 ms），等脚本打印 `RECORD_DONE` 再返回。
</details>

<details>
<summary><b>2. 录出来的视频是剪映主界面/桌面，而不是全屏画面？</b></summary>

脚本在传入 `-PreviewHwnd` 时不会主动点击全屏按钮。请先用 computer-use 点击播放器右下角的 ⛶（四箭头外扩图标）进入全屏，并用 `EnumWindows` 确认存在非主窗口的全屏句柄后再传给 `-PreviewHwnd`。脚本找不到合格句柄会直接报错，不会强行录主界面。
</details>

<details>
<summary><b>3. 画面放大两倍、只显示左上部分？</b></summary>

这是 200% DPI 缩放导致的虚拟化问题。`record_preview.ps1` 已内置 `SetProcessDpiAwarenessContext(-4)` 和 `SetWindowPos` 尺寸修正；如果手动修改了脚本，请确保保留这两段逻辑。
</details>

<details>
<summary><b>4. 成片没有声音（回环录音全零）？</b></summary>

常见原因有三个：
- 系统默认播放设备被静音或音量为 0；
- 空格播放没有触发成功（焦点不在全屏预览窗口，或点击坐标因 DPI 点偏了）；
- 全屏预览根本没开始播放。先用系统音量合成器确认剪映播放时有电平跳动，必要时检查 `audio_log.txt` 中是否成功输出 `started <ms>`。
</details>

<details>
<summary><b>5. 画面中间某段和声音对不上？</b></summary>

如果 `audio_health.healthy` 为 false 或中段有静音插入，说明录音器发生了补零静音。使用 `align_audio.py` 的「无参考自修复模式」剔除零块；若手头已有对齐好的成片，可用「参考锚定模式」交叉验证逐段相关系数（需接近 0.99+）。
</details>

---

## 九、合规声明与开源许可

- **用途边界**：本工具仅用于帮助用户备份、导出自己的合法原创工程或个人合法拥有使用权的素材。请在使用时遵守剪映平台用户协议与相关法律法规；如需使用会员专属模板、字体、音乐或特效进行商业发布，建议通过官方渠道获取对应授权。本项目不鼓励也不支持绕过版权授权进行商业分发。
- **免责说明**：项目按「现状（AS IS）」提供，不保证适用于未来剪映版本更新后的所有客户端构建。录制过程涉及修改屏幕显示分辨率与模拟按键，请确保录制期间电脑处于接通电源状态并暂不操作鼠标键盘。
- **代码许可**：本仓库技能说明与自研脚本（`scripts/*.py`、`scripts/*.ps1`、`SKILL.md` 等）采用 [MIT License](LICENSE) 开源。
- **第三方组件**：`scripts/lib/` 下内置的 `NAudio.Core.dll` 与 `NAudio.Wasapi.dll` 来自开源音频库 [NAudio](https://github.com/naudio/NAudio)（v2.2.1），遵循 MIT 许可证，版权归原作者所有（Copyright © Mark Heath 2023）。详见 [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md)。
- **配图说明**：README 封面主视觉底图由 AI 生成（保留 AI 生成标识）并叠加文字排版；三张流程图与原理说明图均由代码绘制生成。
