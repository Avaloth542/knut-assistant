import CryptoKit
import Foundation

/// The encrypted connection to Claude's server. It accepts one certificate only: the paired one. The same messages as Link.kt.
@MainActor
final class Link: NSObject {
    private(set) var open = false
    private var ws: URLSessionWebSocketTask?
    private var session: URLSession?
    private var server: Pairing?
    private var round = 0, started = false, pongs = 0

    func start() { if !started { started = true; connect() } }
    /// After a new pairing.
    func restart() { started = true; drop(); connect() }
    /// Back in front: do not wait for the next try.
    func wake() { if started && ws == nil { connect() } }

    private func drop() {
        round += 1
        ws?.cancel(with: .goingAway, reason: nil); ws = nil
        session?.invalidateAndCancel(); session = nil
        if open { open = false; Desk.js("linkState(false)") }
    }

    private func connect() {
        guard ws == nil, let p = Pairing.saved else { return }
        server = p
        round += 1
        let mine = round, s = URLSession(configuration: .ephemeral, delegate: Pinned(pin: p.pin), delegateQueue: nil)
        session = s
        var r = request(p, "wss", "/ws")
        r.timeoutInterval = 86400 // this counts silence, not only the start: the watch below looks at the start
        let task = s.webSocketTask(with: r)
        task.maximumMessageSize = 24 << 20
        ws = task
        task.resume()
        receive(task, mine)
        // The answer to the first ping says that the connection stands.
        task.sendPing { e in Task { @MainActor in if e == nil { self.stands(mine) } else { self.lost(mine, e) } } }
        after(8) { if mine == self.round && !self.open { self.lost(mine, Problem("no answer")) } }
    }

    private func request(_ p: Pairing, _ scheme: String, _ path: String) -> URLRequest {
        var r = URLRequest(url: p.url(scheme, path))
        r.setValue("Bearer " + p.key, forHTTPHeaderField: "Authorization")
        return r
    }

    private func after(_ sec: Double, _ run: @escaping @MainActor () -> Void) { Task { try? await Task.sleep(nanoseconds: UInt64(sec * 1e9)); run() } }

    private func stands(_ mine: Int) {
        guard mine == round, !open else { return }
        open = true
        Desk.ears.set(linked: true)
        Desk.log("connected")
        Desk.js("linkState(true)")
        beat(mine)
        Task { await flush() }
    }

    private func beat(_ mine: Int) {
        after(20) {
            guard mine == self.round, let ws = self.ws else { return }
            let before = self.pongs
            ws.sendPing { e in Task { @MainActor in if let e { self.lost(mine, e) } else { self.pongs += 1 } } }
            self.after(10) { if self.pongs == before { self.lost(mine, Problem("silent")) } }
            self.beat(mine)
        }
    }

    private func receive(_ task: URLSessionWebSocketTask, _ mine: Int) {
        task.receive { r in
            Task { @MainActor in
                guard mine == self.round else { return }
                switch r {
                case .failure(let e): return self.lost(mine, e)
                case .success(.data(let d)): self.stands(mine); Desk.voice.play(d)
                case .success(.string(let s)): self.stands(mine); self.message(s)
                @unknown default: break
                }
                self.receive(task, mine)
            }
        }
    }

    private func lost(_ mine: Int, _ why: Error?) {
        guard mine == round else { return }
        Desk.log("connection: \(why?.localizedDescription ?? "ended")")
        drop()
        Desk.ears.set(linked: false)
        Desk.ears.set(streaming: false)
        Desk.voice.stop("connection")
        let next = round
        after(4) { if next == self.round { self.connect() } }
    }

    func send(_ m: [String: Any]) { if let d = try? JSONSerialization.data(withJSONObject: m) { send(json: String(decoding: d, as: UTF8.self)) } }
    func send(json: String) { ws?.send(.string(json)) { _ in } }
    func send(pcm: Data) { ws?.send(.data(pcm)) { _ in } }

