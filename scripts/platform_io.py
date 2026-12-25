"""跨平台采集与显示基础设施（纯 Python 标准库，解析函数与命令构造器可独立单测）。

支持平台标识统一为：windows / macos / linux。
"""
import ctypes
import os
import platform
import re
import shutil
import subprocess
import sys


def detect_os(override=None):
    v = (override or os.environ.get("JY_PLATFORM_OVERRIDE") or sys.platform).lower()
    if v in ("windows", "win32", "win"):
        return "windows"
    if v in ("macos", "darwin", "osx"):
        return "macos"
    return "linux"


def default_cache_dir(os_name=None):
    os_name = os_name or detect_os()
    if os_name == "windows":
        return os.path.join(os.environ.get("TEMP", os.path.expanduser("~")), "jianying-nomember-export")
    if os_name == "macos":
        return os.path.expanduser("~/Library/Caches/jianying-nomember-export")
    base = os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache")
    return os.path.join(base, "jianying-nomember-export")


# ---------------------------------------------------------------------------
# 纯解析器（fixture 可直接单测）
# ---------------------------------------------------------------------------

def parse_xrandr_query(text):
    """解析 `xrandr --query` 输出。"""
    modes = []
    current = None
    output = None
    for line in text.splitlines():
        m = re.match(r"^(\S+)\s+connected\s+(?:primary\s+)?(\d+)x(\d+)\+(-?\d+)\+(-?\d+)", line)
        if m:
            output = output or m.group(1)
            current = (int(m.group(2)), int(m.group(3)))
        elif re.match(r"^\S+\s+connected", line) and not re.search(r"\d+x\d+\+", line):
            output = output or line.split()[0]
        mm = re.match(r"^\s+(\d+)x(\d+)\s+.*\*", line)
        if mm and (int(mm.group(1)), int(mm.group(2))) not in modes:
            modes.append((int(mm.group(1)), int(mm.group(2))))
    # 兜底：有的驱动模式列表存在但当前行解析失败
    if current is None:
        for m in re.finditer(r"^\S+\s+connected.*?(\d+)x(\d+)\+\S+", text, flags=re.M):
            current = (int(m.group(1)), int(m.group(2)))
            break
    # 收集该输出下所有模式（不只当前带 * 的）
    all_modes = []
    in_out = False
    out_name = None
    for line in text.splitlines():
        cm = re.match(r"^(\S+)\s+connected\b.*", line)
        if cm:
            out_name = cm.group(1)
            if output is None:
                output = out_name
            in_out = (out_name == output)
            continue
        if in_out:
            mm = re.match(r"^\s+(\d+)x(\d+)\s+([\d.]+.*)", line)
            if mm:
                wh = (int(mm.group(1)), int(mm.group(2)))
                if wh not in all_modes:
                    all_modes.append(wh)
                if "*" in mm.group(3):
                    current = wh
    return {
        "output": output,
        "current": list(current) if current else None,
        "width": current[0] if current else 0,
        "height": current[1] if current else 0,
        "modes": [list(x) for x in (all_modes or modes)],
    }


def parse_wmctrl_lg(text):
    """解析 `wmctrl -lG`：id desktop x y w h client title。"""
    wins = []
    for line in text.splitlines():
        parts = line.split(None, 7)
        if len(parts) < 8 or not re.match(r"^0x[0-9a-fA-F]+$", parts[0]):
            continue
        try:
            x, y, w, h = int(parts[2]), int(parts[3]), int(parts[4]), int(parts[5])
        except ValueError:
            continue
        wins.append({"id": parts[0], "x": x, "y": y, "w": w, "h": h, "title": parts[7].strip()})
    return wins


def is_fullscreen_geometry(w, h, x, y, screen_w, screen_h, allow_non_fullscreen=False):
    if allow_non_fullscreen:
        return True
    if screen_w <= 0 or screen_h <= 0:
        return False
    return w >= screen_w * 0.95 and h >= screen_h * 0.92 and abs(x) <= 40 and abs(y) <= 40


def parse_osascript_windows(text):
    """解析 macOS osascript 输出的 `procId\twinIdx\tprocName\ttitle\tx\ty\tw\th` 行。"""
    wins = []
    for line in text.splitlines():
        parts = line.rstrip("\n").split("\t")
        if len(parts) < 8:
            continue
        try:
            wins.append({
                "pid": int(parts[0]), "win_index": int(parts[1]),
                "process": parts[2], "title": parts[3],
                "x": int(float(parts[4])), "y": int(float(parts[5])),
                "w": int(float(parts[6])), "h": int(float(parts[7])),
            })
        except ValueError:
            continue
    return wins


