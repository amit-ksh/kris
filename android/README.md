# Kris for Android: Show me mode

Say or type what you want to do. Kris reads the screen of the app you are in, highlights the next thing to tap
and says it aloud in your language. **You do every tap and keystroke.** The app has no code that can.

**Status:** builds, and its logic is tested on a computer against the real Sarvam API. **It has not been run on a phone.**

## Build and install

Needs a JDK 17 and the Android SDK (platform 35, build-tools 35.0.0) in `ANDROID_HOME`.

```
python android/build.py test      # logic tests
python android/build.py           # android/build/kris.apk
adb install android/build/kris.apk
```

Then open Kris, read and accept what it reads, paste your Sarvam key, and turn Kris on under Settings, Accessibility.
On Android 13 and newer, a side-loaded app may first need App info, the three dots, **Allow restricted settings**.

## Privacy and safety

- Screen text is read only while a task you started is running, and goes to Sarvam with your key.
- Password boxes and password, OTP, PIN and card fields are sent as hidden. Banking and payment apps are not read.
- The key is encrypted with the phone's keystore. Backups are off.

## Why it is not on Google Play

Play's [Accessibility API policy](https://support.google.com/googleplay/android-developer/answer/10964491) (read 2026-12-26):

- bans apps that use the API to "autonomously initiate, plan, and execute actions or decisions";
- says assistants are not accessibility tools, so `isAccessibilityTool` stays false;
- requires an in-app disclosure with consent (built), a store listing note and a Play Console declaration with a video.

Kris never performs actions, but an AI does choose the next instruction, and the policy does not say whether that
counts. So this is a direct download. Ask Play policy support before submitting it.

The APK is signed with a debug key made on your computer. A public release needs your own signing key.
