import AVFoundation
import UIKit
import UserNotifications

/// What the parts share. Everything here runs on the main thread, except the listening (Ears).
@MainActor
enum Desk {
    static let link = Link()
    static let sound = Sound()
    static let voice = Voice()
    static let ears = Ears()
    static let device = Device()
    static weak var screen: Screen?
    static var busy = false { didSet { ears.set(busy: busy) } } // Claude listens, thinks, talks or rings: a plain "stop" counts

    static func js(_ call: String) { screen?.js(call) }
    /// How loud it is at this moment, 0 to 1, for the mascot. Kept nowhere.
    static func loud(_ v: Float) { if screen?.inFront == true { js(String(format: "loud(%.2f)", locale: Locale(identifier: "en_US_POSIX"), min(max(v, 0), 1))) } }

    /// A simulator on a build server has no sound, and iOS ends an app that waits for it.
    static let silent: Bool = {
        #if targetEnvironment(simulator)
        let e = ProcessInfo.processInfo.environment
        return e["XCTestConfigurationFilePath"] != nil || e["KNUT_SILENT"] != nil
        #else
        return false
        #endif
    }()

    static func log(_ what: String) { NSLog("Knut: %@", what) }

    /// Asked for once, one after the other; then it listens and connects.
    static func begin() {
        link.start()
        if silent { return }
        Task {
            if await AVAudioApplication.requestRecordPermission() { ears.start() } else { log("no microphone") }
            sound.again() // it may run already, but without the microphone
            _ = try? await UNUserNotificationCenter.current().requestAuthorization(options: [.alert, .sound])
        }
    }
}

@main
final class AppDelegate: UIResponder, UIApplicationDelegate, UNUserNotificationCenterDelegate {
    func application(_ application: UIApplication, didFinishLaunchingWithOptions options: [UIApplication.LaunchOptionsKey: Any]?) -> Bool {
        UNUserNotificationCenter.current().delegate = self
        return true
    }

    // On its own screen the page rings by itself.
    func userNotificationCenter(_ center: UNUserNotificationCenter, willPresent n: UNNotification, withCompletionHandler done: @escaping (UNNotificationPresentationOptions) -> Void) { done([]) }
}

final class SceneDelegate: UIResponder, UIWindowSceneDelegate {
    var window: UIWindow?

    func scene(_ scene: UIScene, willConnectTo session: UISceneSession, options: UIScene.ConnectionOptions) {
        guard let scene = scene as? UIWindowScene else { return }
        let w = UIWindow(windowScene: scene), s = Screen()
        Desk.screen = s
        w.rootViewController = s
        w.makeKeyAndVisible()
        window = w
        UIApplication.shared.isIdleTimerDisabled = true // it stands on the desk and stays on; rest.js darkens it
        Desk.begin()
        if let url = options.urlContexts.first?.url { s.pair(link: url.absoluteString) } else if Pairing.saved == nil { s.showPairing() }
    }

    func scene(_ scene: UIScene, openURLContexts contexts: Set<UIOpenURLContext>) {
        if let url = contexts.first?.url { Desk.screen?.pair(link: url.absoluteString) }
    }

    func sceneDidBecomeActive(_ scene: UIScene) {
        Desk.sound.start() // a call or another app may have taken the microphone
        Desk.link.wake()
        Desk.screen?.showBubble("")
        UNUserNotificationCenter.current().removeAllDeliveredNotifications()
    }
}
