# OCEAN phone app (Android remote)

Control the laptop and OCEAN from your phone: talk to OCEAN, see and touch the laptop screen live, volume /
brightness / media keys, drag files from the phone to the laptop, the Gallery of things OCEAN made, and more.

## Install

- **Easiest:** download `OCEAN-remote.apk` from the [latest release](../../../releases/latest) on your phone and
  open it (allow "install unknown apps" for your browser once).
- **Build it yourself:** see [Build](#build-the-apk) below.

## Pair the phone (once)

1. Phone and laptop on the **same Wi-Fi**.
2. Say to OCEAN: *"phone se laptop chalana hai"* (or *"remote control on"*). She shows a **link + 6-digit PIN**.
3. Open the app → enter the link and PIN → done. Your fingerprint unlocks the app afterwards.

Pairing only works on the local network. Wrong PINs lock pairing for a while.
Remove a phone: *"purana phone hatao"* / `remote_devices(remove)`.

## Use it from anywhere (outside your Wi-Fi)

1. Download **cloudflared** for Windows (https://github.com/cloudflare/cloudflared/releases) and save it as
   `%USERPROFILE%\.ocean\bin\cloudflared.exe`.
2. Restart OCEAN. She opens a free Cloudflare quick tunnel and posts the current address to a **secret, random
   ntfy.sh topic** (your "OCEAN code"). The app reads the newest address from that topic, so it always finds the
   laptop — no port forwarding, no account.
3. Already paired phones keep working over the internet; new phones must pair on Wi-Fi first.

## Build the APK

Needs the Android SDK (build-tools + platform `android-36`), JDK 17+, Python and Git Bash. No Gradle.

```bash
cd phone-app
bash build_apk.sh 1 1.0      # versionCode versionName
```

The first build creates **your own signing key** (`ocean.keystore` + `keystore.txt`, git-ignored). Keep them —
Android only installs updates signed with the same key.
