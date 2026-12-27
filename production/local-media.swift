// Optional macOS 26 local backends. No asset installation, device capture or tools.
import Foundation
import AVFoundation
import Speech
import Vision
import FoundationModels

func emit(_ value: Any) throws {
    FileHandle.standardOutput.write(try JSONSerialization.data(withJSONObject: value))
}

@available(macOS 26, *)
func speech(_ lang: String, _ path: String) async throws {
    let locales = await SpeechTranscriber.installedLocales
    guard SpeechTranscriber.isAvailable,
          let locale = locales.first(where: { $0.language.languageCode?.identifier == lang }) else {
        try emit(["status": "needs_model"])
        return
    }
    let module = SpeechTranscriber(locale: locale, transcriptionOptions: [],
                                   reportingOptions: [], attributeOptions: [.audioTimeRange])
    let analyzer = SpeechAnalyzer(modules: [module])
    let file = try AVAudioFile(forReading: URL(fileURLWithPath: path))
    try await analyzer.start(inputAudioFile: file, finishAfterFile: true)
    var segments = [[String: Any]]()
    for try await result in module.results where result.isFinal {
        let text = String(result.text.characters).trimmingCharacters(in: .whitespacesAndNewlines)
        if !text.isEmpty {
            segments.append(["start": result.range.start.seconds,
                             "end": result.range.end.seconds, "text": text])
        }
    }
    try emit(["segments": segments])
}

@available(macOS 26, *)
func screen(_ lang: String, _ directory: String, _ input: Data) throws {
    let request = VNRecognizeTextRequest()
    request.recognitionLevel = .accurate
    request.usesLanguageCorrection = false
    let available = try request.supportedRecognitionLanguages()
    guard let selected = available.first(where: { $0.split(separator: "-").first == Substring(lang) }) else {
        try emit(["status": "needs_model"])
        return
    }
    request.recognitionLanguages = [selected] + (lang != "en" && available.contains("en-US") ? ["en-US"] : [])
    var frames = [[[String: Any]]]()
    for index in try JSONDecoder().decode([Int].self, from: input) {
        try autoreleasepool {
            let file = URL(fileURLWithPath: directory).appendingPathComponent("\(index).png")
            try VNImageRequestHandler(url: file).perform([request])
            var lines = [[String: Any]]()
            for box in request.results ?? [] {
                guard let line = box.topCandidates(1).first, line.confidence >= 0.65 else { continue }
                let rect = box.boundingBox
                let y = 1 - rect.midY
                lines.append(["text": line.string, "confidence": line.confidence,
                              "box": [rect.minX, 1 - rect.maxY, rect.width, rect.height],
                              "zone": y < 1/3 ? "top" : (y < 2/3 ? "middle" : "bottom")])
            }
            frames.append(lines)
        }
    }
    try emit(["frames": frames])
}

@available(macOS 26, *)
func analyze(_ input: Data) async throws {
    let args = try JSONDecoder().decode([String:String].self, from: input)
    guard SystemLanguageModel.default.isAvailable,
          let prompt = args["prompt"], let rules = args["rules"] else {
        try emit(["status": "needs_model"])
        return
    }
    let session = LanguageModelSession(instructions: rules)
    let answer = try await session.respond(to: prompt, options: .init(sampling: .greedy, maximumResponseTokens: 850))
    let text = answer.content.trimmingCharacters(in: .whitespacesAndNewlines)
    try emit(JSONSerialization.jsonObject(with: Data(text.utf8)))
}

if #available(macOS 26, *) {
    let args = CommandLine.arguments
    do {
        switch args.dropFirst().first {
        case "speech" where args.count == 4: try await speech(args[2], args[3])
        case "ocr" where args.count == 4: try screen(args[2], args[3], FileHandle.standardInput.readDataToEndOfFile())
        case "analysis": try await analyze(FileHandle.standardInput.readDataToEndOfFile())
        default: exit(2)
        }
    } catch { exit(1) }
} else { try emit(["status": "needs_model"]) }
