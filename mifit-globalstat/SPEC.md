# mifit-globalstat — Specification

## Purpose

**mifit-globalstat** is a personal Android app that downloads daily Mi Fitness / Mi Band aggregates and shows them as a year-by-month table. One row is the twelve months of one year. Under that row, each month shows the percent change versus the same month of the previous year. Years run from oldest to newest.

| Field | Value |
|-------|-------|
| App name | mifit-globalstat |
| Package | `com.tepmex.mifitglobalstat` |
| Min SDK | 34 (Android 14+) |
| Target / compile SDK | 35 |

It uses the same Xiaomi account sign-in as [running-log](../running-log) and [ideal-timing](../ideal-timing).

## Requirements

1. Sign in with a Xiaomi account via **browser Custom Tabs** or **in-app WebView**. Password + SMS remain as fallback.
2. Persist auth tokens on device; reuse them across launches; refresh via `passToken` when possible.
3. Manual **Sync** downloads daily reports for four series, from 1 January twelve years before the current year through today, in 30-day windows:
   - steps (`key=steps`, `value.steps`)
   - calories (`key=calories`, `value.calories`, with `calorie` as a fallback field)
   - sleep duration (`key=sleep`, `value.total_duration` minutes; if that is missing or 0, the sum of `segment_details[].duration`)
   - sleep score (`key=sleep`, `value.sleep_score`)
4. The calendar day is the aggregate item’s `time` in the device time zone, not `value.time`. When several items share a day, the greatest `update_time` wins.
5. Cache the daily rows on device and show them offline. Sync replaces each metric inside the window it just fetched and leaves the other metrics, and days outside the window, unchanged. A recorded `0` steps or calories day counts. A sleep duration or score of `0` does not.
6. The stat screen has a selector at the top: **Шаги**, **Ккал**, **Сон**, **Оценка**. One metric is visible at a time.
7. The table is one row of twelve months per year, years stacked oldest first. Gap years between the first and last year that have data for the selected metric are included. Under every year row, including the first, is a percent row.
8. Aggregates:
   - Steps: sum of daily steps in the calendar month.
   - Calories: sum of daily calories in the calendar month.
   - Sleep: mean hours per night that has a positive duration (`minutes / 60`).
   - Score: mean of positive sleep scores.
   A month with no qualifying days is blank (`—`).
9. The percent under a month is `(this − same month last year) / same month last year`, rounded half away from zero to a whole percent, with a `+` when positive. It is `—` when either month has no aggregate or last year’s aggregate is 0. The first year is entirely `—`.
10. Positive percents are green, negative percents are red, zero and blank stay neutral.
11. Sign out clears the token and the local daily cache.
12. **CSV** exports the whole yearbook, whichever metric chip is selected. The system save dialog suggests `mifit-globalstat.csv`. Cancelling it writes nothing. The file is UTF-8 with LF line endings: one row per calendar month from the earliest year that has any metric through the latest, including gap years and months with no aggregate. Columns are `year`, `month`, then a value and a `*_yoy_percent` for steps, calories, sleep hours, and sleep score. Values are the same aggregates as the grid, written as plain numbers (`150`, `7.5`, `0`), not the compact on-screen form (`12.4k`, one decimal hour, rounded score). A missing aggregate or percent is an empty cell. The percent is the same integer as on screen, without a `%` sign. After a successful save the status line says «CSV сохранён».
13. Release builds sign with the shared sideload keystore. GitHub Pages publishes `/mifit-globalstat/mifit-globalstat.apk`.

## Interfaces

### Xiaomi account / Mi Fitness cloud (unofficial)

```text
Mi Band → Xiaomi Fitness daily reports → mifit-globalstat → local cache → year rows
```

- Login matches running-log: long-poll session (`/longPolling/loginUrl`, SID `miothealth`) → Custom Tabs or WebView → STS exchange. Password and SMS remain available.
- API base (default): `https://ru.hlth.io.mi.com` (region `ru` / `cn`).
- Health API: RC4-encrypted `data` + signature; cookies `cUserId` + `serviceToken`.
- Daily reports: `GET /app/v1/data/get_aggregated_fitness_data_by_time` with `relative_uid`, `key` (`steps` | `calories` | `sleep`), `tag=daily_report`, `start_time`, `end_time`, `limit` equal to the number of days in the 30-day window.