def parse_avfoundation_devices(text):
    """解析 `ffmpeg -f avfoundation -list_devices true -i ""` 输出。"""
    video, audio = [], []
    section = None
    for line in text.splitlines():
        low = line.lower()
        if "avfoundation video devices" in low:
            section = "video"
            continue
        if "avfoundation audio devices" in low:
            section = "audio"
            continue
        m = re.search(r"\[(\d+)\]\s+(.+?)\s*$", line)
        if m and "AVFoundation" in line and section:
            idx, name = int(m.group(1)), m.group(2)
            if section == "video":
                video.append((idx, name))
            else:
                audio.append((idx, name))
    screens = [(i, n) for i, n in video if "capture screen" in n.lower() or "screen" in n.lower()]
    return {"video": video, "audio": audio, "screens": screens}


def parse_pulse_short_sources(text, default_sink=None):
    """从 `pactl list short sources` 选出最佳回环 monitor source。"""
    sources = []
    for line in text.splitlines():
        parts = line.split("\t")
        if len(parts) < 2:
            parts = line.split()
        if len(parts) >= 2 and parts[1].strip():
            sources.append(parts[1].strip())
    monitors = [s for s in sources if s.endswith(".monitor")]
    if default_sink:
        exact = default_sink + ".monitor"
        if exact in sources:
            return exact
    return monitors[0] if monitors else (sources[0] if sources else None)


def parse_displayplacer_list(text):
    """解析 `displayplacer list` 获取 screen id、当前模式与 WxH -> persistent mode id 映射。"""
    screen_id = None
    cur_mode = None
    mode_map = {}
    for line in text.splitlines():
        m = re.search(r"Persistent screen id:\s*([^\s]+)", line)
        if m and screen_id is None:
            screen_id = m.group(1)
        m = re.search(r"^mode\s+(\d+):\s*res:(\d+)x(\d+)", line, re.I)
        if m:
            mid = m.group(1)
            wh = (int(m.group(2)), int(m.group(3)))
            mode_map[f"{wh[0]}x{wh[1]}"] = mid
            compact = line.replace(" ", "").lower()
            if "current" in compact and "enabled" in compact:
                cur_mode = mid
    return {"screen_id": screen_id, "current_mode_id": cur_mode, "modes": mode_map}


# ---------------------------------------------------------------------------
# 系统状态探测（支持注入 runner 单测）
# ---------------------------------------------------------------------------

def _default_runner(cmd, timeout=30):
    return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="ignore", timeout=timeout)


def get_display_info(os_override=None, runner=None):
    """返回 {'width': w, 'height': h, 'backend': ...}（当前桌面像素分辨率）。"""
    os_name = detect_os(os_override)
    run = runner or _default_runner
    if os_name == "windows":
        if os_override is None and sys.platform.startswith("win"):
            try:
                ctypes.windll.user32.SetProcessDPIAware()
            except Exception:
                pass
            u = ctypes.windll.user32
            return {"width": int(u.GetSystemMetrics(0)), "height": int(u.GetSystemMetrics(1)), "backend": "win32"}
        try:
            p = run(["powershell", "-NoProfile", "-Command", "(Get-CimInstance Win32_VideoController | Select-Object -First 1).CurrentHorizontalResolution; (Get-CimInstance Win32_VideoController | Select-Object -First 1).CurrentVerticalResolution"])
            nums = [int(x) for x in re.findall(r"\d+", p.stdout or "")]
            return {"width": nums[0] if nums else 0, "height": nums[1] if len(nums) > 1 else 0, "backend": "powershell"}
        except OSError:
            return {"width": 0, "height": 0, "backend": "unavailable-dry-run"}
    if os_name == "macos":
        if sys.platform == "darwin" and os_override is None:
            try:
                class CGPoint(ctypes.Structure):
                    _fields_ = [("x", ctypes.c_double), ("y", ctypes.c_double)]
                class CGSize(ctypes.Structure):
                    _fields_ = [("width", ctypes.c_double), ("height", ctypes.c_double)]
                class CGRect(ctypes.Structure):
                    _fields_ = [("origin", CGPoint), ("size", CGSize)]
                cg = ctypes.CDLL("/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics")
                cg.CGMainDisplayID.restype = ctypes.c_uint32
                cg.CGDisplayBounds.restype = CGRect
                cg.CGDisplayBounds.argtypes = [ctypes.c_uint32]
                r = cg.CGDisplayBounds(cg.CGMainDisplayID())
                return {"width": int(r.size.width), "height": int(r.size.height), "backend": "coregraphics"}
            except Exception:
                pass
        try:
            p = run(["osascript", "-e", 'tell application "Finder" to get bounds of window of desktop'])
            nums = [int(float(x)) for x in re.findall(r"-?\d+\.?\d*", p.stdout or "")]
            if len(nums) >= 4:
                return {"width": nums[2] - nums[0], "height": nums[3] - nums[1], "backend": "osascript"}
            p = run(["system_profiler", "SPDisplaysDataType"])
            m = re.search(r"Resolution:\s*(\d+)\s*x\s*(\d+)", p.stdout or "")
            return {"width": int(m.group(1)) if m else 0, "height": int(m.group(2)) if m else 0, "backend": "system_profiler"}
        except OSError:
            return {"width": 0, "height": 0, "backend": "unavailable-dry-run"}
    # linux：xrandr 与 xdpyinfo 各自独立兜底，避免缺其中一个工具时跳过另一个
    try:
        p = run(["xrandr", "--query"])
        xr = parse_xrandr_query(p.stdout or "")
        if xr["width"]:
            return {"width": xr["width"], "height": xr["height"], "backend": "xrandr"}
    except OSError:
        pass
    try:
        p = run(["xdpyinfo"])
        m = re.search(r"dimensions:\s*(\d+)x(\d+)\s*pixels", p.stdout or "")
        if m:
            return {"width": int(m.group(1)), "height": int(m.group(2)), "backend": "xdpyinfo"}
    except OSError:
        pass
    return {"width": 0, "height": 0, "backend": "unavailable-dry-run"}


