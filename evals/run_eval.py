"""jianying-nomember-export 跨平台改造任务质量评估套件（满分 100，默认通过线 ≥90 且关键门禁全过）。

五个评估维度：
1. 跨平台功能完整性（30 分，关键门禁）：脚本编译、CLI --help、三平台模拟矩阵 dry-run、macOS/Linux 命令无 PowerShell 依赖。
2. 录制健壮性与防废片（25 分，关键门禁）：全屏窗口强校验拒绝主界面、原分辨率状态防覆盖、录音启动超时清理子进程、异常零孤儿进程。
3. 音画同步与时序精度（25 分，关键门禁）：真实 FFmpeg 录制模拟管线重复运行，互相关实测音画偏差与时长误差。
4. 画质与音频电平质量（10 分）：输出分辨率/帧率精确、信箱与角落鼠标彻底去除、音量电平健康无削波。
5. 效率与稳定性（10 分）：多次重复运行通过率 100%、端到端管线执行时间达标、临时目录无泄漏。

用法：
    python evals/run_eval.py --out-dir eval-results/local --repeat 3
"""
import argparse
import datetime
import json
import os
import platform
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, "scripts")
TESTS = os.path.join(ROOT, "tests")
sys.path.insert(0, SCRIPTS)
sys.path.insert(0, TESTS)

from ffmpeg_path import find_ffmpeg  # noqa: E402
from test_e2e_pipeline import run_e2e_once  # noqa: E402

PASS_THRESHOLD = 90.0


def _run_cli(args, timeout=120):
    return subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="ignore", timeout=timeout)


def eval_dimension_1_functional():
    details = {}
    required = [
        "platform_io.py", "switch_resolution.py", "record_audio.py", "record_preview_cross.py",
        "analyze_recording.py", "align_audio.py", "overlay_and_export.py", "ffmpeg_path.py",
        "macos_sck_audio.swift", "switch_resolution.ps1", "record_preview.ps1", "record_loopback.ps1",
    ]
    missing = [f for f in required if not os.path.exists(os.path.join(SCRIPTS, f))]
    py_files = [f for f in required if f.endswith(".py")]
    compile_ok = True
    for f in py_files:
        p = _run_cli([sys.executable, "-m", "py_compile", os.path.join(SCRIPTS, f)])
        if p.returncode != 0:
            compile_ok = False
    score_files = 10.0 if not missing and compile_ok else max(0.0, 10.0 - 3.0 * len(missing) - (4.0 if not compile_ok else 0))
    details["missing_files"] = missing
    details["py_compile_ok"] = compile_ok

    help_targets = ["switch_resolution.py", "record_audio.py", "record_preview_cross.py",
                    "analyze_recording.py", "align_audio.py", "overlay_and_export.py"]
    help_pass = []
    for f in help_targets:
        p = _run_cli([sys.executable, os.path.join(SCRIPTS, f), "--help"])
        help_pass.append(p.returncode == 0)
    score_help = 10.0 * sum(help_pass) / len(help_targets)
    details["help_pass_rate"] = round(sum(help_pass) / len(help_targets), 3)

    matrix_pass = []
    no_ps_violations = []
    with tempfile.TemporaryDirectory() as td:
        for os_name in ("windows", "macos", "linux"):
            for script, extra in [
                ("switch_resolution.py", ["--action", "Set", "--width", "2560", "--height", "1600"]),
                ("record_audio.py", ["--out", os.path.join(td, f"{os_name}_a.wav")]),
                ("record_preview_cross.py", ["--work-dir", os.path.join(td, os_name)]),
            ]:
                cmd = [sys.executable, os.path.join(SCRIPTS, script)] + extra + ["--validate-only", "--simulate-os", os_name]
                p = _run_cli(cmd)
                ok = p.returncode == 0 and bool(p.stdout.strip())
                if ok and script != "switch_resolution.py":
                    # 解析 JSON 校验命令构造中 macOS/Linux 绝不包含 PowerShell 或 .ps1
                    try:
                        d = json.loads(p.stdout[p.stdout.index("{"):p.stdout.rindex("}") + 1])
                        blob = json.dumps(d.get("cmd") or d.get("video_cmd", "") + d.get("audio_cmd", ""), ensure_ascii=False)
                        if os_name in ("macos", "linux") and ("powershell" in blob.lower() or "pwsh" in blob.lower() or ".ps1" in blob.lower()):
                            ok = False
                            no_ps_violations.append(f"{os_name}/{script}")
                    except Exception:
                        ok = False
                matrix_pass.append(ok)
    score_matrix = 10.0 * sum(matrix_pass) / len(matrix_pass)
    details["matrix_cases_passed"] = f"{sum(matrix_pass)}/{len(matrix_pass)}"
    details["powershell_in_mac_linux_violations"] = no_ps_violations

    score = round(score_files + score_help + score_matrix, 2)
    critical_pass = (not missing and compile_ok and sum(help_pass) == len(help_targets)
                     and all(matrix_pass) and not no_ps_violations)
    return score, critical_pass, details


