# kontur-dnya — Specification

## Purpose

**Контур дня** is a personal Android journal: the first **16 hours after wake-up**, split into **15-minute** slots. Each slot records one main activity (from a dictionary that grows as you type) and zero or more **values** (ценности) defined in settings.

Wake-up time comes from Xiaomi Fitness / Mi Band sleep data, the same unofficial cloud API as [ideal-timing](../ideal-timing).

| Field | Value |
|-------|-------|
| App name | Контур дня |
| Folder | `kontur-dnya` |
| Package | `com.tepmex.konturdnya` |
| Min SDK | 34 (Android 14+) |
| Target / compile SDK | 35 |

## Requirements

1. Sign in with a Xiaomi account the same way as ideal-timing: browser Custom Tabs, in-app WebView, password + SMS fallback. Persist and refresh tokens on device.
2. Sync the latest **wake-up time** from Mi Fitness sleep (`get_aggregated_fitness_data_by_time`, key `sleep`, `segment_details[].wake_up_time`). Choice rule matches ideal-timing: latest `wake_up_time` that is not after now; if every wake is slightly in the future, take the latest anyway.
3. A **day** is the local calendar date of that wake (`ZoneId.systemDefault()` at sync). Re-syncing the same local date updates the wake instant and **keeps** slot text and values. A newer wake date opens a new day.
4. The day grid is **64 slots**: wake + 15 minutes × index `0…63`. The last slot ends at wake + 16 hours. The time column shows the slot **start** in local wall-clock `HH:mm` (slots follow wake, they are not snapped to :00/:15/:30/:45).
5. The text column is the main activity for that slot. Picking or typing a name uses a **searchable combobox** over a dictionary. A new non-empty name is added to the dictionary. Matching is case-insensitive; the stored spelling is kept. Blank text clears the activity.
6. Each slot can be tied to **no values, one value, or several**. The value list is edited in settings (add, rename, delete). Order in settings is the display order. Rename updates every day. Delete removes that value from every day.
7. The screen opens on the **latest synchronized day**. That day is labeled «сегодня» and is the only editable day. Older days are an archive: readable, not editable.
8. A day switcher at the top moves through stored days. Days exist only after a successful sync while the app is used; missed days are not backfilled from history.
9. **Copy** the open day’s journal to the clipboard. In settings, **copy every journal** in one action, or **export** them as one Markdown file.
10. Journals, the dictionary, and values stay on device after sign-out. The next sign-in can sync again.

## Interfaces

### Xiaomi / Mi Fitness (unofficial)

Same protocol as ideal-timing / running-log:

```text
Mi Band → Xiaomi Fitness cloud sleep → kontur-dnya → wake epoch → 64×15 min grid
```

- Login: Xiaomi long-poll (`/longPolling/loginUrl`, SID `miothealth`) → Custom Tabs or WebView → STS exchange. Password + SMS fallback.
- API base (default): `https://ru.hlth.io.mi.com` (region `ru` / `cn`).
- Health API: RC4-encrypted `data` + cookies `cUserId` + `serviceToken`.
- Sleep: `GET /app/v1/data/get_aggregated_fitness_data_by_time` with `relative_uid`, `key=sleep`, `tag=daily_report`, `start_time`, `end_time`, `limit` (last 3 days).

### Day grid

| Concept | Rule |
|---------|------|
| Slot count | 64 |
| Slot start | `wakeEpochSec + index × 900` |
| Slot end | start + 900 seconds |
| Window | `[wake, wake + 16 h]` |
| Clock label | local `HH:mm` of the start |
| Editable day | lexicographic max of stored ISO dates `YYYY-MM-DD` |

### Clipboard and Markdown

One day:

```markdown
# 17 декабря 2026
Пробуждение: 07:07

| Время | Занятие | Ценности |
| --- | --- | --- |
| 07:07 | Завтрак | Здоровье, Семья |
| 07:22 | | |
```

All journals (copy-all and the `.md` export) start with `# Контур дня` and use `##` for each day, **oldest first**. Every slot is included. `|` and newlines inside cells are escaped. Value names follow the current settings order.

Export uses the system document picker (`text/markdown`, suggested name `kontur-dnya.md`).

