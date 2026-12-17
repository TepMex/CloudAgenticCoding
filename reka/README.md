# РЕКА

Android planner for a personal map of values. Values and directions are joined by streams. Each activity keeps the smallest next step and a note about where it stopped. The week is a colored TODO and DONE list, with up to seven starred tasks. The retrospective lays that week's intentions next to what was actually done.

The first launch opens an example. **Начать свой журнал** clears the sample rows and keeps the map.

## Features

- Map of values and directions, with streams sized by how the links share each card
- Long press a value or a direction on the map to edit it
- Activity cards: minimal next action and **Где остановился**
- Week lists with emoji, a seven-task star cap, and unplanned DONE rows
- Retrospective of intentions against the week's facts
- JSON export and import in the same shape as the «Течения» prototype

## Requirements

- Android 16 (API 36)

## Build

```bash
cd reka
./gradlew assembleRelease
```

APK: `app/build/outputs/apk/release/app-release.apk`

Release builds use the committed sideload keystore (`sideload.keystore` + `sideload-signing.properties`) so CI and local builds share one signing key with the other monorepo Android apps. Optional override: `reka.signing*` in `local.properties`.

## Install / update

1. Download the latest `reka.apk` from GitHub Pages and install it over the existing app.
2. If Android refuses the install (older build signed with a different key), uninstall once, reinstall, then later updates stay in place.

## Deployment

On push to `master`, `.github/workflows/deploy.yml` builds the release APK, verifies sideload signing, and publishes it on GitHub Pages at `/<repository>/reka/reka.apk`.

## Tech stack

- Kotlin, Jetpack Compose, Material 3
- One local JSON document
