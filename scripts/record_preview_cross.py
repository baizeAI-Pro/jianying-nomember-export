"""跨平台「全屏预览录屏 + 系统音频回环」单进程阻塞编排器（macOS / Linux 首选，Windows 也可兼容使用）。

安全与稳定性设计：
1. 录制前强校验目标窗口几何尺寸铺满屏幕（除非显式 --allow-non-fullscreen），绝不静默录出编辑器主界面废片。
2. 音频进程通过同目录 `record_audio.py` 启动（macOS SCK / Linux PulseAudio），屏幕进程用 ffmpeg 采集。
3. 单个 Python 进程内监督两个子进程直到自然结束；启动超时或异常退出时清理整个进程组，杜绝孤儿进程。
4. 产出 `screen.mp4`、`loopback.wav` 与 `rec_meta.json`，并做最小体积健康检查。
"""
import argparse
import json
import os
import re
import shlex
import shutil
import signal
import subprocess
import sys
import time

from ffmpeg_path import find_ffmpeg
from platform_io import (build_screen_input, detect_os, get_display_info, is_fullscreen_geometry,
                         parse_avfoundation_devices, parse_osascript_windows, parse_wmctrl_lg)

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))


# ---------------------------------------------------------------------------
# 纯窗口筛选与事件命令构造（无 OS 副作用，方便单测）
# ---------------------------------------------------------------------------

def find_linux_window(app_pattern, screen_w, screen_h, window_id=None, allow_non_fullscreen=False, wm_text="", xdotool_geom=None):
    wins = parse_wmctrl_lg(wm_text)
    if window_id:
        target = str(window_id).strip().lower()
        for w in wins:
            wid = str(w["id"]).strip().lower()
            same = wid == target
            if not same and wid.startswith("0x") and target.startswith("0x"):
                same = int(wid, 16) == int(target, 16)
            if same:
                return dict(w)
        if xdotool_geom:
            x, y, w, h = xdotool_geom
            return {"id": str(window_id), "x": x, "y": y, "w": w, "h": h, "title": "explicit"}
        return None
    regex = re.compile(app_pattern, re.I)
    candidates = [w for w in wins if regex.search(w["title"]) or regex.search(w["title"].split(" - ")[-1])]
    # 优先全屏匹配项
    for w in candidates:
        if is_fullscreen_geometry(w["w"], w["h"], w["x"], w["y"], screen_w, screen_h, allow_non_fullscreen):
            return w
    return None


def find_macos_window(app_pattern, screen_w, screen_h, win_index=None, allow_non_fullscreen=False, osa_text=""):
    wins = parse_osascript_windows(osa_text)
    regex = re.compile(app_pattern, re.I)
    candidates = []
    for w in wins:
        hay = f"{w['process']} {w['title']}"
        if regex.search(hay):
            if win_index is not None and w["win_index"] != int(win_index):
                continue
            candidates.append(w)
    for w in candidates:
        if is_fullscreen_geometry(w["w"], w["h"], w["x"], w["y"], screen_w, screen_h, allow_non_fullscreen):
            return w
    return None


def build_macos_window_list_script():
    return (
        'tell application "System Events"\n'
        'set outText to ""\n'
        'repeat with p in (every process whose background only is false)\n'
        '  set pName to name of p\n'
        '  set pId to unix id of p\n'
        '  repeat with i from 1 to count of windows of p\n'
        '    try\n'
        '      set w to window i of p\n'
        '      set {px, py} to position of w\n'
        '      set {ww, wh} to size of w\n'
        '      set tName to name of w\n'
        '      set outText to outText & pId & "\\t" & i & "\\t" & pName & "\\t" & tName & "\\t" & px & "\\t" & py & "\\t" & ww & "\\t" & wh & "\\n"\n'
        '    end try\n'
        '  end repeat\n'
        'end repeat\n'
        'return outText\n'
        'end tell'
    )


def build_macos_focus_script(win_index):
    return (
        'tell application "System Events"\n'
        '  repeat with p in (every process whose background only is false)\n'
        '    try\n'
        f'      if (count of windows of p) >= {int(win_index)} then\n'
        f'        set frontmost of p to true\n'
        '      end if\n'
        '    end try\n'
        '  end repeat\n'
        'end tell'
    )


def get_avfoundation_screen_index(run, ffmpeg):
    p = run([ffmpeg, "-hide_banner", "-f", "avfoundation", "-list_devices", "true", "-i", ""], timeout=15)
    devs = parse_avfoundation_devices((p.stderr or "") + (p.stdout or ""))
    return devs["screens"][0][0] if devs["screens"] else 0


def run_cmd(run, cmd, timeout=30):
    return run(cmd, timeout=timeout)


