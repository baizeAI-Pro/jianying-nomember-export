"""跨平台系统音频回环录制（统一入口，输出 48kHz 立体声 float32 WAV 与 `started <ms>` 协议）。

后端：
- Windows：NAudio WASAPI Loopback（调用内置 record_loopback.ps1）。
- macOS：ScreenCaptureKit 原生系统音频（macOS 13+，swiftc 自动编译缓存，免虚拟声卡）；
         备选 AVFoundation 音频设备（如已安装 BlackHole 2ch，用 --device 指定）。
- Linux：PulseAudio `.monitor` 回环源（兼容 pipewire-pulse），用 `pactl` 自动定位默认输出 monitor。

所有后端输出均为 pcm_f32le，与 analyze_recording.py 的健康检查格式保持一致。
"""
import argparse
import hashlib
import os
import shutil
import signal
import subprocess
import sys
import time

from ffmpeg_path import find_ffmpeg, ffmpeg_has_device
from platform_io import default_cache_dir, detect_os, parse_avfoundation_devices, parse_pulse_short_sources

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))


def powershell_exe():
    return shutil.which("pwsh") or shutil.which("powershell") or "powershell"


def find_swiftc(run=None):
    w = shutil.which("swiftc")
    if w:
        return w
    run = run or subprocess.run
    try:
        p = run(["xcrun", "--find", "swiftc"], capture_output=True, text=True, timeout=15)
        if p.returncode == 0 and p.stdout.strip():
            return p.stdout.strip()
    except Exception:
        pass
    return None


def ensure_sck_binary(swiftc=None, cache_dir=None):
    """把 macos_sck_audio.swift 编译到用户缓存目录（按源码哈希缓存，只编译一次）。"""
    swiftc = swiftc or find_swiftc()
    if not swiftc:
        raise FileNotFoundError("swiftc not found. Install Xcode Command Line Tools (`xcode-select --install`), or use --backend avfoundation --device 'BlackHole 2ch'.")
    src = os.path.join(SCRIPT_DIR, "macos_sck_audio.swift")
    digest = hashlib.sha256(open(src, "rb").read()).hexdigest()[:12]
    cache_dir = cache_dir or os.path.join(default_cache_dir("macos"), "bin")
    os.makedirs(cache_dir, exist_ok=True)
    out_bin = os.path.join(cache_dir, f"sck_audio_{digest}")
    if os.path.exists(out_bin) and os.path.getsize(out_bin) > 0 and os.access(out_bin, os.X_OK):
        return out_bin
    tmp_out = out_bin + ".tmp"
    p = subprocess.run([swiftc, "-O", src, "-o", tmp_out], capture_output=True, text=True)
    if p.returncode != 0:
        if os.path.exists(tmp_out):
            os.remove(tmp_out)
        raise RuntimeError(f"Failed to compile macos_sck_audio.swift: {p.stderr[-1500:]}")
    os.replace(tmp_out, out_bin)
    return out_bin


def resolve_linux_pulse_source(device=None, run=None):
    if device:
        return device
    run = run or _default_run
    default_sink = None
    try:
        p = run(["pactl", "get-default-sink"])
        if p.returncode == 0:
            default_sink = (p.stdout or "").strip() or None
        ps = run(["pactl", "list", "short", "sources"])
        src = parse_pulse_short_sources(ps.stdout or "", default_sink)
        if src:
            return src
    except (FileNotFoundError, OSError) as e:
        raise RuntimeError(f"pactl unavailable: {e}") from e
    raise RuntimeError("No PulseAudio monitor source found. Check `pactl list short sources` and ensure pipewire-pulse/pulseaudio is running and output is not muted.")


