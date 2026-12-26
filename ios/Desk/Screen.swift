import UIKit
import UniformTypeIdentifiers
import UserNotifications
import WebKit

/// The one screen: the page from app/.../assets/ui, shared with Android. This class is its way to the phone (window.deskNative).
final class Screen: UIViewController, WKScriptMessageHandler, WKNavigationDelegate, WKUIDelegate {
    private var page: WKWebView!
    private var ready = false, early: [String] = [] // what arrives while the page still loads
    private var over: Overlay?, back: UIButton?
    private let bubble = Bubble()

    /// Whether what Claude shows can be seen: not while another app, or a web page or video over it, is in front.
    var inFront: Bool { active && (over == nil || over!.isHidden) }
    private var active: Bool { UIApplication.shared.applicationState == .active }

    override var prefersStatusBarHidden: Bool { true }
    override var prefersHomeIndicatorAutoHidden: Bool { true }
    override var preferredScreenEdgesDeferringSystemGestures: UIRectEdge { .all }
    override var supportedInterfaceOrientations: UIInterfaceOrientationMask { .landscape }

    override func viewDidLoad() {
        super.viewDidLoad()
        view.backgroundColor = .black
        let c = WKWebViewConfiguration()
        c.setURLSchemeHandler(Shelf(), forURLScheme: "desk")
        c.allowsInlineMediaPlayback = true
        c.mediaTypesRequiringUserActionForPlayback = []
        // Only our own page can reach the phone's functions: not the small apps Claude writes. The check is below.
        c.userContentController.addUserScript(WKUserScript(source: "window.deskNative={ios:true,postMessage:m=>webkit.messageHandlers.desk.postMessage(m)}", injectionTime: .atDocumentStart, forMainFrameOnly: true))
        c.userContentController.add(self, name: "desk")
        page = WKWebView(frame: view.bounds, configuration: c)
        page.navigationDelegate = self
        page.uiDelegate = self
        page.isOpaque = false
        page.backgroundColor = .black
        page.scrollView.isScrollEnabled = false
        page.scrollView.contentInsetAdjustmentBehavior = .never
        page.allowsLinkPreview = false
        #if DEBUG
        page.isInspectable = true
        #endif
        view.addSubview(page)
        view.addSubview(bubble)
        page.translatesAutoresizingMaskIntoConstraints = false
        view.keyboardLayoutGuide.usesBottomSafeArea = false
        NSLayoutConstraint.activate([page.leadingAnchor.constraint(equalTo: view.leadingAnchor), page.trailingAnchor.constraint(equalTo: view.trailingAnchor),
                                     page.topAnchor.constraint(equalTo: view.topAnchor), page.bottomAnchor.constraint(equalTo: view.keyboardLayoutGuide.topAnchor),
                                     bubble.centerXAnchor.constraint(equalTo: view.centerXAnchor), bubble.bottomAnchor.constraint(equalTo: view.bottomAnchor, constant: -22),
                                     bubble.widthAnchor.constraint(lessThanOrEqualToConstant: 680)])
        load()
    }

    private func load() { ready = false; page.load(URLRequest(url: URL(string: "desk://app/index.html")!)) }

    override func viewSafeAreaInsetsDidChange() { super.viewSafeAreaInsetsDidChange(); safe() }
    /// Where the camera and the round corners are.
    private func safe() { let i = view.safeAreaInsets; js("safe(\(i.left),\(i.top),\(i.right),\(i.bottom))") }

    func js(_ call: String, always: Bool = false) {
        if ready || always { page.evaluateJavaScript(call, completionHandler: nil) } else if early.count < 200 { early.append(call) }
    }

    func userContentController(_ c: WKUserContentController, didReceive m: WKScriptMessage) {
        guard m.frameInfo.isMainFrame, m.frameInfo.securityOrigin.protocol == "desk", let s = m.body as? String,
              let o = try? JSONSerialization.jsonObject(with: Data(s.utf8)) as? [String: Any], let name = o["name"] as? String else { return }
        let a = o["args"] as? [String: Any] ?? [:]
        switch name {
        case "ready":
            ready = true
            safe()
            let e = early; early = []; e.forEach { js($0) }
            js("linkState(\(Desk.link.open))")
        case "send": Desk.link.send(a)
        default:
            let id = o["id"] as? String ?? ""
            Task {
                var ok = true, v: Any?
                do { v = try await Desk.device.run(name, a) } catch { ok = false; v = error.localizedDescription; Desk.log("\(name): \(error.localizedDescription)") }
                js("nativeDone(\(json(id)),\(ok),\(json(v)))", always: true)
            }
        }
    }

