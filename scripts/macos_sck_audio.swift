// macOS 13+ ScreenCaptureKit 原生系统音频回环采集（无需 BlackHole 等虚拟声卡驱动）。
// 输出 32-bit IEEE Float 立体声 WAV (48kHz)，启动成功时向 stdout 打印 `started <unix_ms>`。
import Foundation
import ScreenCaptureKit
import CoreMedia
import AudioToolbox

final class AudioRingSink {
    private let handle: FileHandle
    private var dataBytes: UInt32 = 0

    init(path: String, sampleRate: UInt32, channels: UInt16) throws {
        FileManager.default.createFile(atPath: path, contents: nil)
        self.handle = try FileHandle(forWritingTo: URL(fileURLWithPath: path))
        var header = Data()
        func u32(_ v: UInt32) { var x = v.littleEndian; header.append(Data(bytes: &x, count: 4)) }
        func u16(_ v: UInt16) { var x = v.littleEndian; header.append(Data(bytes: &x, count: 2)) }
        header.append("RIFF".data(using: .ascii)!); u32(36); header.append("WAVE".data(using: .ascii)!)
        header.append("fmt ".data(using: .ascii)!); u32(16); u16(3) // IEEE float
        u16(channels); u32(sampleRate); u32(sampleRate * UInt32(channels) * 4)
        u16(channels * 4); u16(32); header.append("data".data(using: .ascii)!); u32(0)
        try self.handle.write(contentsOf: header)
    }

    func append(_ bytes: UnsafeRawPointer, count: Int) throws {
        if count > 0 {
            let chunk = Data(bytes: bytes, count: count)
            try self.handle.write(contentsOf: chunk)
            self.dataBytes += UInt32(count)
        }
    }

    func close() throws {
        var riffSize = (36 + self.dataBytes).littleEndian
        var dataSize = self.dataBytes.littleEndian
        try self.handle.seek(toOffset: 4)
        try self.handle.write(contentsOf: Data(bytes: &riffSize, count: 4))
        try self.handle.seek(toOffset: 40)
        try self.handle.write(contentsOf: Data(bytes: &dataSize, count: 4))
        try self.handle.close()
    }
}

@available(macOS 13.0, *)
final class SCKAudioRecorder: NSObject, SCStreamOutput, SCStreamDelegate {
    private var stream: SCStream?
    private var sink: AudioRingSink?
    private let queue = DispatchQueue(label: "sck.audio.write")
    private let lock = NSLock()
    private var failedMessage: String?

    func start(path: String, seconds: Double) async throws {
        self.sink = try AudioRingSink(path: path, sampleRate: 48000, channels: 2)
        let content: SCShareableContent = try await SCShareableContent.excludingDesktopWindows(false, onScreenWindowsOnly: true)
        guard let display = content.displays.first else {
            throw NSError(domain: "SCKAudio", code: 2, userInfo: [NSLocalizedDescriptionKey: "No shareable display found. Check Screen Recording permission."])
        }
        let filter = SCContentFilter(display: display, excludingApplications: [], exceptingWindows: [])
        let cfg = SCStreamConfiguration()
        cfg.capturesAudio = true
        cfg.excludesCurrentProcessAudio = true
        cfg.sampleRate = 48000
        cfg.channelCount = 2
        cfg.width = 64
        cfg.height = 64
        cfg.minimumFrameInterval = CMTime(value: 1, timescale: 10)
        let stream = SCStream(filter: filter, configuration: cfg, delegate: self)
        try stream.addStreamOutput(self, type: .audio, sampleHandlerQueue: queue)
        self.stream = stream
        try await stream.startCapture()
        print("started \(Int(Date().timeIntervalSince1970 * 1000))")
        fflush(stdout)

        let nanos = UInt64(max(0.1, seconds) * 1_000_000_000)
        try? await Task.sleep(nanoseconds: nanos)
        try? await stream.stopCapture()
        finish()
    }

