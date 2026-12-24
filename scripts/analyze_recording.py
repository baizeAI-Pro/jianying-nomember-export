"""测量屏幕录制的视频区裁剪框、播放起点和回环音频内容区间，并检查音频健康度。

用法:
    python analyze_recording.py --video screen.mp4 --audio loopback.wav --out-dir measure_out

输出 JSON: 包含 video_bbox (w,h,x,y)、video_play_start (建议的视频 -ss)、audio_onset (音乐起点) 与建议的音频 -ss。
"""
import argparse
import glob
import json
import os
import re
import subprocess

import numpy as np
from PIL import Image

from ffmpeg_path import find_ffmpeg

FFMPEG = None


def run(cmd):
    return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="ignore")


def audio_intervals(wav):
    p = run([FFMPEG, "-hide_banner", "-i", wav, "-af", "silencedetect=noise=-45dB:d=0.4", "-f", "null", "-"])
    starts = [float(x) for x in re.findall(r"silence_start: ([0-9.]+)", p.stderr)]
    ends = [float(x) for x in re.findall(r"silence_end: ([0-9.]+)", p.stderr)]
    dur = 0.0
    m = re.findall(r"Duration: (\d+):(\d+):([0-9.]+)", p.stderr)
    if m:
        dur = int(m[-1][0]) * 3600 + int(m[-1][1]) * 60 + float(m[-1][2])
    times = re.findall(r"time=(\d+):(\d+):([0-9.]+)", p.stderr)
    if times:
        dur = max(dur, int(times[-1][0]) * 3600 + int(times[-1][1]) * 60 + float(times[-1][2]))
    # 把静音区间配对成有声区间
    sil = []
    i, j = 0, 0
    while i < len(starts):
        s = starts[i]
        e = ends[j] if j < len(ends) and ends[j] > s else dur
        sil.append((s, e))
        if e == dur and (j >= len(ends) or ends[j] <= s):
            break
        j += 1
        i += 1
    sound, cur = [], 0.0
    for s, e in sil:
        if s > cur + 0.05:
            sound.append((cur, s))
        cur = max(cur, e)
    if dur > cur + 0.05:
        sound.append((cur, dur))
    onset = sound[0][0] if sound else 0.0
    end = sound[-1][1] if sound else 0.0
    return {"music_onset": round(onset, 3), "content_end": round(end, 3),
            "content_duration": round(max(0.0, end - onset), 3), "raw_starts": starts[:10], "raw_ends": ends[:10]}


def audio_health(wav):
    # 直接按 RIFF data chunk 读取原始字节做完整性检查（错位 WAV 会让 ffmpeg 解码器报 Invalid PCM packet）
    raw = open(wav, "rb").read()
    pos = 12
    size = 0
    off = 44
    while pos < len(raw) - 8:
        cid = raw[pos:pos + 4]
        sz = int.from_bytes(raw[pos + 4:pos + 8], "little")
        if cid == b"data":
            off, size = pos + 8, min(sz, len(raw) - (pos + 8))
            break
        pos += 8 + sz + (sz % 2)
    a = np.frombuffer(raw[off:off + (size // 4) * 4], dtype=np.float32).astype(np.float64)
    finite = a[np.isfinite(a)]
    bad = float(np.mean(np.abs(finite) > 2.0)) if finite.size else 0.0
    return {"data_bytes_mod8": int(size % 8), "nan_count": int(np.isnan(a).sum()),
            "max_abs": round(float(np.max(np.abs(finite))) if finite.size else 0.0, 4),
            "fraction_abs_gt2": round(bad, 4), "healthy": size % 8 == 0 and int(np.isnan(a).sum()) == 0 and bad < 0.001}


def detect_bbox(video, workdir, t_probe=10.0, min_side=200):
    frame = os.path.join(workdir, "probe_frame.png")
    run([FFMPEG, "-hide_banner", "-loglevel", "error", "-y", "-ss", str(t_probe), "-i", video, "-frames:v", "1", frame])
    im = Image.open(frame).convert("RGB")
    w, h = im.size
    a = np.asarray(im).astype(int)
    bg = np.median(np.stack([a[:20, :20].reshape(-1, 3), a[-20:, -20:].reshape(-1, 3)]), axis=0)[0]
    mask = np.abs(a - bg).sum(axis=2) > 60
    xs = np.where(mask.mean(axis=0) > 0.5)[0]
    x0, x1 = int(xs.min()), int(xs.max()) + 1
    ys = np.where(mask[:, x0:x1].mean(axis=1) > 0.5)[0]
    y0, y1 = (int(ys.min()), int(ys.max()) + 1) if len(ys) else (0, h)
    y0, y1 = int(ys.min()), int(ys.max()) + 1
    return [x1 - x0, y1 - y0, x0, y0], [w, h]


def detect_play_start(video, workdir, probe_from=1.0, dur=2.5, th=0.08):
    # 在推定起点附近按 30fps 抽缩略图，找第一帧与静止画面的显著变化
    pat = os.path.join(workdir, "pre_%03d.png")
    run([FFMPEG, "-hide_banner", "-loglevel", "error", "-y", "-ss", str(probe_from), "-t", str(dur),
         "-i", video, "-vf", "fps=30,scale=160:100", "-fps_mode", "passthrough", pat])
    files = sorted(glob.glob(os.path.join(workdir, "pre_*.png")))
    prev = Image.open(files[0]).convert("L") if files else None
    for i, f in enumerate(files[1:], 1):
        cur = Image.open(f).convert("L")
        d = np.abs(np.asarray(cur, dtype=float) - np.asarray(prev, dtype=float)).mean()
        prev = cur
        if d > th:
            return round(probe_from + i / 30.0, 3)
    return round(probe_from + 1.2, 3)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--video", required=True)
    ap.add_argument("--audio", required=True)
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--probe-from", type=float, default=1.0)
    ap.add_argument("--ffmpeg", default=None)
    args = ap.parse_args()
    global FFMPEG
    FFMPEG = find_ffmpeg(args.ffmpeg)
    os.makedirs(args.out_dir, exist_ok=True)
    bbox, screen = detect_bbox(args.video, args.out_dir)
    vstart = detect_play_start(args.video, args.out_dir, args.probe_from)
    ai = audio_intervals(args.audio)
    health = audio_health(args.audio)
    res = {
        "screen_size": screen, "video_bbox_whx_y": bbox, "crop_filter": f"crop={bbox[0]}:{bbox[1]}:{bbox[2]}:{bbox[3]}",
        "video_play_start": vstart,
        "audio": ai, "audio_health": health,
        "hint": "视频 -ss 取 video_play_start，音频 -ss 取 music_onset（音画都以内容起点对齐）；若 audio_health.healthy=false 用 align_audio.py 修复",
    }
    print(json.dumps(res, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
