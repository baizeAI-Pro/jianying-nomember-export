import io
import json
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))

import record_preview_cross as rpc  # noqa: E402

WM_NON_FULLSCREEN = "0x01 0 40 60 1800 1000 0x0  JianyingPro Editor\n"
WM_FULLSCREEN = "0x01 0 40 60 1800 1000 0x0  JianyingPro Editor\n0x02 0 0 0 2560 1600 0x0  JianyingPro Fullscreen\n"
OSA_NON_FULLSCREEN = "501\t1\t剪映专业版\t剪映专业版\t40\t60\t1800\t1000\n"
OSA_FULLSCREEN = "501\t1\t剪映专业版\t剪映专业版\t40\t60\t1800\t1000\n501\t2\t剪映专业版\t预览\t0\t0\t2560\t1600\n"


class FakeProc:
    def __init__(self, stdout_text="", create_files=(), hung=False):
        self.stdout = io.StringIO(stdout_text)
        self.stderr = io.StringIO("")
        self.pid = 99991
        self.killed = False
        self._hung = hung
        for path, size in create_files:
            with open(path, "wb") as f:
                f.write(b"\0" * size)

    def poll(self):
        if self._hung and not self.killed:
            return None
        return 0 if not self.killed else -9

    def kill(self):
        self.killed = True


def make_fake_run(platform_name):
    calls = []

    def run(cmd, timeout=30):
        calls.append(list(cmd))
        s = " ".join(cmd)
        assert "powershell" not in cmd[0] and "pwsh" not in cmd[0], f"PowerShell used on {platform_name}: {s}"
        if cmd[0] == "xrandr":
            return subprocess.CompletedProcess(cmd, 0, "Screen 0\nHDMI-1 connected primary 2560x1600+0+0\n   2560x1600 60.00*+\n   1920x1080 60.00\n", "")
        if "bounds of window of desktop" in s:
            return subprocess.CompletedProcess(cmd, 0, "0, 0, 2560, 1600", "")
        if "wmctrl" in s:
            return subprocess.CompletedProcess(cmd, 0, WM_FULLSCREEN, "")
        if "osascript" in s:
            return subprocess.CompletedProcess(cmd, 0, OSA_FULLSCREEN, "")
        return subprocess.CompletedProcess(cmd, 0, "", "")

    return run, calls


class TestRecordPreviewCross(unittest.TestCase):
    def test_window_selectors_reject_editor_main_window(self):
        self.assertIsNone(rpc.find_linux_window("Jianying", 2560, 1600, wm_text=WM_NON_FULLSCREEN))
        w = rpc.find_linux_window("Jianying", 2560, 1600, wm_text=WM_FULLSCREEN)
        self.assertEqual(w["id"], "0x02")
        self.assertIsNone(rpc.find_macos_window("剪映", 2560, 1600, osa_text=OSA_NON_FULLSCREEN))
        wm = rpc.find_macos_window("剪映", 2560, 1600, osa_text=OSA_FULLSCREEN)
        self.assertEqual(wm["win_index"], 2)

    def test_non_fullscreen_window_aborts_before_spawning_anything(self):
        with tempfile.TemporaryDirectory() as td:
            def run(cmd, timeout=30):
                if cmd[0] == "xrandr":
                    return subprocess.CompletedProcess(cmd, 0, "HDMI-1 connected primary 2560x1600+0+0\n   2560x1600 60.00*+\n", "")
                if cmd[0] == "wmctrl":
                    return subprocess.CompletedProcess(cmd, 0, WM_NON_FULLSCREEN, "")
                return subprocess.CompletedProcess(cmd, 0, "", "")

            spawned = []

            def popen_factory(*a, **k):
                spawned.append(a[0])
                raise AssertionError("Must not spawn recorder for non-fullscreen window")

            with self.assertRaises(RuntimeError):
                rpc.record_preview(td, os_name="linux", run=run, popen_factory=popen_factory, validate_only=False)
            self.assertEqual(spawned, [])

    def test_audio_start_timeout_cleans_up_child_processes(self):
        with tempfile.TemporaryDirectory() as td:
            run, _ = make_fake_run("linux")
            procs = []

            def popen_factory(cmd, **kw):
                p = FakeProc(stdout_text="", hung=True)  # 永不输出 started
                procs.append(p)
                return p

            with self.assertRaises(RuntimeError):
                rpc.record_preview(td, os_name="linux", run=run, popen_factory=popen_factory,
                                   started_timeout_s=0.3, validate_only=False)
            self.assertTrue(all(p.killed for p in procs), "Hung audio child was not killed on timeout")

    def test_full_orchestration_simulated_linux_and_macos_uses_python_audio_not_powershell(self):
        for os_name in ("linux", "macos"):
            with tempfile.TemporaryDirectory() as td:
                run, calls = make_fake_run(os_name)
                seen_cmds = []

                def popen_factory(cmd, **kw):
                    seen_cmds.append(cmd)
                    joined = " ".join(cmd)
                    self.assertNotIn("powershell", joined)
                    self.assertNotIn("record_loopback.ps1", joined)
                    if any("record_audio.py" in c for c in cmd):
                        return FakeProc(stdout_text="started 1700000000123\n", create_files=[(os.path.join(td, "loopback.wav"), 30_000)])
                    self.assertIn("libx264", cmd)
                    return FakeProc(create_files=[(os.path.join(td, "screen.mp4"), 120_000)])

                meta = rpc.record_preview(td, os_name=os_name, run=run, popen_factory=popen_factory,
                                          pre_play_ms=10, video_seconds=5, audio_seconds=5, validate_only=False)
                self.assertEqual(meta["platform"], os_name)
                self.assertEqual(meta["audio_start_ms"], 1700000000123)
                self.assertTrue(os.path.exists(os.path.join(td, "rec_meta.json")))
                # macOS 的 avfoundation 校验调用与键盘控制走 osascript，无 PowerShell
                if os_name == "macos":
                    self.assertIn("avfoundation", " ".join(seen_cmds[-1]))
                else:
                    self.assertIn("x11grab", " ".join(seen_cmds[-1]))

    def test_cli_validate_only_cross_simulated_os(self):
        with tempfile.TemporaryDirectory() as td:
            for os_name in ("macos", "linux", "windows"):
                p = subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "record_preview_cross.py"),
                                    "--work-dir", td, "--validate-only", "--simulate-os", os_name],
                                   capture_output=True, text=True, encoding="utf-8", errors="replace")
                self.assertEqual(p.returncode, 0, f"{os_name}: {p.stderr}")
                d = json.loads(p.stdout.strip().splitlines()[-1])
                self.assertTrue(d["validate_only"])


if __name__ == "__main__":
    unittest.main()
