"""Gets the two small speech models that listen for "Hey Knut" and "stop" on the display. The same ones as in the phone apps."""
import hashlib
import io
import shutil
import sys
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PLACES = ("https://alphacephei.com/vosk/models/", "https://huggingface.co/localstack/vosk-models/resolve/main/")
MODELS = {"de": ("vosk-model-small-de-0.15", "b7e53c90b1f0a38456f4cd62b366ecd58803cd97cd42b06438e2c131713d5e43"),
          "en": ("vosk-model-small-en-us-0.15", "30f26242c4eb449f948e42cb302dd7a686cb29a3423a8367f99ff41780942498")}


def fetch(name, sum):
    for place in PLACES:
        try:
            with urllib.request.urlopen(place + name + ".zip", timeout=60) as r:
                data = r.read()
        except OSError:
            continue
        if hashlib.sha256(data).hexdigest() == sum:
            return data
    sys.exit(f"The speech model {name} could not be downloaded. Is there internet?")


def main():
    folder = ROOT / "models/vosk"
    folder.mkdir(parents=True, exist_ok=True)
    for lang, (name, sum) in MODELS.items():
        if (folder / lang).exists():
            continue
        shutil.rmtree(folder / name, ignore_errors=True)
        zipfile.ZipFile(io.BytesIO(fetch(name, sum))).extractall(folder)
        (folder / name).rename(folder / lang)
    print("The models for "Hey Knut" are there.")


if __name__ == "__main__":
    main()
