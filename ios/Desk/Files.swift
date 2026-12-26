import Foundation

/// The files kept on the phone. The same rules for names as in Device.kt.
enum Files {
    static let home: URL = {
        let d = FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask)[0]
        try? FileManager.default.createDirectory(at: d.appendingPathComponent("files"), withIntermediateDirectories: true)
        return d
    }()
    private static let store = home.appendingPathComponent("files")
    private static let bad = CharacterSet(charactersIn: "/\\:*?\"<>|").union(.controlCharacters)

    static func file(_ name: String) throws -> URL {
        guard !name.trimmingCharacters(in: .whitespaces).isEmpty, name.count < 150, !name.hasPrefix("."), name.rangeOfCharacter(from: bad) == nil else { throw Problem("This file name does not work.") }
        return store.appendingPathComponent(name)
    }

    static func existing(_ name: String) throws -> URL {
        let f = try file(name)
        guard FileManager.default.fileExists(atPath: f.path) else { throw Problem("There is no such file.") }
        return f
    }

    /// A file under this name, or with a number when it is taken: nothing is overwritten.
    static func free(_ name: String) throws -> URL {
        var clean = String(name.components(separatedBy: bad).joined(separator: "-").drop { $0 == "." }.suffix(120))
        if clean.trimmingCharacters(in: .whitespaces).isEmpty { clean = "file" }
        let end = (clean as NSString).pathExtension, base = (clean as NSString).deletingPathExtension
        for n in 1... {
            let f = try file(n == 1 ? clean : "\(base) (\(n))" + (end.isEmpty ? "" : "." + end))
            if !FileManager.default.fileExists(atPath: f.path) { return f }
        }
        throw Problem("could not save")
    }

    static func list() -> [[String: Any]] {
        let all = (try? FileManager.default.contentsOfDirectory(at: store, includingPropertiesForKeys: [.fileSizeKey, .contentModificationDateKey], options: .skipsHiddenFiles)) ?? []
        return all.map { f in
            let v = try? f.resourceValues(forKeys: [.fileSizeKey, .contentModificationDateKey])
            return ["name": f.lastPathComponent, "size": v?.fileSize ?? 0, "at": Int((v?.contentModificationDate ?? .distantPast).timeIntervalSince1970 * 1000)]
        }.sorted { ($0["at"] as? Int ?? 0) > ($1["at"] as? Int ?? 0) }
    }

    static func size(_ f: URL) -> Int { (try? f.resourceValues(forKeys: [.fileSizeKey]))?.fileSize ?? 0 }
    static func space() -> Int64 { (try? home.resourceValues(forKeys: [.volumeAvailableCapacityForImportantUsageKey]))?.volumeAvailableCapacityForImportantUsage ?? 0 }

    static func download(_ r: URLRequest, with s: URLSession = .shared, as name: String) async throws -> String {
        var r = r
        r.timeoutInterval = 300
        let (part, a) = try await s.download(for: r)
        defer { try? FileManager.default.removeItem(at: part) }
        guard let h = a as? HTTPURLResponse, h.statusCode == 200 else { throw Problem("the server answered \((a as? HTTPURLResponse)?.statusCode ?? 0)") }
        guard a.url?.scheme == "https" else { throw Problem("Only https links can be saved.") }
        guard space() > 1_000_000_000 else { throw Problem("not enough free space") }
        let f = try free(name)
        try FileManager.default.moveItem(at: part, to: f)
        return f.lastPathComponent
    }
}
