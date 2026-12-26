import AVFoundation
import UIKit

/// Connects the phone to its server: scan the QR code that tools/pair_phone.py shows, or paste its link.
final class PairScreen: UIViewController, AVCaptureMetadataOutputObjectsDelegate {
    private let session = AVCaptureSession(), queue = DispatchQueue(label: "scan"), window = UIView()
    private var picture: AVCaptureVideoPreviewLayer?, last = ""

    override func viewDidLoad() {
        super.viewDidLoad()
        view.backgroundColor = UIColor(red: 0.125, green: 0.118, blue: 0.169, alpha: 1)
        let title = UILabel(), text = UILabel()
        title.text = both("Connect to your server", "Mit deinem Server verbinden")
        title.font = .systemFont(ofSize: 22, weight: .bold); title.textColor = .white; title.numberOfLines = 0
        text.text = both("On the computer that Knut runs on, start tools/pair_phone.py (on a Raspberry Pi: knut pair). Hold the phone over the code, or copy the link and paste it here.", "Starte auf dem Computer, auf dem Knut läuft, tools/pair_phone.py (auf einem Raspberry Pi: knut pair). Halte das iPhone über den Code, oder kopiere den Link und füge ihn hier ein.")
        text.numberOfLines = 0; text.textColor = .lightGray; text.adjustsFontSizeToFitWidth = true
        let paste = UIButton(configuration: .filled(), primaryAction: UIAction(title: both("Paste the link", "Link einfügen")) { _ in Desk.screen?.pair(link: UIPasteboard.general.string ?? "") })
        paste.tintColor = UIColor(red: 0.43, green: 0.66, blue: 0.86, alpha: 1)
        let later = UIButton(configuration: .plain(), primaryAction: UIAction(title: both("Not now", "Nicht jetzt")) { [weak self] _ in self?.dismiss(animated: true) })
        later.tintColor = .lightGray
        window.backgroundColor = .black; window.layer.cornerRadius = 14; window.clipsToBounds = true
        let words = UIStackView(arrangedSubviews: [title, text, paste, later])
        words.axis = .vertical; words.spacing = 12
        let all = UIStackView(arrangedSubviews: [window, words])
        all.spacing = 20; all.distribution = .fillEqually; all.alignment = .center
        all.translatesAutoresizingMaskIntoConstraints = false
        view.addSubview(all)
        let g = view.safeAreaLayoutGuide
        NSLayoutConstraint.activate([all.leadingAnchor.constraint(equalTo: g.leadingAnchor, constant: 20), all.trailingAnchor.constraint(equalTo: g.trailingAnchor, constant: -20), all.centerYAnchor.constraint(equalTo: g.centerYAnchor),
                                     window.heightAnchor.constraint(equalTo: g.heightAnchor, constant: -40)])
        Task { if await AVCaptureDevice.requestAccess(for: .video) { scan() } }
    }

    private func scan() {
        let out = AVCaptureMetadataOutput()
        guard let d = AVCaptureDevice.default(for: .video), let i = try? AVCaptureDeviceInput(device: d), session.canAddInput(i), session.canAddOutput(out) else { return }
        session.automaticallyConfiguresApplicationAudioSession = false
        session.addInput(i); session.addOutput(out)
        out.setMetadataObjectsDelegate(self, queue: .main)
        out.metadataObjectTypes = [.qr]
        let p = AVCaptureVideoPreviewLayer(session: session)
        p.videoGravity = .resizeAspectFill
        window.layer.addSublayer(p)
        picture = p
        view.setNeedsLayout()
        queue.async { [session] in session.startRunning() }
    }

    override func viewDidLayoutSubviews() {
        super.viewDidLayoutSubviews()
        window.layoutIfNeeded()
        picture?.frame = window.bounds
        let left = view.window?.windowScene?.interfaceOrientation == .landscapeLeft, turn: CGFloat = left ? 180 : 0
        if let c = picture?.connection, c.isVideoRotationAngleSupported(turn) { c.videoRotationAngle = turn }
    }
    override func viewDidDisappear(_ a: Bool) { super.viewDidDisappear(a); queue.async { [session] in session.stopRunning() } }

    func metadataOutput(_ o: AVCaptureMetadataOutput, didOutput m: [AVMetadataObject], from c: AVCaptureConnection) {
        guard let s = (m.first as? AVMetadataMachineReadableCodeObject)?.stringValue, s != last, presentedViewController == nil else { return }
        last = s
        Desk.screen?.pair(link: s)
    }
}
