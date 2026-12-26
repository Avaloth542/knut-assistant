"""Speech to text and text to speech for Knut, on this computer. Only programs on this computer can reach it (Wyoming protocol)."""
import asyncio
import logging
from functools import partial

from wyoming.asr import Transcribe, Transcript
from wyoming.audio import AudioChunk, AudioStart, AudioStop
from wyoming.error import Error
from wyoming.event import Event
from wyoming.info import Attribution, AsrModel, AsrProgram, Describe, Info, TtsProgram, TtsVoice
from wyoming.server import AsyncEventHandler, AsyncServer
from wyoming.tts import Synthesize

import config
from speech import Listener, Speaker

log = logging.getLogger("server")
STT_PORT, TTS_PORT = 10300, 10200
MAX_AUDIO = 16000 * 2 * 60  # a minute
BY = Attribution(name="Knut", url="https://github.com/Avaloth542/knut-assistant")


class Shared:
    """What both parts know together: which language was spoken last."""

    def __init__(self, cfg, listener, speaker):
        self.cfg, self.listener, self.speaker = cfg, listener, speaker
        self.last_lang: dict[str, str] = {}

    def lang(self, ip) -> str:
        return self.last_lang.get(ip, self.cfg.languages[0])

    def info(self) -> Info:
        ls = self.cfg.languages
        return Info(
            asr=[AsrProgram(name="knut", description="Whisper", attribution=BY, installed=True, version="1",
                            models=[AsrModel(name=self.cfg.whisper_model, description="Whisper", attribution=BY,
                                             installed=True, version="1", languages=ls)])],
            tts=[TtsProgram(name="knut", description="Supertonic and Piper", attribution=BY, installed=True, version="1",
                            voices=[TtsVoice(name="auto", description="Matches the language", attribution=BY,
                                             installed=True, version="1", languages=ls)])])


class SpeechHandler(AsyncEventHandler):
    def __init__(self, shared: Shared, reader, writer):
        super().__init__(reader, writer)
        self.s, self.audio, self.names = shared, bytearray(), []
        self.careful = False
        self.ip = (writer.get_extra_info("peername") or ("?",))[0]

    async def handle_event(self, event: Event) -> bool:
        try:
            return await self._handle(event)
        except (ConnectionError, asyncio.CancelledError):
            raise
        except Exception as e:
            log.exception("speech failed")
            await self.write_event(Error(text=f"{type(e).__name__}").event())
            return False

    async def _handle(self, event: Event) -> bool:
        if Describe.is_type(event.type):
            await self.write_event(self.s.info().event())
        elif Transcribe.is_type(event.type) or AudioStart.is_type(event.type):
            self.audio.clear()
            if Transcribe.is_type(event.type):
                wanted = Transcribe.from_event(event)
                self.names = [str(n)[:60] for n in wanted.transcript_names or []][:12]
                self.careful = wanted.name == "careful"
        elif AudioChunk.is_type(event.type):
            if len(self.audio) < MAX_AUDIO:
                self.audio += AudioChunk.from_event(event).audio
        elif AudioStop.is_type(event.type):
            text, lang = await asyncio.to_thread(self.s.listener.transcribe, bytes(self.audio), self.names, self.careful)
            self.audio.clear()
            if text:
                self.s.last_lang[self.ip] = lang
            log.info("heard %d characters in %s", len(text), lang)  # never the words themselves
            await self.write_event(Transcript(text=text, language=lang).event())
            return False
        elif Synthesize.is_type(event.type):
            await self._speak(Synthesize.from_event(event).text)
            return False
        return True

    async def _speak(self, text: str):
        parts = self.s.speaker.speak(text, self.s.lang(self.ip))
        rate = 22050
        started = False
        while (part := await asyncio.to_thread(next, parts, None)) is not None:
            rate, pcm = part
            if not started:
                await self.write_event(AudioStart(rate=rate, width=2, channels=1).event())
                started = True
            for i in range(0, len(pcm), 8192):
                await self.write_event(AudioChunk(rate=rate, width=2, channels=1, audio=pcm[i:i + 8192]).event())
        if not started:
            await self.write_event(AudioStart(rate=rate, width=2, channels=1).event())
        await self.write_event(AudioStop().event())


async def start(s: Shared, host="127.0.0.1", ports=(STT_PORT, TTS_PORT)):
    for port in ports:
        srv = AsyncServer.from_uri(f"tcp://{host}:{port}")
        await srv.start(partial(SpeechHandler, s))
        s.__dict__.setdefault("servers", []).append(srv)


async def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s: %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    cfg = config.load()
    s = Shared(cfg, Listener(cfg), Speaker(cfg))
    await asyncio.to_thread(s.speaker.warm)
    await start(s)
    log.info("ready: speech to text on %s, text to speech on %s", STT_PORT, TTS_PORT)
    await asyncio.Event().wait()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