# ---------------------------------------------------------------------------
# ffmpeg 输入参数构造（纯函数）
# ---------------------------------------------------------------------------

def build_screen_input(os_name, width, height, fps=30, display=":0.0", avf_screen_index=0, input_override=None):
    if input_override:
        return list(input_override) if isinstance(input_override, (list, tuple)) else ["-i", input_override]
    if os_name == "windows":
        return ["-f", "gdigrab", "-framerate", str(fps), "-video_size", f"{width}x{height}", "-draw_mouse", "0", "-i", "desktop"]
    if os_name == "macos":
        # avfoundation 屏幕采集不强制 -video_size，避免 Retina 缩放模式下协商失败；录制后用 analyze 自动测裁剪框
        return ["-f", "avfoundation", "-framerate", str(fps), "-capture_cursor", "0", "-i", str(avf_screen_index)]
    # linux：优先 X11 x11grab；Wayland 可由 --video-input-override 传 pipewire / portal 设备
    return ["-f", "x11grab", "-framerate", str(fps), "-video_size", f"{width}x{height}", "-draw_mouse", "0", "-i", display]


def check_dependencies(os_name=None, runner=None):
    """返回各平台依赖体检字典（不抛异常，供 --validate-only 与 SKILL 前置检查使用）。"""
    os_name = detect_os(os_name)
    run = runner or _default_runner
    info = {"os": os_name, "ffmpeg": shutil.which("ffmpeg") or "", "ffprobe": shutil.which("ffprobe") or "",
            "python": sys.version.split()[0], "tools": {}, "warnings": []}
    if os_name == "windows":
        info["tools"]["powershell"] = shutil.which("pwsh") or shutil.which("powershell") or ""
        info["audio_backend"] = "WASAPI Loopback (NAudio)"
        info["screen_backend"] = "ffmpeg gdigrab"
    elif os_name == "macos":
        swiftc = shutil.which("swiftc") or ""
        info["tools"]["swiftc"] = swiftc
        info["tools"]["osascript"] = shutil.which("osascript") or ""
        info["tools"]["displayplacer"] = shutil.which("displayplacer") or ""
        info["audio_backend"] = "ScreenCaptureKit (macOS 13+, 原生免虚拟声卡)" if swiftc else "AVFoundation 音频设备 (需 BlackHole 等回环设备)"
        info["screen_backend"] = "ffmpeg avfoundation (Capture screen)"
        info["required_permissions"] = ["屏幕录制与系统录音 (Screen & System Audio Recording)", "辅助功能 (Accessibility，用于点击与按键)"]
        info["warnings"].append("首次使用需在「系统设置 → 隐私与安全性」为运行终端/宿主 App 开启屏幕录制与辅助功能权限。")
    else:
        info["tools"]["pactl"] = shutil.which("pactl") or ""
        info["tools"]["xdotool"] = shutil.which("xdotool") or ""
        info["tools"]["wmctrl"] = shutil.which("wmctrl") or ""
        info["tools"]["xrandr"] = shutil.which("xrandr") or ""
        info["session_type"] = os.environ.get("XDG_SESSION_TYPE", "x11")
        info["audio_backend"] = "PulseAudio monitor (.monitor, 兼容 pipewire-pulse)" if info["tools"]["pactl"] else "未检测到 pactl"
        info["screen_backend"] = "ffmpeg x11grab" if info["session_type"] != "wayland" else "Wayland (需 --video-input-override 指定 pipewire/portal 输入)"
        info["app_note"] = "剪映专业版无官方原生 Linux 客户端；可通过 Wine/CapCut 或自定义 --app-name 指定全屏预览/播放窗口。"
        if not info["tools"]["pactl"]:
            info["warnings"].append("缺少 pactl（安装 pulseaudio-utils 或 pipewire-pulse）。")
    return info
