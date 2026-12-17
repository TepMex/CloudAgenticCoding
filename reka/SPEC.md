# РЕКА — Specification

## Purpose

**РЕКА** is a personal Android planner built from the «Течения» HTML prototype. Values sit on one side of a map, directions of activity on the other, and the streams between them show how the two are tied together. Each activity card keeps the smallest next step and a note about where the work stopped. The week holds colored TODO and DONE lists. The retrospective lays the week's intentions next to what actually happened.

The UI is Russian. The board stays on the device.

| Field | Value |
| ----- | ------ |
| App name | РЕКА |
| Package | `com.tepmex.reka` |
| Min / target / compile SDK | 36 |
| UI | Jetpack Compose, Material 3, fixed river palette |

## Requirements

1. The first launch opens an example board: six values, seven directions, sixteen activities, and seven journal rows for the current week. The example can be edited. **Начать свой журнал** deletes every TODO and DONE row, including rows added on top of the example, and keeps the map, the values, and the minimal actions. The example flag turns off.
2. **Карта** shows values on the left and directions on the right. A filled stream connects a value to a direction when at least one activity of that direction lists the value. The stream's thickness is the share of that card's links: a value with two directions splits its height in half, and a direction with three values splits its height in three ways. Thickness does not measure time or importance. Tapping a card selects it, draws its streams stronger, and opens the detail: kind, name, linked values when a direction is selected, and the minimal actions. A long press on a value or a direction opens its editor and selects that card; the pencil in the detail does the same. **Все связи** shows the whole map. **За неделю** keeps only activities that have a DONE row in the selected week, fades cards with no remaining link, and shows how many DONE rows there are, how many of them were unplanned, and how many have no value.
3. A value has a name and an icon. A direction has a name, an icon, and one of eight colors. A new value uses the spark icon. A new direction uses the book icon and the first color no other direction is using. The last value and the last direction cannot be deleted. A value or direction that still has activities cannot be deleted; the editor says so. Deleting a value or a direction shifts the later indexes the way the prototype does.
4. **Активности** lists every direction and the cards under it. A card has a name, a direction, one or more values or none, a minimal next action, and **Где остановился**. The next action is required. From a card, **+** opens a TODO row and the check opens a DONE row, both starting from that next action.
5. **Неделя** shows TODO and DONE for the Monday-based week on screen. The range control moves by seven days and a tap on the range returns to the week that contains today. Rows are grouped by direction, in the order the rows appear. A direction filter can keep one direction or the rows with no direction. A TODO row has an emoji, a check, and a star. A star marks a main task. At most seven main tasks share one plan week, counting tasks that are already done. An eighth star is refused. Checking a TODO row on the current week puts today into DONE. Checking one on another week asks for the done date. Clearing the check removes the DONE date and keeps the plan. DONE rows show the done date, the activity name, and either **Из плана** or **Вне плана**. DONE can be filtered to all rows, unplanned rows, or rows that have a plan week. Under the lists, **Что появилось вне плана** counts those DONE rows by direction.
6. **Ретроспектива** uses the same week. It separates intentions (rows whose plan week is this week) into coincided, not done, and done in another week. It separates facts (rows whose done date falls in this week) into this week's plan, another week's plan, and unplanned. It marks which values appear in the intentions, in the facts, in both, or in neither, and it counts intentions and facts for every direction.
7. A journal row has text, an optional emoji, an activity or none, a plan week, a done date, or both. A plan date is stored as the Monday of that date. A row needs a plan week or a done date. The done date cannot be after today. Deleting an activity keeps its journal rows and clears their activity. Deleting a row removes it from TODO and DONE together when it was in both.
8. **Данные и настройки** exports the board as JSON in the prototype shape (`v`, `s`, `a`, `r`, `demo`) and imports a file of that shape. Import replaces the board after confirmation. A file with more than seven main tasks on one plan week is refused and names that week. A file that is not this shape is refused. There is no account and no sync.
9. **Очистить журнал** deletes every journal row and leaves the map. It asks first. On the example board the same action is **Начать свой журнал** and it also leaves example mode.
10. Release and debug builds sign with the shared sideload keystore when it is present. GitHub Pages publishes `/reka/reka.apk`.

## Interfaces

