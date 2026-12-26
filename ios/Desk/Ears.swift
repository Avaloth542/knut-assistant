import Foundation

/// Listens for "Hey Knut" or just "Knut" on the phone. Sound leaves the phone only after that, until you stop talking, and for a moment
/// after something new popped up, so that "read it" works. The deciding is in Listener.swift.
final class Ears: @unchecked Sendable { // everything it keeps is touched only on its own queue
    private let queue = DispatchQueue(label: "ears", qos: .userInitiated)
    private var listener: Listener?, rest = Data()
    private var streaming = false, muted = false, busy = false, speaking = false, linked = false
    private var skip = 0 // tenths of a second not sent: the tone that says "I listen" must not count as something you said
    private var heard = false, waits: Int?, asked = 0 // waits: for the server's word on a "stop"

    func start() {
        queue.async {
            guard self.listener == nil else { return }
            do {
                let r = Bundle.main.resourceURL!
                self.listener = try Listener(german: Recognizer.model(r.appendingPathComponent("model-de")), english: Recognizer.model(r.appendingPathComponent("model-en")),
                                             rule: Rule.load(r.appendingPathComponent("wake.json")))
            } catch { self.main { Desk.log("ears: \(error.localizedDescription)") } }
        }
    }

    private func main(_ run: @escaping @MainActor () -> Void) { DispatchQueue.main.async { MainActor.assumeIsolated(run) } }

    func set(streaming v: Bool) { queue.async { self.streaming = v } }
    func set(muted v: Bool) { queue.async { self.muted = v; if v { self.streaming = false } } }
    func set(busy v: Bool) { queue.async { self.busy = v } }
    func set(speaking v: Bool) { queue.async { self.speaking = v } }
    func set(linked v: Bool) { queue.async { self.linked = v } }

    /// Listens at once: after a tap, or for the answer to a question of Knut's.
    @MainActor func ask() { Desk.voice.stop(); queue.async { if !self.muted { self.skip = 3; self.streaming = true; self.main { Desk.sound.listening() } } } }
    /// After the sound for something new: what you say is listened to for a few seconds. The server ends it.
    func offer() { queue.async { if !self.muted { self.streaming = true } } }

    /// From the microphone, in pieces of any length.
    func took(_ d: Data) {
        queue.async {
            self.rest.append(d)
            while true {
                let n = self.streaming ? 3200 : Listener.piece // to the server in tenths of a second
                guard self.rest.count >= n else { break }
                let pcm = Data(self.rest.prefix(n))
                self.rest = Data(self.rest.dropFirst(n))
                self.step(pcm)
            }
        }
    }

    private func step(_ pcm: Data) {
        if muted { return }
        if streaming {
            if skip > 0 { skip -= 1; return }
            heard = true
            // from a quiet room to a loud voice, as the ear hears it; only this number goes to the page
            let v = (20 * log10(rms(pcm) + 1) - 42) / 30
            return main { Desk.loud(v); Desk.link.send(pcm: pcm) }
        }
        if heard { heard = false; main { Desk.loud(0) } }
        switch listener?.feed(pcm, busy: busy, speaking: speaking, linked: linked, now: ProcessInfo.processInfo.systemUptime) ?? .nothing {
        case .nothing: break
        case .stop(sure: true, _): halted()
        case .stop(sure: false, let sound):
            // Claude's own voice can sound like "stop". The server knows what it sent and tells the two apart in about half a second.
            // If it does not answer, "stop" counts: rather quiet than deaf.
            asked += 1
            waits = asked
            let mine = asked
            main { Desk.link.send(["t": "stopped"]); Desk.link.send(pcm: sound) }
            queue.asyncAfter(deadline: .now() + 3.5) { if self.waits == mine { self.halted() } }
        case .name(let hey, let busy, let talking, let sound):
            streaming = true; skip = 0
            main {
                Desk.log(hey ? "heard the name" : "maybe the name")
                // "Knut" alone shows at once that it was heard. Over a video, or while Claude is at it, the server looks first.
                if hey && !busy { self.called() } else if !busy && Desk.screen?.inFront == true { Desk.js("woke()") }
                Desk.link.send(["t": "listen", "wake": true, "bare": !hey || busy, "hey": hey, "talking": talking])
                Desk.link.send(pcm: sound)
            }
        }
    }

    func stopping(_ yes: Bool) { queue.async { if self.waits != nil { self.waits = nil; if yes { self.halted() } } } }
    private func halted() { waits = nil; main { Desk.voice.stop("stop"); Desk.js("halt()"); Desk.log("stopped by voice") } }

    /// The server agrees that it was the name.
    func woke() { queue.async { if self.streaming { self.main { self.called() } } } }
    /// It was the name: whatever talks makes way.
    @MainActor private func called() {
        Desk.voice.stop("name"); Desk.js("woke()"); Desk.sound.listening()
        // What you say right after the name is kept, as iOS takes the tone out of it. Where it cannot, the tone's moment is left out.
        if !Desk.sound.echo { queue.async { self.skip = 3 } }
    }
}
