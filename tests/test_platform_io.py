import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))

import platform_io as pio  # noqa: E402
from overlay_and_export import FONT_B_CANDIDATES, FONT_R_CANDIDATES  # noqa: E402
from ffmpeg_path import find_ffmpeg  # noqa: E402

XRANDR_FIXTURE = """Screen 0: minimum 320 x 200, current 1920 x 1080, maximum 16384 x 16384
HDMI-1 connected primary 1920x1080+0+0 (normal left inverted right x axis y axis) 527mm x 296mm
   1920x1080     60.00*+  59.94
   2560x1440     59.95
   2560x1600     60.00
   1280x720      60.00
DP-1 disconnected (normal left inverted right x axis y axis)
"""

AVF_FIXTURE = """ffmpeg version 6.1 Copyright (c) 2000-2023 the FFmpeg developers
[AVFoundation indev @ 0x600003b4c0] AVFoundation video devices:
[AVFoundation indev @ 0x600003b4c0] [0] FaceTime HD Camera
[AVFoundation indev @ 0x600003b4c0] [1] Capture screen 0
[AVFoundation indev @ 0x600003b4c0] AVFoundation audio devices:
[AVFoundation indev @ 0x600003b4c0] [0] MacBook Pro Microphone
[AVFoundation indev @ 0x600003b4c0] [1] BlackHole 2ch
"""

PULSE_SHORT = """53\talsa_output.pci-0000_00_1f.3.analog-stereo\tmodule-alsa-card.c\ts16le 2ch 48000Hz\tIDLE
54\talsa_output.pci-0000_00_1f.3.analog-stereo.monitor\tmodule-alsa-card.c\ts16le 2ch 48000Hz\tIDLE
61\tbluez_sink.XXYY.monitor\tmodule-bluez5-device.c\ts16le 2ch 48000Hz\tRUNNING
"""

WMCTRL_FIXTURE = """0x01c00007 -1 0 0 2560 1600 0x0  Desktop
0x0280000a  0 0 0 2560 1600 0x0  JianyingPro - 剪映专业版
0x03000012  0 40 60 1800 1000 0x0  Other Editor
"""

DP_FIXTURE = """(==) Using default (only) screen: 37D8832A-2D37-5C4B-91A0-123456789ABC
Persistent screen id: 37D8832A-2D37-5C4B-91A0-123456789ABC
Contextual screen id: 69733443
Serial screen id: s159743840
Type: Mac
mode 1: res:2560x1600 hz:60 color_depth:8 scaling:on enabled,current
mode 2: res:1920x1200 hz:60 color_depth:8 scaling:on enabled
mode 3: res:2560x1440 hz:60 color_depth:8 scaling:on enabled
"""


class TestPlatformIO(unittest.TestCase):
    def test_detect_os_aliases(self):
        self.assertEqual(pio.detect_os("win32"), "windows")
        self.assertEqual(pio.detect_os("darwin"), "macos")
        self.assertEqual(pio.detect_os("macos"), "macos")
        self.assertEqual(pio.detect_os("linux2"), "linux")

    def test_parse_xrandr(self):
        r = pio.parse_xrandr_query(XRANDR_FIXTURE)
        self.assertEqual(r["output"], "HDMI-1")
        self.assertEqual(r["current"], [1920, 1080])
        self.assertIn([2560, 1600], r["modes"])
        self.assertIn([2560, 1440], r["modes"])
        # JSON 可序列化（无 lambda）
        import json
        json.dumps(r)

    def test_wmctrl_and_fullscreen_guard(self):
        wins = pio.parse_wmctrl_lg(WMCTRL_FIXTURE)
        self.assertEqual(len(wins), 3)
        self.assertTrue(pio.is_fullscreen_geometry(2560, 1600, 0, 0, 2560, 1600))
        self.assertFalse(pio.is_fullscreen_geometry(1800, 1000, 40, 60, 2560, 1600))
        self.assertTrue(pio.is_fullscreen_geometry(1800, 1000, 40, 60, 2560, 1600, allow_non_fullscreen=True))

    def test_avfoundation_parser(self):
        d = pio.parse_avfoundation_devices(AVF_FIXTURE)
        self.assertEqual(len(d["video"]), 2)
        self.assertEqual(d["screens"], [(1, "Capture screen 0")])
        self.assertIn((1, "BlackHole 2ch"), d["audio"])

    def test_pulse_monitor_selection(self):
        self.assertEqual(pio.parse_pulse_short_sources(PULSE_SHORT, "alsa_output.pci-0000_00_1f.3.analog-stereo"),
                         "alsa_output.pci-0000_00_1f.3.analog-stereo.monitor")
        self.assertEqual(pio.parse_pulse_short_sources(PULSE_SHORT, "nonexistent"), "alsa_output.pci-0000_00_1f.3.analog-stereo.monitor")
        self.assertIsNone(pio.parse_pulse_short_sources(""))

    def test_displayplacer_parser(self):
        r = pio.parse_displayplacer_list(DP_FIXTURE)
        self.assertEqual(r["screen_id"], "37D8832A-2D37-5C4B-91A0-123456789ABC")
        self.assertEqual(r["modes"]["2560x1600"], "1")
        self.assertEqual(r["current_mode_id"], "1")

    def test_build_screen_input_cross_platform(self):
        mac = pio.build_screen_input("macos", 2560, 1600, avf_screen_index=1)
        self.assertIn("avfoundation", mac)
        self.assertIn("1", mac)
        lin = pio.build_screen_input("linux", 2560, 1600, display=":0.0")
        self.assertIn("x11grab", lin)
        win = pio.build_screen_input("windows", 2560, 1600)
        self.assertIn("gdigrab", win)
        ovr = pio.build_screen_input("linux", 1920, 1080, input_override=["-f", "pipewire", "-i", "node"])
        self.assertEqual(ovr, ["-f", "pipewire", "-i", "node"])
        for cmd in (mac, lin):
            self.assertFalse(any("powershell" in x or "pwsh" in x for x in cmd))

    def test_check_dependencies_all_os(self):
        for name in ("windows", "macos", "linux"):
            info = pio.check_dependencies(os_name=name)
            self.assertEqual(info["os"], name)
            self.assertIn("audio_backend", info)
            self.assertIn("screen_backend", info)

    def test_cjk_font_candidates_cover_three_platforms(self):
        for lst in (FONT_B_CANDIDATES, FONT_R_CANDIDATES):
            self.assertTrue(any("Windows" in p for p in lst))
            self.assertTrue(any("/System/Library/Fonts/" in p for p in lst))
            self.assertTrue(any("NotoSansCJK" in p or "wqy" in p for p in lst))

    def test_find_ffmpeg_available(self):
        self.assertTrue(os.path.exists(find_ffmpeg()))


if __name__ == "__main__":
    unittest.main()
