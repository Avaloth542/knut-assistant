# Update and remove

## Update

In this folder, with the phone in the same network:

```powershell
git pull
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe tools\restart.py
.venv\Scripts\python.exe tools\update_phone.py      # then tap Update on the phone
```

Settings, memory and learned tasks stay. The Claude Code that Knut uses renews itself once a week.

On a Raspberry Pi: `knut update`. An iPhone gets the new app the way it got the first one.

## Remove

1. Phone: `tools\install_phone.py --release` if Knut is the home screen or locked, then remove the app like any other. Switch USB debugging off.
2. `.venv\Scripts\python.exe tools\connect_claude_code.py --remove`, if you connected Claude Code's chats.
3. `.venv\Scripts\python.exe tools\autostart.py --remove`, then sign out and in again.
4. Delete this folder and `.knut` in your user folder. What Knut remembers is in them: keep `data` if you might come back.
5. If you made the firewall rule: remove "Knut" in *Windows Defender Firewall > Advanced settings > Inbound rules*.
