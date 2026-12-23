// Optional offline, anonymous face placement measurements for sampled frames.
// Input: 270 x 480 RGBA. Never emit pixels, landmarks, names or embeddings.
import Foundation
import Vision

let width = 270, height = 480
let input = FileHandle.standardInput
let length = width * height * 4
while true {
    var data = Data()
    while data.count < length {
        let fragment = input.readData(ofLength: length - data.count)
        if fragment.isEmpty { exit(data.isEmpty ? 0 : 1) }
        data.append(fragment)
    }
    try autoreleasepool {
        guard let provider = CGDataProvider(data: data as CFData),
              let image = CGImage(width: width, height: height, bitsPerComponent: 8,
                   bitsPerPixel: 32, bytesPerRow: width * 4, space: CGColorSpaceCreateDeviceRGB(),
                   bitmapInfo: CGBitmapInfo(rawValue: CGImageAlphaInfo.noneSkipLast.rawValue),
                   provider: provider, decode: nil, shouldInterpolate: false, intent: .defaultIntent)
        else { exit(1) }
        let request = VNDetectFaceRectanglesRequest()
        try VNImageRequestHandler(cgImage: image).perform([request])
        guard let box = request.results?.map({ $0.boundingBox }).max(by: { $0.width < $1.width })
        else { print("unknown"); return }
        let column = box.midX < 0.35 ? "left" : box.midX > 0.65 ? "right" : "center"
        let row = box.midY > 0.67 ? "top" : box.midY < 0.33 ? "bottom" : "middle"
        print((box.width >= 0.32 ? "large" : "small") + "-" + row + "-" + column)
    }
}
