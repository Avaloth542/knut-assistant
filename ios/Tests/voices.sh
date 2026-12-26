#!/bin/sh
# Sounds for the tests, spoken by the Mac's own voices. Run it before ios/prepare.sh.
set -eu
cd "$(dirname "$0")/.."
mkdir -p Vendor/tests-audio && cd Vendor/tests-audio
speak() { say -v "$2" -o "$1.wav" --data-format=LEI16@16000 "$3"; }
speak name_de Anna "Hey Knut, wie wird das Wetter?"
speak name_en Samantha "Hey Knut, what time is it?"
speak other_de Anna "Guten Morgen zusammen, das Essen ist fertig."
speak stop_en Samantha "Stop!"