def build_macos_avfoundation_audio_cmd(ffmpeg, out_path, seconds, device=None, device_list_text=None):
    audio_idx = None
    if device:
        if str(device).isdigit():
            audio_idx = int(device)
        else:
            devs = parse_avfoundation_devices(device_list_text or "")["audio"]
            for idx, name in devs:
                if device.lower() in name.lower():
                    audio_idx = idx
                    break
            if audio_idx is None:
                raise RuntimeError(f"Audio device '{device}' not found in avfoundation devices: {devs}")
    else:
        devs = parse_avfoundation_devices(device_list_text or "")["audio"]
        for idx, name in devs:
            if "blackhole" in name.lower() or "loopback" in name.lower() or "soundflower" in name.lower():
                audio_idx = idx
                break
        if audio_idx is None:
            raise RuntimeError("No BlackHole/loopback audio device found for AVFoundation fallback. Either grant Screen Recording permission so native ScreenCaptureKit works, or install BlackHole 2ch and pass --device 'BlackHole 2ch'.")
    return [ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-f", "avfoundation",
            "-i", f":{audio_idx}", "-t", str(seconds), "-ar", "48000", "-ac", "2", "-c:a", "pcm_f32le", out_path]


def build_linux_audio_cmd(ffmpeg, out_path, seconds, source, sample_rate=48000):
    return [ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-f", "pulse", "-i", source,
            "-t", str(seconds), "-ar", str(sample_rate), "-ac", "2", "-c:a", "pcm_f32le", out_path]


def _default_run(cmd, timeout=30):
    return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="ignore", timeout=timeout)


def record_audio(out_path, seconds=75, sample_rate=48000, device=None, backend="auto",
                 os_name=None, validate_only=False, started_timeout=30):
    os_name = detect_os(os_name)
    out_path = os.path.abspath(out_path)
    os.makedirs(os.path.dirname(out_path), exist_ok=True)

    if os_name == "windows":
        script = os.path.join(SCRIPT_DIR, "record_loopback.ps1")
        ps = powershell_exe()
        cmd = [ps, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", script,
               "-OutPath", out_path, "-Seconds", str(int(round(seconds)))]
        if validate_only:
            return {"os": os_name, "backend": "wasapi", "cmd": cmd, "validate_only": True}
        return _run_and_relay_start(cmd, started_timeout=started_timeout)

    if os_name == "linux":
        ffmpeg = find_ffmpeg()
        if backend in ("auto", "pulse") and (shutil.which("pactl") or validate_only):
            try:
                src = resolve_linux_pulse_source(device, run=None if not validate_only else _default_run)
            except RuntimeError:
                if not validate_only:
                    raise
                src = device or "<pulse-monitor>"
            cmd = build_linux_audio_cmd(ffmpeg, out_path, seconds, src, sample_rate)
            if validate_only:
                return {"os": os_name, "backend": "pulse", "source": src, "cmd": cmd, "validate_only": True}
            return _run_and_emit_on_spawn(cmd, seconds, started_timeout)
        raise RuntimeError(f"Unsupported Linux audio backend '{backend}'. Install pulseaudio-utils / pipewire-pulse (providing pactl + ffmpeg pulse input).")

    if os_name == "macos":
        # 显式 avfoundation 或显式给了非数字名称/BlackHole 设备 -> 走 AVFoundation
        if backend == "avfoundation" or (device and backend != "sck"):
            ffmpeg = find_ffmpeg()
            list_text = None
            if not str(device or "").isdigit() and not validate_only:
                p = _default_run([ffmpeg, "-hide_banner", "-f", "avfoundation", "-list_devices", "true", "-i", ""], timeout=15)
                list_text = (p.stderr or "") + (p.stdout or "")
            try:
                cmd = build_macos_avfoundation_audio_cmd(ffmpeg, out_path, seconds, device, list_text)
            except RuntimeError:
                if not validate_only:
                    raise
                cmd = [ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-f", "avfoundation",
                       "-i", f":{device if str(device or '').isdigit() else 1}", "-t", str(seconds),
                       "-ar", "48000", "-ac", "2", "-c:a", "pcm_f32le", out_path]
            if validate_only:
                return {"os": os_name, "backend": "avfoundation", "cmd": cmd, "validate_only": True}
            return _run_and_emit_on_spawn(cmd, seconds, started_timeout)
        # 原生 ScreenCaptureKit（macOS 13+）
        swiftc = find_swiftc()
        if validate_only:
            return {"os": os_name, "backend": "sck", "swiftc": swiftc or "", "cmd": [f"sck_audio_binary", "--out", out_path, "--seconds", str(seconds)], "validate_only": True}
        if backend == "sck" and not swiftc:
            raise FileNotFoundError("swiftc missing for --backend sck. Run xcode-select --install or pass --backend avfoundation --device 'BlackHole 2ch'.")
        if swiftc:
            try:
                binary = ensure_sck_binary(swiftc)
                cmd = [binary, "--out", out_path, "--seconds", str(seconds)]
                res = _run_and_relay_start(cmd, started_timeout=started_timeout, file_check=out_path)
                if res["ok"] and os.path.exists(out_path) and os.path.getsize(out_path) > 10000:
                    res["backend"] = "sck"
                    return res
                err_tail = res.get("stderr_tail", "")
            except Exception as e:
                err_tail = str(e)
            # SCK 权限拒绝或失败时：若系统已有 BlackHole 则自动降级
            ffmpeg = find_ffmpeg()
            p = _default_run([ffmpeg, "-hide_banner", "-f", "avfoundation", "-list_devices", "true", "-i", ""], timeout=15)
            list_text = (p.stderr or "") + (p.stdout or "")
            try:
                avf_cmd = build_macos_avfoundation_audio_cmd(ffmpeg, out_path, seconds, device, list_text)
            except RuntimeError as e:
                raise RuntimeError(
                    f"ScreenCaptureKit audio failed (likely missing Screen Recording permission): {err_tail}\n"
                    f"Fix: 1) 系统设置 → 隐私与安全性 → 屏幕录制与系统录音，勾选运行终端/宿主 App 后重试；\n"
                    f"   2) 或安装 BlackHole 2ch (brew install blackhole-2ch) 并配置多输出设备后加 --device 'BlackHole 2ch'。原始错误: {e}"
                )
            res = _run_and_emit_on_spawn(avf_cmd, seconds, started_timeout)
            res["backend"] = "avfoundation"
            return res
        raise RuntimeError("Neither swiftc (Xcode Command Line Tools) nor --device 'BlackHole 2ch' is available on macOS.")


