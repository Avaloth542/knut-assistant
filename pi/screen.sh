#!/bin/bash
# Puts Knut on the 3.5 inch display. Kept running by the signed-in user's systemd (knut-screen.service, made by install.sh);
# "knut desktop" stops it until the next restart.
cd "$(dirname "$(readlink -f "$0")")/.." || exit
PAGE=file://$PWD/pi/wait.html # it goes on to http://localhost:10480/screen once the server answers
export XDG_RUNTIME_DIR=${XDG_RUNTIME_DIR:-/run/user/$(id -u)}
LANG_HERE=$(sed -n 's/^LANGUAGES=\([a-z][a-z]\).*/\1/p' .env) # the first language you speak with him
LANG_HERE=${LANG_HERE:-en}
mkdir -p data/screen
exec > data/screen/start.log 2>&1 # "knut status" shows its end when Knut is missing
say() { echo "$(date '+%F %T') $*"; }

display() {
  # The desktop may come later than this script, or anew.
  WAYLAND_DISPLAY=$(cd "$XDG_RUNTIME_DIR" && for s in wayland-[0-9]; do [ -S "$s" ] && echo "$s" && break; done) || return 1
  export WAYLAND_DISPLAY
  # The display's driver names a refresh rate of 0.007 Hz. Taken literally, the picture would stand still for minutes.
  wlr-randr | grep -q '^SPI-1' || return 1
  wlr-randr --output SPI-1 --on --custom-mode 480x320@30Hz --scale 1
}

while true; do
  say "waiting for the display"
  until display; do sleep 1; done
  say "Chromium starts on $WAYLAND_DISPLAY"
  LANGUAGE=$LANG_HERE chromium --user-data-dir="$HOME/.config/knut-screen" --kiosk --app="$PAGE" --ozone-platform=wayland \
    --password-store=basic --no-first-run --noerrdialogs --disable-infobars --disable-session-crashed-bubble --hide-crash-restore-bubble \
    --autoplay-policy=no-user-gesture-required --accept-lang="$LANG_HERE" --disable-pinch --overscroll-history-navigation=0 > data/screen/chromium.log 2>&1
  say "Chromium ended: $? $(tail -n 1 data/screen/chromium.log | cut -c1-200)"
  sleep 2
done
