"""跨环境定位 ffmpeg / ffprobe：--ffmpeg 参数 > FFMPEG_BIN 环境变量 > PATH > 各平台常见安装路径。"""
import glob
import os
import shutil
import subprocess
import sys


def _extra_bin_dirs():
    dirs = [
        "/opt/homebrew/bin",          # Apple Silicon Homebrew
        "/usr/local/bin",             # Intel macOS Homebrew / 手动安装
        "/opt/local/bin",             # MacPorts
        "/usr/bin",
    ]
    if sys.platform.startswith("win"):
        dirs += [
            os.path.expandvars(r"%LOCALAPPDATA%\Microsoft\WinGet\Links"),
        ]
    return dirs


def find_ffmpeg(explicit=None):
    candidates = [
        explicit,
        os.environ.get("FFMPEG_BIN"),
        os.environ.get("FFMPEG"),
        shutil.which("ffmpeg"),
        shutil.which("ffmpeg.exe"),
    ]
    for d in _extra_bin_dirs():
        candidates += [os.path.join(d, "ffmpeg"), os.path.join(d, "ffmpeg.exe")]
    for c in candidates:
        if c and os.path.exists(c):
            return os.path.abspath(c)
    patterns = []
    if sys.platform.startswith("win"):
        patterns = [
            os.path.expandvars(r"%LOCALAPPDATA%\Microsoft\WinGet\Packages\Gyan.FFmpeg*\ffmpeg-*\bin\ffmpeg.exe"),
            r"C:\ffmpeg*\bin\ffmpeg.exe",
            r"D:\ffmpeg*\bin\ffmpeg.exe",
        ]
    else:
        patterns = [os.path.expanduser("~/ffmpeg*/bin/ffmpeg"), "/opt/ffmpeg*/bin/ffmpeg"]
    for pat in patterns:
        hits = sorted(glob.glob(pat))
        if hits:
            return os.path.abspath(hits[-1])
    raise FileNotFoundError("ffmpeg not found. Pass --ffmpeg <path>, set FFMPEG_BIN, or add ffmpeg to PATH.")


def find_ffprobe(ffmpeg=None):
    env = os.environ.get("FFPROBE_BIN")
    if env and os.path.exists(env):
        return os.path.abspath(env)
    w = shutil.which("ffprobe")
    if w:
        return os.path.abspath(w)
    if ffmpeg:
        sib = os.path.join(os.path.dirname(os.path.abspath(ffmpeg)), "ffprobe" + (".exe" if sys.platform.startswith("win") else ""))
        if os.path.exists(sib):
            return sib
    for d in _extra_bin_dirs():
        p = os.path.join(d, "ffprobe")
        if os.path.exists(p):
            return p
    raise FileNotFoundError("ffprobe not found. Pass ffmpeg with --ffmpeg or add ffprobe to PATH.")


def ffmpeg_has_device(ffmpeg, fmt):
    """检测当前 ffmpeg 是否编译了指定输入设备（如 pulse / avfoundation / x11grab）。"""
    try:
        p = subprocess.run([ffmpeg, "-hide_banner", "-devices"], capture_output=True, text=True, timeout=15)
        text = (p.stdout or "") + (p.stderr or "")
        return fmt in text
    except Exception:
        return False
