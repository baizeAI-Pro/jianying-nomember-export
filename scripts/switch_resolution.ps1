param(
    [ValidateSet('Query', 'Set', 'Restore')][string]$Action = 'Query',
    [int]$Width = 2560,
    [int]$Height = 1600,
    [string]$StateFile = (Join-Path $env:TEMP 'jianying_nomember_orig_display.json'),
    [switch]$ValidateOnly
)
$ErrorActionPreference = 'Stop'
if ($ValidateOnly) {
    Write-Output 'SWITCH_VALIDATE_OK'
    exit 0
}
Add-Type @'
using System;
using System.Collections.Generic;
using System.Runtime.InteropServices;
using System.Text;

public static class DispRaw {
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] public static extern bool EnumDisplaySettings(string dev, uint mode, IntPtr buf);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] public static extern int ChangeDisplaySettings(IntPtr buf, int flags);
    [DllImport("user32.dll")] public static extern bool SetProcessDpiAwarenessContext(IntPtr v);

    public const int BYTES = 220;
    public const uint ENUM_CURRENT_SETTINGS = 0xFFFFFFFF;

    static IntPtr NewBuf() {
        IntPtr b = Marshal.AllocHGlobal(BYTES);
        for (int i = 0; i < BYTES; i++) Marshal.WriteByte(b, i, 0);
        Marshal.WriteInt16(b, 68, BYTES); // dmSize 偏移 68（Win10/11 x64 固定）
        return b;
    }

    public class Mode {
        public int width, height, bpp, freq;
        public IntPtr raw;
        public string ToStr() { return width + "x" + height + "@" + freq + "Hz(" + bpp + "bpp)"; }
    }

    static Mode ParseBuf(IntPtr b) {
        Mode m = new Mode();
        // 标准偏移：bitsPerPel=168, width=172, height=176, frequency=184；若不符则动态扫描一次
        m.bpp = Marshal.ReadInt32(b, 168);
        m.width = Marshal.ReadInt32(b, 172);
        m.height = Marshal.ReadInt32(b, 176);
        m.freq = Marshal.ReadInt32(b, 184);
        if (!(m.width >= 640 && m.height >= 480 && m.bpp >= 16)) {
            for (int off = 160; off <= 180; off += 4) {
                int w = Marshal.ReadInt32(b, off), h = Marshal.ReadInt32(b, off + 4);
                int bp = Marshal.ReadInt32(b, off - 4), fq = Marshal.ReadInt32(b, off + 12);
                if (w >= 640 && h >= 480 && (bp == 16 || bp == 24 || bp == 32) && fq >= 20 && fq <= 500) {
                    m.bpp = bp; m.width = w; m.height = h; m.freq = fq;
                    // 动态偏移缓存到静态字段
                    OffW = off; OffH = off + 4; OffBpp = off - 4; OffFreq = off + 12;
                    break;
                }
            }
        }
        return m;
    }
    static int OffW = 172, OffH = 176, OffBpp = 168, OffFreq = 184;

    public static Mode GetCurrent() {
        IntPtr b = NewBuf();
        Mode m = new Mode();
        if (EnumDisplaySettings(null, ENUM_CURRENT_SETTINGS, b)) {
            m.bpp = Marshal.ReadInt32(b, OffBpp);
            m.width = Marshal.ReadInt32(b, OffW);
            m.height = Marshal.ReadInt32(b, OffH);
            m.freq = Marshal.ReadInt32(b, OffFreq);
        }
        Marshal.FreeHGlobal(b);
        return m;
    }

    public static List<Mode> ListModes() {
        var list = new List<Mode>();
        for (uint i = 0; i < 600; i++) {
            IntPtr b = NewBuf();
            if (!EnumDisplaySettings(null, i, b)) { Marshal.FreeHGlobal(b); break; }
            var m = ParseBuf(b);
            m.raw = b; // 调用方负责释放或内部使用
            list.Add(m);
        }
        return list;
    }

    // 用驱动枚举出的原生 DEVMODE 原样提交（不做手改，避免字段错位导致 DISP_CHANGE_BADMODE）
    public static int SetExact(int w, int h, int preferredFreq) {
        var all = ListModes();
        Mode best = null;
        foreach (var m in all) {
            if (m.width == w && m.height == h && (m.bpp == 32 || m.bpp == 24 || m.bpp == 0)) {
                if (m.freq == preferredFreq) { best = m; break; }
                if (best == null || Math.Abs(m.freq - preferredFreq) < Math.Abs(best.freq - preferredFreq)) best = m;
            }
        }
        int ret = -999;
        if (best != null) ret = ChangeDisplaySettings(best.raw, 0);
        foreach (var m in all) if (m.raw != IntPtr.Zero) Marshal.FreeHGlobal(m.raw);
        return ret;
    }
}
'@
[DispRaw]::SetProcessDpiAwarenessContext([IntPtr](-4)) | Out-Null