    private func json(_ v: Any?) -> String {
        guard let v, let d = try? JSONSerialization.data(withJSONObject: v, options: .fragmentsAllowed) else { return "null" }
        return String(decoding: d, as: UTF8.self)
    }

    func webView(_ w: WKWebView, decidePolicyFor a: WKNavigationAction, decisionHandler: @escaping @MainActor @Sendable (WKNavigationActionPolicy) -> Void) {
        decisionHandler(a.targetFrame?.isMainFrame == false || a.request.url?.scheme == "desk" ? .allow : .cancel)
    }
    func webViewWebContentProcessDidTerminate(_ w: WKWebView) { load() } // iOS took its memory

    // ---- pages and videos that lie over the page

    private func put(_ o: Overlay) {
        closeOver()
        over = o
        o.frame = view.bounds
        o.autoresizingMask = [.flexibleWidth, .flexibleHeight]
        view.insertSubview(o, belowSubview: bubble)
        o.closed = { [weak self] in self?.closeOver(); self?.js("document.getElementById('stage-close').click()") }
    }

    func openWeb(_ url: URL) { put(Overlay(web: url)) }
    func openTube(_ id: String) async throws { let o = Overlay(tube: id); put(o); try await o.plays() }
    func tube(_ what: String, _ n: Double) { over?.tell(what, n) }

    func closeOver() { over?.end(); over?.removeFromSuperview(); over = nil; back?.removeFromSuperview(); back = nil; showBubble("") }

    /// Brings the page itself to the front. True if something was over it that `goBack` can bring back.
    func toFront() -> Bool {
        guard active else { remind(); return false } // iOS lets no app come to the front by itself
        guard let over, !over.isHidden else { return false }
        over.tell("pause", 0)
        over.isHidden = true
        showBubble("")
        let b = UIButton(configuration: .filled(), primaryAction: UIAction(title: both("Back to it", "Zurück dazu")) { [weak self] _ in self?.goBack() })
        b.tintColor = UIColor(red: 0.43, green: 0.66, blue: 0.86, alpha: 1)
        b.translatesAutoresizingMaskIntoConstraints = false
        view.addSubview(b)
        NSLayoutConstraint.activate([b.topAnchor.constraint(equalTo: view.topAnchor, constant: 14), b.centerXAnchor.constraint(equalTo: view.centerXAnchor)])
        back = b
        return true
    }

    func goBack() {
        back?.removeFromSuperview(); back = nil
        guard let over else { return }
        over.isHidden = false
        over.tell("play", 0)
    }

    private func remind() {
        let c = UNMutableNotificationContent()
        c.title = "Knut"
        c.body = both("Something waits for you. Tap to open.", "Etwas wartet auf dich. Tippe zum Öffnen.")
        c.sound = .default
        UNUserNotificationCenter.current().add(UNNotificationRequest(identifier: "front", content: c, trigger: nil))
    }

    /// Captions while a video or web page covers the page.
    func showBubble(_ text: String) { bubble.show(inFront ? "" : text) }

    // ---- pairing

    func showPairing() {
        guard presentedViewController == nil else { return }
        let p = PairScreen()
        p.modalPresentationStyle = .formSheet
        present(p, animated: true)
    }

    /// From a QR code read by the camera app, or from the pairing screen. A link alone must not change the server, so it asks.
    func pair(link: String) {
        let shown = presentedViewController ?? self
        do {
            let p = try Pairing(link: link)
            let a = UIAlertController(title: both("Connect to \(p.host)?", "Mit \(p.host) verbinden?"), message: both("Only if you made this code on your own server.", "Nur wenn du diesen Code auf deinem eigenen Server erzeugt hast."), preferredStyle: .alert)
            a.addAction(UIAlertAction(title: both("Cancel", "Abbrechen"), style: .cancel))
            a.addAction(UIAlertAction(title: both("Connect", "Verbinden"), style: .default) { [weak self] _ in
                Pairing.saved = p
                Desk.link.restart()
                self?.dismiss(animated: true)
            })
            shown.present(a, animated: true)
        } catch {
            let a = UIAlertController(title: nil, message: error.localizedDescription, preferredStyle: .alert)
            a.addAction(UIAlertAction(title: "OK", style: .default))
            shown.present(a, animated: true)
        }
    }
}

