# Kris for Android

Say or type a task in your own language. Then choose:

- **Do it**: Kris opens the app, taps and types for you. The feather shows where it is working, a bar says what it is
  doing, and Stop is always there. It tells you aloud when it is done.
- **Show me how**: Kris highlights the next thing to tap and says it aloud. You do every tap yourself.

**Status:** early preview. Tried on one phone, a Moto G32 with Android 13. Other phones and versions are untested.

| Tried on that phone | Result |
|---|---|
| Camera: open it and take one photo | worked each time, spoken in Hindi and typed in English |
| Clock: start a timer (Tamil), delete it after approval (Gujarati) | worked |
| Calculator: 18 × 24, asked in Hindi | worked |
| Torch on and off through quick settings, after approval | worked |
| Settings: search for a word | worked |
| Slack: open your own messages | worked; sending a message was not tried |
| A payment app (PhonePe, Google Pay) | refused |
| Show me how: start the stopwatch (Bengali) | worked |

It can still pick a wrong step or mishear a name, so watch it work. It stops after 25 steps, or when it is stuck.

## Build and install

Needs a JDK 17 and the Android SDK (platform 35, build-tools 35.0.0) in `ANDROID_HOME`.

```
python android/build.py test           # logic tests, add --live to include Sarvam
python android/build.py                # android/build/kris.apk
adb install -r android/build/kris.apk
```

Then open Kris, read and accept what it reads and does, paste your Sarvam key, and turn Kris on under Settings,
Accessibility. On Android 13 and newer, a side-loaded app may first need App info, the three dots, **Allow restricted settings**.

## Privacy and safety

- The words on the screen are read only while a task you started is running, and go to Sarvam with your key. That
  includes whatever the app shows, such as names in a chat or a call list, so open private apps with that in mind.
  No screenshot is taken.
- Passwords, OTPs, PINs and card numbers are blanked where Kris can recognise them. It cannot recognise every secret
  written in ordinary text.
- Banking, payment, trading and password apps are neither opened nor read, and neither are such pages in a browser.
- Kris asks before it sends, posts, buys, calls, deletes, installs or changes a setting. No answer in a minute means no.
- The key is encrypted with the phone's keystore. Backups are off.

## Why it is not on Google Play

Play's [Accessibility API policy](https://support.google.com/googleplay/android-developer/answer/10964491) (read 2026-12-26)
bans apps that use the API to "autonomously initiate, plan, and execute actions or decisions", which is what Do it
does. So this is a direct download.

The APK is signed with a debug key made on your computer. A public release needs your own signing key.
