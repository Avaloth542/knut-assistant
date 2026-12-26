import AVFoundation
import CoreLocation
import EventKit
import Network
import UIKit
import UserNotifications

/// The phone's functions, called by the page. Names and arguments are the same as in Device.kt.
@MainActor
final class Device {
    private let events = EKEventStore()
    private let place = Place()
    private let camera = Camera()
    private let net = NWPathMonitor()
    private var muted = false

    init() { UIDevice.current.isBatteryMonitoringEnabled = true; net.start(queue: .global()) }

    func run(_ name: String, _ a: [String: Any]) async throws -> Any? {
        func s(_ k: String) throws -> String { guard let v = a[k] as? String else { throw Problem("\(k) is missing") }; return v }
        func n(_ k: String) throws -> Double { guard let v = a[k] as? NSNumber else { throw Problem("\(k) is missing") }; return v.doubleValue }
        let on = a["on"] as? Bool == true
        switch name {
        case "status": return status()
        case "load": return (try? Data(contentsOf: Files.home.appendingPathComponent("state.json"))).flatMap { try? JSONSerialization.jsonObject(with: $0) }
        case "save":
            guard let v = a["state"] as? [String: Any] else { throw Problem("state is missing") }
            try JSONSerialization.data(withJSONObject: v).write(to: Files.home.appendingPathComponent("state.json"), options: .atomic)
            await remind(v["times"] as? [[String: Any]] ?? [])
        case "files": return Files.list()
        case "readText":
            let f = try Files.existing(s("name"))
            if Files.size(f) > 2_000_000 { throw Problem("This file is too long to read.") }
            return String(decoding: try Data(contentsOf: f), as: UTF8.self)
        case "writeText":
            let f = try Files.free(s("name"))
            try Data(s("text").utf8).write(to: f)
            return f.lastPathComponent
        case "readImage": return try small(UIImage(contentsOfFile: Files.existing(s("name")).path))
        case "remove": try FileManager.default.removeItem(at: Files.existing(s("name")))
        case "download":
            guard let u = URL(string: try s("url")), u.scheme == "https" else { throw Problem("Only https links can be saved.") }
            return try await Files.download(URLRequest(url: u), as: s("name"))
        case "openFile": throw Problem("This kind of file cannot be shown here.")
        case "photo":
            let d = try await camera.photo(front: a["camera"] as? String == "front")
            if let keep = a["name"] as? String, !keep.isEmpty { try d.write(to: Files.free(keep.hasSuffix(".jpg") ? keep : keep + ".jpg")) }
            return try small(UIImage(data: d))
        case "eye":
            if a["on"] != nil { UserDefaults.standard.set(on, forKey: "eye") }
            return UserDefaults.standard.bool(forKey: "eye")
        case "someone": return UserDefaults.standard.bool(forKey: "eye") ? await camera.someone() : "unknown"
        case "volume":
            Desk.sound.engine.mainMixerNode.outputVolume = Float(min(max(try n("percent"), 0), 100) / 100)
            return "Knut's own voice is set. The volume of the whole iPhone can only be changed with its buttons."
        case "brightness":
            let p = try n("percent")
            if p < 0 { throw Problem("An app cannot switch the automatic brightness on. It is in the iPhone's settings.") }
            Desk.screen?.view.window?.windowScene?.screen.brightness = min(max(p / 100, 0.01), 1)
        case "calendar": return await calendar(try n("start"), try n("end"))
        case "calendarAdd": return try await add(title: s("title"), start: n("start"), end: n("end"), place: a["place"] as? String ?? "")
        case "notifications": return [Any]()
        case "apps": return Self.known.keys.map { $0.capitalized }.sorted()
        case "openApp": return try await openApp(s("name"))
        case "openLink":
            guard let u = URL(string: try s("url")), u.scheme == "https" else { throw Problem("Only https links can be opened.") }
            return try await open(u)
        case "map": return try await map(s("search"), a["directions"] as? Bool == true)
        case "place": return try await place.words()
        case "mute": muted = on; Desk.ears.set(muted: on)
        case "listen": Desk.ears.ask()
        case "offer": Desk.ears.offer()
        case "music": return !Desk.voice.speaking && AVAudioSession.sharedInstance().isOtherAudioPlaying
        case "chime": Desk.sound.chime()
        case "tone":
            if let level = a["level"] as? NSNumber { Desk.sound.tone = level.intValue; Desk.sound.listening() }
            return Desk.sound.tone
        case "isFront": return Desk.screen?.inFront == true
        case "front": return Desk.screen?.toFront() == true
        case "back": Desk.screen?.goBack()
        case "busy": Desk.busy = on
        case "pauseMedia": Desk.screen?.tube("pause", 0)
        case "bubble": Desk.screen?.showBubble(try s("text"))
        case "toComputer": return try await Desk.link.toComputer(s("name"))
        case "web":
            guard let u = URL(string: try s("url")), u.scheme == "https" else { throw Problem("Only https pages can be opened.") }
            Desk.screen?.openWeb(u)
        case "webClose": Desk.screen?.closeOver()
        case "youtube":
            let id = try s("id")
            guard id.range(of: "^[A-Za-z0-9_-]{11}$", options: .regularExpression) != nil else { throw Problem("This is not a YouTube video.") }
            try await Desk.screen?.openTube(id)
        case "tube": Desk.screen?.tube(try s("what"), try n("n"))
        case "pair": Desk.screen?.showPairing()
        default: throw Problem("An iPhone does not let an app do that.")
        }
        return nil
    }

