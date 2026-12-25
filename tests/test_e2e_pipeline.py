"""真实 FFmpeg 端到端测试：模拟全屏预览（信箱灰边 + 左上角鼠标 + 延迟 3.2s 的回环音频），
运行真实 `analyze_recording.py` 与 `overlay_and_export.py`，并用互相关实测成片音画同步误差。

跨平台兼容：不使用 drawtext（避免部分系统缺 fontconfig），测试图卡用 testsrc2 + color overlay 构造。
"""
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import unittest

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, "scripts")
sys.path.insert(0, SCRIPTS)

from ffmpeg_path import find_ffmpeg, find_ffprobe  # noqa: E402


def _run(cmd, check=True):
    p = subprocess.run(cmd, capture_output=True)
    if check and p.returncode != 0:
        raise RuntimeError(f"Command failed rc={p.returncode}: {' '.join(str(c) for c in cmd)}\nstderr={p.stderr.decode('utf-8', errors='ignore')[-2000:]}\nstdout={p.stdout.decode('utf-8', errors='ignore')[-2000:]}")
    return p


def _decode_mono16k(path, ffmpeg):
    raw = _run([ffmpeg, "-v", "error", "-i", path, "-vn", "-ac", "1", "-ar", "16000", "-f", "f32le", "-"]).stdout
    return np.frombuffer(raw, dtype=np.float32).astype(np.float64)


def _measure_sync_ms(out_wav_or_mp4, src_mp4, duration, ffmpeg):
    out_a = _decode_mono16k(out_wav_or_mp4, ffmpeg)
    src_a = _decode_mono16k(src_mp4, ffmpeg)
    sr = 16000
    seg_len = int(min(duration - 0.5, 4.0) * sr)
    if len(out_a) < seg_len or len(src_a) < seg_len:
        return 9999.0, 0.0
    off = sr  # 两个信号统一从 1.0s 处取片段，确保 ref 向左扩展 max_lag 时索引不为负（线性区无循环回绕）
    exp = out_a[off:off + seg_len]
    max_lag = int(0.25 * sr)
    ref = src_a[off - max_lag:off + seg_len + max_lag]
    M = 1 << (len(ref) + len(exp)).bit_length()
    c_full = np.fft.irfft(np.fft.rfft(ref, M) * np.conj(np.fft.rfft(exp, M)), M)
    n_lags = 2 * max_lag + 1
    cs = np.cumsum(np.concatenate([[0.0], ref ** 2]))
    energies = cs[seg_len:seg_len + n_lags] - cs[:n_lags]
    nc = c_full[:n_lags] / (np.sqrt(np.maximum(energies, 1e-12)) * np.linalg.norm(exp) + 1e-12)
    best_i = int(np.argmax(nc))
    lag_samples = best_i - max_lag
    return abs(lag_samples) / sr * 1000.0, float(nc[best_i])


