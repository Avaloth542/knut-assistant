import Foundation

/// The words and patterns in wake.json, shared with the Android app.
struct Rule: Decodable {
    var wakeWords: [String], stopWords: [String], wake: String, bare: String, stop: String
    static func load(_ url: URL) throws -> Rule { try JSONDecoder().decode(Rule.self, from: Data(contentsOf: url)) }
}

/// A speech model that listens only for a list of words.
final class Recognizer {
    private let r: OpaquePointer

    init(model: OpaquePointer, words: [String]) throws {
        let list = String(decoding: try JSONEncoder().encode(words), as: UTF8.self)
        guard let r = vosk_recognizer_new_grm(model, 16000, list) else { throw Problem("the speech model does not take the words") }
        self.r = r
    }
    deinit { vosk_recognizer_free(r) }

    static func model(_ folder: URL) throws -> OpaquePointer {
        vosk_set_log_level(-1)
        guard let m = vosk_model_new(folder.path) else { throw Problem("the speech model \(folder.lastPathComponent) does not load") }
        return m
    }

    func hear(_ pcm: Data) -> String {
        let end = pcm.withUnsafeBytes { vosk_recognizer_accept_waveform(r, $0.bindMemory(to: CChar.self).baseAddress, Int32(pcm.count)) } == 1
        guard let c = end ? vosk_recognizer_result(r) : vosk_recognizer_partial_result(r),
              let o = try? JSONSerialization.jsonObject(with: Data(String(cString: c).utf8)) as? [String: Any] else { return "" }
        return o[end ? "text" : "partial"] as? String ?? ""
    }
    func reset() { vosk_recognizer_reset(r) }
}

/// Decides from one short piece of sound (Listener.piece) after the other whether somebody said "Hey Knut", "Knut" or "stop". The same rules as in Ears.kt,
/// but it looks twice as often and takes "Hey Knut" sooner, because hardly anything else sounds like it even for a moment.
final class Listener {
    enum Heard: Equatable {
        case nothing
        /// sure: stop at once. Otherwise the server looks first whether it was only Knut's own voice.
        case stop(sure: Bool, sound: Data)
        case name(hey: Bool, busy: Bool, talking: Bool, sound: Data)
    }
    static let piece = 1600 // bytes: a twentieth of a second
    private let steps = 6 // pieces the phrase has to stand: first guesses change quickly
    private let heySteps = 2
    private let names: Recognizer, stops: Recognizer, rule: Rule
    private var before = Data(), sure = 0, ends = 0, wasBusy = false, asked = -100.0, talked = -100.0

    init(german: OpaquePointer, english: OpaquePointer, rule: Rule) throws {
        self.rule = rule
        names = try Recognizer(model: german, words: rule.wakeWords); stops = try Recognizer(model: english, words: rule.stopWords)
    }

    private func has(_ text: String, _ pattern: String) -> Bool { text.range(of: pattern, options: .regularExpression) != nil }

    /// busy: Claude is at it, so "stop" counts. speaking: its voice is in the room. now: seconds.
    func feed(_ pcm: Data, busy atWork: Bool = false, speaking: Bool = false, linked: Bool = true, now: Double) -> Heard {
        if speaking { talked = now }
        let talking = now - talked < 1 // the room still answers for a moment
        let text = names.hear(pcm), hey = has(text, rule.wake)
        sure = hey || has(text, rule.bare) ? sure + 1 : 0
        // Only while Claude is at it, so a video that says "stop" changes nothing.
        let busy = atWork || talking
        if busy != wasBusy { wasBusy = busy; stops.reset() }
        ends = busy && has(stops.hear(pcm), rule.stop) ? ends + 1 : 0
        let sound = before + pcm
        before = Data(sound.suffix(64000)) // two seconds: the server checks the name again
        if ends >= (talking ? steps + 4 : steps), sure == 0 {
            ends = 0; names.reset(); stops.reset()
            if !talking || !linked { return .stop(sure: true, sound: sound) }
            if now - asked > 4 { asked = now; return .stop(sure: false, sound: sound) }
        }
        if sure >= (talking ? steps + 2 : hey ? heySteps : steps) {
            sure = 0; names.reset()
            if linked { return .name(hey: hey, busy: busy, talking: talking, sound: sound) }
        }
        return .nothing
    }
}

/// How loud 16 bit sound is.
func rms(_ pcm: Data) -> Float {
    let n = pcm.count / 2
    if n == 0 { return 0 }
    let sum = pcm.withUnsafeBytes { b in (0..<n).reduce(0.0) { let v = Double(b.loadUnaligned(fromByteOffset: $1 * 2, as: Int16.self)); return $0 + v * v } }
    return Float((sum / Double(n)).squareRoot())
}
