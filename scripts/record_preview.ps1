param(
    [Parameter(Mandatory = $true)][string]$WorkDir,
    [int]$Width = 2560,
    [int]$Height = 1600,
    [int]$VideoSeconds = 70,
    [int]$AudioSeconds = 75,
    [int]$PrePlayMs = 1500,
    [int]$ClickX = -1,
    [int]$ClickY = -1,
    [string]$MainWindowTitle = '剪映专业版',
    [string]$Ffmpeg = 'ffmpeg',
    [switch]$SkipFullscreenClick,
    [long]$PreviewHwnd = 0,
    [switch]$ValidateOnly
)
$ErrorActionPreference = 'Stop'
function Resolve-FfmpegPath([string]$p) {
    if ($p -and $p -ne 'ffmpeg' -and (Test-Path $p)) { return (Resolve-Path $p).Path }
    $cmd = Get-Command ffmpeg -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }
    $hits = Get-ChildItem "$env:LOCALAPPDATA\Microsoft\WinGet\Packages\Gyan.FFmpeg*\ffmpeg-*\bin\ffmpeg.exe" -ErrorAction SilentlyContinue | Sort-Object FullName
    if ($hits) { return $hits[-1].FullName }
    throw 'ffmpeg not found. Pass -Ffmpeg <full path to ffmpeg.exe>.'
}
$Ffmpeg = Resolve-FfmpegPath $Ffmpeg
$ShellHost = if (Get-Command pwsh -ErrorAction SilentlyContinue) { 'pwsh' } else { 'powershell' }
if ($ValidateOnly) {
    if (-not (Test-Path (Join-Path $PSScriptRoot 'record_loopback.ps1'))) { throw 'record_loopback.ps1 missing' }
    if (-not (Test-Path (Join-Path $PSScriptRoot 'lib\NAudio.Core.dll'))) { throw 'NAudio.Core.dll missing' }
    Write-Output ("VALIDATE_OK ffmpeg=" + $Ffmpeg + " host=" + $ShellHost)
    exit 0
}