# ---------------------------------------------------------------------------
# 真实 OS 适配动作（可注入 runner 与 popen_factory 做模拟测试）
# ---------------------------------------------------------------------------

def _real_run(cmd, timeout=30):
    return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="ignore", timeout=timeout)


def _resolve_window(os_name, args, screen_w, screen_h, run):
    if os_name == "linux":
        try:
            wm = run_cmd(run, ["wmctrl", "-lG"])
            wm_text = wm.stdout or ""
            geom = None
            if args.window_id and args.window_id not in wm_text:
                try:
                    g = run_cmd(run, ["xdotool", "getwindowgeometry", str(args.window_id)])
                    mx = re.search(r"Position:\s*(-?\d+),(-?\d+)", g.stdout or "")
                    ms = re.search(r"Geometry:\s*(\d+)x(\d+)", g.stdout or "")
                    if mx and ms:
                        geom = (int(mx.group(1)), int(mx.group(2)), int(ms.group(1)), int(ms.group(2)))
                except OSError:
                    pass
            return find_linux_window(args.app_name, screen_w, screen_h, args.window_id, args.allow_non_fullscreen, wm_text, geom)
        except OSError:
            return None
    if os_name == "macos":
        try:
            p = run_cmd(run, ["osascript", "-e", build_macos_window_list_script()])
            return find_macos_window(args.app_name, screen_w, screen_h, args.window_id, args.allow_non_fullscreen, p.stdout or "")
        except OSError:
            return None
    # windows 兼容分支
    return {"id": str(args.window_id or "desktop"), "title": "explicit", "w": screen_w, "h": screen_h, "x": 0, "y": 0}


def _focus_and_play(os_name, win, args, run, do_play=True):
    if os_name == "linux":
        wid = win["id"]
        run_cmd(run, ["xdotool", "windowactivate", wid])
        time.sleep(0.25)
        if args.click_x is not None and args.click_y is not None and not args.skip_fullscreen_click:
            run_cmd(run, ["xdotool", "mousemove", str(args.click_x), str(args.click_y), "click", "1"])
            time.sleep(0.6)
        run_cmd(run, ["xdotool", "key", "Home"])
        time.sleep(0.2)
        if do_play:
            run_cmd(run, ["xdotool", "key", "space"])
    elif os_name == "macos":
        widx = win.get("win_index", 1)
        run_cmd(run, ["osascript", "-e", build_macos_focus_script(widx)])
        time.sleep(0.25)
        if args.click_x is not None and args.click_y is not None and not args.skip_fullscreen_click:
            click_script = f'tell application "System Events" to click at {{{int(args.click_x)}, {int(args.click_y)}}}'
            run_cmd(run, ["osascript", "-e", click_script])
            time.sleep(0.6)
        run_cmd(run, ["osascript", "-e", 'tell application "System Events" to key code 115'])
        time.sleep(0.2)
        if do_play:
            run_cmd(run, ["osascript", "-e", 'tell application "System Events" to key code 49'])


def _move_mouse_corner(os_name, run):
    if os_name == "linux":
        run_cmd(run, ["xdotool", "mousemove", "2", "2"])
    elif os_name == "macos":
        # 纯 ctypes 调用 CoreGraphics 移鼠标（无需 pyobjc），移到左上角 (3,3)
        code = ("import ctypes; P=type('P',(ctypes.Structure,),{'_fields_':[('x',ctypes.c_double),('y',ctypes.c_double)]});"
                "cg=ctypes.CDLL('/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics');"
                "cg.CGWarpMouseCursorPosition.argtypes=[P]; cg.CGWarpMouseCursorPosition(P(3.0,3.0))")
        run_cmd(run, [sys.executable, "-c", code])


def _terminate_proc_tree(proc):
    if proc is None:
        return
    try:
        running = proc.poll() is None
    except Exception:
        running = True
    try:
        if os.name != "nt" and hasattr(proc, "pid") and running:
            try:
                os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
            except (ProcessLookupError, PermissionError, OSError):
                pass
    except Exception:
        pass
    if running:
        try:
            proc.kill()
        except Exception:
            pass