    func stream(_ stream: SCStream, didOutputSampleBuffer sampleBuffer: CMSampleBuffer, of type: SCStreamOutputType) {
        guard type == .audio, sampleBuffer.isValid, CMSampleBufferIsReady(sampleBuffer) else { return }
        guard let blockBuffer = CMSampleBufferGetDataBuffer(sampleBuffer) else { return }
        let totalLen = CMBlockBufferGetDataLength(blockBuffer)
        guard totalLen > 0 else { return }
        var ptr: UnsafeMutablePointer<Int8>?
        var lengthAtOffset = 0
        var totalLength = 0
        let status = CMBlockBufferGetDataPointer(blockBuffer, atOffset: 0, lengthAtOffsetOut: &lengthAtOffset, totalLengthOut: &totalLength, dataPointerOut: &ptr)
        guard status == kCMBlockBufferNoErr, let base = ptr, totalLength > 0 else { return }
        // ScreenCaptureKit 默认输出 float32 非交错双声道：用 AudioBufferList 更稳妥处理两种布局
        var sizeNeeded = 0
        CMSampleBufferGetAudioBufferListWithRetainedBlockBuffer(sampleBuffer, bufferListSizeNeededOut: &sizeNeeded, bufferListOut: nil, bufferListSize: 0, blockBufferAllocator: kCFAllocatorDefault, blockBufferMemoryAllocator: kCFAllocatorDefault, flags: 0, blockBufferOut: nil)
        if sizeNeeded > 0 {
            let raw = UnsafeMutableRawPointer.allocate(byteCount: sizeNeeded, alignment: 16)
            defer { raw.deallocate() }
            let ablPtr = raw.bindMemory(to: AudioBufferList.self, capacity: 1)
            var keepAlive: CMBlockBuffer?
            let st = CMSampleBufferGetAudioBufferListWithRetainedBlockBuffer(sampleBuffer, bufferListSizeNeededOut: nil, bufferListOut: ablPtr, bufferListSize: sizeNeeded, blockBufferAllocator: kCFAllocatorDefault, blockBufferMemoryAllocator: kCFAllocatorDefault, flags: kCMSampleBufferFlag_AudioBufferList_Assure16ByteAlignment, blockBufferOut: &keepAlive)
            if st == noErr {
                let buffers = UnsafeMutableAudioBufferListPointer(ablPtr)
                if buffers.count == 2 && buffers[0].mNumberChannels == 1 && buffers[1].mNumberChannels == 1 {
                    let n = min(buffers[0].mDataByteSize, buffers[1].mDataByteSize) / 4
                    if let d0 = buffers[0].mData?.assumingMemoryBound(to: Float.self), let d1 = buffers[1].mData?.assumingMemoryBound(to: Float.self) {
                        var inter = [Float](repeating: 0, count: Int(n) * 2)
                        for i in 0..<Int(n) { inter[2 * i] = d0[i]; inter[2 * i + 1] = d1[i] }
                        inter.withUnsafeBytes { b in try? self.sink?.append(b.baseAddress!, count: b.count) }
                        return
                    }
                }
                for buf in buffers {
                    if let p = buf.mData, buf.mDataByteSize > 0 {
                        try? self.sink?.append(p, count: Int(buf.mDataByteSize))
                    }
                }
                return
            }
        }
        try? self.sink?.append(base, count: totalLength)
    }

    func stream(_ stream: SCStream, didStopWithError error: Error) {
        lock.lock()
        failedMessage = error.localizedDescription
        lock.unlock()
        finish()
    }

    private func finish() {
        try? sink?.close()
        sink = nil
    }
}

if #available(macOS 13.0, *) {
    let args = CommandLine.arguments
    func valueOf(_ flag: String, default def: String) -> String {
        if let i = args.firstIndex(of: flag), i + 1 < args.count { return args[i + 1] }
        return def
    }
    let outPath = valueOf("--out", default: "loopback.wav")
    let seconds = Double(valueOf("--seconds", default: "75")) ?? 75
    let semaphore = DispatchSemaphore(value: 0)
    Task {
        do {
            let rec = SCKAudioRecorder()
            try await rec.start(path: outPath, seconds: seconds)
            semaphore.signal()
        } catch {
            FileHandle.standardError.write(("SCK audio error: \(error.localizedDescription)\n").data(using: .utf8)!)
            semaphore.signal()
            exit(2)
        }
    }
    _ = semaphore.wait(timeout: .now() + seconds + 30)
} else {
    FileHandle.standardError.write("ScreenCaptureKit audio requires macOS 13.0 or later. Use --backend avfoundation --device 'BlackHole 2ch' fallback.\n".data(using: .utf8)!)
    exit(3)
}
