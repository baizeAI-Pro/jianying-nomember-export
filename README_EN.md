<p align="center">
  <img src="docs/images/hero-banner.png" alt="Jianying No-Member Export — Windows / macOS / Linux" width="100%" />
</p>

<p align="center">
  <a href="README.md">中文</a> · <a href="README_EN.md">English</a>
</p>

<p align="center">
  <a href="https://github.com/baizeAI-Pro/jianying-nomember-export/actions/workflows/ci.yml"><img src="https://github.com/baizeAI-Pro/jianying-nomember-export/actions/workflows/ci.yml/badge.svg" alt="Cross-Platform CI" /></a>
  <a href="https://github.com/baizeAI-Pro/jianying-nomember-export/releases/latest"><img src="https://img.shields.io/github/v/release/baizeAI-Pro/jianying-nomember-export?color=blue&label=release" alt="Release" /></a>
  <img src="https://img.shields.io/badge/license-MIT-green.svg" alt="License MIT" />
  <img src="https://img.shields.io/badge/platform-Windows%20%7C%20macOS%20%7C%20Linux-brightgreen.svg" alt="Platform" />
</p>

<h1 align="center">Jianying Export Blocked by a VIP Paywall? Let Your AI Export It in HD</h1>

<p align="center">
  <b>A cross-platform AI Agent Skill (<code>SKILL.md</code>) + Python / PowerShell / Swift toolkit for Windows, macOS, and Linux.<br/>
  When a finished timeline is blocked by a membership prompt or <code>kExportStatusNeedVip</code>, it records the fullscreen original-quality preview with pure digital system audio and encodes a clean MP4 locally — <b>no VIP subscription, no draft modification, no client tampering</b>.</b>
</p>

<p align="center">
  <img src="docs/images/before-after.png" alt="Before and After exporting with this skill" width="100%" />
</p>

> **Why not just use a screen recorder?** Normal screen recording compresses bitrate, blurs text, and mixes microphone noise into your audio. This skill captures **GPU-native fullscreen preview frames** and **lossless system loopback audio** (WASAPI / ScreenCaptureKit / PulseAudio monitor), aligns A/V by content onset, and encodes with `libx264 CRF 16 + AAC 256k`. It is an **AI Agent Skill** (for TRAE, Claude Code, etc.), not a crack or binary patch for Jianying/CapCut.

---

## 30-Second Quick Start

### Option A: One-Prompt Installation (Easiest)

Paste this into your AI coding assistant (TRAE / Claude Code):

```text
Please install this open-source skill: https://github.com/baizeAI-Pro/jianying-nomember-export
Clone it into my user-level skills directory for this AI client (keep folder name jianying-nomember-export),
and install Python dependencies from requirements.txt. Then tell me how to trigger it.
```

### Option B: Download ZIP or Manual Git Clone

