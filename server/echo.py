"""Takes Knut's own voice out of what the microphone heard while Knut talked. What it says is known exactly, so what is left is
whoever spoke into it. Of what the microphone heard nothing is kept."""
import numpy as np

RATE, TAPS, KEEP = 16000, 1200, 90
OWN = 0.12  # of the last second is left at most when only Knut spoke (measured: 0.04 to 0.08; with somebody else from 0.13 up)


def to_16k(pcm: bytes, rate: int):
    a = np.frombuffer(pcm[:len(pcm) // 2 * 2], np.int16).astype(np.float32)
    n = int(len(a) * RATE / rate)
    if rate == RATE or n < 2:
        return a
    f = np.fft.rfft(a)
    out = np.zeros(n // 2 + 1, f.dtype)
    k = min(len(f), len(out))
    out[:k] = f[:k]
    return (np.fft.irfft(out, n) * n / len(a)).astype(np.float32)


class Voice:
    """The last minute and a half of what was sent to the speaker."""

    def __init__(self):
        self.parts, self.long = [], 0

    def add(self, pcm: bytes, rate: int):
        self.parts.append((pcm, rate))
        self.long += len(pcm) / 2 / rate
        while self.long > KEEP and len(self.parts) > 1:
            old, r = self.parts.pop(0)
            self.long -= len(old) / 2 / r

    def sound(self):
        if not self.parts:
            return np.zeros(0, np.float32)
        rate = self.parts[-1][1]
        return to_16k(b"".join(p for p, r in self.parts if r == rate), rate)

    def only(self, heard: bytes) -> bool:
        """Whether the last second of a recording holds nobody but Knut."""
        a, b = (np.frombuffer(x[:len(x) // 2 * 2], np.int16).astype(np.float64) for x in (heard, without(heard, self.sound())))
        n = len(a) // 1600
        if n < 10:
            return False
        a, b = ((x[-n * 1600:].reshape(n, 1600) ** 2).sum(1) for x in (a, b))  # tenths of a second
        # The room's own steady noise is nobody. In a pause of Knut's it would be all there is.
        return float(np.maximum(0, b[-10:] - 1.5 * b.min()).sum()) < OWN * float(a[-10:].sum())


def without(heard: bytes, voice) -> bytes:
    """The recording without the voice: finds where in it we are, how the room and the speaker change it, and subtracts that."""
    mic = np.frombuffer(heard[:len(heard) // 2 * 2], np.int16).astype(np.float32)
    n = len(mic)
    if n < RATE // 2 or len(voice) < RATE // 2:
        return heard
    lead = TAPS // 6  # the loudest path is not always the first
    around = np.zeros(n + TAPS, np.float32)
    v = np.concatenate([around, voice, around])
    size = 1 << int(np.ceil(np.log2(len(v) + n)))
    # Whitened, so that the exact place stands out and not just some other vowel.
    a, b = np.fft.rfft(v, size), np.fft.rfft(mic, size)
    match = np.fft.irfft(a * np.conj(b) / (np.abs(a) * np.abs(b) + 1e-3 * np.abs(a * b).max()), size)[TAPS:len(v) - n - lead]
    at = TAPS + int(np.abs(match).argmax()) + lead
    x = v[at - TAPS:at + n]  # with what came just before: its echo is still in the room
    size = 1 << int(np.ceil(np.log2(2 * len(x))))
    fx, fm = np.fft.rfft(x, size), np.fft.rfft(np.concatenate([np.zeros(TAPS, np.float32), mic]), size)
    auto = np.fft.irfft(np.abs(fx) ** 2, size)[:TAPS]
    if auto[0] < 1:
        return heard
    auto[0] *= 1.001
    k = np.arange(TAPS)
    h = np.linalg.solve(auto[np.abs(k[:, None] - k)], np.fft.irfft(np.conj(fx) * fm, size)[:TAPS])
    left = mic - np.fft.irfft(fx * np.fft.rfft(h, size), size)[TAPS:TAPS + n]
    return np.clip(left, -32768, 32767).astype(np.int16).tobytes()
