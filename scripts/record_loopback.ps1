param(
    [Parameter(Mandatory = $true)][string]$OutPath,
    [Parameter(Mandatory = $true)][int]$Seconds
)
$ErrorActionPreference = 'Stop'
$lib = Join-Path $PSScriptRoot 'lib'
Add-Type -Path (Join-Path $lib 'NAudio.Core.dll')
Add-Type -Path (Join-Path $lib 'NAudio.Wasapi.dll')
$tpa = [System.AppContext]::GetData('TRUSTED_PLATFORM_ASSEMBLIES') -split ';'
$refs = $tpa + @((Join-Path $lib 'NAudio.Core.dll'), (Join-Path $lib 'NAudio.Wasapi.dll'))
Add-Type -ReferencedAssemblies $refs -TypeDefinition @'
using System;
using System.Diagnostics;
using NAudio.CoreAudioApi;
using NAudio.Wave;

public class LoopbackRecorderSafe {
    private WasapiLoopbackCapture cap;
    private WaveFileWriter writer;
    private Stopwatch sw;
    private long frameSize;
    private byte[] zeros = new byte[8 * 96000];
    public long StartTimeMs;
    public string Error = "";

    public void Start(string outPath) {
        cap = new WasapiLoopbackCapture();
        var wf = cap.WaveFormat;
        frameSize = (long)(wf.Channels * (wf.BitsPerSample / 8));
        writer = new WaveFileWriter(outPath, wf);
        cap.DataAvailable += (s, e) => {
            try {
                long expectedFrames = (long)Math.Floor(sw.Elapsed.TotalSeconds * (cap.WaveFormat.AverageBytesPerSecond / (double)frameSize));
                long expectedBytes = expectedFrames * frameSize;
                long deficit = expectedBytes - writer.Length;
                if (deficit >= frameSize * 4) {
                    // 关键：补静音字节数必须是帧字节数（如 8 字节）的整数倍，否则后续全部样本字节错位出现 NaN/垃圾值
                    long pad = deficit - (deficit % frameSize);
                    while (pad > 0) {
                        int w = (int)Math.Min(zeros.Length, pad);
                        writer.Write(zeros, 0, w);
                        pad -= w;
                    }
                }
                writer.Write(e.Buffer, 0, e.BytesRecorded);
            } catch (Exception ex) { Error = ex.ToString(); }
        };
        cap.RecordingStopped += (s, e) => { };
        writer.Flush();
        sw = Stopwatch.StartNew();
        StartTimeMs = DateTimeOffset.Now.ToUnixTimeMilliseconds();
        cap.StartRecording();
    }
    public void Stop() {
        try { cap.StopRecording(); } catch { }
        long len = writer.Length;
        writer.Flush();
        writer.Dispose();
        cap.Dispose();
        Console.WriteLine("stopped bytes=" + len + " at=" + DateTimeOffset.Now.ToUnixTimeMilliseconds() + " err=" + Error);
    }
}
'@
$r = [LoopbackRecorderSafe]::new()
$r.Start($OutPath)
Write-Output ("started " + $r.StartTimeMs)
$start = Get-Date
while (((Get-Date) - $start).TotalSeconds -lt $Seconds) { Start-Sleep -Milliseconds 200 }
$r.Stop()