def run_e2e_once(work_dir, duration=6.0, out_w=960, out_h=540, repeat_index=0):
    t_start = time.time()
    os.makedirs(work_dir, exist_ok=True)
    ffmpeg = find_ffmpeg()
    ffprobe = find_ffprobe(ffmpeg)
    src = os.path.join(work_dir, "src.mp4")
    scr = os.path.join(work_dir, "screen.mp4")
    wav = os.path.join(work_dir, "loopback.wav")
    out = os.path.join(work_dir, f"final_{repeat_index}.mp4")
    caps = os.path.join(work_dir, f"captions_{repeat_index}.json")

    t_fix0 = time.time()
    _run([ffmpeg, "-y", "-v", "error",
          "-f", "lavfi", "-i", "testsrc2=s=1280x720:r=30:d=9",
          "-f", "lavfi", "-i", "anoisesrc=d=9:r=48000:a=0.25:seed=42",
          "-c:v", "libx264", "-preset", "ultrafast", "-crf", "16", "-pix_fmt", "yuv420p", "-c:a", "aac", src])
    fc = ("[1:v]format=yuv420p[v];color=c=0x262626:s=1600x1000:r=30:d=13[bg];"
          "[bg][v]overlay=0:140:enable='gte(t,2.0)'[m1];color=c=white:s=8x12:d=13[w];"
          "[m1][w]overlay=2:2,format=yuv420p[vout]")
    _run([ffmpeg, "-y", "-v", "error", "-f", "lavfi", "-i", "color=c=black:s=16x16:d=13:r=30",
          "-i", src, "-filter_complex", fc, "-map", "[vout]",
          "-c:v", "libx264", "-preset", "ultrafast", "-crf", "16", scr])
    _run([ffmpeg, "-y", "-v", "error", "-i", src, "-af", "adelay=3200|3200,apad=whole_dur=13",
          "-t", "13", "-ar", "48000", "-ac", "2", "-c:a", "pcm_f32le", wav])
    fixture_s = time.time() - t_fix0

    t_ana0 = time.time()
    p_ana = _run([sys.executable, os.path.join(SCRIPTS, "analyze_recording.py"),
                  "--video", scr, "--audio", wav, "--out-dir", os.path.join(work_dir, f"measure_{repeat_index}"),
                  "--probe-from", "0.8"])
    ana = json.loads(p_ana.stdout.decode("utf-8"))
    analyze_s = time.time() - t_ana0

    bbox = ana["video_bbox_whx_y"]
    v_ss = float(ana["video_play_start"])
    a_ss = float(ana["audio"]["music_onset"])
    audio_ss_used = a_ss
    audio_used = wav
    align_used = False
    if not ana["audio_health"]["healthy"]:
        # 音频异常分支也走真实 align_audio.py 自修复
        aligned = os.path.join(work_dir, f"aligned_{repeat_index}.wav")
        _run([sys.executable, os.path.join(SCRIPTS, "align_audio.py"), "--clean", wav, "--duration", str(duration), "--out", aligned])
        audio_used, audio_ss_used, align_used = aligned, 0.0, True

    # 验证 captions 参数：中文 + 英文标签，覆盖三平台 CJK 字体选择
    with open(caps, "w", encoding="utf-8") as f:
        json.dump([{"start": 0.5, "end": 4.5, "tag": "CHAPTER 01", "text": "跨越平台的山与海", "yc": 420, "dark": True}], f, ensure_ascii=False)

    t_exp0 = time.time()
    p_exp = subprocess.run([sys.executable, os.path.join(SCRIPTS, "overlay_and_export.py"),
                            "--video", scr, "--video-ss", f"{v_ss:.3f}", "--audio", audio_used,
                            "--audio-ss", f"{audio_ss_used:.3f}", "--duration", str(duration),
                            "--crop", ana["crop_filter"], "--out-w", str(out_w), "--out-h", str(out_h),
                            "--out", out, "--captions", caps],
                           capture_output=True, text=True, encoding="utf-8", errors="ignore")
    if p_exp.returncode != 0:
        raise RuntimeError("overlay_and_export failed: " + p_exp.stderr[-2000:] + p_exp.stdout[-500:])
    export_s = time.time() - t_exp0

    probe = json.loads(_run([ffprobe, "-v", "error", "-show_entries",
                             "stream=codec_type,codec_name,width,height,r_frame_rate,sample_rate,channels:format=duration",
                             "-of", "json", out]).stdout.decode("utf-8"))
    vstreams = [s for s in probe["streams"] if s["codec_type"] == "video"]
    astreams = [s for s in probe["streams"] if s["codec_type"] == "audio"]
    vs = vstreams[0] if vstreams else {}
    dur_out = float(probe["format"]["duration"])
    dur_err_ms = abs(dur_out - duration) * 1000.0

    vol = subprocess.run([ffmpeg, "-hide_banner", "-i", out, "-af", "volumedetect", "-vn", "-f", "null", "-"],
                         capture_output=True, text=True, encoding="utf-8", errors="ignore")
    m_mean = re.findall(r"mean_volume:\s*([-\d.]+)\s*dB", vol.stderr)
    m_max = re.findall(r"max_volume:\s*([-\d.]+)\s*dB", vol.stderr)
    mean_vol = float(m_mean[-1]) if m_mean else -99.0
    max_vol = float(m_max[-1]) if m_max else 0.0

    sync_ms, corr_peak = _measure_sync_ms(out, src, duration, ffmpeg)

    raw_frame = _run([ffmpeg, "-v", "error", "-ss", "2.0", "-i", out, "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]).stdout
    frame = np.frombuffer(raw_frame, dtype=np.uint8).reshape(out_h, out_w, 3)
    # 左上角原模拟鼠标白块在信箱区 (2,2)，裁剪后不得残留纯白鼠标块；首行应有视频内容（非灰边）
    cursor_corner_mean = float(frame[0:6, 0:10].mean())
    top_row_std = float(frame[0:12].std())
    crop_match = (abs(bbox[0] - 1280) <= 8 and abs(bbox[1] - 720) <= 8 and abs(bbox[2]) <= 4 and abs(bbox[3] - 140) <= 6)
    letterbox_removed = crop_match and cursor_corner_mean < 225 and top_row_std > 12

    total_s = time.time() - t_start
    return {
        "repeat_index": repeat_index,
        "resolution_ok": (int(vs.get("width", 0)) == out_w and int(vs.get("height", 0)) == out_h and vs.get("r_frame_rate") == "30/1"),
        "width": vs.get("width"), "height": vs.get("height"), "fps": vs.get("r_frame_rate"),
        "audio_codec": astreams[0]["codec_name"] if astreams else None,
        "duration_out_s": round(dur_out, 3), "duration_err_ms": round(dur_err_ms, 2),
        "sync_offset_abs_ms": round(sync_ms, 2), "audio_corr_peak": round(corr_peak, 4),
        "mean_volume_db": mean_vol, "max_volume_db": max_vol,
        "crop_bbox": bbox, "crop_match": crop_match, "letterbox_removed": letterbox_removed,
        "audio_health_healthy": ana["audio_health"]["healthy"], "align_fallback_used": align_used,
        "fixture_s": round(fixture_s, 2), "analyze_s": round(analyze_s, 2),
        "export_s": round(export_s, 2), "total_s": round(total_s, 2),
        "out_size_bytes": os.path.getsize(out),
    }


class TestEndToEndPipeline(unittest.TestCase):
    def test_real_ffmpeg_pipeline_with_chinese_captions(self):
        with tempfile.TemporaryDirectory() as td:
            m = run_e2e_once(td, duration=6.0, repeat_index=0)
            self.assertTrue(m["resolution_ok"], m)
            self.assertTrue(m["crop_match"], m)
            self.assertTrue(m["letterbox_removed"], m)
            self.assertLessEqual(m["sync_offset_abs_ms"], 80.0, f"AV sync offset too high: {m}")
            self.assertGreaterEqual(m["audio_corr_peak"], 0.7, f"Audio correlation too low (content mismatch?): {m}")
            self.assertLessEqual(m["duration_err_ms"], 120.0, m)
            self.assertGreaterEqual(m["mean_volume_db"], -30.0, m)
            self.assertLessEqual(m["mean_volume_db"], -6.0, m)
            self.assertLess(m["max_volume_db"], 0.0, m)


if __name__ == "__main__":
    unittest.main()