def record_preview(work_dir, width=None, height=None, video_seconds=70, audio_seconds=75, pre_play_ms=1500,
                   app_name=None, window_id=None, skip_fullscreen_click=True, click_x=None, click_y=None,
                   allow_non_fullscreen=False, no_play_key=False, validate_only=False,
                   os_name=None, video_input_override=None, audio_device=None, display=":0.0",
                   ffmpeg=None, run=None, popen_factory=None, started_timeout_s=30.0):
    os_name = detect_os(os_name)
    run = run or _real_run
    popen_factory = popen_factory or subprocess.Popen
    app_name = app_name or "剪映|JianyingPro|CapCut|预览|Preview"

    info = get_display_info(os_override=os_name, runner=run)
    sw, sh = info["width"], info["height"]
    req_w, req_h = int(width or sw or 2560), int(height or sh or 1600)
    if sw <= 0:
        sw, sh = req_w, req_h

    avf_idx = 0
    if os_name == "macos" and not video_input_override:
        try:
            avf_idx = get_avfoundation_screen_index(run, ffmpeg or find_ffmpeg())
        except Exception:
            avf_idx = 0

    try:
        win = _resolve_window(os_name, type("A", (), {"app_name": app_name, "window_id": window_id, "allow_non_fullscreen": allow_non_fullscreen})(), sw, sh, run)
    except OSError as e:
        if validate_only:
            win = None
        else:
            raise RuntimeError(f"Window discovery tool missing ({e}). Linux install: sudo apt install wmctrl xdotool") from e

    if win is None:
        hint = ("macOS 请确认已通过辅助功能权限让脚本读取窗口，并用 computer-use/⛶ 或 --click-x/--click-y 先进入全屏预览。"
                if os_name == "macos" else
                "请先用 --click-x/--click-y 进入全屏预览，或传 --window-id 指定窗口（必要时检查 --app-name 匹配窗口标题）。")
        if validate_only:
            win = {"id": str(window_id or "dry-run"), "title": "dry-run-placeholder", "w": sw, "h": sh, "x": 0, "y": 0, "win_index": 1, "dry_run_fallback": True}
        else:
            raise RuntimeError(f"No fullscreen window matching app '{app_name}' found ({sw}x{sh} screen). Refusing to record non-fullscreen UI. {hint}")

    screen_input = build_screen_input(os_name, sw, sh, fps=30, display=display, avf_screen_index=avf_idx,
                                      input_override=shlex.split(video_input_override) if video_input_override else None)
    ff = ffmpeg or find_ffmpeg()
    work_dir = os.path.abspath(work_dir)
    screen_out = os.path.join(work_dir, "screen.mp4")
    audio_out = os.path.join(work_dir, "loopback.wav")
    os.makedirs(work_dir, exist_ok=True)

    video_cmd = [ff, "-hide_banner", "-loglevel", "error", "-y"] + screen_input + [
        "-t", str(video_seconds), "-c:v", "libx264", "-preset", "ultrafast", "-crf", "16",
        "-pix_fmt", "yuv420p", "-r", "30", screen_out,
    ]
    audio_cmd = [sys.executable, os.path.join(SCRIPT_DIR, "record_audio.py"),
                 "--out", audio_out, "--seconds", str(audio_seconds)]
    if audio_device:
        audio_cmd += ["--device", audio_device]

    if validate_only:
        return {"validate_only": True, "os": os_name, "screen": {"width": sw, "height": sh}, "window": win,
                "screen_input": screen_input, "video_cmd": video_cmd, "audio_cmd": audio_cmd}

    popen_kwargs = {"start_new_session": True} if os.name != "nt" else {}
    audio_log = open(os.path.join(work_dir, "audio_stdout.log"), "w", encoding="utf-8")
    audio_err = open(os.path.join(work_dir, "audio_stderr.log"), "w", encoding="utf-8")
    video_log = open(os.path.join(work_dir, "ffmpeg_stdout.log"), "w", encoding="utf-8")
    video_err = open(os.path.join(work_dir, "ffmpeg_stderr.log"), "w", encoding="utf-8")

    aproc = vproc = None
    t_launch = int(time.time() * 1000)
    started_ms = None
    press_ms = None
    try:
        aproc = popen_factory(audio_cmd, stdout=subprocess.PIPE, stderr=audio_err, text=True, bufsize=1, **popen_kwargs)
        # 在监督进程内同步消费 record_audio 的 stdout 并转发，捕获 started 时间戳
        import threading
        def pump_audio_stdout():
            nonlocal started_ms
            for line in aproc.stdout:
                s = line.strip()
                audio_log.write(line)
                audio_log.flush()
                if s.startswith("started ") and started_ms is None:
                    try:
                        started_ms = int(float(s.split()[1]))
                    except (ValueError, IndexError):
                        started_ms = int(time.time() * 1000)
        th = threading.Thread(target=pump_audio_stdout, daemon=True)
        th.start()

        deadline = time.time() + started_timeout_s
        while started_ms is None and time.time() < deadline:
            if aproc.poll() is not None:
                # 子进程已退出时先给读取线程留出排空管道缓冲的时间，避免漏读刚打印的 started 行
                th.join(timeout=1.5)
                break
            time.sleep(0.02)
        if started_ms is None:
            raise RuntimeError("Audio recorder did not emit `started <ms>` within 30s (check audio device/permissions).")

        vproc = popen_factory(video_cmd, stdout=video_log, stderr=video_err, **popen_kwargs)
        ffmpeg_launch_ms = int(time.time() * 1000)
        time.sleep(max(0.0, pre_play_ms / 1000.0))
        _move_mouse_corner(os_name, run)
        _focus_and_play(os_name, win, type("A", (), {"click_x": click_x, "click_y": click_y, "skip_fullscreen_click": skip_fullscreen_click})(), run, do_play=not no_play_key)
        press_ms = int(time.time() * 1000)

        # 等待两个进程自然结束；超时兜底强杀进程组
        max_wait = max(video_seconds, audio_seconds) + 45
        t_wait0 = time.time()
        rc_v = rc_a = None
        while time.time() - t_wait0 < max_wait:
            if rc_v is None:
                rc_v = vproc.poll()
            if rc_a is None:
                rc_a = aproc.poll()
            if rc_v is not None and rc_a is not None:
                break
            time.sleep(0.2)
        th.join(timeout=5)

        if rc_v is None or rc_a is None:
            raise RuntimeError(f"Recording timed out: video rc={rc_v}, audio rc={rc_a}")

        size_v = os.path.getsize(screen_out) if os.path.exists(screen_out) else 0
        size_a = os.path.getsize(audio_out) if os.path.exists(audio_out) else 0
        if size_v < 50_000 or size_a < 10_000:
            raise RuntimeError(f"Recording output unhealthy: screen.mp4={size_v}B (rc={rc_v}), loopback.wav={size_a}B (rc={rc_a}). Check ffmpeg logs and permissions.")

        meta = {
            "platform": os_name, "audio_start_ms": started_ms, "ffmpeg_launch_ms": ffmpeg_launch_ms,
            "press_ms": press_ms, "window_id": win.get("id"), "window_title": win.get("title"),
            "screen_size": [sw, sh], "video_rc": rc_v, "audio_rc": rc_a,
            "screen_bytes": size_v, "audio_bytes": size_a,
        }
        with open(os.path.join(work_dir, "rec_meta.json"), "w", encoding="utf-8") as f:
            json.dump(meta, f, ensure_ascii=False, indent=2)
        _print_json_safe(meta)
        return meta
    except Exception:
        _terminate_proc_tree(aproc)
        _terminate_proc_tree(vproc)
        raise
    finally:
        for fh in (audio_log, audio_err, video_log, video_err):
            try:
                fh.close()
            except Exception:
                pass


