import XCTest
#if canImport(Desk)
@testable import Desk
#endif

final class ListenerTests: XCTestCase {
    static let env = ProcessInfo.processInfo.environment
    /// In Xcode everything is in the bundles; elsewhere FILES names a folder with model-de, model-en, wake.json and tests-audio.
    static func find(_ name: String, tests: Bool = false) -> URL {
        if let f = env["FILES"] { return URL(fileURLWithPath: f).appendingPathComponent(name) }
        return (tests ? Bundle(for: ListenerTests.self) : Bundle.main).resourceURL!.appendingPathComponent(name)
    }
    static let german = try! Recognizer.model(find("model-de")), english = try! Recognizer.model(find("model-en"))
    static let rule = try! Rule.load(find("wake.json"))

    func first(_ pcm: Data, busy: Bool = false, speaking: Bool = false) throws -> Listener.Heard {
        let l = try Listener(german: Self.german, english: Self.english, rule: Self.rule)
        var at = 0, now = 0.0
        while at < pcm.count {
            let h = l.feed(pcm.subdata(in: at..<min(at + Listener.piece, pcm.count)), busy: busy, speaking: speaking, now: now)
            if h != .nothing { return h }
            at += Listener.piece; now += 0.05
        }
        return .nothing
    }

    /// Spoken by the Mac (Tests/voices.sh). Without it there is nothing to listen to.
    func sound(_ name: String) throws -> Data {
        let f = Self.find("tests-audio", tests: true).appendingPathComponent(name + ".wav")
        guard let d = try? Data(contentsOf: f), let at = d.range(of: Data("data".utf8)) else { throw XCTSkip("Tests/voices.sh was not run") }
        return Data(d[(at.upperBound + 4)...]) + Data(count: 16000)
    }

    func testHisName() throws {
        for f in ["name_de", "name_en"] {
            guard case .name = try first(sound(f)) else { return XCTFail("\(f) was not heard") }
        }
        XCTAssertEqual(try first(sound("other_de")), .nothing)
    }

    func testStopCountsOnlyWhileHeIsAtIt() throws {
        XCTAssertEqual(try first(sound("stop_en")), .nothing)
        guard case .stop(let sure, _) = try first(sound("stop_en"), busy: true) else { return XCTFail("not heard") }
        XCTAssertTrue(sure)
    }

    func testWhileItTalksTheServerIsAskedFirst() throws {
        guard case .stop(let sure, let sound) = try first(sound("stop_en"), speaking: true) else { return XCTFail("not heard") }
        XCTAssertFalse(sure)
        XCTAssertGreaterThan(sound.count, 3200)
    }

    func testPairing() throws {
        let pin = String(repeating: "a1", count: 32), key = "abcdefghijklmnopqrstuvwxyz_-12"
        let p = try Pairing(link: " knut://pair?host=raspberrypi.local&port=10443&key=\(key)&pin=\(pin.uppercased())\n")
        XCTAssertEqual(p, Pairing(host: "raspberrypi.local", port: 10443, key: key, pin: pin))
        XCTAssertEqual(p.url("wss", "/ws").absoluteString, "wss://raspberrypi.local:10443/ws")
        for bad in ["", "https://example.com", "knut://pair?host=a&key=\(key)&pin=12", "knut://pair?host=a/b&key=\(key)&pin=\(pin)", "knut://pair?host=a&key=short&pin=\(pin)", "knut://pair?host=a&port=0&key=\(key)&pin=\(pin)"] {
            XCTAssertThrowsError(try Pairing(link: bad), bad)
        }
    }
}
