# When something does not work

Always first: `.venv\Scripts\python.exe tools\doctor.py`. It checks everything and says what to do. The log is `data\servers.log`.

**No phone was found.** Another cable (many only charge), another USB socket directly at the computer, *File transfer* in the phone's USB notification. Windows sometimes needs the maker's USB driver: [list](https://developer.android.com/studio/run/oem-usb).

**The phone never asks "Allow USB debugging?".** Developer options > *Revoke USB debugging authorisations*, unplug, plug in again, keep it unlocked.

**The installation is refused.** See the brands in [INSTALL.md](INSTALL.md#4-the-phone). `UPDATE_INCOMPATIBLE` means an app with another signature is there: remove Knut from the phone first. If Play Protect asks, the person decides: the app does not come from the Play Store.

**The phone does not connect.**
1. Both in the same network? Guest Wi-Fi, a VPN and "client isolation" in the router keep them apart.
2. Windows: *Settings > Network & internet > (your network)* must be *Private network*, if it is your home.
3. The firewall. If you once clicked *Cancel* on its question, Windows keeps blocking. The person opens PowerShell **as administrator** and runs:
   ```powershell
   Get-NetFirewallApplicationFilter | Where-Object Program -like "*python*" | Get-NetFirewallRule | Where-Object Action -eq Block
   ```
   This lists the blocking rules; the ones for Knut's Python can be removed in *Windows Defender Firewall > Allow an app*. Then allow the port, only in private networks and only for devices in the same network:
   ```powershell
   New-NetFirewallRule -DisplayName "Knut" -Direction Inbound -Protocol TCP -LocalPort 10443 -Action Allow -Profile Private -RemoteAddress LocalSubnet
   ```
4. Has the computer got a new address? `doctor.py` says so and gives the commands.

**He does not react to his name.** Is the microphone button on the screen crossed out? Is the microphone allowed in the app's permissions? Another assistant that holds the microphone ("Hey Google") can be in the way. Say "Hey Knut" with a hard K and a pause before the question.

**He reacts, but understands badly.** Set `LANGUAGES` to the languages you really use. Without an NVIDIA card, `WHISPER_MODEL=medium` understands more and takes longer. Then `tools\restart.py` is not enough: sign out and in again, because the speech part has to start anew as well.

**He starts to answer while you are still thinking.** Raise `PAUSE_SECONDS` in `.env`, for example to `1.4`, then `tools\restart.py`.

**He is slow.** On a computer without an NVIDIA card try `WHISPER_MODEL=base` and `VOICE=piper`.

**"Claude Code on the computer is not signed in."** In a terminal of your own: `claude auth login`.

**He stops after some time.** The phone saves battery: see [INSTALL.md](INSTALL.md#6-before-the-cable-comes-off).

**Something else.** Ask Claude Code in this folder, with the output of `doctor.py`. Before you put a log anywhere public, read it: it can contain names of your files and apps.
