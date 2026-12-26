import Foundation

/// Something went wrong, in words for Claude or the user.
struct Problem: LocalizedError {
    let text: String
    init(_ text: String) { self.text = text }
    var errorDescription: String? { text }
}

/// Which server this phone belongs to. tools/pair_phone.py shows it as a QR code and as a link:
/// knut://pair?host=...&port=10443&key=...&pin=...
struct Pairing: Equatable {
    var host: String, port: Int, key: String, pin: String

    init(host: String, port: Int, key: String, pin: String) { (self.host, self.port, self.key, self.pin) = (host, port, key, pin) }

    init(link: String) throws {
        let bad = Problem(both("This is not a pairing link from the server.", "Das ist kein Kopplungslink vom Server."))
        guard let c = URLComponents(string: link.trimmingCharacters(in: .whitespacesAndNewlines)), c.scheme?.lowercased() == "knut", c.host == "pair" else { throw bad }
        var v: [String: String] = [:]
        for i in c.queryItems ?? [] { v[i.name] = i.value }
        let host = v["host"] ?? "", key = v["key"] ?? "", pin = (v["pin"] ?? "").lowercased()
        guard let port = Int(v["port"] ?? "10443"), (1...65535).contains(port),
              host.range(of: "^[A-Za-z0-9.-]+$", options: .regularExpression) != nil,
              key.range(of: "^[!-~]{24,}$", options: .regularExpression) != nil,
              pin.range(of: "^[0-9a-f]{64}$", options: .regularExpression) != nil else { throw bad }
        self.init(host: host, port: port, key: key, pin: pin)
    }

    func url(_ scheme: String, _ path: String) -> URL { URL(string: "\(scheme)://\(host):\(port)\(path)")! }

    static var saved: Pairing? {
        get {
            let d = UserDefaults.standard
            guard let h = d.string(forKey: "host"), let k = d.string(forKey: "key"), let p = d.string(forKey: "pin") else { return nil }
            return Pairing(host: h, port: d.integer(forKey: "port"), key: k, pin: p)
        }
        set {
            let d = UserDefaults.standard
            d.set(newValue?.host, forKey: "host"); d.set(newValue?.port, forKey: "port"); d.set(newValue?.key, forKey: "key"); d.set(newValue?.pin, forKey: "pin")
        }
    }
}

/// The phone's language: German or English, as the page does it.
func both(_ en: String, _ de: String) -> String { (Bundle.main.preferredLocalizations.first ?? "en").hasPrefix("de") ? de : en }
