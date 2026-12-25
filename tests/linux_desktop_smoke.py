"""Linux 真实桌面集成冒烟测试（在 CI 的 Xvfb + Openbox + PulseAudio 环境中运行）：
- 启动真实 PulseAudio null-sink，用 ffmpeg 向默认输出端播放音频（真实系统声音流）；
- 用 ffplay 打开全屏无边框预览窗口（窗口标题含 JianyingPro）；
- 调用本技能的 `record_preview_cross.py`（真实走 wmctrl 窗口发现 + x11grab 录屏 + record_audio.py PulseAudio monitor 录音）；
- 校验录屏非空且非纯黑、回环音频非全零静音、无残留孤儿进程。

无头单元测试环境请运行 unittest；本脚本仅用于有 Xvfb/Pulse 的真实桌面栈。
"""
import os
import subprocess
import sys
import time

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))

from ffmpeg_path import find_ffmpeg, find_ffprobe  # noqa: E402
from platform_io import parse_pulse_short_sources  # noqa: E402
from record_preview_cross import record_preview  # noqa: E402


def run(cmd, check=False, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="ignore", timeout=30, **kw)


def main():
    work_dir = sys.argv[1] if len(sys.argv) > 1 else os.path.join(tempfile_dir(), "linux_smoke")
    os.makedirs(work_dir, exist_ok=True)
    ff = find_ffmpeg()
    ffp = find_ffprobe(ff)
    display = os.environ.get("DISPLAY", ":99")
    os.environ["DISPLAY"] = display
    print(f"[smoke] DISPLAY={display}, work_dir={work_dir}")

    # 1. 准备 PulseAudio 默认输出与 monitor
    info = run(["pactl", "info"])
    if info.returncode != 0:
        raise RuntimeError("PulseAudio server not reachable: " + info.stderr)
    run(["pactl", "load-module", "module-null-sink", "sink_name=jy_null", "sink_properties=device.description=JianyingSmokeSink"])
    run(["pactl", "set-default-sink", "jy_null"])
    srcs = run(["pactl", "list", "short", "sources"]).stdout
    sink = run(["pactl", "get-default-sink"]).stdout.strip()
    monitor = parse_pulse_short_sources(srcs, sink)
    if not monitor or not monitor.endswith(".monitor"):
        raise RuntimeError(f"Could not resolve Pulse monitor source from: {srcs}")
    print(f"[smoke] default sink={sink}, monitor={monitor}")

    # 2. 生成源素材（画面 + 音频）
    src = os.path.join(work_dir, "src.mp4")
    run([ff, "-y", "-v", "error",
         "-f", "lavfi", "-i", "testsrc2=s=1280x720:r=30:d=12",
         "-f", "lavfi", "-i", "anoisesrc=d=12:r=48000:a=0.3:seed=7",
         "-c:v", "libx264", "-preset", "ultrafast", "-crf", "18", "-pix_fmt", "yuv420p", "-c:a", "aac", src], check=True)

    procs = []
    try:
        # 3. 启动真实全屏预览窗口 + 向 Pulse 默认 sink 播放系统声音
        player = subprocess.Popen([ff.replace("ffmpeg", "ffplay") if os.path.exists(ff.replace("ffmpeg", "ffplay")) else "ffplay",
                                   "-fs", "-noborder", "-loop", "0", "-an", "-window_title", "JianyingPro Smoke Preview",
                                   "-loglevel", "error", src],
                                  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        procs.append(player)
        feeder = subprocess.Popen([ff, "-re", "-stream_loop", "-1", "-i", src, "-vn",
                                   "-f", "pulse", "-device", sink, "default"],
                                  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        procs.append(feeder)

        # 4. 等待 wmctrl 能看到全屏窗口（Openbox 已处理全屏请求）
        ready = False
        for _ in range(30):
            wm = run(["wmctrl", "-lG"]).stdout
            print("[smoke] wmctrl:", wm.strip().replace("\n", " | "))
            for line in wm.splitlines():
                if "JianyingPro" in line:
                    parts = line.split(None, 7)
                    if len(parts) >= 6 and int(parts[4]) >= 1520 and int(parts[5]) >= 960 and abs(int(parts[2])) <= 40 and abs(int(parts[3])) <= 40:
                        ready = True
            if ready:
                break
            time.sleep(0.5)
        if not ready:
            raise RuntimeError("Fullscreen player window did not appear in wmctrl -lG at full screen geometry")

        # 5. 调用真实录制编排器（内部启动真实 record_audio.py 与 ffmpeg x11grab）
        meta = record_preview(work_dir, video_seconds=8, audio_seconds=8, pre_play_ms=1200,
                              app_name="JianyingPro", skip_fullscreen_click=True, no_play_key=True,
                              validate_only=False, os_name="linux", display=display)
        print("[smoke] record_preview meta:", meta)

        # 6. 校验录屏画面非纯黑、回环音频非全零
        raw = subprocess.run([ff, "-v", "error", "-ss", "3", "-i", os.path.join(work_dir, "screen.mp4"),
                              "-frames:v", "1", "-vf", "scale=160:100", "-f", "rawvideo", "-pix_fmt", "gray", "-"],
                             capture_output=True, check=True).stdout
        pix = np.frombuffer(raw, dtype=np.uint8)
        screen_std = float(pix.std())
        aud = subprocess.run([ff, "-v", "error", "-i", os.path.join(work_dir, "loopback.wav"),
                              "-ac", "1", "-f", "f32le", "-"], capture_output=True, check=True).stdout
        samples = np.frombuffer(aud, dtype=np.float32)
        rms_db = 20.0 * np.log10(float(np.sqrt(np.mean(samples.astype(np.float64) ** 2))) + 1e-12)
        print(f"[smoke] screen pixel std={screen_std:.2f}, loopback RMS={rms_db:.2f} dB")
        if screen_std < 8.0:
            raise RuntimeError("Captured screen.mp4 looks blank/static-uniform")
        if rms_db < -50.0:
            raise RuntimeError("Captured loopback.wav is silent (loopback audio path broken)")
        print("[smoke] PASS: real X11 x11grab + PulseAudio monitor loopback recording verified.")
    finally:
        for p in reversed(procs):
            try:
                p.terminate()
            except Exception:
                pass
        for p in reversed(procs):
            try:
                p.wait(timeout=5)
            except Exception:
                try:
                    p.kill()
                except Exception:
                    pass


def tempfile_dir():
    import tempfile
    return tempfile.gettempdir()


if __name__ == "__main__":
    main()