def _popen_kwargs():
    return {"start_new_session": True} if os.name != "nt" else {}


def _kill_tree(proc):
    if proc.poll() is not None:
        return
    try:
        if os.name != "nt":
            os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
        else:
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True)
    except Exception:
        try:
            proc.kill()
        except Exception:
            pass


def _run_and_relay_start(cmd, started_timeout=30, file_check=None):
    """非阻塞流式读取子进程 stdout（守护线程+队列），一旦出现 `started <ms>` 立即向上层打印。

    超时未收到 started 或任何异常都会强杀整个进程组并回收子进程，杜绝孤儿进程与永久挂起。
    """
    import queue
    import threading
    t0 = time.time()
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, bufsize=1, **_popen_kwargs())
    started_ms = None
    stderr_chunks = []
    q = queue.Queue()
    try:
        def drain_out():
            for line in proc.stdout:
                q.put(line)
            q.put(None)

        def drain_err():
            for line in proc.stderr:
                stderr_chunks.append(line)
                if len(stderr_chunks) > 100:
                    stderr_chunks.pop(0)

        threading.Thread(target=drain_out, daemon=True).start()
        threading.Thread(target=drain_err, daemon=True).start()

        deadline = time.time() + started_timeout
        while started_ms is None and time.time() < deadline:
            try:
                line = q.get(timeout=min(0.1, max(0.01, deadline - time.time())))
            except queue.Empty:
                if proc.poll() is not None:
                    break
                continue
            if line is None:
                break
            s = line.strip()
            if s:
                print(s, flush=True)
                if s.startswith("started "):
                    try:
                        started_ms = int(float(s.split()[1]))
                    except (ValueError, IndexError):
                        started_ms = int(time.time() * 1000)

        if started_ms is None:
            _kill_tree(proc)
            try:
                proc.wait(timeout=5)
            except Exception:
                pass
            return {"ok": False, "returncode": proc.returncode if proc.returncode is not None else -9,
                    "audio_start_ms": None, "stderr_tail": "".join(stderr_chunks)[-2000:], "error": "started_timeout"}

        # started 之后继续消费 stdout 并等待自然结束（超时则强杀）
        proc_deadline = time.time() + max(60, started_timeout * 20)
        eof_seen = False
        while time.time() < proc_deadline:
            if not eof_seen:
                try:
                    line = q.get(timeout=0.2)
                    if line is None:
                        eof_seen = True
                    else:
                        s = line.strip()
                        if s:
                            print(s, flush=True)
                except queue.Empty:
                    pass
            if proc.poll() is not None and (eof_seen or q.empty()):
                break
        else:
            _kill_tree(proc)
        rc = proc.wait(timeout=10)
        if rc != 0:
            return {"ok": False, "returncode": rc, "audio_start_ms": started_ms, "stderr_tail": "".join(stderr_chunks)[-2000:], "elapsed": round(time.time() - t0, 2)}
        return {"ok": True, "returncode": 0, "audio_start_ms": started_ms, "stderr_tail": "".join(stderr_chunks)[-500:], "elapsed": round(time.time() - t0, 2)}
    except Exception:
        _kill_tree(proc)
        raise
    finally:
        for pipe in (proc.stdout, proc.stderr):
            try:
                if pipe:
                    pipe.close()
            except Exception:
                pass


