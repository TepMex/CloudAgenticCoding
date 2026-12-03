# КПТ

Android diary for one cognitive-behavioral chain at a time. Capture follows A–F: situation, belief, reaction, disputation, a new belief, and the follow-up. The chrome is Russian. Each step shows the English name larger and the Russian description smaller.

## Features

- Capture opens on A: type, save, the next letter is ready
- Back and forward revisit steps that are already open
- A finished chain is stored on the device and listed newest first
- Copy or delete each chain
- Settings for haptic feedback, the keyboard, the draft, and clearing the diary

## Requirements

- Android 16 (API 36)

## Build

```bash
cd kpt
./gradlew assembleRelease
```

APK: `app/build/outputs/apk/release/app-release.apk`

Release builds use the committed sideload keystore (`sideload.keystore` + `sideload-signing.properties`) so CI and local builds share one signing key with the other monorepo Android apps. Optional override: `kpt.signing*` in `local.properties`.

## Install / update

1. Download the latest `kpt.apk` from GitHub Pages and install it over the existing app.
2. If Android refuses the install (older build signed with a different key), uninstall once, reinstall, then later updates stay in place.

## Deployment

On push to `master`, `.github/workflows/deploy.yml` builds the release APK, verifies sideload signing, and publishes it on GitHub Pages at `/<repository>/kpt/kpt.apk`.

## Tech stack

- Kotlin, Jetpack Compose, Material 3 dynamic color
- Room, Navigation Compose