    private func status() -> [String: Any] {
        let d = UIDevice.current, p = net.currentPath
        let heat: String
        switch ProcessInfo.processInfo.thermalState {
        case .nominal: heat = "normal"
        case .fair: heat = "slightly warm"
        case .serious: heat = "hot"
        case .critical: heat = "much too hot"
        @unknown default: heat = "unknown"
        }
        return ["battery": Int((d.batteryLevel * 100).rounded()), "charging": d.batteryState == .charging || d.batteryState == .full, "temperature": heat,
                "freeGB": (Double(Files.space()) / 1e8).rounded() / 10, "model": d.model, "system": "iOS " + d.systemVersion,
                "network": p.status != .satisfied ? "none" : p.usesInterfaceType(.wifi) ? "Wi-Fi" : "mobile or cable", "microphone": muted ? "off" : "on"]
    }

    private func small(_ i: UIImage?) throws -> String {
        guard let i, i.size.width > 0 else { throw Problem("This is not a picture I can read.") }
        let k = min(1, 1400 / max(i.size.width * i.scale, i.size.height * i.scale)), size = CGSize(width: i.size.width * i.scale * k, height: i.size.height * i.scale * k)
        let f = UIGraphicsImageRendererFormat()
        f.scale = 1
        return UIGraphicsImageRenderer(size: size, format: f).jpegData(withCompressionQuality: 0.82) { _ in i.draw(in: CGRect(origin: .zero, size: size)) }.base64EncodedString()
    }

    /// The page rings by itself, but iOS stops it while another app is in front. Then these notifications stand in.
    private func remind(_ times: [[String: Any]]) async {
        let c = UNUserNotificationCenter.current()
        let old = await c.pendingNotificationRequests().map(\.identifier).filter { $0.hasPrefix("time") }
        c.removePendingNotificationRequests(withIdentifiers: old)
        for t in times.prefix(50) {
            guard let at = (t["at"] as? NSNumber)?.doubleValue, let id = t["id"] as? String else { continue }
            let wait = at / 1000 - Date().timeIntervalSince1970
            if wait < 1 { continue }
            let m = UNMutableNotificationContent(), label = t["label"] as? String ?? ""
            m.title = "Knut"
            m.body = label.isEmpty ? both("The time is up.", "Die Zeit ist um.") : label
            m.sound = .default
            try? await c.add(UNNotificationRequest(identifier: "time" + id, content: m, trigger: UNTimeIntervalNotificationTrigger(timeInterval: wait, repeats: false)))
        }
    }

    // ---- calendar

    private func calendars() async -> [EKCalendar] {
        guard (try? await events.requestFullAccessToEvents()) == true else { return [] }
        return events.calendars(for: .event).filter { $0.type != .birthday && $0.type != .subscription }
    }

    private func find(_ from: Date, _ to: Date, _ c: [EKCalendar]) -> [EKEvent] { events.events(matching: events.predicateForEvents(withStart: from, end: to, calendars: c)) }

    private func calendar(_ start: Double, _ end: Double) async -> [String: Any] {
        let c = await calendars(), day = 86400.0
        // Every iPhone has an empty calendar. Unless it is used, the server's Google Calendar counts.
        guard !c.isEmpty, !find(Date(timeIntervalSinceNow: -60 * day), Date(timeIntervalSinceNow: 90 * day), c).isEmpty else { return ["allowed": false, "events": [Any]()] }
        let list = find(Date(timeIntervalSince1970: start / 1000), Date(timeIntervalSince1970: end / 1000), c).sorted { $0.startDate < $1.startDate }.map { e -> [String: Any] in
            ["title": e.title ?? "", "start": Int(e.startDate.timeIntervalSince1970 * 1000), "end": Int(e.endDate.timeIntervalSince1970 * 1000), "day": e.isAllDay, "place": e.location ?? ""]
        }
        return ["allowed": true, "events": list]
    }