- Launcher activity `com.tepmex.reka.MainActivity` (`singleTop`).
- No network permission, account, widget, or reminder.
- Storage: one JSON document `reka-board.json` in the app files directory. The file is the board. A document that cannot be read is moved to `reka-board.bad.json` and replaced with the example.
- Clock: `ZoneId.systemDefault()` and `LocalDate`. A plan week is the Monday of its date, stored as an ISO date. The screen week is remembered across rotation and process death.
- Export and import use the system document picker. The suggested file name is `reka-YYYY-MM-DD.json`.

JSON object:

| Key | Meaning |
| --- | ------- |
| `v` | Values. `n` name, `k` icon key |
| `s` | Directions. `n` name, `k` icon key, `c` color 0–7 |
| `a` | Activities. `s` direction index, `n` name, `t` minimal action, `resume` note, `v` value indexes |
| `r` | Journal. `t` text, `a` activity index or `-1`, `p` plan Monday or `""`, `d` done date or `""`, `main` only when `p` is set, `emoji` |
| `demo` | Example board |

## Data model

`Board`: `values`, `directions`, `activities`, `entries`, `demo`.

`Value`: `name`, `icon`. Its color is its index among the eight tones.

`Direction`: `name`, `icon`, `color`.

`Activity`: `name`, `direction`, `nextAction`, `resume`, `values`.

`Entry`: `text`, `activity`, `planWeek`, `doneOn`, `main`, `emoji`.

Color tones, in order: teal `#267663`, blue `#436BB0`, clay `#AA5943`, gold `#996514`, violet `#8154A1`, green `#527D35`, water `#397B90`, plum `#966089`. A row with no direction uses `#62706A`.

Suggested emoji: 📖 🧠 🇨🇳 💻 🛠️ 📩 📞 🏡 📄 💰 🏊 🐕 🎮 🎧 ❤️ ☕ 🌿 🎯. Any other emoji can be typed.

## UI / UX

- Bottom navigation: **Карта**, **Активности**, **Неделя**, **Ретро**. **Карта** is selected on a fresh process. Labels wrap on syllable boundaries, not through the middle of a word.
- Value and direction names, and the activity line under a direction, wrap on syllable boundaries. A narrow column does not cut a word through the middle. The two column headers stay the same height, so the first cards line up.
- The top bar carries the river mark, **РЕКА**, **Запись** (a DONE row with no activity), and settings. While the example is loaded, **Пример** opens settings.
- Map detail and the activity list share the card actions: edit, add to TODO, add to DONE.
- Long press a value or a direction on the map to edit it. A tap still only selects the card.
- Forms scroll, grow with the system font, and stay above the keyboard. Save stays inactive while a required name or action is blank, or while a main-task checkbox would pass seven for that plan week.
- Delete asks for a second press, **Точно удалить?**.
- Light and dark themes use the river green `#176650` as the primary color. Value and direction colors stay the eight fixed tones, so a stream remains readable in both themes. Text uses scalable Material styles. Rows are at least 48dp.
- Edge-to-edge. On a wide window the map sits beside its detail, and TODO sits beside DONE.

## Out of scope

- Accounts, sync, widgets, notifications, and reminders.
- Dragging cards to reorder them, and picking a different icon inside the editor.
- Treating stream width as time, effort, or importance.
- More than seven main tasks on one plan week.
- Editing a journal row from the retrospective. The row opens from the week lists.

## Acceptance criteria

1. A fresh install shows the example map, the sixteen activities, and the current week's TODO and DONE rows. Two of those TODO rows are main tasks.
2. Selecting a value or a direction highlights only its streams and lists its minimal actions. **За неделю** hides activities that have no DONE row in that week and fades a card left with no stream.
3. An activity saves a next action and **Где остановился**. **+** creates a TODO row with that action. The check creates a DONE row.
4. The week screen groups rows by direction color. A star stops at seven main tasks for the plan week, including tasks already done. An unplanned DONE row is labeled **Вне плана** and counted in the panel under the lists.
5. The retrospective for that week lists intentions that coincided with the week, intentions still open, facts from the plan, and unplanned facts, then the values and directions on each side.
6. Exported JSON imports back into the same board. A file with eight main tasks on one week is refused. **Начать свой журнал** clears the rows and keeps the values, directions, and activities.
7. `./gradlew test` passes the week, stream, cap, retrospective, JSON, and syllable-break tests. The release APK is signed with the shared sideload certificate.
8. A long press on a value opens «Изменить ценность». A long press on a direction opens «Изменить направление». The card stays selected.
