// Only coarse locations of observed hands. No identity or gesture inference.
import Foundation
import Vision

guard CommandLine.arguments.count == 3,
      let count = Int(CommandLine.arguments[2]), (1...12).contains(count) else { exit(1) }
let directory = URL(fileURLWithPath: CommandLine.arguments[1])
let request = VNDetectHumanHandPoseRequest()
request.maximumHandCount = 2
var observations = [[[Double]]]()
for index in 0..<count {
    try autoreleasepool {
        let url = directory.appendingPathComponent("\(index).png")
        try VNImageRequestHandler(url: url).perform([request])
        var frame = [[Double]]()
        for hand in request.results ?? [] {
            let points = try hand.recognizedPoints(.all).values.filter { $0.confidence >= 0.55 }
            guard points.count >= 6 else { continue }
            let x = points.map { Double($0.location.x) }.sorted()
            let y = points.map { 1 - Double($0.location.y) }.sorted()
            frame.append([x[x.count/2], y[y.count/2]])
        }
        observations.append(frame)
    }
}
FileHandle.standardOutput.write(try JSONSerialization.data(withJSONObject: observations))
