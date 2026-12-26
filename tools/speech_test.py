"""Says a sentence with Knut's voice and lets his speech recognition write it down. Knut has to be running.

python tools/speech_test.py ["another sentence"]"""
import asyncio
import re
import sys
import time

import numpy as np

import phone  # noqa: F401  makes the modules in server/ available
from speech import RATE, Speech


async def main(text):
    speech, rate, pcm, began = Speech("127.0.0.1"), 0, b"", time.time()
    async for rate, part in speech.audio(text):
        pcm += part
    spoken = time.time()
    a = np.frombuffer(pcm, np.int16).astype(np.float32)
    n = int(len(a) * RATE / rate)
    heard, lang = await speech.text(np.interp(np.arange(n) * rate / RATE, np.arange(len(a)), a).astype(np.int16).tobytes())
    print(f"said: {text}\nheard ({lang}): {heard}\nspeaking took {spoken - began:.1f} s, listening {time.time() - spoken:.1f} s")
    words = lambda s: set(re.findall(r"\w+", s.lower()))
    return len(words(text) & words(heard)) >= .7 * len(words(text))


if __name__ == "__main__":
    sys.exit(not asyncio.run(main(" ".join(sys.argv[1:]) or "What will the weather be like tomorrow afternoon?")))
