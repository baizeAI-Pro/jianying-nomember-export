"""回环录音对齐与补静音错位修复（支持有参考音轨 / 无参考音轨自修复两种模式）。

背景：record_loopback.ps1 在回环缓冲不足时会补「精确数字零」字节来对齐墙钟，插入点之后的音乐
相对原时间轴整体后移，导致局部错位。本脚本提供两种修复路径：
1) 参考模式（传 --ref）：用同时间轴参考音轨做逐段互相关锚定，坏区段用参考音轨填补。输出 t=0 对应参考 t=0。
2) 无参考自修复模式（不传 --ref）：利用「注入的静音是精确 0.0」这一特征，自动定位音乐起点、剔除夹在
   活跃音乐中间的零块插入并交叉淡化拼接。输出 t=0 对应 clean 的 --clean-start（默认自动检测的音乐起点）。

两种模式输出的 aligned.wav 在合成时统一用 `--audio-ss 0`。
"""
import argparse
import subprocess
import sys
import wave

import numpy as np

from ffmpeg_path import find_ffmpeg

FFMPEG = None


def load_mono(path, sr=16000):
    p = subprocess.run([FFMPEG, "-v", "error", "-i", path, "-ac", "1", "-ar", str(sr), "-f", "f32le", "-"], capture_output=True)
    if p.returncode != 0:
        raise RuntimeError(p.stderr.decode("utf-8", errors="ignore")[:500])
    return np.frombuffer(p.stdout, dtype=np.float32).astype(np.float64)


def load_stereo48(path):
    p = subprocess.run([FFMPEG, "-v", "error", "-i", path, "-ar", "48000", "-ac", "2", "-f", "f32le", "-"], capture_output=True)
    if p.returncode != 0:
        raise RuntimeError(p.stderr.decode("utf-8", errors="ignore")[:500])
    arr = np.frombuffer(p.stdout, dtype=np.float32).astype(np.float64)
    return arr.reshape(-1, 2)


def best_lag(ref_seg, sig, approx_pos, half_range_s, sr):
    lo = max(0, int(approx_pos - half_range_s * sr))
    hi = min(len(sig) - len(ref_seg), int(approx_pos + half_range_s * sr))
    if hi <= lo:
        return approx_pos, 0.0
    L = len(ref_seg)
    M = 1
    while M < (hi - lo + L) * 2:
        M *= 2
    sub = sig[lo:hi + L]
    corr = np.fft.irfft(np.fft.rfft(sub, M) * np.conj(np.fft.rfft(ref_seg, M)), M)[:hi - lo + 1]
    cs = np.cumsum(np.insert(sub ** 2, 0, 0))
    en = cs[L:L + len(corr)] - cs[:len(corr)]
    nc = corr / (np.sqrt(np.maximum(en, 1e-9)) * (np.linalg.norm(ref_seg) + 1e-12) + 1e-12)
    b = int(np.argmax(nc))
    return lo + b, float(nc[b])


