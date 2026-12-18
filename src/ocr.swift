import Vision

func request(_ languages: [String]) -> VNRecognizeTextRequest {
    let request = VNRecognizeTextRequest()
    request.recognitionLanguages = languages
    request.usesLanguageCorrection = false
    return request
}

let textRequest = request(["zh-Hans", "en-US"])
let digitsRequest = request(["en-US"])

func recognize(_ paths: [String]) throws {
    for (index, path) in paths.enumerated() {
        let request = index == 0 ? textRequest : digitsRequest
        try VNImageRequestHandler(url: URL(fileURLWithPath: path)).perform([request])
        for observation in request.results ?? [] {
            guard let text = observation.topCandidates(1).first else { continue }
            print(index, observation.boundingBox.midX, 1 - observation.boundingBox.midY, text.string)
        }
    }
}

let arguments = Array(CommandLine.arguments.dropFirst())
if arguments == ["--stream"] {
    while let line = readLine() {
        let paths = try JSONDecoder().decode([String].self, from: Data(line.utf8))
        try recognize(paths)
        print("END")
        fflush(stdout)
    }
} else {
    try recognize(arguments)
}
