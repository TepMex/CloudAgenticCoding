# mifit-globalstat

Android yearbook for Mi Fitness **steps**, **calories**, **sleep duration**, and **sleep score**. Signs in with a Xiaomi account (browser Custom Tabs / in-app WebView, same flow as [running-log](../running-log) and [ideal-timing](../ideal-timing)), syncs daily reports, and shows one row of twelve months per year. Years stack from oldest to newest. Under each row is the percent change versus the same month last year. Pick the metric at the top.

**CSV** in the top bar saves that whole yearbook: every month, all four metrics, and the percent beside each value, as plain numbers.

See [SPEC.md](./SPEC.md).

## Requirements

- Android 14 (API 34+)
- Xiaomi account with Mi Fitness daily steps, calories, or sleep

## Build

```bash
cd mifit-globalstat
./gradlew assembleRelease test
```

APK: `app/build/outputs/apk/release/app-release.apk`

## Install

Download `mifit-globalstat.apk` from GitHub Pages and install. Sideload signing matches other monorepo Android apps.

## Note

Unofficial reverse-engineered API — not affiliated with Xiaomi. Endpoints may change without notice. Auth / crypto protocol matches [running-log](../running-log).
