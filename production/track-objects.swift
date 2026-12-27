// Anonymous boxes in local sampled images. No face descriptors or identity matching.
import Foundation
import Vision

let directory = URL(fileURLWithPath: CommandLine.arguments[1])
let count = Int(CommandLine.arguments[2]) ?? 0
guard (1...480).contains(count) else { exit(1) }
let people = VNDetectHumanRectanglesRequest()
people.upperBodyOnly = true
let panels = VNDetectRectanglesRequest()
panels.minimumAspectRatio = 0.28
panels.maximumAspectRatio = 0.92
panels.minimumSize = 0.085
panels.quadratureTolerance = 36
panels.minimumConfidence = 0.65
panels.maximumObservations = 12
func xywh(_ rect: CGRect) -> [CGFloat] {
    [rect.minX, 1 - rect.maxY, rect.width, rect.height]
}
var result = [[[String: Any]]]()
for index in 0..<count {
    try autoreleasepool {
        let file = directory.appendingPathComponent("\(index).png")
        try VNImageRequestHandler(url: file).perform([people, panels])
        var frame = [[String: Any]]()
        for person in people.results ?? [] where person.confidence >= 0.55 {
            frame.append(["kind": "person", "box": xywh(person.boundingBox),
                          "confidence": person.confidence])
        }
        for panel in panels.results ?? [] {
            let w = hypot((panel.topRight.x-panel.topLeft.x)*270, (panel.topRight.y-panel.topLeft.y)*480)
            let h = hypot((panel.bottomLeft.x-panel.topLeft.x)*270, (panel.bottomLeft.y-panel.topLeft.y)*480)
            guard h > 1 else { continue }
            frame.append(["kind": "panel", "box": xywh(panel.boundingBox),
                          "ratio": w/h, "confidence": panel.confidence])
        }
        result.append(frame)
    }
}
FileHandle.standardOutput.write(try JSONSerialization.data(withJSONObject: result))