1. Download `jianying-nomember-export-v*.zip` from [**Releases**](https://github.com/baizeAI-Pro/jianying-nomember-export/releases/latest) and extract it (the folder is already named `jianying-nomember-export` with `SKILL.md` at its root).
   *(If using **Code → Download ZIP**, rename the extracted folder from `jianying-nomember-export-main` to `jianying-nomember-export`.)*
2. Place the folder inside your AI client's skills directory:

| Client | Windows Path / Import Method | macOS / Linux Path / Import Method |
| --- | --- | --- |
| **Doubao / Doubao Work (豆包工作)** | UI Import (recommended): `插件·技能·伙伴 → 技能 → + 添加 → 上传技能` (select the ZIP or folder directly). Manual workspace path: `%LOCALAPPDATA%\Doubao\User Data\<profile>\.doubao\agent_mode\workspace\.user_skills\jianying-nomember-export` | Same UI Import. Manual path (Doubao Work): `~/Library/Application Support/DoubaoWork/<profile>/.doubaowork/agent_mode/workspace/.user_skills/jianying-nomember-export` |
| **WorkBuddy** | `%USERPROFILE%\.workbuddy\skills\jianying-nomember-export` | `~/.workbuddy/skills/jianying-nomember-export` |
| **TRAE CN** | `%USERPROFILE%\.trae-cn\skills\` | `~/.trae-cn/skills/` |
| **TRAE** | `%USERPROFILE%\.trae\skills\` | `~/.trae/skills/` |
| **Claude Code** | `%USERPROFILE%\.claude\skills\` | `~/.claude/skills/` |

> **Doubao / WorkBuddy Execution Notes**: In Doubao, create a **Work Task (工作任务)** with **Local Computer (本地电脑)** mode (normal chat or cloud-VM mode cannot control your local Jianying app), and optionally trigger via `/` or `@` in the input box. In WorkBuddy, run the task on your **local machine** and allow terminal command permissions when prompted.

3. Or clone via Git and install Python deps (`numpy`, `Pillow`):

```bash
git clone https://github.com/baizeAI-Pro/jianying-nomember-export.git ~/.claude/skills/jianying-nomember-export
pip install numpy Pillow
```

### Trigger It

Open your timeline in Jianying Pro, verify export is blocked by VIP, then tell your agent:
- "Export is blocked by VIP (`kExportStatusNeedVip`). Use `jianying-nomember-export` to export my current timeline."
- "Export a 1920×1080 landscape MP4 and add clean caption text in the letterbox margins."

---

## How It Works

<p align="center">
  <img src="docs/images/workflow-pipeline.png" alt="7-Step Automated Pipeline" width="100%" />
</p>

1. **Never records a bad frame**: Verifies the target window truly fills the screen before starting capture; aborts early otherwise.
2. **Pristine digital audio**: WASAPI Loopback (Windows), native ScreenCaptureKit audio (macOS 13+, **no BlackHole required**), or PulseAudio `.monitor` (Linux/PipeWire-Pulse).
3. **Frame-accurate A/V sync**: Measures video and audio content onsets independently (`--video-ss` / `--audio-ss`) and removes anomalous zero-blocks, preventing drift.

## Platform Support & Dependencies

| Platform | Client | Dependencies | Setup Command |
| --- | --- | --- | --- |
| **Windows** | Jianying Pro (Windows) | Python 3.9+, FFmpeg, PowerShell 5.1+ | `winget install Gyan.FFmpeg` + `pip install numpy Pillow` |
| **macOS** | Jianying Pro (Mac) | macOS 13+, FFmpeg, Python 3.9+, Xcode CLT | `xcode-select --install` + `brew install ffmpeg` + `pip install numpy Pillow` |
| **Linux** | Wine Jianying/CapCut or any fullscreen preview window (no native Linux client exists) | FFmpeg, `pactl`, `wmctrl`, `xdotool`, Python 3.9+ | `sudo apt install ffmpeg pulseaudio-utils wmctrl xdotool fonts-noto-cjk` + `pip install numpy Pillow` |

**macOS Privacy Permissions (Required)**:
Grant **Screen & System Audio Recording** and **Accessibility** permissions to your Terminal or host Agent App in *System Settings → Privacy & Security*, then **fully quit and relaunch** the App.

## Verified Benchmarks

Tested on real GitHub Actions runners across three OSes (`--repeat 3`):
- **Score**: 100 / 100 on Windows, macOS (`macos-15` Apple Silicon, including native `swiftc` SCK compilation), and Linux (`Xvfb + Openbox + PulseAudio` live capture smoke test).
- **A/V sync error**: **0.0 ms** mean deviation, correlation coefficient **1.0000** (Windows / macOS).
- **Real 48s timeline sample**: 1920×1080 @ 30fps H.264 (~15.4 Mbps, ~89.7 MB) with clean digital stereo audio.

Reproduce locally:
```bash
python -m unittest discover -s tests -v
python evals/run_eval.py --out-dir eval-results/local --repeat 3
```

## Star Support & License

If this saved you from a VIP paywall on your own project, please consider giving it a **Star ⭐** — it helps more creators find the tool!

- **Fair Use**: This tool is intended solely for exporting/backing up **your own original projects or properly licensed assets**. Please respect Jianying's Terms of Service and applicable copyright laws. Commercial distribution of VIP-exclusive templates, fonts, or music via bypassing licensing is not supported.
- **Disclaimer**: Provided **AS IS** under the [MIT License](LICENSE). Future Jianying client updates may affect compatibility. Do not touch your mouse/keyboard during recording.
- **Third-party**: Bundles NAudio v2.2.1 (`NAudio.Core.dll`, `NAudio.Wasapi.dll`) under MIT License — see [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md).