function Write-Result($obj) { $obj | ConvertTo-Json -Depth 5 -Compress }

if ($Action -eq 'Query') {
    $cur = [DispRaw]::GetCurrent()
    $modes = [DispRaw]::ListModes()
    $uniq = @{}
    foreach ($m in $modes) { $uniq["$($m.width)x$($m.height)"] = $true }
    $resStr = @($uniq.Keys | Sort-Object { [int]($_.Split('x')[0]) } -Descending)
    foreach ($m in $modes) { if ($m.raw -ne [IntPtr]::Zero) { [void][Runtime.InteropServices.Marshal]::FreeHGlobal($m.raw) } }
    Write-Result ([ordered]@{ action = 'Query'; current = [ordered]@{ width = $cur.width; height = $cur.height; bpp = $cur.bpp; freq = $cur.freq }; supported_resolutions = $resStr })
    exit 0
}

if ($Action -eq 'Set') {
    $cur = [DispRaw]::GetCurrent()
    if (Test-Path $StateFile) {
        $orig = Get-Content $StateFile -Raw -Encoding UTF8 | ConvertFrom-Json
        $origW = [int]$orig.width; $origH = [int]$orig.height; $origF = [int]$orig.freq
    } else {
        $origW = $cur.width; $origH = $cur.height; $origF = $cur.freq
        ([ordered]@{ width = $origW; height = $origH; freq = $origF } | ConvertTo-Json -Compress) | Set-Content $StateFile -Encoding UTF8
    }
    $ret = [DispRaw]::SetExact($Width, $Height, 60)
    Start-Sleep -Milliseconds 800
    $after = [DispRaw]::GetCurrent()
    $ok = ($ret -eq 0 -and $after.width -eq $Width -and $after.height -eq $Height)
    if ($ok) {
        Write-Result ([ordered]@{ action = 'Set'; requested = "$Width`x$Height"; actual = [ordered]@{ width = $after.width; height = $after.height; freq = $after.freq }; original = [ordered]@{ width = $origW; height = $origH; freq = $origF }; fallback_used = $false; message = 'Target resolution applied.' })
        exit 0
    }
    # 目标分辨率不被驱动/显示器支持：退回切换前的原生/原始分辨率，并用返回值告知调用方按 actual 尺寸走
    [void][DispRaw]::SetExact($origW, $origH, $origF)
    Start-Sleep -Milliseconds 800
    $fb = [DispRaw]::GetCurrent()
    Write-Result ([ordered]@{ action = 'Set'; requested = "$Width`x$Height"; actual = [ordered]@{ width = $fb.width; height = $fb.height; freq = $fb.freq }; original = [ordered]@{ width = $origW; height = $origH; freq = $origF }; fallback_used = $true; ret_code = $ret; message = 'Requested mode unsupported or failed; fell back to original/native resolution. Pass actual.width/height to record_preview.ps1 and let analyze_recording.py auto-detect crop.' })
    exit 0
}

if ($Action -eq 'Restore') {
    if (-not (Test-Path $StateFile)) {
        $cur = [DispRaw]::GetCurrent()
        Write-Result ([ordered]@{ action = 'Restore'; restored = $false; message = "No saved state file at $StateFile; current $($cur.width)x$($cur.height)." })
        exit 0
    }
    $orig = Get-Content $StateFile -Raw -Encoding UTF8 | ConvertFrom-Json
    [void][DispRaw]::SetExact([int]$orig.width, [int]$orig.height, [int]$orig.freq)
    Start-Sleep -Milliseconds 800
    $now = [DispRaw]::GetCurrent()
    Remove-Item -LiteralPath $StateFile -ErrorAction SilentlyContinue
    $ok = ($now.width -eq [int]$orig.width -and $now.height -eq [int]$orig.height)
    Write-Result ([ordered]@{ action = 'Restore'; restored = $ok; current = [ordered]@{ width = $now.width; height = $now.height; freq = $now.freq } })
    if ($ok) { exit 0 } else { exit 1 }
}