    private func message(_ text: String) {
        guard let m = try? JSONSerialization.jsonObject(with: Data(text.utf8)) as? [String: Any], let t = m["t"] as? String else { return }
        let page = { Desk.js("linkMessage(\(text))") }
        switch t {
        case "audio": Desk.voice.rate = (m["rate"] as? NSNumber)?.doubleValue ?? 22050
        case "said", "done": Desk.voice.then(page) // in step with the voice
        case "hush": Desk.voice.stop("new"); page()
        case "stopping": Desk.ears.stopping(m["yes"] as? Bool == true)
        case "woke": Desk.ears.woke()
        case "listened": Desk.ears.set(streaming: false); page()
        case "fetch":
            let id = m["id"] as? String ?? "", path = m["path"] as? String ?? "", name = m["name"] as? String ?? "file"
            Task {
                var ok = true, said = ""
                do {
                    guard let p = server, let s = session, path.hasPrefix("/file/") else { throw Problem("no connection") }
                    said = try await Files.download(request(p, "https", path), with: s, as: name)
                } catch { ok = false; said = error.localizedDescription }
                send(["t": "result", "id": id, "ok": ok, "text": said])
            }
        case "update": send(["t": "result", "id": m["id"] ?? "", "ok": false, "text": "An iPhone does not take a new version of the app from the computer. docs/IPHONE.md says how."])
        default: page()
        }
    }

    /// Sends a kept file to the server, now or as soon as it is there.
    func toComputer(_ name: String) async throws -> String {
        let f = try Files.existing(name)
        do { return "Sent to the computer as " + (try await upload(f)) } catch let e as URLError {
            Desk.log("upload: \(e.code.rawValue)")
            outbox = outbox.filter { $0 != name } + [name]
            return "The computer is off or not reachable. The file will be sent when it is on."
        }
    }

    private var outbox: [String] {
        get { UserDefaults.standard.stringArray(forKey: "outbox") ?? [] }
        set { UserDefaults.standard.set(newValue, forKey: "outbox") }
    }

    private func upload(_ f: URL) async throws -> String {
        guard let p = server, let s = session else { throw URLError(.notConnectedToInternet) }
        let name = f.lastPathComponent.addingPercentEncoding(withAllowedCharacters: .alphanumerics) ?? "file"
        var r = request(p, "https", "/upload?name=" + name)
        r.httpMethod = "POST"
        r.timeoutInterval = 300
        let (d, a) = try await s.upload(for: r, fromFile: f)
        guard (a as? HTTPURLResponse)?.statusCode == 200, let o = try JSONSerialization.jsonObject(with: d) as? [String: Any] else { throw Problem("The computer did not take the file.") }
        return o["name"] as? String ?? f.lastPathComponent
    }

    private func flush() async {
        for n in outbox {
            guard let f = try? Files.existing(n) else { outbox.removeAll { $0 == n }; continue }
            if (try? await upload(f)) != nil { outbox.removeAll { $0 == n } }
        }
    }
}

/// Lets a connection through only if the other side shows exactly the paired certificate.
final class Pinned: NSObject, URLSessionDelegate {
    private let pin: String
    init(pin: String) { self.pin = pin }

    func urlSession(_ session: URLSession, didReceive c: URLAuthenticationChallenge, completionHandler done: @escaping (URLSession.AuthChallengeDisposition, URLCredential?) -> Void) {
        guard c.protectionSpace.authenticationMethod == NSURLAuthenticationMethodServerTrust, let trust = c.protectionSpace.serverTrust,
              let first = (SecTrustCopyCertificateChain(trust) as? [SecCertificate])?.first else { return done(.cancelAuthenticationChallenge, nil) }
        let got = SHA256.hash(data: SecCertificateCopyData(first) as Data).map { String(format: "%02x", $0) }.joined()
        if got == pin { done(.useCredential, URLCredential(trust: trust)) } else { done(.cancelAuthenticationChallenge, nil) }
    }
}
