import AVFoundation

/// The microphone and the speaker, as one engine, so that iOS can take Knut's own voice out of what the microphone hears.
@MainActor
final class Sound {
    let engine = AVAudioEngine(), player = AVAudioPlayerNode(), bell = AVAudioPlayerNode()
    static let format = AVAudioFormat(standardFormatWithSampleRate: 48000, channels: 1)!
    private var ready = false, trying = false
    private(set) var echo = true // Knut's own sounds are taken out of what the microphone hears

    private func setUp() {
        ready = true
        for n in [player, bell] { engine.attach(n); engine.connect(n, to: engine.mainMixerNode, format: Self.format) }
        let c = NotificationCenter.default
        c.addObserver(forName: .AVAudioEngineConfigurationChange, object: engine, queue: .main) { _ in Task { @MainActor in Desk.sound.again() } }
        c.addObserver(forName: AVAudioSession.mediaServicesWereResetNotification, object: nil, queue: .main) { _ in Task { @MainActor in Desk.sound.again() } }
        c.addObserver(forName: AVAudioSession.interruptionNotification, object: nil, queue: .main) { n in
            let ended = n.userInfo?[AVAudioSessionInterruptionTypeKey] as? UInt == AVAudioSession.InterruptionType.ended.rawValue
            Task { @MainActor in if ended { Desk.sound.again() } else { Desk.voice.stop("interrupted") } }
        }
    }

    func again() { engine.stop(); start() }

    func start() {
        if Desk.silent { return }
        if !ready { setUp() }
        guard !engine.isRunning else { return }
        do { try run() } catch {
            Desk.log("sound: \(error.localizedDescription)")
            echo.toggle() // not every way the sound goes allows the echo to be taken out
            Desk.voice.stop("sound")
            guard !trying else { return }
            trying = true
            Task { try? await Task.sleep(nanoseconds: 3_000_000_000); trying = false; start() }
        }
    }

    private func run() throws {
        let s = AVAudioSession.sharedInstance()
        try s.setCategory(.playAndRecord, mode: .default, options: [.defaultToSpeaker, .mixWithOthers, .allowBluetoothA2DP])
        try s.setActive(true)
        let mic = engine.inputNode
        mic.removeTap(onBus: 0)
        if AVAudioApplication.shared.recordPermission == .granted {
            if mic.isVoiceProcessingEnabled != echo { try mic.setVoiceProcessingEnabled(echo) }
            if echo { mic.voiceProcessingOtherAudioDuckingConfiguration = .init(enableAdvancedDucking: false, duckingLevel: .min) }
            let f = mic.outputFormat(forBus: 0)
            guard f.sampleRate > 0, f.channelCount > 0 else { throw Problem("there is no microphone") }
            let ears = Desk.ears, change = try ToSpeech(from: f)
            Self.tap(mic, f, change, ears)
        }
        engine.prepare()
        try engine.start()
        player.play(); bell.play()
        Desk.log("listening, echo \(echo ? "taken out" : "left in")")
    }

    /// Outside the main thread's rules: iOS calls this from its sound thread.
    nonisolated private static func tap(_ mic: AVAudioInputNode, _ f: AVAudioFormat, _ change: ToSpeech, _ ears: Ears) {
        mic.installTap(onBus: 0, bufferSize: AVAudioFrameCount(f.sampleRate / 20), format: f) { b, _ in if let d = change.pcm(b) { ears.took(d) } }
    }

    /// The sound for something new, the same as on Android.
    func chime() { ring(Self.bellSound) }
    /// Short and soft: Knut listens now.
    func listening() { if tone > 0 { ring(Self.listenSounds[tone - 1]) } }
    /// How loud that tone is: 0 (off) to 3.
    var tone: Int {
        get { UserDefaults.standard.object(forKey: "tone") as? Int ?? 2 }
        set { UserDefaults.standard.set(min(max(newValue, 0), 3), forKey: "tone") }
    }
    private func ring(_ b: AVAudioPCMBuffer?) { if engine.isRunning, let b { bell.scheduleBuffer(b, completionHandler: nil) } }

    private static let bellSound = tones([(0, 659.3), (0.16, 987.8), (0.32, 1318.5)], sec: 1.1, fade: 6, loud: 0.26)
    private static let listenSounds = [0.1, 0.2, 0.36].map { tones([(0, 784), (0.07, 1174.7)], sec: 0.2, fade: 22, loud: $0) }

    /// Notes as (when, pitch).
    private static func tones(_ notes: [(Double, Double)], sec: Double, fade: Double, loud: Double) -> AVAudioPCMBuffer? {
        let hz = 48000.0, n = AVAudioFrameCount(hz * sec)
        guard let b = AVAudioPCMBuffer(pcmFormat: format, frameCapacity: n), let out = b.floatChannelData?[0] else { return nil }
        b.frameLength = n
        for i in 0..<Int(n) {
            let t = Double(i) / hz
            var v = 0.0
            for (at, f) in notes where t >= at {
                let s = t - at, w = 2 * Double.pi * f * s
                v += exp(-s * fade) * min(1, s * 300) * (sin(w) + 0.3 * sin(2 * w))
            }
            let end = min(1, (sec - t) * 100) // no click at the end
            out[i] = Float(min(max(v * loud * end, -1), 1))
        }
        return b
    }
}

