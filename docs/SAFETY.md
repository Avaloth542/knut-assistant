# Safety and privacy

## What goes where

| What | Where it is handled |
|---|---|
| Listening for "Hey Knut" | on the phone, without internet |
| What you say after it | goes encrypted to your computer, and becomes text there. The sound is not kept. |
| That text, and what he needs to answer (your lists, what is on the screen if you ask about it, a photo if you ask for one) | goes to Claude, as in any Claude Code session. [What Anthropic does with it](https://code.claude.com/docs/en/data-usage) depends on your account and its privacy settings. |
| His voice | made on your computer |
| Weather and videos | the weather service [Open-Meteo](https://open-meteo.com) gets your town, YouTube gets what it always gets |
| What he remembers, allowed actions, logs | in `data` in this folder and in `.knut` in your user folder. No statistics and no reports go to the author of this project. |

The phone shows Android's green dot all the time, because the microphone is open for his name. The button with the microphone switches it off. An iPhone shows an orange dot instead, and a Raspberry Pi with a display shows nothing: there you have to know it.

Think of the people around you: tell guests that he is there, and ask flatmates before you put him in a shared room.

## What he may do

He starts careful. Before sending, writing to a calendar, installing or deleting, a card with the details appears on the phone, and **only a tap** allows it, never a voice. For a few harmless kinds, such as events without guests, one tap counts from then on. The page *What Knut may do without asking* (behind the folder on the phone's screen) shows them and takes them back. Things that cannot be undone are asked about each time, with one exception: *Send emails* is such a kind too. If you allow it, he sends later mails you ask for without another card.

He also reads web pages and mails for you. Somebody could hide instructions for him in them. He is told not to follow those, and the cards are the safety net, so read them before you tap.

Anyone in the room can talk to him, and he can say out loud what he knows. Do not put a phone with your mail and calendar where strangers are alone with it.

## Using other apps on the phone

Through Android's accessibility service he can read the screen, tap and type, when you ask him to. This is the most powerful permission of the phone. Banking apps may refuse to start while it is on. You can switch it off in *Settings > Accessibility*; everything else goes on working.

## Access to the computer

Off, unless you put `COMPUTER_ACCESS=true` into `.env` (Windows only). Then he can read and change files, start programs and run commands there **with your own rights**. Risky commands wait for a tap, and passwords, keys and his own settings are blocked. That catches mistakes. It is not a wall that holds against everything. Leave it off on a computer with things that must not get lost, and have a backup in any case.

## The connection

The phone and the computer share a random key, and the phone accepts only your computer's own certificate. The server answers in your home network on port 10443. **Never forward this port in the router** and do not use Knut in a network you share with strangers. Whoever has the `.env` file has the key.

## Costs

Every question uses your Claude plan or your API credit. After 300 questions a day he stops (`MAX_REQUESTS_PER_DAY`).
