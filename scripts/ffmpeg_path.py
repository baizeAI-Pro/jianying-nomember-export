"""跨环境定位 ffmpeg：--ffmpeg 参数 > FFMPEG_BIN 环境变量 > PATH > Windows WinGet 默认安装路径。"""
import glob
import os
import shutil


def find_ffmpeg(explicit=None):
    candidates = [
        explicit,
        os.environ.get("FFMPEG_BIN"),
        os.environ.get("FFMPEG"),
        shutil.which("ffmpeg"),
        shutil.which("ffmpeg.exe"),
    ]
    for c in candidates:
        if c and os.path.exists(c):
            return os.path.abspath(c)
    for pat in [
        os.path.expandvars(r"%LOCALAPPDATA%\Microsoft\WinGet\Packages\Gyan.FFmpeg*\ffmpeg-*\bin\ffmpeg.exe"),
        r"C:\ffmpeg*\bin\ffmpeg.exe",
        r"D:\ffmpeg*\bin\ffmpeg.exe",
    ]:
        hits = sorted(glob.glob(pat))
        if hits:
            return hits[-1]
    raise FileNotFoundError("ffmpeg not found. Pass --ffmpeg <path>, set FFMPEG_BIN, or add ffmpeg to PATH.")
