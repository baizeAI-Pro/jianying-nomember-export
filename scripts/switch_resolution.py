"""跨平台分辨率切换 / 查询 / 恢复（失败自动回退原生分辨率并返回退出码 0）。

Windows：委托已实测的 switch_resolution.ps1（Win32 DEVMODE）。
macOS：若安装 displayplacer 则按其模式切换；否则（Retina 原生高分辨率）自动回退并返回实际分辨率。
Linux：X11 下用 xrandr 切换并核对；不支持的模式或 Wayland 下自动回退并返回实际分辨率。

输出 JSON 结构与 switch_resolution.ps1 对齐。
"""
import argparse
import json
import os
import subprocess
import sys

from platform_io import default_cache_dir, detect_os, get_display_info, parse_displayplacer_list, parse_xrandr_query


def default_state_file(os_name=None):
    os_name = os_name or detect_os()
    if os_name == "windows":
        return os.path.join(os.environ.get("TEMP", os.path.expanduser("~")), "jianying_nomember_orig_display.json")
    return os.path.join(default_cache_dir(os_name), "orig_display.json")


def _run_cmd(run, cmd, timeout=30):
    return run(cmd, timeout=timeout)


def _read_state(path):
    if path and os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
        return {"width": int(d["width"]), "height": int(d["height"]), "freq": int(d.get("freq", 60))}
    return None


def _write_state(path, d):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(d, f)


def _query_current(os_name, run):
    if os_name == "macos":
        info = get_display_info(os_override="macos", runner=run)
        return {"width": info["width"], "height": info["height"], "freq": 60}
    if os_name == "linux":
        try:
            p = run(["xrandr", "--query"])
            xr = parse_xrandr_query(p.stdout or "")
        except OSError:
            xr = {"width": 0, "height": 0, "output": None, "modes": []}
        if xr["width"]:
            return {"width": xr["width"], "height": xr["height"], "freq": 60, "output": xr["output"], "modes": xr["modes"]}
        info = get_display_info(os_override="linux", runner=run)
        return {"width": info["width"], "height": info["height"], "freq": 60, "output": None, "modes": []}
    info = get_display_info(os_override="windows", runner=run)
    return {"width": info["width"], "height": info["height"], "freq": 60}