def eval_dimension_2_robustness():
    # 独立子进程运行关键安全与健壮性单测，隔离且与 CI unittest 步骤一致
    suites = [
        ("test_switch_resolution", ["SwitchResolution"]),
    ]
    cmd = [sys.executable, "-m", "unittest", "-v",
           "tests.test_switch_resolution", "tests.test_record_audio", "tests.test_record_preview_cross"]
    p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="ignore", timeout=180)
    import re
    m = re.search(r"Ran (\d+) tests in", p.stderr)
    total = int(m.group(1)) if m else 0
    ok = p.returncode == 0 and total > 0
    passed_n = total if ok else max(0, total - p.stderr.count("\nFAIL:") - p.stderr.count("\nERROR:"))
    rate = (passed_n / total) if total else 0.0
    # 25 分全部由关键安全单测构成（必须全过才过关键门禁）
    score = round(25.0 * rate, 2)
    details = {"unit_test_suites": ["tests.test_switch_resolution", "tests.test_record_audio", "tests.test_record_preview_cross"],
               "tests_ran": total, "exit_code": p.returncode,
               "safety_covered": ["拒绝非全屏主界面录制", "原分辨率状态防覆盖+自动回退", "录音超时强杀子进程", "macOS/Linux 无 PowerShell 编排"]}
    if not ok:
        details["stderr_tail"] = p.stderr[-2000:]
    return score, ok, details


