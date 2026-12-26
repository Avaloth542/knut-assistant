"""Listens for "Hey Knut", "Knut" and "stop" on this machine itself, for the display on the Raspberry Pi. The same rules as in the
iPhone app (ios/Desk/Listener.swift), with the same words and patterns (wake.json)."""
import json
import re
import time

import config

PIECE = 1600  # bytes: a twentieth of a second
STEPS, HEY_STEPS = 6, 2  # pieces the phrase has to stand: first guesses change quickly
RULE = config.UI.parent / "wake.json"


class Listener:
    def __init__(self, models):
        """models: the folder with the two small speech models, de and en."""
        import vosk
        vosk.SetLogLevel(-1)
        rule = json.loads(RULE.read_text("utf-8"))
        self.wake, self.bare, self.stop = (re.compile(rule[k]) for k in ("wake", "bare", "stop"))
        german, english = vosk.Model(str(models / "de")), vosk.Model(str(models / "en"))
        self.names = vosk.KaldiRecognizer(german, 16000, json.dumps(rule["wakeWords"], ensure_ascii=False))
        self.stops = vosk.KaldiRecognizer(english, 16000, json.dumps(rule["stopWords"], ensure_ascii=False))
        self.reset()

    def reset(self):
        self.names.Reset()
        self.stops.Reset()
        self.sure = self.ends = 0
        self.was_busy, self.asked, self.talked = False, -100.0, -100.0

    @staticmethod
    def _hear(rec, pcm) -> str:
        if rec.AcceptWaveform(pcm):
            return json.loads(rec.Result()).get("text", "")
        return json.loads(rec.PartialResult()).get("partial", "")

    def feed(self, pcm, busy=False, speaking=False, linked=True, now=None) -> dict | None:
        """busy: Claude is at it, so "stop" counts. speaking: its voice is in the room."""
        now = time.monotonic() if now is None else now
        if speaking:
            self.talked = now
        talking = now - self.talked < 1  # the room still answers for a moment
        text = self._hear(self.names, pcm)
        hey = bool(self.wake.search(text))
        self.sure = self.sure + 1 if hey or self.bare.search(text) else 0
        busy = busy or talking  # else a video that says "stop" would count
        if busy != self.was_busy:
            self.was_busy = busy
            self.stops.Reset()
        self.ends = self.ends + 1 if busy and self.stop.search(self._hear(self.stops, pcm)) else 0
        if self.ends >= (STEPS + 4 if talking else STEPS) and not self.sure:
            self.ends = 0
            self.names.Reset()
            self.stops.Reset()
            if not talking or not linked:
                return {"heard": "stop"}
            if now - self.asked > 4:  # it may be Knut's own voice: the server looks first
                self.asked = now
                return {"heard": "maybe stop"}
        if self.sure >= (STEPS + 2 if talking else HEY_STEPS if hey else STEPS):
            self.sure = 0
            self.names.Reset()
            if linked:
                return {"heard": "name", "hey": hey, "busy": busy, "talking": talking}
        return None