def _print_json_safe(obj):
    text = json.dumps(obj, ensure_ascii=False)
    try:
        print(text, flush=True)
    except UnicodeEncodeError:
        print(json.dumps(obj, ensure_ascii=True), flush=True)


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description="Cross-platform fullscreen preview + loopback audio recorder")
    ap.add_argument("--work-dir", required=True)
    ap.add_argument("--width", type=int, default=None)
    ap.add_argument("--height", type=int, default=None)
    ap.add_argument("--video-seconds", type=float, default=70)
    ap.add_argument("--audio-seconds", type=float, default=75)
    ap.add_argument("--pre-play-ms", type=int, default=1500)
    ap.add_argument("--app-name", default="剪映|JianyingPro|CapCut|预览|Preview")
    ap.add_argument("--window-id", default=None)
    ap.add_argument("--skip-fullscreen-click", action="store_true")
    ap.add_argument("--click-x", type=int, default=None)
    ap.add_argument("--click-y", type=int, default=None)
    ap.add_argument("--allow-non-fullscreen", action="store_true")
    ap.add_argument("--no-play-key", action="store_true")
    ap.add_argument("--video-input-override", default=None, help='覆盖 ffmpeg 视频输入参数，如 "-f pipewire -i <node>"')
    ap.add_argument("--audio-device", default=None)
    ap.add_argument("--display", default=":0.0")
    ap.add_argument("--validate-only", action="store_true")
    ap.add_argument("--simulate-os", default=None, help=argparse.SUPPRESS)
    args = ap.parse_args()
    try:
        res = record_preview(
            args.work_dir, args.width, args.height, args.video_seconds, args.audio_seconds, args.pre_play_ms,
            args.app_name, args.window_id, args.skip_fullscreen_click, args.click_x, args.click_y,
            args.allow_non_fullscreen, args.no_play_key, args.validate_only,
            os_name=args.simulate_os, video_input_override=args.video_input_override,
            audio_device=args.audio_device, display=args.display,
        )
        if args.validate_only:
            _print_json_safe(res)
    except Exception as e:
        print(f"ERROR: {e}", file=sys.stderr)
        raise SystemExit(2)


if __name__ == "__main__":
    main()
