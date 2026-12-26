"""Sends a new version of the app to the phone over the home network. The phone shows Android's own question: tap Update.

python tools/update_phone.py              the newest release
python tools/update_phone.py --apk FILE   this file
"""
import argparse
import json
import sys
import tempfile
import urllib.request
from pathlib import Path

from install_phone import newest_apk

p = argparse.ArgumentParser()
p.add_argument("--apk")
a = p.parse_args()
with tempfile.TemporaryDirectory() as t:
    apk = Path(a.apk or newest_apk(t)).read_bytes()
print(f"sending {len(apk) / 1e6:.0f} MB; then tap Update on the phone", flush=True)
r = json.load(urllib.request.urlopen(urllib.request.Request("http://localhost:10480/update", data=apk), timeout=700))
print(r["text"] or "the phone has it")
sys.exit(not r["ok"])