/// Microphone sound to what the server and the speech models want: 16 kHz, one channel, 16 bit.
final class ToSpeech {
    private let one: AVAudioFormat, out: AVAudioFormat, change: AVAudioConverter

    init(from f: AVAudioFormat) throws {
        guard let one = AVAudioFormat(standardFormatWithSampleRate: f.sampleRate, channels: 1),
              let out = AVAudioFormat(commonFormat: .pcmFormatInt16, sampleRate: 16000, channels: 1, interleaved: true),
              let change = AVAudioConverter(from: one, to: out) else { throw Problem("this microphone's sound cannot be used") }
        (self.one, self.out, self.change) = (one, out, change)
    }

    func pcm(_ b: AVAudioPCMBuffer) -> Data? {
        // With the echo taken out there can be several channels; the first is the clean one.
        guard let from = b.floatChannelData?[0], b.frameLength > 0, let mono = AVAudioPCMBuffer(pcmFormat: one, frameCapacity: b.frameLength), let to = mono.floatChannelData?[0] else { return nil }
        mono.frameLength = b.frameLength
        let step = b.stride
        for i in 0..<Int(b.frameLength) { to[i] = from[i * step] }
        guard let o = convert(mono, change, out), let p = o.int16ChannelData?[0] else { return nil }
        return Data(bytes: p, count: Int(o.frameLength) * 2)
    }
}

/// One piece through a converter that keeps going: the next piece joins without a click.
func convert(_ b: AVAudioPCMBuffer, _ c: AVAudioConverter, _ f: AVAudioFormat) -> AVAudioPCMBuffer? {
    let room = AVAudioFrameCount(Double(b.frameLength) * f.sampleRate / b.format.sampleRate) + 512
    guard let o = AVAudioPCMBuffer(pcmFormat: f, frameCapacity: room) else { return nil }
    var given = false, e: NSError?
    let r = c.convert(to: o, error: &e) { _, status in
        if given { status.pointee = .noDataNow; return nil }
        given = true; status.pointee = .haveData; return b
    }
    return r == .error || o.frameLength == 0 ? nil : o
}

/// Plays what Claude says, and keeps captions in step with it.
@MainActor
final class Voice {
    var rate = 22050.0
    private(set) var speaking = false { didSet { if speaking != oldValue { Desk.ears.set(speaking: speaking) } } }
    private var round = 0 // goes up when it is told to stop
    private var queued = 0, played = 0 // tenths of a second
    private var levels: [Float] = [], waiting: [(after: Int, run: () -> Void)] = []
    private var came = 0.0, heard = 0.0 // seconds of what is being said now
    private var change: AVAudioConverter?, from: AVAudioFormat?

    func play(_ pcm: Data) {
        came += Double(pcm.count / 2) / rate
        guard Desk.sound.engine.isRunning else { return }
        if from?.sampleRate != rate {
            from = AVAudioFormat(standardFormatWithSampleRate: rate, channels: 1)
            change = from.flatMap { AVAudioConverter(from: $0, to: Sound.format) }
        }
        guard let from, let change else { return }
        let part = max(1, Int(rate / 10)), n = pcm.count / 2
        for at in stride(from: 0, to: n, by: part) {
            let len = min(part, n - at)
            guard let b = AVAudioPCMBuffer(pcmFormat: from, frameCapacity: AVAudioFrameCount(len)), let to = b.floatChannelData?[0] else { continue }
            b.frameLength = AVAudioFrameCount(len)
            pcm.withUnsafeBytes { p in for i in 0..<len { to[i] = Float(p.loadUnaligned(fromByteOffset: (at + i) * 2, as: Int16.self)) / 32768 } }
            let sec = Double(len) / rate
            guard let o = convert(b, change, Sound.format) else { heard += sec; continue }
            let level = rms(pcm.subdata(in: pcm.startIndex + at * 2..<pcm.startIndex + (at + len) * 2)) / 7000
            queued += 1
            if !speaking { speaking = true; Desk.loud(level) } else { levels.append(level) }
            let mine = round
            Desk.sound.player.scheduleBuffer(o, completionCallbackType: .dataPlayedBack) { @Sendable _ in Task { @MainActor in Desk.voice.done(mine, sec) } }
        }
    }

    private func done(_ mine: Int, _ sec: Double) {
        guard mine == round else { return }
        played += 1; heard += sec
        if !levels.isEmpty { Desk.loud(levels.removeFirst()) }
        // The last words have left the speaker: now captions follow and the microphone may take over.
        while let w = waiting.first, w.after <= played {
            if queued == played { quiet("") }
            waiting.removeFirst(); w.run()
        }
    }

    /// Runs when everything that came before it was heard.
    func then(_ run: @escaping () -> Void) {
        if queued == played { quiet(""); run() } else { waiting.append((queued, run)) }
    }

    func stop(_ why: String = "tap") {
        round += 1
        quiet(why)
        queued = 0; played = 0; came = 0; heard = 0; levels = []; waiting = []
        let p = Desk.sound.player
        if p.engine != nil { p.stop(); if Desk.sound.engine.isRunning { p.play() } }
    }

    /// Tells the server how much of what it sent was really heard: the only way to see that an answer was cut off.
    private func quiet(_ why: String) {
        guard speaking else { return }
        speaking = false
        Desk.loud(0)
        Desk.link.send(["t": "played", "sec": heard, "of": came, "why": why])
        came = 0; heard = 0
    }
}
