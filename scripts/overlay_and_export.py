"""把录屏裁剪放大锐化，叠加可选的「留白文字」文案胶囊，并导出高质量成片（绕开剪映会员导出）。

要点（都是踩坑换来的）：
- 每条文案 PNG 输入流时长必须给到 `end + 0.5` 秒（而不是文案自身长度），否则叠加流提前结束只剩残影。
- 1080x2274 超出 level 4.2 宏块上限，要用 `-level 5.0`。
- 文案位置用梯度评分自动找最干净的横带，避开原片文字与底部 UI 图标。

用法:
    python overlay_and_export.py --video screen.mp4 --video-ss 2.14 --audio aligned.wav --audio-ss 0 \
        --duration 56.933 --crop 760:1600:900:0 --out out.mp4 --captions captions.json
"""
import argparse
import json
import os
import subprocess
import sys
import tempfile

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from ffmpeg_path import find_ffmpeg

FFMPEG = None
W_OUT_DEFAULT, H_OUT_DEFAULT = 1080, 2274


def pick_font(candidates):
    for p in candidates:
        if os.path.exists(p):
            return p
    return None


FONT_B_CANDIDATES = [
    # Windows 中文字体
    r"C:\Windows\Fonts\msyhbd.ttc", r"C:\Windows\Fonts\simhei.ttf",
    # macOS 中文字体（苹方 / 华文黑体 / 冬青黑体）
    "/System/Library/Fonts/PingFang.ttc", "/System/Library/Fonts/STHeiti Medium.ttc",
    "/System/Library/Fonts/Hiragino Sans GB.ttc",
    # Linux 中文字体（Noto Sans CJK / 文泉驿正黑）
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJKsc-Bold.otf",
    "/usr/share/fonts/truetype/noto-cjk/NotoSansCJK-Bold.ttc",
    "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
    "/usr/share/fonts/truetype/wqy/wqy-microhei.ttc",
    # 拉丁兜底（不含中文，仅在前述中文字体全缺失时兜底）
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
]
FONT_R_CANDIDATES = [
    r"C:\Windows\Fonts\msyh.ttc", r"C:\Windows\Fonts\simsun.ttc",
    "/System/Library/Fonts/PingFang.ttc", "/System/Library/Fonts/STHeiti Light.ttc",
    "/System/Library/Fonts/Hiragino Sans GB.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJKsc-Regular.otf",
    "/usr/share/fonts/truetype/noto-cjk/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/wqy/wqy-microhei.ttc",
    "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
]


def _font_via_fc(lang="zh-cn"):
    try:
        p = subprocess.run(["fc-match", "-f", "%{file}", f"sans:lang={lang}"], capture_output=True, text=True, timeout=10)
        path = p.stdout.strip()
        if p.returncode == 0 and path and os.path.exists(path):
            return path
    except Exception:
        pass
    return None


FONT_B = pick_font(FONT_B_CANDIDATES) or _font_via_fc("zh-cn")
FONT_R = pick_font(FONT_R_CANDIDATES) or _font_via_fc("zh-cn")


def draw_spaced(draw, cx, y, text, font, fill, spacing=3):
    widths = [draw.textlength(ch, font=font) for ch in text]
    total = sum(widths) + spacing * (len(text) - 1)
    x = cx - total / 2
    for ch, w in zip(text, widths):
        draw.text((x, y), ch, font=font, fill=fill)
        x += w + spacing