### Month math

| Concept | Rule |
|---------|------|
| Steps / calories | Sum of non-null daily values in that calendar month |
| Sleep hours | Mean of `sleepMinutes > 0`, divided by 60 |
| Sleep score | Mean of `sleepScore > 0` |
| YoY percent | `round((current − previous) / previous × 100)` or blank |
| Year order | Ascending, from the earliest year with a value for the selected metric through the latest, inclusive |
| Display | Steps and calories as `8432`, `12.4k`, `284k`. Sleep as `7.5` hours. Score as a rounded integer. Percent as `+12%`, `-3%`, `0%`, or `—` |
| CSV | Same aggregates and percents, all four metrics, plain numbers. See requirement 12 |

## Data model

### AuthToken (encrypted prefs)

Same fields as running-log: `userId`, `cUserId`, `serviceToken`, `ssecurity`, `passToken`, `deviceId`, `region`, `username`.

### Daily cache (app file `daily_samples.json`)

| Field | Type | Notes |
|-------|------|-------|
| date | ISO local date | one row per day |
| steps | number, optional | |
| calories | number, optional | |
| sleepMinutes | int, optional | positive nights only |
| sleepScore | int, optional | positive scores only |

## UI / UX

1. **Login** — region; Sign in with browser / in-app browser; optional password + SMS (same flow as running-log).
2. **Stats** — metric chips on top; short line naming the aggregate; a horizontally scrollable grid. The month header (`янв` … `дек`) stays at the top while the years scroll. The year label stays at the left while the months scroll. Each year is a value row with a percent row directly under it.
3. Empty state asks for a sync. While syncing, the status line shows the `yyyy-MM` window in progress. The first sync walks twelve years and can take several minutes; each finished window is saved.
4. **CSV** — a text action in the top bar once any day is cached. It opens the system save dialog (`text/csv`, suggested name `mifit-globalstat.csv`) and then shows «CSV сохранён» or an error. It does not depend on the selected chip. An empty cache hides the action.

Visual direction: ink-navy ledger on warm paper, amber selected chip. Not the running-log forest green, not the ideal-timing parchment clock, and not Material purple defaults.

## Out of scope (v1)

- Live BLE to the band
- Heart rate, SpO₂, weight, or workout journals
- Background scheduled sync
- Editing the daily cache, or exporting those raw rows (the CSV is the monthly statistics, not `daily_samples.json`)
- Multi-account / family relative browsing
- Comparing a partial current month with only the elapsed days of last year (the open month’s sum is whatever has been recorded so far, against the full same month last year)
- Play Store distribution (sideload APK via GitHub Pages)

## Acceptance criteria

1. With a valid Xiaomi Fitness account, Sync stores daily steps, calories, sleep duration, and sleep score and the grid shows them.
2. Years are ascending. Each year is one row of twelve months, with a percent row underneath.
3. Steps and calories are monthly sums. Sleep duration and score are monthly means. Percents match the formula above.
4. Switching the chip at the top changes which metric the rows show, without another sync.
5. Unit tests cover month aggregation, year order, gap years, YoY rounding (including a zero previous month), compact formatting, JSON parsing for steps / calories / sleep (including segment fallback and newer `update_time`), cache merge, the twelve-year sync window, the Mi crypto round-trip, and the CSV (all four metrics, a gap year, a zero month, blank percents, and plain numbers rather than the compact display).
6. With cached days, CSV writes every month of every metric. With an empty cache the action is hidden.
7. `./gradlew test assembleRelease` succeeds and the APK verifies with `android/verify-apk-sideload-cert.sh`.

## Attribution / risk

Unofficial reverse-engineered Xiaomi Fitness cloud API. Not affiliated with Xiaomi / Zepp / Huami. Protocol reference: [alexgetmancom/miband-bot](https://github.com/alexgetmancom/miband-bot). Xiaomi may change the API without notice.
