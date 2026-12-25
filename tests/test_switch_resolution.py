import json
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))

import switch_resolution as sr  # noqa: E402

XR_BASE = """Screen 0: minimum 320 x 200, current {w} x {h}, maximum 16384 x 16384
HDMI-1 connected primary {w}x{h}+0+0 (normal left inverted right x axis y axis) 527mm x 296mm
   1920x1080     60.00{star1080}
   2560x1600     60.00{star1600}
"""


def fake_xrandr_runner(state):
    calls = []

    def run(cmd, timeout=30):
        calls.append(list(cmd))
        assert "powershell" not in cmd[0] and "pwsh" not in cmd[0], f"PowerShell invoked on non-Windows path: {cmd}"
        if cmd[0] == "xrandr" and "--query" in cmd:
            cur = state["cur"]
            s1080 = "*+" if cur == (1920, 1080) else "+"
            s1600 = "*+" if cur == (2560, 1600) else "+"
            out = XR_BASE.format(w=cur[0], h=cur[1], star1080=s1080, star1600=s1600)
            return subprocess.CompletedProcess(cmd, 0, out, "")
        if cmd[0] == "xrandr" and "--mode" in cmd:
            mw, mh = [int(v) for v in cmd[cmd.index("--mode") + 1].split("x")]
            if (mw, mh) in [(1920, 1080), (2560, 1600)]:
                state["cur"] = (mw, mh)
                return subprocess.CompletedProcess(cmd, 0, "", "")
            return subprocess.CompletedProcess(cmd, 1, "", "BadMode")
        return subprocess.CompletedProcess(cmd, 1, "", "unexpected")

    return run, calls


class TestSwitchResolution(unittest.TestCase):
    def test_linux_set_supported_and_restore_state_never_overwritten(self):
        with tempfile.TemporaryDirectory() as td:
            sf = os.path.join(td, "orig.json")
            state = {"cur": (1920, 1080)}
            run, calls = fake_xrandr_runner(state)
            r1 = sr.do_switch("Set", 2560, 1600, sf, os_name="linux", run=run)
            self.assertFalse(r1["fallback_used"])
            self.assertEqual(r1["actual"]["width"], 2560)
            self.assertEqual(r1["original"]["width"], 1920)
            # 第二次 Set 不得覆盖原分辨率状态
            r2 = sr.do_switch("Set", 1920, 1080, sf, os_name="linux", run=run)
            self.assertFalse(r2["fallback_used"])
            self.assertEqual(r2["original"]["width"], 1920)
            with open(sf) as f:
                saved = json.load(f)
            self.assertEqual((saved["width"], saved["height"]), (1920, 1080))
            # 恢复
            rr = sr.do_switch("Restore", state_file=sf, os_name="linux", run=run)
            self.assertTrue(rr["restored"])
            self.assertFalse(os.path.exists(sf))

    def test_linux_unsupported_mode_safe_fallback_exit0(self):
        with tempfile.TemporaryDirectory() as td:
            sf = os.path.join(td, "orig.json")
            state = {"cur": (1920, 1080)}
            run, _ = fake_xrandr_runner(state)
            r = sr.do_switch("Set", 9999, 9999, sf, os_name="linux", run=run)
            self.assertTrue(r["fallback_used"])
            self.assertEqual((r["actual"]["width"], r["actual"]["height"]), (1920, 1080))

    def test_macos_fallback_when_no_displayplacer(self):
        def run(cmd, timeout=30):
            self.assertNotIn(cmd[0], ("powershell", "pwsh"))
            if cmd[0] == "osascript":
                return subprocess.CompletedProcess(cmd, 0, "0, 0, 2560, 1440", "")
            return subprocess.CompletedProcess(cmd, 0, "", "")

        with tempfile.TemporaryDirectory() as td, mock.patch("shutil.which", return_value=None):
            sf = os.path.join(td, "orig.json")
            r = sr.do_switch("Set", 2560, 1600, sf, os_name="macos", run=run)
            self.assertTrue(r["fallback_used"])
            self.assertEqual((r["actual"]["width"], r["actual"]["height"]), (2560, 1440))
            rr = sr.do_switch("Restore", state_file=sf, os_name="macos", run=run)
            self.assertTrue(rr["restored"])

    def test_windows_delegates_to_ps1(self):
        payload = json.dumps({"action": "Set", "requested": "2560x1600", "actual": {"width": 2560, "height": 1600}, "fallback_used": False})
        with mock.patch.object(sr.subprocess, "run", return_value=subprocess.CompletedProcess(["x"], 0, payload, "")) as mrun, \
             mock.patch.object(sr, "_which", return_value="pwsh"):
            r = sr.do_switch("Set", 2560, 1600, os_name="windows")
            self.assertEqual(r["actual"]["width"], 2560)
            self.assertIn("switch_resolution.ps1", " ".join(mrun.call_args[0][0]))

    def test_cli_validate_only_all_os(self):
        for name in ("windows", "macos", "linux"):
            p = subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "switch_resolution.py"),
                                "--validate-only", "--simulate-os", name], capture_output=True, text=True, encoding="utf-8", errors="replace")
            self.assertEqual(p.returncode, 0, p.stderr)
            d = json.loads(p.stdout.strip())
            self.assertTrue(d["validate_only"])


if __name__ == "__main__":
    unittest.main()