def render_capsule(cap, W, H, font_path, tag_font_path, chh=136):
    tag_fs = int(W * 0.025)
    txt_fs = int(W * 0.036)
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    # 超长文案自动缩字号，保证胶囊左右留边不超屏
    max_tw = W * 0.80
    while txt_fs > 20:
        f_txt_try = ImageFont.truetype(font_path, txt_fs)
        if ImageDraw.Draw(im).textlength(cap["text"], font=f_txt_try) <= max_tw:
            break
        txt_fs -= 2
    f_tag = ImageFont.truetype(tag_font_path or font_path, tag_fs)
    f_txt = ImageFont.truetype(font_path, txt_fs)
    tw = ImageDraw.Draw(im).textlength(cap["text"], font=f_txt)
    tag = cap.get("tag", "")
    tmp = ImageDraw.Draw(im)
    gw = sum(tmp.textlength(c, font=f_tag) for c in tag) + 3 * max(0, len(tag) - 1)
    cw = int(max(tw, gw) + W * 0.085)
    x0, x1 = (W - cw) // 2, (W + cw) // 2
    yc = cap["yc"]
    y0, y1 = int(yc - chh / 2), int(yc + chh / 2)
    sh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle([x0 - 6, y0 - 2, x1 + 6, y1 + 8], radius=chh // 2 + 6, fill=(0, 0, 0, 70))
    im = Image.alpha_composite(im, sh.filter(ImageFilter.GaussianBlur(14)))
    d = ImageDraw.Draw(im)
    if cap.get("dark"):
        d.rounded_rectangle([x0, y0, x1, y1], radius=chh // 2, fill=(30, 40, 74, 180), outline=(255, 209, 102, 160), width=2)
    else:
        d.rounded_rectangle([x0, y0, x1, y1], radius=chh // 2, fill=(14, 24, 38, 155), outline=(255, 255, 255, 55), width=2)
    ty = y0 + 22
    draw_spaced(d, W / 2, ty, tag, f_tag, (255, 209, 102, 255))
    d.text((W / 2 - tw / 2, ty + 38), cap["text"], font=f_txt, fill=(255, 255, 255, 255))
    return im


def auto_place_yc(caps, video, video_ss, crop, W, H, ranges):
    # 用连续解码 2fps 低分辨率帧评估候选位置的梯度密度（越低越干净）
    cw, ch, cx, cy = [int(v) for v in crop.removeprefix("crop=").split(":")]
    sw, sh = W // 4, H // 4
    raw = subprocess.run([FFMPEG, "-hide_banner", "-loglevel", "error", "-ss", str(video_ss), "-t",
                          str(max(c["end"] for c in caps) + 1), "-i", video, "-vf",
                          f"crop={cw}:{ch}:{cx}:{cy},fps=2,scale={sw}:{sh}:flags=area",
                          "-f", "rawvideo", "-pix_fmt", "gray", "-"], capture_output=True, check=True).stdout
    frames = np.frombuffer(raw, dtype=np.uint8).astype(np.float32).reshape(-1, sh, sw)

    def score(st, en, yc, box_w):
        x0, x1 = int((W - box_w) / 2 / W * sw), int((W + box_w) / 2 / W * sw)
        y0, y1 = int((yc - 68) / H * sh), int((yc + 68) / H * sh)
        ts = np.arange(st, max(st + 0.1, en - 0.4), 0.4)
        vals = []
        for t in ts:
            idx = min(len(frames) - 1, max(0, int(round(t * 2))))
            sub = frames[idx, y0:y1, x0:x1]
            vals.append(float(np.abs(np.diff(sub, axis=1)).mean() + np.abs(np.diff(sub, axis=0)).mean()))
        return max(vals) * 0.6 + (sum(vals) / len(vals)) * 0.4 if vals else 999

    for cap in caps:
        if "yc" in cap and cap["yc"] is not None:
            continue
        rr = ranges or [(150, 320), (1750, 1980)]
        cands = []
        box_w = min(W * 0.85, max(len(cap["text"]) * 44, 520))
        for a, b in rr:
            for yc in range(a, b + 1, 10):
                cands.append((score(cap["start"], cap["end"], yc, box_w), yc))
        cands.sort()
        cap["yc"] = cands[0][1]
        print(f'auto place "{cap["text"]}" -> yc={cap["yc"]} score={cands[0][0]:.2f}')
    return caps


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("--video", required=True)
    ap.add_argument("--video-ss", type=float, default=0.0)
    ap.add_argument("--audio", required=True)
    ap.add_argument("--audio-ss", type=float, default=0.0)
    ap.add_argument("--duration", type=float, required=True)
    ap.add_argument("--crop", required=True, help="w:h:x:y 屏幕上的视频区域")
    ap.add_argument("--out-w", type=int, default=1080)
    ap.add_argument("--out-h", type=int, default=2274)
    ap.add_argument("--out", required=True)
    ap.add_argument("--captions", default="", help="JSON: [{start,end,tag,text,yc?,dark?,ranges?}]")
    ap.add_argument("--auto-place", action="store_true")
    ap.add_argument("--crf", default="16")
    ap.add_argument("--preset", default="faster", help="默认 faster 兼顾速度与画质（crf16 下与 medium 几乎无差）；追求极限压缩率可传 medium/slow")
    ap.add_argument("--level", default="5.0")
    ap.add_argument("--font", default=FONT_B)
    ap.add_argument("--tag-font", default=None)
    ap.add_argument("--ffmpeg", default=None)
    args = ap.parse_args()
    global FFMPEG
    FFMPEG = find_ffmpeg(args.ffmpeg)
    if not args.tag_font:
        args.tag_font = args.font
    caps = []
    with tempfile.TemporaryDirectory() as td:
        if args.captions:
            if not args.font or not os.path.exists(args.font):
                raise SystemExit("No usable CJK font found automatically. Install fonts-noto-cjk (Linux) or pass --font /path/to/CJK-Bold.ttf")
            caps = json.load(open(args.captions, encoding="utf-8"))
            ranges = [c["ranges"] for c in caps if "ranges" in c]
            if args.auto_place or any(c.get("yc") is None for c in caps):
                auto_place_yc(caps, args.video, args.video_ss, args.crop, args.out_w, args.out_h, ranges[0] if ranges else None)
            json.dump(caps, open(os.path.join(os.path.dirname(os.path.abspath(args.out)), "captions_resolved.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=2)

        cmd = [FFMPEG, "-hide_banner", "-y",
               "-ss", str(args.video_ss), "-t", str(args.duration), "-i", args.video,
               "-ss", str(args.audio_ss), "-t", str(args.duration), "-i", args.audio]
        for cap in caps:
            dur = cap["end"] + 0.5  # 关键：按绝对时间轴给足输入流长度
            png = os.path.join(td, f'cap_{cap["start"]:.2f}.png')
            render_capsule(cap, args.out_w, args.out_h, args.font, args.tag_font).save(png)
            cmd += ["-loop", "1", "-framerate", "30", "-t", f"{dur:.3f}", "-i", png]

        cw, ch, cx, cy = [int(v) for v in args.crop.removeprefix("crop=").split(":")]
        fc = [f"[0:v]crop={cw}:{ch}:{cx}:{cy},scale={args.out_w}:{args.out_h}:flags=lanczos+accurate_rnd+full_chroma_int,"
              "unsharp=5:5:0.75:5:5:0.0,fps=30,setsar=1,format=rgba[b0]"]
        prev = "b0"
        for i, c in enumerate(caps):
            st, en = float(c["start"]), float(c["end"])
            fc.append(f"[{i + 2}:v]format=rgba,fade=t=in:st={st:.3f}:d=0.35:alpha=1,fade=t=out:st={en - 0.35:.3f}:d=0.35:alpha=1[o{i}]")
            lbl = f"b{i + 1}"
            fc.append(f"[{prev}][o{i}]overlay=0:0:enable='between(t,{st:.3f},{en:.3f})'[{lbl}]")
            prev = lbl
        fc.append(f"[{prev}]format=yuv420p[vout]")
        cmd += ["-filter_complex", ";".join(fc), "-map", "[vout]", "-map", "1:a",
                "-c:v", "libx264", "-preset", args.preset, "-crf", args.crf, "-profile:v", "high", "-level", args.level,
                "-pix_fmt", "yuv420p", "-r", "30", "-g", "60",
                "-c:a", "aac", "-b:a", "256k", "-ar", "48000", "-ac", "2",
                "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709",
                "-movflags", "+faststart", "-t", str(args.duration), args.out]
        p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="ignore")
        if p.returncode != 0:
            print(p.stderr[-3000:])
            raise SystemExit(p.returncode)
        print("SAVED", args.out, os.path.getsize(args.out))


if __name__ == "__main__":
    main()