def do_switch(action, width=2560, height=1600, state_file=None, os_name=None, run=None):
    os_name = detect_os(os_name)
    action = action.capitalize()
    if action not in ("Query", "Set", "Restore"):
        raise ValueError(f"Unsupported action: {action}")
    state_file = state_file or default_state_file(os_name)

    if os_name == "windows" and run is None:
        script = os.path.join(os.path.dirname(os.path.abspath(__file__)), "switch_resolution.ps1")
        ps = "pwsh" if _which("pwsh") else "powershell"
        cmd = [ps, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", script,
               "-Action", action, "-Width", str(width), "-Height", str(height), "-StateFile", state_file]
        p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="ignore")
        if p.returncode != 0:
            raise RuntimeError(p.stderr[-1000:] or p.stdout[-1000:])
        for line in reversed(p.stdout.splitlines()):
            line = line.strip()
            if line.startswith("{"):
                return json.loads(line)
        raise RuntimeError("Unexpected switch_resolution.ps1 output: " + p.stdout[:500])

    run = run or _default_run
    if action == "Query":
        cur = _query_current(os_name, run)
        supported = [f"{w}x{h}" for w, h in cur.get("modes", [])] or [f"{cur['width']}x{cur['height']}"]
        return {"action": "Query", "current": {k: cur[k] for k in ("width", "height", "freq")}, "supported_resolutions": supported}

    if action == "Set":
        orig = _read_state(state_file) or _query_current(os_name, run)
        orig_simple = {"width": int(orig.get("width", 0)), "height": int(orig.get("height", 0)), "freq": int(orig.get("freq", 60))}
        if not (state_file and os.path.exists(state_file)):
            _write_state(state_file, orig_simple)
        req = f"{width}x{height}"

        if os_name == "linux":
            cur = _query_current(os_name, run)
            out = cur.get("output")
            supported = (int(width), int(height)) in [tuple(x) for x in cur.get("modes", [])]
            if supported and out:
                _run_cmd(run, ["xrandr", "--output", out, "--mode", req])
                now = _query_current(os_name, run)
                if now["width"] == width and now["height"] == height:
                    return {"action": "Set", "requested": req, "actual": {"width": now["width"], "height": now["height"], "freq": 60},
                            "original": orig_simple, "fallback_used": False, "message": "Target resolution applied via xrandr."}
            # 自动回退到原分辨率
            if (orig_simple["width"], orig_simple["height"]) in [tuple(x) for x in cur.get("modes", [])] and out:
                run(["xrandr", "--output", out, "--mode", f"{orig_simple['width']}x{orig_simple['height']}"])
            now = _query_current(os_name, run)
            return {"action": "Set", "requested": req,
                    "actual": {"width": now["width"] or orig_simple["width"], "height": now["height"] or orig_simple["height"], "freq": 60},
                    "original": orig_simple, "fallback_used": True,
                    "message": "Requested mode unsupported (or Wayland without xrandr); fell back to native resolution. Pass actual.width/height to recorder."}

        if os_name == "macos":
            import shutil
            dp = shutil.which("displayplacer")
            if dp:
                p = _run_cmd(run, [dp, "list"])
                info = parse_displayplacer_list(p.stdout or "")
                mid = info["modes"].get(req)
                if mid and info["screen_id"]:
                    _run_cmd(run, [dp, f"id:{info['screen_id']}", f"mode:{mid}"])
                    now = _query_current(os_name, run)
                    if now["width"] == width and now["height"] == height:
                        return {"action": "Set", "requested": req, "actual": {"width": now["width"], "height": now["height"], "freq": 60},
                                "original": orig_simple, "fallback_used": False, "message": "Target resolution applied via displayplacer."}
            now = _query_current(os_name, run)
            return {"action": "Set", "requested": req,
                    "actual": {"width": now["width"], "height": now["height"], "freq": now.get("freq", 60)},
                    "original": orig_simple, "fallback_used": True,
                    "message": "macOS native Retina resolution kept (install displayplacer for optional HiDPI mode switching); recording uses actual native size."}

    if action == "Restore":
        if not (state_file and os.path.exists(state_file)):
            cur = _query_current(os_name, run)
            return {"action": "Restore", "restored": False, "message": f"No saved state file at {state_file}.",
                    "current": {"width": cur["width"], "height": cur["height"], "freq": cur.get("freq", 60)}}
        orig = _read_state(state_file)
        cur = _query_current(os_name, run)
        if os_name == "linux":
            target = f"{orig['width']}x{orig['height']}"
            out = cur.get("output")
            if out and (orig["width"], orig["height"]) in [tuple(x) for x in cur.get("modes", [])]:
                _run_cmd(run, ["xrandr", "--output", out, "--mode", target])
        elif os_name == "macos":
            import shutil
            dp = shutil.which("displayplacer")
            if dp:
                p = _run_cmd(run, [dp, "list"])
                info = parse_displayplacer_list(p.stdout or "")
                mid = info["modes"].get(f"{orig['width']}x{orig['height']}")
                if mid and info["screen_id"]:
                    _run_cmd(run, [dp, f"id:{info['screen_id']}", f"mode:{mid}"])
        now = _query_current(os_name, run)
        ok = (now["width"] == orig["width"] and now["height"] == orig["height"]) or os_name == "macos"
        try:
            os.remove(state_file)
        except OSError:
            pass
        return {"action": "Restore", "restored": bool(ok), "current": {"width": now["width"], "height": now["height"], "freq": now.get("freq", 60)}}


def _which(name):
    import shutil
    return shutil.which(name)


def _default_run(cmd, timeout=30):
    return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="ignore", timeout=timeout)


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description="Cross-platform display resolution switch with safe fallback")
    ap.add_argument("-Action", "--action", dest="action", default="Query")
    ap.add_argument("-Width", "--width", dest="width", type=int, default=2560)
    ap.add_argument("-Height", "--height", dest="height", type=int, default=1600)
    ap.add_argument("-StateFile", "--state-file", dest="state_file", default=None)
    ap.add_argument("-ValidateOnly", "--validate-only", action="store_true")
    ap.add_argument("--simulate-os", default=None, help=argparse.SUPPRESS)
    args = ap.parse_args()
    if args.validate_only:
        print(json.dumps({"validate_only": True, "os": detect_os(args.simulate_os), "state_file": args.state_file or default_state_file(detect_os(args.simulate_os))}, ensure_ascii=False))
        return
    res = do_switch(args.action, args.width, args.height, args.state_file, os_name=args.simulate_os)
    print(json.dumps(res, ensure_ascii=False))


if __name__ == "__main__":
    main()
