# Knut on an iPhone

The iPhone app shows the same screen and talks to the same server. It is not in the App Store. Apple lets you put an app like this on **your own** iPhone if it is signed with **your own** Apple account. That takes a few more steps than on Android.

For Claude: never ask for the Apple password or type it in. The person does everything that has to do with their Apple account.

## What you need

- an iPhone with **iOS 17 or newer**
- Knut's server on a computer ([INSTALL.md](INSTALL.md), steps 1 to 3) or on a [Raspberry Pi](RASPBERRY_PI.md)
- an Apple account. With a free one the app runs for **7 days** and then has to be put on again; with the paid developer programme for a year

## With a Mac

1. Install Xcode from the App Store and [Homebrew](https://brew.sh). Then in this folder:

   ```bash
   brew install xcodegen
   sh ios/prepare.sh
   open ios/Desk.xcodeproj
   ```
2. In Xcode: *Settings > Accounts*, add your Apple account. In the project choose the target *Desk*, *Signing & Capabilities*, your team, and change the *Bundle Identifier* to something of your own, such as `com.yourname.knut`.
3. Connect the iPhone and unlock it. Switch on *Settings > Privacy & Security > Developer Mode* on it; it restarts.
4. Choose the iPhone at the top in Xcode and press the play button. With a free account also allow yourself once on the iPhone: *Settings > General > VPN & Device Management*.

## Without a Mac

Every [release](https://github.com/Avaloth542/knut-assistant/releases) contains `Knut-unsigned.ipa`. It does not run as it is: a program such as [AltStore](https://altstore.io) signs it with your own Apple account and puts it on the iPhone. These programs are not from Apple and not from this project, and they want your Apple account, so decide for yourself whether you trust them. An extra Apple account is a good idea. Keep away from services that offer to sign with somebody else's certificate.

## Connect it

On the computer `.venv\Scripts\python.exe tools\pair_phone.py`, on a Raspberry Pi `knut pair`. Scan the code in the app, or paste the link. For the picture of the code: `pip install segno` in the same environment. **The code holds the key to your Knut**: show it to nobody and do not send it anywhere.

If you miss the question or tapped *Don't allow*: *Settings > Privacy & Security > Local Network > Knut* has to be on.

## What is different from Android

Apple does not allow apps to read or use other apps, see their notifications, come to the front by themselves or change the iPhone's volume. So Knut can open an app there, but do nothing in it, and you come back by hand. He listens for his name while the app is open; leave it open, on the charger. Everything else works the same way.