final class Bubble: UILabel {
    private let edge = UIEdgeInsets(top: 10, left: 20, bottom: 10, right: 20)
    init() {
        super.init(frame: .zero)
        isHidden = true; numberOfLines = 0; textColor = .white; font = .systemFont(ofSize: 17, weight: .medium)
        backgroundColor = UIColor(red: 0.16, green: 0.30, blue: 0.50, alpha: 1)
        layer.cornerRadius = 20; clipsToBounds = true
        translatesAutoresizingMaskIntoConstraints = false
    }
    required init?(coder: NSCoder) { nil }
    func show(_ s: String) { text = s; isHidden = s.isEmpty }
    override func drawText(in r: CGRect) { super.drawText(in: r.inset(by: edge)) }
    override func textRect(forBounds b: CGRect, limitedToNumberOfLines n: Int) -> CGRect {
        let r = super.textRect(forBounds: b.inset(by: edge), limitedToNumberOfLines: n)
        return CGRect(x: r.minX - edge.left, y: r.minY - edge.top, width: r.width + edge.left + edge.right, height: r.height + edge.top + edge.bottom)
    }
}

/// Serves desk://app/...: the page out of the app, and the kept files under /files/.
final class Shelf: NSObject, WKURLSchemeHandler {
    private var running = Set<ObjectIdentifier>() // main thread
    private let types = ["html": "text/html", "js": "text/javascript", "css": "text/css", "woff2": "font/woff2", "json": "application/json"]

    func webView(_ w: WKWebView, stop t: WKURLSchemeTask) { running.remove(ObjectIdentifier(t)) }

    func webView(_ w: WKWebView, start t: WKURLSchemeTask) {
        running.insert(ObjectIdentifier(t))
        let url = t.request.url!, path = String(url.path.drop { $0 == "/" }), kept = path.hasPrefix("files/")
        let end = (path as NSString).pathExtension.lowercased()
        var head = ["Content-Type": types[end] ?? UTType(filenameExtension: end)?.preferredMIMEType ?? "application/octet-stream", "Access-Control-Allow-Origin": "desk://app", "Cache-Control": "no-store"]
        let f = kept ? try? Files.existing(String(path.dropFirst(6))) : path.contains("..") ? nil : Bundle.main.resourceURL?.appendingPathComponent("ui/" + path)
        guard let f, let h = try? FileHandle(forReadingFrom: f) else { return answer(t, url, 404, [:], nil, 0) }
        let size = Files.size(f)
        var from = 0, to = size - 1, code = 200
        if kept {
            // Kept files never run as part of the page.
            head["Accept-Ranges"] = "bytes"; head["Content-Security-Policy"] = "sandbox"; head["X-Content-Type-Options"] = "nosniff"
            if let r = t.request.value(forHTTPHeaderField: "Range"), r.hasPrefix("bytes=") {
                let p = r.dropFirst(6).split(separator: "-", omittingEmptySubsequences: false)
                if let a = p.first.flatMap({ Int($0) }) { from = a; to = min(p.count > 1 ? Int(p[1]) ?? to : to, to) }
                guard from <= to else { return answer(t, url, 416, ["Content-Range": "bytes */\(size)"], nil, 0) }
                code = 206
                head["Content-Range"] = "bytes \(from)-\(to)/\(size)"
            }
        }
        head["Content-Length"] = String(to - from + 1)
        try? h.seek(toOffset: UInt64(from))
        answer(t, url, code, head, h, to - from + 1)
    }

    private func answer(_ t: WKURLSchemeTask, _ url: URL, _ code: Int, _ head: [String: String], _ h: FileHandle?, _ size: Int) {
        t.didReceive(HTTPURLResponse(url: url, statusCode: code, httpVersion: "HTTP/1.1", headerFields: head)!)
        let id = ObjectIdentifier(t)
        Task {
            var left = size
            while left > 0, let h, let d = await Self.read(h, min(left, 1 << 20)), running.contains(id) { // WebKit may have stopped it meanwhile
                left -= d.count
                t.didReceive(d)
            }
            try? h?.close()
            if running.remove(id) != nil { t.didFinish() }
        }
    }
    nonisolated private static func read(_ h: FileHandle, _ n: Int) async -> Data? { (try? h.read(upToCount: n)).flatMap { $0.isEmpty ? nil : $0 } }
}
