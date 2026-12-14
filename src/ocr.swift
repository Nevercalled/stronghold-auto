import Vision
for (index, path) in CommandLine.arguments.dropFirst().enumerated() {
    let request = VNRecognizeTextRequest()
    request.recognitionLanguages = index == 0 ? ["zh-Hans","en-US"] : ["en-US"]
    request.usesLanguageCorrection = false
    try VNImageRequestHandler(url: URL(fileURLWithPath: path)).perform([request])
    for observation in request.results ?? [] {
        guard let text = observation.topCandidates(1).first else { continue }
        print(index, observation.boundingBox.midX, 1 - observation.boundingBox.midY, text.string)
    }
}
