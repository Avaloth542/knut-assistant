"""Speech through Knut's speech server (speech/server.py), and knowing when someone has finished talking."""
import numpy as np
from wyoming.asr import Transcribe, Transcript
from wyoming.audio import AudioChunk, AudioStart, AudioStop
from wyoming.client import AsyncTcpClient
from wyoming.tts import Synthesize

RATE = 16000


class Speech:
    def __init__(self, host: str, stt=10300, tts=10200):
        self.host, self.stt, self.tts = host, stt, tts
        self.names = lambda: []  # people and apps the recognition should expect

    async def text(self, pcm: bytes, careful=False) -> tuple[str, str]:
        """careful: takes about seven times as long, and understands more when a video is playing."""
        async with AsyncTcpClient(self.host, self.stt) as c:
            await c.write_event(Transcribe(name="careful" if careful else None, transcript_names=self.names() or None).event())
            await c.write_event(AudioStart(rate=RATE, width=2, channels=1).event())
            for i in range(0, len(pcm), 32000):
                await c.write_event(AudioChunk(rate=RATE, width=2, channels=1, audio=pcm[i:i + 32000]).event())
            await c.write_event(AudioStop().event())
            while e := await c.read_event():
                if Transcript.is_type(e.type):
                    t = Transcript.from_event(e)
                    return t.text.strip(), t.language or "en"
        return "", "en"

    async def audio(self, text: str):
        """Yields (rate, pcm)."""
        async with AsyncTcpClient(self.host, self.tts) as c:
            await c.write_event(Synthesize(text=text).event())
            while e := await c.read_event():
                if AudioChunk.is_type(e.type):
                    a = AudioChunk.from_event(e)
                    yield a.rate, a.audio
                elif AudioStop.is_type(e.type):
                    return
        raise ConnectionError("the voice ended too early")


class Endpoint:
    """Loudness compared with the room: done after a pause that follows speech."""
    PAUSE, NOTHING, LONGEST = 0.9, 5.0, 30.0

    def __init__(self, longest=LONGEST, nothing=NOTHING, deaf=0.0, pause=PAUSE, name=False):
        """name: the first piece ends with the name. Taking a breath after it is no end, so what counts is what comes then.
        deaf: seconds in which the phone's own tone may sound. They are kept, but do not count as somebody talking."""
        self.nothing, self.deaf, self.pause, self.name = nothing, deaf, pause, name
        self.audio, self.floor, self.spoke, self.quiet, self.longest = bytearray(), None, 0.0, 0.0, longest

    def feed(self, pcm: bytes) -> bool:
        """The sound from before the name comes in one piece: it is looked at in tenths of a second too."""
        done = any([self._feed(pcm[i:i + 3200]) for i in range(0, len(pcm), 3200)])
        if self.name:
            self.name = done = False
            if self.quiet:  # else the sentence goes on already, without a breath
                self.spoke = self.quiet = 0.0
        return done

    def _feed(self, pcm: bytes) -> bool:
        self.audio += pcm
        a = np.frombuffer(pcm[:len(pcm) // 2 * 2], np.int16).astype(np.float32)
        if not len(a):
            return False
        loud, sec = float(np.sqrt(np.mean(a * a))) + 1, len(a) / RATE
        if self.deaf > 0:
            self.deaf -= sec
            return False
        # The room's own noise: falls at once, rises slowly, so speech does not become the new normal.
        self.floor = min(loud, 400) if self.floor is None else min(loud, self.floor * (1 + 0.25 * sec))
        if loud > max(self.floor * 3, 50):
            self.spoke, self.quiet = self.spoke + sec, 0.0
        else:
            self.quiet += sec
        total = len(self.audio) / 2 / RATE
        return (self.spoke > 0.15 and self.quiet >= self.pause) or (
            self.spoke <= 0.15 and total >= self.nothing) or total >= self.longest

    @property
    def pausing(self) -> bool:
        """Probably finished: worth starting to write it down."""
        return self.spoke > 0.15 and self.quiet >= min(0.4, self.pause)

    @property
    def heard_something(self) -> bool:
        return self.spoke > 0.15