def _run_and_emit_on_spawn(cmd, seconds, started_timeout=30):
    t0 = time.time()
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, **_popen_kwargs())
    try:
        time.sleep(0.15)
        if proc.poll() is not None:
            _, err = proc.communicate()
            return {"ok": False, "returncode": proc.returncode, "audio_start_ms": None, "stderr_tail": (err or "")[-2000:]}
        start_ms = int((t0 + 0.15) * 1000)
        print(f"started {start_ms}", flush=True)
        _, err = proc.communicate(timeout=max(seconds + 30, started_timeout + seconds))
        ok = proc.returncode == 0
        return {"ok": ok, "returncode": proc.returncode, "audio_start_ms": start_ms, "stderr_tail": (err or "")[-1500:], "elapsed": round(time.time() - t0, 2)}
    except Exception:
        _kill_tree(proc)
        raise


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description="Cross-platform system audio loopback recorder")
    ap.add_argument("--out", default="", help="输出 WAV 路径（pcm_f32le 48kHz stereo）")
    ap.add_argument("--seconds", type=float, default=75)
    ap.add_argument("--sample-rate", type=int, default=48000)
    ap.add_argument("--device", default=None, help="Linux PulseAudio source 名，或 macOS AVFoundation 设备名/索引")
    ap.add_argument("--backend", default="auto", help="auto / wasapi / sck / avfoundation / pulse")
    ap.add_argument("--validate-only", action="store_true")
    ap.add_argument("--simulate-os", default=None, help=argparse.SUPPRESS)
    args = ap.parse_args()
    if not args.out and not args.validate_only:
        ap.error("--out is required")
    out = args.out or os.path.join(os.path.expanduser("~"), "jy_audio_validate.wav")
    try:
        res = record_audio(out, args.seconds, args.sample_rate, args.device, args.backend,
                           os_name=args.simulate_os, validate_only=args.validate_only)
    except Exception as e:
        print(f"ERROR: {e}", file=sys.stderr)
        raise SystemExit(2)
    if args.validate_only:
        import json
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return
    if not res.get("ok"):
        print(f"ERROR: audio recording failed rc={res.get('returncode')}: {res.get('stderr_tail')}", file=sys.stderr)
        raise SystemExit(3)


if __name__ == "__main__":
    main()