def eval_dimensions_3_4_5(repeat, e2e_timeout_note=""):
    runs = []
    leak_violations = 0
    # 用独立子目录跟踪每个 repeat 是否干净，不依赖仓库工作区（避免污染 git）
    for i in range(repeat):
        with tempfile.TemporaryDirectory(prefix=f"jy_eval_run{i}_") as td:
            try:
                m = run_e2e_once(td, duration=6.0, out_w=960, out_h=540, repeat_index=i)
                m["success"] = True
                runs.append(m)
            except Exception as e:
                runs.append({"repeat_index": i, "success": False, "error": str(e)[:600]})

    ok_runs = [r for r in runs if r.get("success")]
    success_rate = len(ok_runs) / repeat if repeat else 0.0

    # 维度 3：音画同步与时序精度（25 分）
    if ok_runs:
        syncs = [r["sync_offset_abs_ms"] for r in ok_runs]
        durs = [r["duration_err_ms"] for r in ok_runs]
        mean_sync = sum(syncs) / len(syncs)
        max_sync = max(syncs)
        mean_dur = sum(durs) / len(durs)
        s_sync = max(0.0, 15.0 - max(0.0, mean_sync - 20.0) * (15.0 / 60.0))
        s_dur = max(0.0, 10.0 - mean_dur * (10.0 / 200.0))
        s3 = round(s_sync + s_dur, 2) if success_rate == 1.0 else round((s_sync + s_dur) * success_rate, 2)
        gate3 = (success_rate == 1.0 and max_sync <= 80.0 and mean_dur <= 120.0
                 and all(r["audio_corr_peak"] >= 0.7 for r in ok_runs))
    else:
        mean_sync = max_sync = mean_dur = 9999.0
        s3, gate3 = 0.0, False

    # 维度 4：画质与音频电平（10 分）
    if ok_runs:
        n_res = sum(1 for r in ok_runs if r["resolution_ok"]) / repeat
        n_crop = sum(1 for r in ok_runs if r["letterbox_removed"]) / repeat
        vol_ok = sum(1 for r in ok_runs if -30.0 <= r["mean_volume_db"] <= -6.0 and r["max_volume_db"] < 0.0) / repeat
        s4 = round(4.0 * n_res + 3.0 * n_crop + 3.0 * vol_ok, 2)
    else:
        s4 = 0.0

    # 维度 5：效率与稳定性（10 分）
    if ok_runs:
        times = [r["total_s"] for r in ok_runs]
        mean_t = sum(times) / len(times)
        max_t = max(times)
        s_time = max(0.0, 5.0 - max(0.0, mean_t - 20.0) * (5.0 / 30.0))
    else:
        mean_t = max_t = 9999.0
        s_time = 0.0
    s5 = round(5.0 * success_rate + s_time, 2)
    # 泄漏检查：评估临时目录由 TemporaryDirectory 自动回收，仓库工作区不新增产物文件
    for fname in os.listdir(ROOT):
        if fname.startswith("final_") or fname.startswith("captions_"):
            leak_violations += 1

    details3 = {
        "runs": runs, "repeat": repeat, "success_rate": round(success_rate, 3),
        "mean_abs_sync_ms": round(mean_sync, 2) if ok_runs else None,
        "max_abs_sync_ms": round(max_sync, 2) if ok_runs else None,
        "mean_duration_err_ms": round(mean_dur, 2) if ok_runs else None,
        "mean_e2e_total_s": round(mean_t, 2) if ok_runs else None,
        "max_e2e_total_s": round(max_t, 2) if ok_runs else None,
        "workspace_leak_files": leak_violations,
    }
    gate4 = (s4 >= 9.0)
    gate5 = (success_rate == 1.0 and leak_violations == 0)
    return (s3, gate3, s4, gate4, s5, gate5, details3)


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description="Cross-platform quality evaluation suite")
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--repeat", type=int, default=3)
    ap.add_argument("--threshold", type=float, default=PASS_THRESHOLD)
    args = ap.parse_args()
    os.makedirs(args.out_dir, exist_ok=True)

    t0 = time.time()
    s1, g1, d1 = eval_dimension_1_functional()
    s2, g2, d2 = eval_dimension_2_robustness()
    s3, g3, s4, g4, s5, g5, d345 = eval_dimensions_3_4_5(max(1, args.repeat))
    elapsed = time.time() - t0

    total = round(s1 + s2 + s3 + s4 + s5, 2)
    gates = {
        "跨平台功能完整性(关键)": g1,
        "录制健壮性与防废片(关键)": g2,
        "音画同步与时序精度(关键)": g3,
        "画质与音频电平质量": g4,
        "效率与稳定性(零泄漏)": g5,
    }
    passed = (total >= args.threshold) and all(gates.values())

    try:
        commit = _run_cli(["git", "rev-parse", "--short", "HEAD"]).stdout.strip()
    except Exception:
        commit = "unknown"
    ffmpeg_ver = ""
    try:
        ffmpeg_ver = _run_cli([find_ffmpeg(), "-version"]).stdout.splitlines()[0]
    except Exception:
        pass

    report = {
        "passed": passed, "total_score": total, "threshold": args.threshold,
        "os": platform.system(), "os_version": platform.release(), "arch": platform.machine(),
        "python_version": platform.python_version(), "machine": platform.node(), "commit": commit,
        "ffmpeg_version": ffmpeg_ver, "elapsed_s": round(elapsed, 2),
        "timestamp_utc": datetime.datetime.utcnow().isoformat() + "Z",
        "dimensions": [
            {"name": "跨平台功能完整性", "score": s1, "max": 30, "critical": True, "passed": g1, "details": d1},
            {"name": "录制健壮性与防废片", "score": s2, "max": 25, "critical": True, "passed": g2, "details": d2},
            {"name": "音画同步与时序精度", "score": s3, "max": 25, "critical": True, "passed": g3},
            {"name": "画质与音频电平质量", "score": s4, "max": 10, "critical": False, "passed": g4},
            {"name": "效率与稳定性", "score": s5, "max": 10, "critical": False, "passed": g5},
        ],
        "gates": gates,
        "metrics": d345,
    }

    json_path = os.path.join(args.out_dir, "eval_report.json")
    md_path = os.path.join(args.out_dir, "eval_report.md")
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)

    lines = [
        f"# 跨平台改造任务评估报告 — {platform.system()} ({platform.machine()})",
        "",
        f"- **最终结论**：{'✅ PASS 通过' if passed else '❌ FAIL 未通过'}",
        f"- **总分**：**{total} / 100**（通过线 ≥ {args.threshold}，且全部关键门禁必须通过）",
        f"- **运行环境**：{platform.system()} {platform.release()} / Python {platform.python_version()}",
        f"- **FFmpeg**：`{ffmpeg_ver}`",
        f"- **Commit**：`{commit}` ｜ 评估耗时：{elapsed:.1f}s ｜ 重复测试次数：{args.repeat}",
        "",
        "## 一、评分矩阵",
        "",
        "| 评估维度 | 得分 | 满分 | 关键门禁 | 门禁结果 |",
        "| --- | ---: | ---: | --- | --- |",
    ]
    for dim in report["dimensions"]:
        lines.append(f"| {dim['name']} | {dim['score']} | {dim['max']} | {'是' if dim['critical'] else '否'} | {'✅ 通过' if dim['passed'] else '❌ 未过'} |")
    lines += [
        f"| **合计** | **{total}** | **100** | — | **{'✅ 全部通过' if passed else '❌ 未通过'}** |",
        "",
        "## 二、关键实测指标",
        "",
        f"- 音画同步误差（互相关实测）：平均 **{d345['mean_abs_sync_ms']} ms**，最大 **{d345['max_abs_sync_ms']} ms**（门禁 ≤ 80 ms）",
        f"- 输出时长误差：平均 **{d345['mean_duration_err_ms']} ms**（门禁 ≤ 120 ms）",
        f"- 端到端单次管线耗时（含素材合成、自动测量、中文胶囊渲染、H.264 编码、互相关校验）：平均 **{d345['mean_e2e_total_s']} s**，最大 **{d345['max_e2e_total_s']} s**",
        f"- 重复运行成功率：**{d345['success_rate'] * 100:.1f}%**，工作区泄漏文件：**{d345['workspace_leak_files']}**",
        f"- 三平台 dry-run 矩阵：`{d1['matrix_cases_passed']}`，macOS/Linux 命令链含 PowerShell 次数：**{len(d1['powershell_in_mac_linux_violations'])}**",
        f"- 安全与健壮性单测：`{d2['tests_ran']}` 项（子进程退出码 {d2['exit_code']}）",
        "",
        "## 三、各轮端到端实测明细",
        "",
        "| 轮次 | 成功 | 分辨率/帧率 | 音画偏差(ms) | 相关系数 | 时长误差(ms) | 音量均值/峰值(dB) | 信箱裁剪 | 总耗时(s) |",
        "| ---: | --- | --- | ---: | ---: | ---: | --- | --- | ---: |",
    ]
    for r in d345["runs"]:
        if r.get("success"):
            lines.append(f"| {r['repeat_index'] + 1} | ✅ | {r['width']}×{r['height']}@{r['fps']} | {r['sync_offset_abs_ms']} | {r['audio_corr_peak']} | {r['duration_err_ms']} | {r['mean_volume_db']} / {r['max_volume_db']} | {'✅' if r['letterbox_removed'] else '❌'} | {r['total_s']} |")
        else:
            lines.append(f"| {r['repeat_index'] + 1} | ❌ | — | — | — | — | — | — | {r.get('error', '')[:80]} |")

    md = "\n".join(lines) + "\n"
    with open(md_path, "w", encoding="utf-8") as f:
        f.write(md)

    print(md)
    print(f"Saved: {json_path}, {md_path}")
    raise SystemExit(0 if passed else 1)


if __name__ == "__main__":
    main()
