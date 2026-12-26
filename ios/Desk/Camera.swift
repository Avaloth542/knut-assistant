import AVFoundation
import Vision

/// Takes a picture when Claude looks, and tells whether somebody is in the room (see Eye.kt: no such picture is kept or sent).
final class Camera: NSObject, AVCapturePhotoCaptureDelegate, AVCaptureVideoDataOutputSampleBufferDelegate, @unchecked Sendable {
    private let queue = DispatchQueue(label: "camera")
    private var session: AVCaptureSession?
    private var photoDone: CheckedContinuation<Data, Error>?
    private var eyeDone: CheckedContinuation<String, Never>?
    private var seen: [Float?] = [], began = Date.distantPast, last = Date.distantPast

    private func open(front: Bool, _ out: AVCaptureOutput) throws {
        if session != nil { throw Problem("The camera is in use.") }
        guard let d = AVCaptureDevice.default(.builtInWideAngleCamera, for: .video, position: front ? .front : .back) else { throw Problem("There is no such camera.") }
        let s = AVCaptureSession(), i = try AVCaptureDeviceInput(device: d)
        s.automaticallyConfiguresApplicationAudioSession = false // the microphone goes on listening
        s.sessionPreset = out is AVCapturePhotoOutput ? .photo : .vga640x480
        guard s.canAddInput(i), s.canAddOutput(out) else { throw Problem("The camera did not start.") }
        s.addInput(i); s.addOutput(out)
        let turn = AVCaptureDevice.RotationCoordinator(device: d, previewLayer: nil).videoRotationAngleForHorizonLevelCapture
        if let c = out.connection(with: .video), c.isVideoRotationAngleSupported(turn) { c.videoRotationAngle = turn }
        session = s
        s.startRunning()
    }
    private func close() { session?.stopRunning(); session = nil }

    private func allowed() async throws { guard await AVCaptureDevice.requestAccess(for: .video) else { throw Problem("The camera is not allowed. The iPhone's settings switch it on.") } }

    func photo(front: Bool) async throws -> Data {
        try await allowed()
        return try await withCheckedThrowingContinuation { c in
            queue.async {
                let out = AVCapturePhotoOutput()
                do { try self.open(front: front, out) } catch { return c.resume(throwing: error) }
                self.photoDone = c
                // A moment, so that light and focus settle.
                self.queue.asyncAfter(deadline: .now() + 0.9) {
                    if self.photoDone != nil { out.capturePhoto(with: AVCapturePhotoSettings(format: [AVVideoCodecKey: AVVideoCodecType.jpeg]), delegate: self) }
                }
                self.queue.asyncAfter(deadline: .now() + 12) { [weak out] in if out != nil { self.finish(.failure(Problem("The camera did not answer."))) } }
            }
        }
    }
    private func finish(_ r: Result<Data, Error>) { guard let c = photoDone else { return }; photoDone = nil; close(); c.resume(with: r) }

    func photoOutput(_ o: AVCapturePhotoOutput, didFinishProcessingPhoto p: AVCapturePhoto, error: Error?) {
        let d = p.fileDataRepresentation()
        queue.async { self.finish(d.map { .success($0) } ?? .failure(Problem("No picture."))) }
    }

    /// "present", "away" or "unknown".
    func someone() async -> String {
        guard (try? await allowed()) != nil else { return "unknown" }
        return await withCheckedContinuation { c in
            queue.async {
                let out = AVCaptureVideoDataOutput()
                out.alwaysDiscardsLateVideoFrames = true
                out.videoSettings = [kCVPixelBufferPixelFormatTypeKey as String: kCVPixelFormatType_420YpCbCr8BiPlanarFullRange]
                out.setSampleBufferDelegate(self, queue: self.queue)
                self.seen = []; self.began = Date(); self.last = .distantPast
                do { try self.open(front: true, out) } catch { return c.resume(returning: "unknown") }
                self.eyeDone = c
                self.queue.asyncAfter(deadline: .now() + 8) { [weak out] in if out != nil { self.tell("unknown") } }
            }
        }
    }
    private func tell(_ word: String) { guard let c = eyeDone else { return }; eyeDone = nil; close(); c.resume(returning: word) }

    func captureOutput(_ o: AVCaptureOutput, didOutput b: CMSampleBuffer, from c: AVCaptureConnection) {
        let now = Date() // the first second goes to finding the right light
        guard eyeDone != nil, now.timeIntervalSince(began) > 1.2, now.timeIntervalSince(last) > 0.35, let p = CMSampleBufferGetImageBuffer(b) else { return }
        last = now
        seen.append(person(p))
        // One sure sight is enough; "away" needs light and no hint of anybody in any picture.
        if seen.contains(where: { ($0 ?? 0) >= 0.5 }) { return tell("present") }
        if seen.count >= 5 { tell(seen.contains { $0 == nil || $0! >= 0.3 } ? "unknown" : "away") }
    }

    /// How sure it is that there is a person, or nil in the dark.
    private func person(_ p: CVPixelBuffer) -> Float? {
        CVPixelBufferLockBaseAddress(p, .readOnly)
        var sum = 0, n = 0
        if let y = CVPixelBufferGetBaseAddressOfPlane(p, 0)?.assumingMemoryBound(to: UInt8.self) {
            let w = CVPixelBufferGetWidthOfPlane(p, 0), h = CVPixelBufferGetHeightOfPlane(p, 0), row = CVPixelBufferGetBytesPerRowOfPlane(p, 0)
            for r in stride(from: 0, to: h, by: 8) { for x in stride(from: 0, to: w, by: 8) { sum += Int(y[r * row + x]); n += 1 } }
        }
        CVPixelBufferUnlockBaseAddress(p, .readOnly)
        guard n > 0, sum / n >= 28 else { return nil }
        let body = VNDetectHumanRectanglesRequest(), face = VNDetectFaceRectanglesRequest()
        guard (try? VNImageRequestHandler(cvPixelBuffer: p, options: [:]).perform([body, face])) != nil else { return nil }
        return ((body.results ?? []).map(\.confidence) + (face.results ?? []).map(\.confidence)).max() ?? 0
    }
}