    private func add(title: String, start: Double, end: Double, place: String) async throws -> String {
        guard !(await calendars()).isEmpty, let c = events.defaultCalendarForNewEvents else { throw Problem("There is no calendar on this phone. Use Google Calendar.") }
        let e = EKEvent(eventStore: events)
        e.calendar = c; e.title = title; e.location = place
        e.startDate = Date(timeIntervalSince1970: start / 1000); e.endDate = Date(timeIntervalSince1970: end / 1000)
        try events.save(e, span: .thisEvent)
        return "Added."
    }

    // ---- other apps: iOS only lets them be opened, by an address they have

    private static let known = ["youtube": "youtube://", "google maps": "comgooglemaps://", "maps": "maps://", "karten": "maps://", "spotify": "spotify://", "whatsapp": "whatsapp://", "claude": "claude://", "gmail": "googlegmail://",
                                "mail": "message://", "calendar": "calshow://", "kalender": "calshow://", "music": "music://", "musik": "music://", "photos": "photos-redirect://", "fotos": "photos-redirect://", "podcasts": "podcasts://",
                                "shortcuts": "shortcuts://", "kurzbefehle": "shortcuts://", "netflix": "nflx://", "telegram": "tg://", "instagram": "instagram://"]

    private func openApp(_ name: String) async throws -> String {
        let want = name.lowercased()
        guard let u = Self.known[want] ?? Self.known.first(where: { want.contains($0.key) })?.value else { throw Problem("An iPhone does not let me open the app \(name).") }
        return try await open(URL(string: u)!)
    }

    private func open(_ u: URL) async throws -> String {
        guard UIApplication.shared.applicationState == .active else { throw Problem("Another app is in front. The user has to open Knut first.") }
        guard await UIApplication.shared.open(u) else { throw Problem("No app on this phone opens that.") }
        return "Opened. On an iPhone its screen cannot be read or used, and the user has to come back to Knut by hand."
    }

    private func map(_ search: String, _ way: Bool) async throws -> String {
        let google = UIApplication.shared.canOpenURL(URL(string: "comgooglemaps://")!)
        var c = URLComponents(string: google ? "https://www.google.com/maps/" + (way ? "dir/" : "search/") : "https://maps.apple.com/")!
        c.queryItems = google ? [URLQueryItem(name: "api", value: "1"), URLQueryItem(name: way ? "destination" : "query", value: search)] : [URLQueryItem(name: way ? "daddr" : "q", value: search)]
        return try await open(c.url!)
    }
}

/// Where the phone is, asked only when it is needed.
@MainActor
final class Place: NSObject, CLLocationManagerDelegate {
    private let m = CLLocationManager()
    private var waiting: [CheckedContinuation<CLLocation, Error>] = []
    override init() { super.init(); m.delegate = self; m.desiredAccuracy = kCLLocationAccuracyHundredMeters }

    func words() async throws -> String {
        let l: CLLocation
        if let last = m.location, last.timestamp.timeIntervalSinceNow > -6 * 3600 { l = last } else {
            l = try await withCheckedThrowingContinuation { c in
                waiting.append(c)
                if m.authorizationStatus == .notDetermined { m.requestWhenInUseAuthorization() } else { m.requestLocation() }
                Task { try? await Task.sleep(nanoseconds: 25_000_000_000); finish(.failure(Problem("The place is not known right now."))) }
            }
        }
        let p = try? await CLGeocoder().reverseGeocodeLocation(l).first
        let town = [p?.postalCode, p?.locality ?? p?.subAdministrativeArea, p?.country].compactMap { $0 }.joined(separator: " ")
        return (town.isEmpty ? "" : town + ", ") + String(format: "%.3f, %.3f", locale: Locale(identifier: "en_US_POSIX"), l.coordinate.latitude, l.coordinate.longitude)
    }

    private func finish(_ r: Result<CLLocation, Error>) { let w = waiting; waiting = []; w.forEach { $0.resume(with: r) } }

    nonisolated func locationManagerDidChangeAuthorization(_ manager: CLLocationManager) {
        Task { @MainActor in
            guard !waiting.isEmpty, m.authorizationStatus != .notDetermined else { return }
            if [.authorizedWhenInUse, .authorizedAlways].contains(m.authorizationStatus) { m.requestLocation() } else { finish(.failure(Problem("The phone may not tell its place. The iPhone's settings switch it on."))) }
        }
    }
    nonisolated func locationManager(_ manager: CLLocationManager, didUpdateLocations l: [CLLocation]) { Task { @MainActor in if let l = l.last { finish(.success(l)) } } }
    nonisolated func locationManager(_ manager: CLLocationManager, didFailWithError e: Error) { Task { @MainActor in finish(.failure(Problem("The place is not known right now."))) } }
}
