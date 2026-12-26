#!/bin/bash
# Sets up Knut's server on a Raspberry Pi (64-bit Raspberry Pi OS). Can be run again at any time: it renews the program and
# keeps the settings, the pairing and Claude's sign-in.
# With --screen, Knut also lives on this Raspberry Pi itself: a 3.5 inch display on the pins, microphone and speaker on USB.
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")/.."
ROOT=$PWD
PY=.venv/bin/python
say() { printf '\n\033[1m%s\033[0m\n' "$*"; }
fail() { printf '\n\033[1;31m%s\033[0m\n' "$*" >&2; exit 1; }

SCREEN=
if [ "${1:-}" = --screen ] || grep -qs '^SCREEN=true' .env; then SCREEN=1; fi

[ "$(id -u)" != 0 ] || fail "Please start it without sudo: bash pi/install.sh"
[ "$(dpkg --print-architecture)" = arm64 ] || fail "This is not a 64-bit system. Please write 'Raspberry Pi OS (64-bit)' to the card, or 'Lite (64-bit)' if there is no display."
[ -z "$SCREEN" ] || command -v labwc > /dev/null || fail "For the display, the card needs the normal 'Raspberry Pi OS (64-bit)' with a desktop, not 'Lite'."
MB=$(($(awk '/MemTotal/{print $2}' /proc/meminfo) / 1024))
[ "$MB" -ge 3400 ] || fail "This Raspberry Pi has only $MB MB of memory. Claude Code needs at least 4 GB."
[ "$(df -Pm . | awk 'NR==2{print $4}')" -ge 4000 ] || fail "Less than 4 GB are free on the card."

say "1/5  System packages"
sudo apt-get update -q
sudo apt-get install -y -q python3-venv avahi-daemon ca-certificates curl git adb android-sdk-platform-tools-common
[ -z "$SCREEN" ] || sudo apt-get install -y -q chromium wlr-randr pipewire-bin wireplumber

say "2/5  The program (takes some minutes)"
[ -x $PY ] || python3 -m venv .venv
$PY -m pip install -q --disable-pip-version-check -r requirements.txt -r pi/requirements.txt ${SCREEN:+-r pi/requirements-screen.txt}

say "3/5  Settings"
umask 077 # the key and the certificate are for this user only
SET=()
[ -f .env ] || SET+=(HUB=true WHISPER_MODEL=small VOICE=piper PAUSE_SECONDS=0.7)
if [ -n "$SCREEN" ]; then
  SET+=(SCREEN=true)
  if ! grep -qs '^CITY=.' .env && [ -t 0 ]; then
    read -r -p "Which town is Knut in (for the weather)? " city
    city=$(printf %s "$city" | tr -d '"#$\\\n' | cut -c1-60)
    [ -z "$city" ] || SET+=("CITY=$city")
  fi
fi
$PY tools/setup.py --set "${SET[@]}"

say "4/5  Speech recognition and voices (about 700 MB)"
$PY pi/check.py
[ -z "$SCREEN" ] || $PY pi/ears.py

say "5/5  Start by itself"
sudo tee /etc/systemd/system/knut.service > /dev/null <<UNIT
[Unit]
Description=Knut
Wants=network-online.target
After=network-online.target

[Service]
User=$(id -un)
WorkingDirectory=$ROOT
ExecStart="$ROOT/.venv/bin/python" "$ROOT/tools/start.py" --log
Restart=always
RestartSec=5
UMask=0077
NoNewPrivileges=true
ProtectSystem=full
PrivateTmp=true

[Install]
WantedBy=multi-user.target
UNIT
sudo ln -sf "$ROOT/pi/knut" /usr/local/bin/knut
sudo systemctl daemon-reload
sudo systemctl enable -q knut
sudo systemctl restart knut

if [ -n "$SCREEN" ]; then
  say "Display"
  CONFIG=${BOOT_CONFIG:-/boot/firmware/config.txt}
  if ! grep -q '^dtoverlay=piscreen' "$CONFIG"; then
    sudo cp "$CONFIG" "$CONFIG.before-knut"
    printf '\n[all]\n# Knut: 3.5 inch display on the pins\ndtparam=spi=on\ndtoverlay=piscreen,drm,speed=16000000,rotate=0\n' | sudo tee -a "$CONFIG" > /dev/null
  fi
  # The maker's own speed. At 32 MHz each pixel arrived one bit off: dark blue turned bright, grey turned yellow-green.
  sudo sed -i '/^dtoverlay=piscreen/s/speed=32000000/speed=16000000/' "$CONFIG"
  sudo mkdir -p /etc/chromium/policies/managed
  # Only Knut's own page may use the microphone.
  echo '{"AudioCaptureAllowedUrls":["http://localhost:10480"],"VideoCaptureAllowed":false,"DefaultNotificationsSetting":2,"DefaultGeolocationSetting":2,"TranslateEnabled":false,"PasswordManagerEnabled":false}' \
    | sudo tee /etc/chromium/policies/managed/knut.json > /dev/null
  sudo chmod 755 /etc/chromium/policies /etc/chromium/policies/managed
  sudo chmod 644 /etc/chromium/policies/managed/knut.json # the umask above would hide it from Chromium
  mkdir -p "$HOME/.config/systemd/user"
  cat > "$HOME/.config/systemd/user/knut-screen.service" <<UNIT
[Unit]
Description=Knut on the display

[Service]
ExecStart="$ROOT/pi/screen.sh"
Restart=always
RestartSec=3

[Install]
WantedBy=default.target
UNIT
  export XDG_RUNTIME_DIR=${XDG_RUNTIME_DIR:-/run/user/$(id -u)}
  systemctl --user daemon-reload
  systemctl --user enable -q knut-screen
  systemctl --user restart knut-screen
  sudo raspi-config nonint do_boot_behaviour B4 # the desktop, without asking for the password
  sudo raspi-config nonint do_blanking 1 # the display stays on; Knut darkens it himself
fi

say "Installed."
echo "Next, if you have not done it yet:"
echo "  knut login     sign in to Claude Code"
echo "  the phone      docs/RASPBERRY_PI.md says how"
if [ -n "$SCREEN" ] && ! ls /sys/class/drm 2> /dev/null | grep -q SPI; then
  echo "Then restart once, so that the display comes on: sudo reboot"
fi
