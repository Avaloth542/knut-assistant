import UIKit
import WebKit

/// A web page or a YouTube video over the page. It cannot reach the phone's functions.
final class Overlay: UIView, WKNavigationDelegate, WKScriptMessageHandler {
    private let web: WKWebView
    private var isTube = false
    var closed: (() -> Void)?
    private var started: CheckedContinuation<Void, Error>?

    init(web url: URL) {
        web = WKWebView(frame: .zero, configuration: Self.setting())
        super.init(frame: .zero)
        build()
        web.load(URLRequest(url: url))
    }

    /// YouTube only plays inside a page that has an address (else error 153), so the frame lies in a tiny page with one.
    init(tube id: String) {
        let c = Self.setting()
        web = WKWebView(frame: .zero, configuration: c)
        super.init(frame: .zero)
        isTube = true
        c.userContentController.add(Weak(self), name: "tube")
        build()
        web.scrollView.isScrollEnabled = false
        web.loadHTMLString(Self.player.replacingOccurrences(of: "VIDEO", with: id), baseURL: URL(string: "https://appassets.androidplatform.net"))
    }
    required init?(coder: NSCoder) { nil }

    private static func setting() -> WKWebViewConfiguration {
        let c = WKWebViewConfiguration()
        c.allowsInlineMediaPlayback = true
        c.mediaTypesRequiringUserActionForPlayback = []
        return c
    }

    private static let player = """
    <!doctype html><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="referrer" content="strict-origin-when-cross-origin">
    <style>html,body,iframe{margin:0;width:100%;height:100%;border:0;background:#000;display:block;overflow:hidden}</style>
    <iframe allow="autoplay; encrypted-media; fullscreen" referrerpolicy="strict-origin-when-cross-origin" src="https://www.youtube.com/embed/VIDEO?autoplay=1&enablejsapi=1&playsinline=1&rel=0&origin=https%3A%2F%2Fappassets.androidplatform.net"></iframe>
    <script>
    const f=document.querySelector('iframe'),out=m=>webkit.messageHandlers.tube.postMessage(m);let at=0;
    const tell=(func,...args)=>f.contentWindow.postMessage(JSON.stringify({event:'command',func,args}),'https://www.youtube.com');
    addEventListener('message',e=>{
      if(e.source!==f.contentWindow)return;let d;try{d=JSON.parse(e.data)}catch{return}
      if(d.info?.currentTime!=null)at=d.info.currentTime;
      if(d.event==='onError')out('error '+d.info);
      if(d.info?.playerState===1)out('plays');
      if(d.info?.playerState===0)out('ended');
    });
    f.onload=()=>f.contentWindow.postMessage(JSON.stringify({event:'listening',id:1}),'https://www.youtube.com');
    window.go=(what,n)=>({play:()=>tell('playVideo'),pause:()=>tell('pauseVideo'),skip:()=>tell('seekTo',Math.max(0,at+n),true),quiet:()=>tell(n?'mute':'unMute')})[what]?.();
    </script>
    """

    private func build() {
        backgroundColor = .black
        web.navigationDelegate = self
        web.isOpaque = false; web.backgroundColor = .black
        let x = UIButton(configuration: .filled(), primaryAction: UIAction(image: UIImage(systemName: "xmark")) { [weak self] _ in self?.closed?() })
        x.tintColor = UIColor(red: 0.125, green: 0.118, blue: 0.169, alpha: 0.9)
        x.accessibilityLabel = both("Close", "Schließen")
        for v in [web, x] as [UIView] { v.translatesAutoresizingMaskIntoConstraints = false; addSubview(v) }
        let side = safeAreaLayoutGuide
        NSLayoutConstraint.activate([web.leadingAnchor.constraint(equalTo: side.leadingAnchor), web.trailingAnchor.constraint(equalTo: side.trailingAnchor), web.topAnchor.constraint(equalTo: topAnchor), web.bottomAnchor.constraint(equalTo: bottomAnchor),
                                     x.topAnchor.constraint(equalTo: topAnchor, constant: 12), x.trailingAnchor.constraint(equalTo: side.trailingAnchor, constant: -12),
                                     x.widthAnchor.constraint(equalToConstant: 56), x.heightAnchor.constraint(equalToConstant: 56)])
    }

    /// Waits until the video runs. YouTube says so if it may not be shown here; if it says nothing for 9 seconds, it probably runs.
    func plays() async throws {
        try await withCheckedThrowingContinuation { (c: CheckedContinuation<Void, Error>) in
            started = c
            Task { try? await Task.sleep(nanoseconds: 9_000_000_000); began(nil) }
        }
    }
    private func began(_ e: Error?) { let c = started; started = nil; if let e { c?.resume(throwing: e) } else { c?.resume() } }

    func userContentController(_ c: WKUserContentController, didReceive m: WKScriptMessage) {
        guard let s = m.body as? String else { return }
        if s == "plays" { began(nil) } else if s == "ended" { closed?() } else if s.hasPrefix("error") {
            let waited = started != nil
            began(Problem("YouTube does not let this video play here (\(s)). Try another one."))
            if waited { closed?() }
        }
    }

    /// play, pause, skip (seconds), quiet (1 or 0). A web page is only paused.
    func tell(_ what: String, _ n: Double) {
        if isTube { web.evaluateJavaScript("go('\(what)',\(n))", completionHandler: nil) } else if what == "pause" { web.pauseAllMediaPlayback(completionHandler: nil) }
    }

    func end() { began(Problem("It was closed.")); web.stopLoading(); web.loadHTMLString("", baseURL: nil); web.configuration.userContentController.removeAllScriptMessageHandlers() }

    func webView(_ w: WKWebView, decidePolicyFor a: WKNavigationAction, decisionHandler: @escaping @MainActor @Sendable (WKNavigationActionPolicy) -> Void) {
        decisionHandler(["https", "about"].contains(a.request.url?.scheme ?? "") ? .allow : .cancel)
    }
}

/// WebKit keeps its handlers; this one must not keep the overlay.
final class Weak: NSObject, WKScriptMessageHandler {
    private weak var to: (NSObject & WKScriptMessageHandler)?
    init(_ to: NSObject & WKScriptMessageHandler) { self.to = to }
    func userContentController(_ c: WKUserContentController, didReceive m: WKScriptMessage) { to?.userContentController(c, didReceive: m) }
}
