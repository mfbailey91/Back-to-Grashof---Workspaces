import AppKit
import AVFoundation

enum EncodingError: Error {
    case invalidArguments, badFrame(Int), incompatibleWriter, missingPool, badPixelBuffer, incomplete
}

func encode() throws {
    let args = CommandLine.arguments
    guard args.count == 6, let count = Int(args[3]), let fps = Int32(args[4]),
          let stride = Int(args[5]), count > 0, fps > 0, stride > 0
    else { throw EncodingError.invalidArguments }
    let directory = URL(fileURLWithPath: args[1], isDirectory: true)
    let output = URL(fileURLWithPath: args[2])
    let inputURL: (Int) -> URL = {
        directory.appendingPathComponent(String(format: "%04d.png", $0))
    }
    guard let source = NSBitmapImageRep(data: try Data(contentsOf: inputURL(0)))
    else { throw EncodingError.badFrame(0) }
    let divisor = stride == 1 ? 1 : 2
    let width = source.pixelsWide / divisor
    let height = source.pixelsHigh / divisor

    let writer = try AVAssetWriter(outputURL: output, fileType: .mp4)
    let input = AVAssetWriterInput(mediaType: .video, outputSettings: [
        AVVideoCodecKey: AVVideoCodecType.h264,
        AVVideoWidthKey: width, AVVideoHeightKey: height,
        AVVideoCompressionPropertiesKey: [
            AVVideoAverageBitRateKey: stride == 1 ? 3_000_000 : 600_000,
            AVVideoAllowFrameReorderingKey: false,
        ],
    ])
    input.mediaTimeScale = fps * 600
    let adaptor = AVAssetWriterInputPixelBufferAdaptor(assetWriterInput: input, sourcePixelBufferAttributes: [
        kCVPixelBufferPixelFormatTypeKey as String: Int(kCVPixelFormatType_32BGRA),
        kCVPixelBufferWidthKey as String: width, kCVPixelBufferHeightKey as String: height,
        kCVPixelBufferCGImageCompatibilityKey as String: true,
        kCVPixelBufferCGBitmapContextCompatibilityKey as String: true,
    ])
    guard writer.canAdd(input) else { throw EncodingError.incompatibleWriter }
    writer.add(input)
    guard writer.startWriting() else { throw writer.error ?? EncodingError.incompatibleWriter }
    writer.startSession(atSourceTime: .zero)
    guard let pool = adaptor.pixelBufferPool else { throw EncodingError.missingPool }
    for (index, frame) in Swift.stride(from: 0, to: count, by: stride).enumerated() {
        while !input.isReadyForMoreMediaData {
            guard writer.status == .writing else { throw writer.error ?? EncodingError.incomplete }
            Thread.sleep(forTimeInterval: 0.003)
        }
        try autoreleasepool {
            guard let image = NSBitmapImageRep(data: try Data(contentsOf: inputURL(frame)))?.cgImage
            else { throw EncodingError.badFrame(frame) }
            var optional: CVPixelBuffer?
            guard CVPixelBufferPoolCreatePixelBuffer(nil, pool, &optional) == kCVReturnSuccess,
                let buffer = optional else { throw EncodingError.badPixelBuffer }
            CVPixelBufferLockBaseAddress(buffer, [])
            do {
                defer { CVPixelBufferUnlockBaseAddress(buffer, []) }
                let bitmap = CGBitmapInfo.byteOrder32Little.rawValue | CGImageAlphaInfo.premultipliedFirst.rawValue
                guard let context = CGContext(data: CVPixelBufferGetBaseAddress(buffer),
                    width: width, height: height, bitsPerComponent: 8,
                    bytesPerRow: CVPixelBufferGetBytesPerRow(buffer),
                    space: CGColorSpaceCreateDeviceRGB(), bitmapInfo: bitmap)
                else { throw EncodingError.badPixelBuffer }
                context.interpolationQuality = .high
                context.draw(image, in: CGRect(x: 0, y: 0, width: width, height: height))
            }
            guard adaptor.append(buffer, withPresentationTime: CMTime(value: Int64(index), timescale: fps))
            else { throw writer.error ?? EncodingError.badFrame(frame) }
        }
    }
    let expected = (count + stride - 1) / stride
    writer.endSession(atSourceTime: CMTime(value: Int64(expected), timescale: fps))
    input.markAsFinished()
    let finished = DispatchSemaphore(value: 0)
    writer.finishWriting { finished.signal() }
    finished.wait()
    guard writer.status == .completed else { throw writer.error ?? EncodingError.incomplete }

    let asset = AVURLAsset(url: output)
    guard let track = asset.tracks(withMediaType: .video).first else { throw EncodingError.incomplete }
    guard abs(Double(track.nominalFrameRate) - Double(fps)) < 1e-3,
          abs(asset.duration.seconds - Double(expected) / Double(fps)) < 1e-5
    else { throw EncodingError.incomplete }
    print("\(width)x\(height), \(track.nominalFrameRate) fps, \(asset.duration.seconds) seconds")
}

try encode()