### Activity dictionary

| Rule | Detail |
|------|--------|
| Normalize | trim, collapse internal whitespace |
| Max length | 80 characters after normalize |
| Identity | case-insensitive; first stored spelling wins |
| Suggestions | empty query: recently used, up to 12; otherwise case-insensitive substring, prefix matches first |
| Lifetime | a name stays in the dictionary after the slot is cleared |

### Values

| Rule | Detail |
|------|--------|
| Normalize | same whitespace rules as activities |
| Max length | 40 characters |
| Uniqueness | case-insensitive |
| Slot link | many-to-many; unknown ids are ignored |

## Data model

### AuthToken (encrypted prefs)

Same fields as ideal-timing: `userId`, `cUserId`, `serviceToken`, `ssecurity`, `passToken`, `deviceId`, `region`, `username`.

### Room (`kontur.db`)

| Table | Key | Fields |
|-------|-----|--------|
| `days` | `localDate` (ISO) | `wakeEpochSec`, `syncedAtEpochSec` |
| `slots` | `(localDate, slotIndex)` | `activity` (may be empty when only values are set) |
| `slot_values` | `(localDate, slotIndex, valueId)` | links a slot to a value |
| `value_defs` | `id` | `name`, `position` |
| `activities` | `name` | `lastUsedAtEpochSec` |

Upserting a day **updates** wake and sync time. It must not delete child rows (SQLite `REPLACE` is a delete). Deleting a value cascades its slot links. Slot text is not a snapshot of a deleted dictionary name: clearing a slot does not remove the dictionary entry, and dictionary entries are not renamed in v1.

Times are stored as wake epoch seconds and formatted with the device zone when drawn or exported.

## UI / UX

1. **Login** — Russian copy. Region `ru` / `cn`. Browser, in-app browser, optional password + SMS.
2. **Journal** — day switcher, wake time, copy / sync / settings. Two columns: time, and the activity (value names on a second line inside that cell). Tap the activity to open a search dialog (pick, add, or clear). Tap the label icon to toggle values. Hour bands every 4 hours after wake (`0–4 ч`, `4–8 ч`, `8–12 ч`, `12–16 ч`).
3. **Archive** — banner «Архив. Этот день нельзя править.» Inputs do nothing.
4. **Empty** — no synced day yet: ask to sync. Sync runs once when a signed-in session starts, and from the sync button.
5. **Settings** — value list (add, rename, delete with confirm), copy all journals, export Markdown, sign out.
6. Visual direction: warm paper, ink rules, green-ink accent. Not the ideal-timing parchment clock and not Material purple.

## Out of scope (v1)

- Live BLE to the band
- Manual wake time
- Editing archive days
- Backfilling days you did not sync
- Renaming or deleting dictionary entries
- Background sync, widgets, reminders
- Play Store (sideload APK via GitHub Pages)
- Several activities in one slot

## Acceptance criteria

1. With a Xiaomi Fitness account that has a recent `wake_up_time`, Sync stores that wake’s local date and shows 64 slots from that instant through wake + 16 h.
2. Re-sync of the same local date keeps activity text and value links; clock labels follow the new wake.
3. A later wake date becomes «сегодня» and is editable; the previous day is visible from the switcher and is not editable.
4. The combobox finds dictionary entries by substring, reuses case-insensitive matches, and adds a new name only when it is non-empty and not already stored.
5. A slot can store no values, one value, or several, drawn in settings order. Rename is visible on old days; delete removes the value everywhere.
6. Copy puts that day’s Markdown on the clipboard. Settings copy all journals (oldest first) or save the same Markdown through the document picker.
7. Unit tests cover the 64-slot window, wake-date edit policy, dictionary resolve/suggest, value-name checks, Markdown (including `|` escaping and value order), and sleep JSON wake extraction.
8. Release APK builds with the monorepo sideload keystore.

## Attribution / risk

Unofficial reverse-engineered Xiaomi Fitness cloud API. Not affiliated with Xiaomi / Zepp / Huami. Protocol reference: [alexgetmancom/miband-bot](https://github.com/alexgetmancom/miband-bot). Xiaomi may change the API without notice.
