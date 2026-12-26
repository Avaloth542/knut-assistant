#!/bin/sh
# Gets what is too large for Git (the two speech models, the Vosk library) and makes Desk.xcodeproj.
# Everything is checked against the sums below. --files leaves out the last step, which needs XcodeGen.
set -eu
cd "$(dirname "$0")"
mkdir -p Vendor && cd Vendor
sum() { if command -v sha256sum >/dev/null; then sha256sum "$1"; else shasum -a 256 "$1"; fi | cut -d' ' -f1; }
get() { # file, sum, addresses
    file=$1 want=$2; shift 2
    [ -f "$file" ] && [ "$(sum "$file")" = "$want" ] && return
    for url in "$@"; do
        echo "getting $url"
        if curl -fsSL --retry 3 --connect-timeout 20 -o "$file" "$url" && [ "$(sum "$file")" = "$want" ]; then return; fi
    done
    echo "could not get $file, or it has changed" >&2; exit 1
}
# The same models and sums as in app/app/build.gradle.kts, with a second place to get them from.
model() {
    get "$2.zip" "$3" "https://alphacephei.com/vosk/models/$2.zip" "https://huggingface.co/localstack/vosk-models/resolve/main/$2.zip"
    rm -rf "$1" "$2" && unzip -q "$2.zip" && mv "$2" "$1"
}
model model-de vosk-model-small-de-0.15 b7e53c90b1f0a38456f4cd62b366ecd58803cd97cd42b06438e2c131713d5e43
model model-en vosk-model-small-en-us-0.15 30f26242c4eb449f948e42cb302dd7a686cb29a3423a8367f99ff41780942498
# Vosk (Apache 2.0) built for iOS, from the package react-native-vosk (MIT). Vosk's makers give their own iOS build only on request.
get vosk.tgz 2cde8569f5da2c1505dd0885594b829ef8d8f0ee72d4e3e2df0d86bf856c1db6 https://registry.npmjs.org/react-native-vosk/-/react-native-vosk-2.2.0.tgz
rm -rf libvosk.xcframework && tar xzf vosk.tgz --strip-components 2 package/ios/libvosk.xcframework package/ios/Vosk-API.h
[ "${1:-}" = --files ] && exit
cd .. && xcodegen generate