New-Item -ItemType Directory -Force -Path $WorkDir | Out-Null
Add-Type @'
using System;
using System.Text;
using System.Collections.Generic;
using System.Runtime.InteropServices;
public class RecWin {
  [StructLayout(LayoutKind.Sequential)] public struct RECT { public int L,T,R,B; }
  [DllImport("user32.dll")] public static extern bool SetProcessDpiAwarenessContext(IntPtr v);
  [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr h, out RECT r);
  [DllImport("user32.dll")] public static extern bool SetWindowPos(IntPtr h, IntPtr after, int x, int y, int cx, int cy, uint flags);
  [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr h, int cmd);
  [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);
  [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
  [DllImport("user32.dll")] public static extern void keybd_event(byte vk, byte scan, uint flags, UIntPtr extra);
  [DllImport("user32.dll")] public static extern bool SetCursorPos(int x, int y);
  [DllImport("user32.dll")] public static extern void mouse_event(uint f, uint dx, uint dy, uint d, UIntPtr e);
  public delegate bool EnumProc(IntPtr h, IntPtr l);
  [DllImport("user32.dll")] public static extern bool EnumWindows(EnumProc cb, IntPtr l);
  [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr h, out uint pid);
  [DllImport("user32.dll")] public static extern bool IsWindowVisible(IntPtr h);
  [DllImport("user32.dll")] public static extern int GetSystemMetrics(int idx);
  [DllImport("user32.dll", CharSet=CharSet.Unicode)] public static extern int GetWindowText(IntPtr h, StringBuilder sb, int n);

  public static void Focus(IntPtr h) {
    ShowWindow(h, 5);
    keybd_event(0x12, 0, 0, UIntPtr.Zero);          // Alt 键 trick，绕过 SetForegroundWindow 限制
    SetForegroundWindow(h);
    keybd_event(0x12, 0, 2, UIntPtr.Zero);
    System.Threading.Thread.Sleep(600);
  }
  public static void ClickAt(int x, int y) {
    SetCursorPos(x, y);
    System.Threading.Thread.Sleep(200);
    mouse_event(0x2, 0, 0, 0, UIntPtr.Zero);
    System.Threading.Thread.Sleep(60);
    mouse_event(0x4, 0, 0, 0, UIntPtr.Zero);
  }
  public static void Tap(byte vk) { keybd_event(vk, 0, 0, UIntPtr.Zero); System.Threading.Thread.Sleep(80); keybd_event(vk, 0, 2, UIntPtr.Zero); }

  public static List<string> WindowsOfPid(uint pid, int minW) {
    var res = new List<string>();
    EnumWindows((h, l) => {
      uint p; GetWindowThreadProcessId(h, out p);
      if (p == pid && IsWindowVisible(h)) {
        RECT r; GetWindowRect(h, out r);
        if ((r.R - r.L) >= minW) {
          var sb = new StringBuilder(256); GetWindowText(h, sb, 256);
          res.Add(h.ToInt64() + "|" + (r.R - r.L) + "x" + (r.B - r.T) + "@" + r.L + "," + r.T + "|" + sb.ToString());
        }
      }
      return true;
    }, IntPtr.Zero);
    return res;
  }
}
'@
# 关键：必须设置 DPI 感知，否则所有 Win32 坐标与点击坐标会被系统按缩放比例虚拟化
[RecWin]::SetProcessDpiAwarenessContext([IntPtr](-4)) | Out-Null
# 自动对齐实际物理屏幕尺寸：当切 2K 失败退回原生分辨率时，防止 gdigrab 尺寸写死导致黑边或录错区域
$physW = [RecWin]::GetSystemMetrics(0)
$physH = [RecWin]::GetSystemMetrics(1)
if ($physW -ge 800 -and $physH -ge 600 -and ($physW -ne $Width -or $physH -ne $Height)) {
    Write-Output ("AUTO_ADJUST_CAPTURE_SIZE requested ${Width}x${Height} -> actual physical screen ${physW}x${physH}")
    $Width = $physW
    $Height = $physH
}

$proc = Get-Process -Name 'JianyingPro' -ErrorAction Stop | Where-Object { $_.MainWindowHandle -ne 0 } | Select-Object -First 1
if (-not $proc) { throw 'JianyingPro process with a main window not found (please open the draft in Jianying first)' }
$pidVal = $proc.Id
$wins = [RecWin]::WindowsOfPid($pidVal, 1000)
Write-Output ('candidate windows: ' + ($wins -join ' ; '))
$mainH = [IntPtr]$proc.MainWindowHandle
if ($mainH -eq [IntPtr]::Zero) { throw 'Jianying main window handle not found' }

# 1. 准备播放头归零与全屏窗口
Add-Type -Namespace RecN -Name U2 -Member '[DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr h, int c);'
if ($SkipFullscreenClick -and $PreviewHwnd -ne 0) {
    # 调用方已开好全屏预览：直接对预览窗口归零（不聚焦主窗口，避免触发焦点切换关闭全屏）
    [RecWin]::Focus([IntPtr]$PreviewHwnd)
    [RecWin]::Tap(0x24)   # VK_HOME
    Start-Sleep -Milliseconds 600
} else {
    [RecN.U2]::ShowWindow($mainH, 3) | Out-Null
    Start-Sleep -Milliseconds 400
    [RecWin]::Focus($mainH)
    [RecWin]::Tap(0x24)
    Start-Sleep -Milliseconds 600
    if (-not $SkipFullscreenClick) {
        if ($ClickX -lt 0 -or $ClickY -lt 0) { throw 'Provide -ClickX/-ClickY (physical pixels of fullscreen button), or use -SkipFullscreenClick -PreviewHwnd <hwnd>' }
        [RecWin]::ClickAt($ClickX, $ClickY)
        Start-Sleep -Seconds 3
    }
}

# 3. 找到全屏预览窗口：优先用调用方显式传入的 PreviewHwnd；否则取非主窗口中面积最大的那个
if ($PreviewHwnd -ne 0) {
    $fsH = [IntPtr]$PreviewHwnd
} else {
    $fsH = [IntPtr]::Zero
    $minW = [Math]::Min(1500, [int]($Width * 0.7))
    $big = [RecWin]::WindowsOfPid($pidVal, $minW)
    Write-Output ('big windows searched with minW=' + $minW)
    $bestArea = 0
    foreach ($line in $big) {
        $parts = $line.Split('|')
        $h = [IntPtr][long]$parts[0]
        $dim = $parts[1].Split('x')
        $area = [long]$dim[0] * [long]($dim[1].Split('@')[0])
        if ($h -ne $mainH -and $area -gt $bestArea) { $bestArea = $area; $fsH = $h }
    }
}
if ($fsH -eq [IntPtr]::Zero) {
    throw 'Fullscreen preview window not detected. Recommended flow: open fullscreen preview via computer-use click on the player fullscreen icon first, then pass -SkipFullscreenClick -PreviewHwnd <hwnd>. Aborting to avoid recording a bad capture.'
}
Write-Output ('preview hwnd=' + $fsH.ToInt64() + ' all big=' + ($big -join ' ; '))

# 4. 关键修复：200% DPI 缩放下剪映全屏窗口物理尺寸会变成屏幕的 2 倍（如 5120x3200），画面被放大裁切。
#    用 SetWindowPos 强制回物理分辨率尺寸即可恢复正常 fit-height 居中显示。
if ($fsH -ne $mainH) {
    [RecWin]::SetWindowPos($fsH, [IntPtr]::Zero, 0, 0, $Width, $Height, 0x0040) | Out-Null
    Start-Sleep -Seconds 2
}
[RecWin]::Focus($fsH)
[RecWin]::SetCursorPos(2, 2) | Out-Null   # 鼠标藏到角落，避免入镜

# 5. 同一次阻塞进程内完成：启动音频子进程 -> 启动 ffmpeg -> 按 Space 播放 -> 等子进程结束
#    （Shell 工具调用结束后其子进程可能被回收，因此整个流程必须一次跑完）
$audioOut = Join-Path $WorkDir 'loopback.wav'
$audioLog = Join-Path $WorkDir 'audio_log.txt'
$ffmpegLog = Join-Path $WorkDir 'ffmpeg_log.txt'
Remove-Item $audioOut, $audioLog, $ffmpegLog, (Join-Path $WorkDir 'screen.mp4') -ErrorAction SilentlyContinue

$a = Start-Process -FilePath $ShellHost -ArgumentList @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', (Join-Path $PSScriptRoot 'record_loopback.ps1'), '-OutPath', $audioOut, '-Seconds', "$AudioSeconds") -RedirectStandardOutput $audioLog -WindowStyle Hidden -PassThru
$deadline = (Get-Date).AddSeconds(30)
$audioStartMs = 0
while ((Get-Date) -lt $deadline) {
    if (Test-Path $audioLog) {
        $c = Get-Content $audioLog -Raw -ErrorAction SilentlyContinue
        if ($c -match 'started\s+(\d+)') { $audioStartMs = [long]$Matches[1]; break }
    }
    Start-Sleep -Milliseconds 100
}
if ($audioStartMs -eq 0) { throw 'audio recorder failed to start' }

$videoOut = Join-Path $WorkDir 'screen.mp4'
$v = Start-Process -FilePath $Ffmpeg -ArgumentList @('-hide_banner', '-y', '-f', 'gdigrab', '-framerate', '30', '-video_size', "${Width}x${Height}", '-offset_x', '0', '-offset_y', '0', '-i', 'desktop', '-c:v', 'libx264', '-preset', 'ultrafast', '-crf', '10', '-pix_fmt', 'yuv420p', '-t', "$VideoSeconds", $videoOut) -RedirectStandardError $ffmpegLog -WindowStyle Hidden -PassThru
$ffmpegLaunchMs = [DateTimeOffset]::Now.ToUnixTimeMilliseconds()

Start-Sleep -Milliseconds $PrePlayMs
[RecWin]::Focus($fsH)
[RecWin]::SetCursorPos(2, 2) | Out-Null
[RecWin]::Tap(0x20)   # Space 开始播放
Start-Sleep -Milliseconds 120
[RecWin]::SetCursorPos(2, 2) | Out-Null
$pressMs = [DateTimeOffset]::Now.ToUnixTimeMilliseconds()
@{ audio_start_ms = $audioStartMs; ffmpeg_launch_ms = $ffmpegLaunchMs; press_ms = $pressMs; preview_hwnd = $fsH.ToInt64() } |
    ConvertTo-Json | Set-Content (Join-Path $WorkDir 'rec_meta.json')

$v.WaitForExit(180000) | Out-Null
$a.WaitForExit(180000) | Out-Null
Write-Output 'RECORD_DONE'
Get-Item $videoOut, $audioOut | Select-Object Name, Length
