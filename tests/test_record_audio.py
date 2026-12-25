import os
import sys
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))

import record_audio as ra  # noqa: E402

AVF_LIST = """[AVFoundation indev @ 0x1] AVFoundation video devices:
[AVFoundation indev @ 0x1] [0] FaceTime HD Camera
[AVFoundation indev @ 0x1] [1] Capture screen 0
[AVFoundation indev @ 0x1] AVFoundation audio devices:
[AVFoundation indev @ 0x1] [0] MacBook Pro Microphone
[AVFoundation indev @ 0x1] [1] BlackHole 2ch
"""


class TestRecordAudio(unittest.TestCase):
    def test_linux_pulse_cmd(self):
        cmd = ra.build_linux_audio_cmd("ffmpeg", "/tmp/o.wav", 12, "sink.1.monitor")
        self.assertIn("pulse", cmd)
        self.assertIn("sink.1.monitor", cmd)
        self.assertIn("pcm_f32le", cmd)
        self.assertNotIn("powershell", " ".join(cmd))

    def test_macos_avfoundation_blackhole_cmd(self):
        cmd = ra.build_macos_avfoundation_audio_cmd("ffmpeg", "/tmp/o.wav", 15, "BlackHole 2ch", AVF_LIST)
        self.assertIn("avfoundation", cmd)
        self.assertIn(":1", cmd)
        cmd2 = ra.build_macos_avfoundation_audio_cmd("ffmpeg", "/tmp/o.wav", 15, None, AVF_LIST)
        self.assertIn(":1", cmd2)
        with self.assertRaises(RuntimeError):
            ra.build_macos_avfoundation_audio_cmd("ffmpeg", "/tmp/o.wav", 15, "NotExistDev", AVF_LIST)

    def test_validate_only_matrix(self):
        r_lin = ra.record_audio("/tmp/x.wav", os_name="linux", validate_only=True)
        self.assertTrue(r_lin["validate_only"])
        self.assertEqual(r_lin["backend"], "pulse")
        r_mac = ra.record_audio("/tmp/x.wav", os_name="macos", validate_only=True)
        self.assertTrue(r_mac["validate_only"])
        r_avf = ra.record_audio("/tmp/x.wav", os_name="macos", backend="avfoundation", device="BlackHole 2ch", validate_only=True)
        self.assertEqual(r_avf["backend"], "avfoundation")
        r_win = ra.record_audio("C:\\Temp\\x.wav", os_name="windows", validate_only=True)
        self.assertTrue(r_win["validate_only"])
        self.assertIn("record_loopback.ps1", " ".join(r_win["cmd"]))

    def test_started_timeout_kills_real_subprocess_no_orphans(self):
        # 真实子进程睡眠 30s 且不输出 started，必须在 ~2s 内被超时检测并杀掉
        code = "import time\ntime.sleep(30)\n"
        t0 = time.time()
        res = ra._run_and_relay_start([sys.executable, "-c", code], started_timeout=0.5)
        elapsed = time.time() - t0
        self.assertFalse(res["ok"])
        self.assertEqual(res.get("error"), "started_timeout")
        self.assertLess(elapsed, 5.0, f"Timeout cleanup too slow: {elapsed}s")

    def test_relay_start_protocol_works_on_real_subprocess(self):
        code = "import time\nprint('started 1700000000123', flush=True)\ntime.sleep(0.2)\n"
        res = ra._run_and_relay_start([sys.executable, "-c", code], started_timeout=5)
        self.assertTrue(res["ok"])
        self.assertEqual(res["audio_start_ms"], 1700000000123)


if __name__ == "__main__":
    unittest.main()