def write_out(out, path):
    peak = np.abs(out).max()
    scaled = np.clip(out * (0.87 / (peak + 1e-9)), -0.99, 0.99)
    with wave.open(path, "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(48000)
        wf.writeframes((scaled * 32767).astype(np.int16).tobytes())


def assemble_from_clean(cst, clean_pieces, out_dur):
    """clean_pieces: [(out_s, out_e, off_s)] 其中源位置 = 输出时间 + off_s"""
    sr48 = 48000
    n = int(round(out_dur * sr48))

    def grab(piece, t0_sec, length_samples):
        _, _, off_s = piece
        i0 = int(round((t0_sec + off_s) * sr48))
        seg = cst[max(0, i0):i0 + length_samples]
        if len(seg) < length_samples:
            pad = np.zeros((length_samples - len(seg), 2))
            seg = np.vstack([seg, pad]) if len(seg) else pad
        return seg

    out = np.zeros((n, 2))
    for p in clean_pieces:
        i0, i1 = max(0, int(round(p[0] * sr48))), min(n, int(round(p[1] * sr48)))
        if i1 > i0:
            out[i0:i1] = grab(p, p[0], i1 - i0)
    # 相邻段交界源对源交叉淡化（左右各取源音频自身连续波形，不挖空声音）
    xf = int(0.04 * sr48)
    for k in range(len(clean_pieces) - 1):
        boundary = clean_pieces[k][1]
        a0 = int(round(boundary * sr48)) - xf // 2
        if a0 < 0 or a0 + xf > n:
            continue
        t_a0 = a0 / sr48
        A = grab(clean_pieces[k], t_a0, xf)
        B = grab(clean_pieces[k + 1], t_a0, xf)
        w = np.linspace(0, 1, xf)[:, None]
        out[a0:a0 + xf] = A * (1 - w) + B * w
    return out


def run_ref_mode(args, cst, rst, r16):
    sr = 16000
    c16 = load_mono(args.clean, sr)
    pts = []
    prev_p = None
    for T in np.arange(0, args.duration - 4, 2.0):
        t0 = int(T * sr)
        tmpl = r16[t0:t0 + 4 * sr]
        approx = (prev_p + 2 * sr) if prev_p is not None else int(0.9 * sr)
        off, corr = best_lag(tmpl, c16, approx, 2.5, sr)
        pts.append((float(T), off / sr, corr))
        prev_p = off

    runs, cur = [], []
    for p in pts:
        if p[2] < 0.95:
            if cur:
                runs.append(cur)
            cur = []
            continue
        if cur and abs((p[1] - p[0]) - (cur[-1][1] - cur[-1][0])) > 0.02:
            runs.append(cur)
            cur = []
        cur.append(p)
    if cur:
        runs.append(cur)
    runs = [r for r in runs if len(r) >= 1]
    print("mode=with-ref runs:", [(round(r[0][0], 1), round(r[-1][0] + 4, 1), round(r[0][1] - r[0][0], 4)) for r in runs])
    if not runs:
        raise RuntimeError("no reliable anchors found; provide a reference that is on the same timeline")

    sr48 = 48000
    pieces, cursor = [], 0.0
    for r in runs:
        s = max(cursor, r[0][0])
        e = min(args.duration, r[-1][0] + 4.0)
        if s > cursor:
            pieces.append((cursor, min(s, args.duration), "ref", 0.0))
        if e > s:
            pieces.append((s, e, "clean", r[0][1] - r[0][0]))
        cursor = max(cursor, e)
    if cursor < args.duration:
        pieces.append((cursor, args.duration, "ref", 0.0))

    n = int(round(args.duration * sr48))

    def grab(piece, t0_sec, length_samples):
        s, e, kind, off_s = piece
        arr = rst if kind == "ref" else cst
        i0 = int(round((t0_sec + (0.0 if kind == "ref" else off_s)) * sr48))
        seg = arr[max(0, i0):i0 + length_samples]
        if len(seg) < length_samples:
            pad = np.zeros((length_samples - len(seg), 2))
            seg = np.vstack([seg, pad]) if len(seg) else pad
        return seg

    out = np.zeros((n, 2))
    for p in pieces:
        i0, i1 = int(round(p[0] * sr48)), min(n, int(round(p[1] * sr48)))
        if i1 > i0:
            out[i0:i1] = grab(p, p[0], i1 - i0)
    xf = int(0.04 * sr48)
    for k in range(len(pieces) - 1):
        boundary = pieces[k][1]
        left, right = pieces[k], pieces[k + 1]
        a0 = int(round(boundary * sr48)) - xf // 2
        t_a0 = a0 / sr48
        A = grab(left, t_a0, xf)
        B = grab(right, t_a0, xf)
        w = np.linspace(0, 1, xf)[:, None]
        if 0 <= a0 and a0 + xf <= n:
            out[a0:a0 + xf] = A * (1 - w) + B * w

    write_out(out, args.out)
    with wave.open(args.out, "rb") as wf:
        raw_i16 = np.frombuffer(wf.readframes(wf.getnframes()), dtype=np.int16).astype(np.float64).reshape(-1, 2) / 32768.0
    f16_16k = load_mono(args.out, 16000)
    corrs = []
    for s in range(0, int(args.duration) - 3, 4):
        x, y = f16_16k[s * 16000:(s + 4) * 16000], r16[s * 16000:(s + 4) * 16000]
        corrs.append(round(float(np.dot(x, y) / (np.linalg.norm(x) * np.linalg.norm(y) + 1e-12)), 3))
    print("aligned dur=%.3f peak=%.3f rms=%.4f" % (len(raw_i16) / 48000, float(np.abs(raw_i16).max()), float(np.sqrt((raw_i16 ** 2).mean()))))
    print("segment correlations vs ref:", corrs)


def find_zero_runs(cst, min_gap_s=0.02):
    sr48 = 48000
    z = (np.max(np.abs(cst), axis=1) < 1e-7)
    idx = np.flatnonzero(np.diff(np.r_[False, z, False].astype(np.int8)))
    # 只取连续精确零区间，绝不跨非零样本合并，避免误删夹在中间的微弱音乐
    return [(int(a) / sr48, int(b) / sr48) for a, b in idx.reshape(-1, 2) if (b - a) / sr48 >= min_gap_s]


def run_self_mode(args, cst):
    sr48 = 48000
    clean_dur = len(cst) / sr48
    # 1. 确定内容起点（录音里音乐第一次持续发声的位置）
    if args.clean_start is not None:
        start_s = max(0.0, args.clean_start)
    else:
        # 精确锚到第一个真实发声样本（避免粗粒度 20ms 窗口预卷造成固定几十毫秒偏移）
        loud = np.max(np.abs(cst), axis=1) > 1e-4
        cand = np.flatnonzero(loud)
        onset_s = 0.0
        for idx in cand[:200000]:
            a = int(idx)
            b = min(len(cst), a + int(0.05 * sr48))
            seg = cst[a:b]
            if len(seg) > 100 and float(np.sqrt((seg ** 2).mean())) > 0.0056:
                onset_s = a / sr48
                break
        start_s = max(0.0, onset_s - 0.002)

    # 2. 找出夹在活跃音乐中间的零块（排除开头片头静音与结尾停止播放后的静音）
    gaps = []
    for gs, ge in find_zero_runs(cst, min_gap_s=0.02):
        if gs <= start_s + 0.3 or ge >= clean_dur - 0.2:
            continue
        pre = cst[int(max(0, gs - 0.8) * sr48):int((gs - 0.01) * sr48)]
        post = cst[int((ge + 0.01) * sr48):int(min(clean_dur, ge + 0.8) * sr48)]
        pre_rms = float(np.sqrt((pre ** 2).mean())) if len(pre) else 0.0
        post_rms = float(np.sqrt((post ** 2).mean())) if len(post) else 0.0
        if pre_rms > 0.008 and post_rms > 0.008:
            gaps.append((gs, ge))

    # 3. 跳过零块顺序拼接，直到填满 duration（clean 不够长时末端补零）
    pieces = []
    pos = start_s
    out_t = 0.0
    removed = []
    for gs, ge in gaps:
        if ge <= pos or gs <= pos:
            continue
        if gs - pos >= args.duration - out_t:
            pieces.append((out_t, args.duration, pos - out_t))
            out_t = args.duration
            break
        pieces.append((out_t, out_t + (gs - pos), pos - out_t))
        removed.append((round(gs, 3), round((ge - gs) * 1000, 1)))
        out_t += gs - pos
        pos = ge
        if out_t >= args.duration - 1e-6:
            break
    if out_t < args.duration - 1e-6:
        pieces.append((out_t, args.duration, pos - out_t))

    out = assemble_from_clean(cst, pieces, args.duration)
    write_out(out, args.out)

    # 4. 无参考自检：时长准确 + 输出内部不再残留夹在活跃音乐中的长零块 + 非静音有能量
    with wave.open(args.out, "rb") as wf:
        raw_i16 = np.frombuffer(wf.readframes(wf.getnframes()), dtype=np.int16).reshape(-1, 2).astype(np.float64) / 32768.0
    out_dur = len(raw_i16) / sr48
    rem_gaps = find_zero_runs(raw_i16, min_gap_s=0.05)
    rms = float(np.sqrt((raw_i16 ** 2).mean()))
    print("mode=self-repair (no ref)")
    print("clean_start=%.3fs removed_inserted_gaps(count=%d, total=%.3fs): %s" % (
        start_s, len(removed), sum(g[1] / 1000.0 for g in removed), removed[:30]))
    print("output dur=%.3f peak=%.3f rms=%.4f remaining_zero_gaps_ge50ms=%d" % (
        out_dur, float(np.abs(raw_i16).max()), rms, len(rem_gaps)))
    if abs(out_dur - args.duration) > 0.01 or rms < 0.005:
        raise RuntimeError("self-repair sanity check failed (duration/rms out of range)")


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("--clean", required=True)
    ap.add_argument("--ref", default=None, help="可选：同时间轴参考音频。不传则走无参考自修复模式（剔除注入的精确零静音块）")
    ap.add_argument("--clean-start", type=float, default=None, help="无参考模式专用：录音中内容起点的秒数，默认自动检测音乐起点")
    ap.add_argument("--duration", type=float, required=True, help="成片时长（秒）")
    ap.add_argument("--out", required=True)
    ap.add_argument("--ffmpeg", default=None)
    args = ap.parse_args()
    global FFMPEG
    FFMPEG = find_ffmpeg(args.ffmpeg)

    cst = load_stereo48(args.clean)
    if args.ref:
        rst = load_stereo48(args.ref)
        r16 = load_mono(args.ref, 16000)
        run_ref_mode(args, cst, rst, r16)
    else:
        run_self_mode(args, cst)


if __name__ == "__main__":
    main()
