# КПТ — Specification

## Purpose

**КПТ** is a personal Android thought diary. It captures one cognitive-behavioral chain at a time, in the ABCDEF order, with the same quick-capture shape as INBOX: one field, one large center button, and the record kept on the device.

The chrome is Russian. Each step shows its English name larger and its Russian description smaller. The layout is built for the largest system font: text uses scalable styles, controls grow with their labels, and the step heading scrolls instead of pushing the field off the screen.

| Field | Value |
|-------|-------|
| App name | КПТ |
| Package | `com.tepmex.kpt` |
| Min / target / compile SDK | 36 (Android 16) |
| UI | Jetpack Compose, Material 3, dynamic color |

## Requirements

1. Open on the capture screen for step A. The heading is `A — Activating event` in a large style, with `Ситуация, возникновение желания` directly under it in a smaller style. B–F use the same pair of styles.
2. The six steps, in order, are:
   - A — Activating event / Ситуация, возникновение желания
   - B — Beliefs / Автоматические мысли и убеждения
   - C — Consequences / Эмоциональная и поведенческая реакция
   - D — Disputation / Критическая проверка убеждения
   - E — Effective new belief / Альтернативное рациональное убеждение
   - F — Follow-up / Фактический результат и последующая оценка решения
3. Bottom menu order, left to right: recorded chains, back, center action, forward, settings. The center control is always larger than the other four. Capture is the default screen.
4. On the capture screen the center control saves the current step. It is inactive while that step is blank or whitespace. Saving A–E trims the text, stores it in the draft, clears the field into the next step, and opens that step. Saving F trims it and, when every step has text, stores the whole chain and starts a new draft at A.
5. The back arrow is inactive on A. It becomes active once a later step is open. It returns to the previous step and shows the text already stored there, which can be edited. The forward arrow is active only to return to a step that has already been opened. Neither arrow skips a step that has not been opened, and neither commits the chain.
6. A step indicator shows A–F. Opened steps can be tapped to jump there. Steps that are not open yet are inactive. Leaving a step with the arrows, the indicator, or the center control keeps what was typed.
7. On the chains screen and on settings, the center control opens capture without clearing the draft. Back and forward are inactive. The draft survives those screens, rotation, and process death. Settings can discard the draft after confirmation.
8. A finished chain appears in **Записи**, newest first. The card shows the time, then each step with the English name, the smaller Russian description, and the saved text. **Скопировать** copies the whole chain as plain text. **Удалить** removes that chain after confirmation.
9. If F is saved while an earlier step was cleared, the chain is not stored. The draft moves to the first empty step and a notice names that letter.
10. **Настройки** has toggles for save haptic and keyboard on open, the draft reset, the chain count, clear-all with confirmation, and the version name. Haptic and keyboard default to on. Save haptic uses `HapticFeedbackConstants.CONFIRM` on a successful step save and on a committed chain.
11. Blank or whitespace-only text does not advance the step and does not create a chain. System back on A leaves the app. System back on a later step does what the back arrow does. System back from chains or settings returns to capture.
12. Release and debug builds sign with the shared sideload keystore when it is present. GitHub Pages publishes `/kpt/kpt.apk`.

## Interfaces

- Launcher activity `com.tepmex.kpt.MainActivity` (`singleTop`).
- No share intent, notifications, or alarms.
- Storage: Room database `kpt.db`, table `chains`. Preferences file `kpt_settings`.
- Draft keys in the activity saved state: `kpt_index`, `kpt_reached`, `kpt_epoch`, `kpt_slot_0` … `kpt_slot_5`.
- Copied text, UTF-8 plain text:

```
КПТ
<localized date and time>

A — Activating event
Ситуация, возникновение желания
<text>

B — Beliefs
Автоматические мысли и убеждения
<text>
```

The same block repeats through F. Each step's text is trimmed. Internal line breaks are kept.

## Data model

`Chain`:

| Field | Meaning |
|-------|---------|
| `id` | Stable id |
| `createdAtMillis` | When F was saved |
| `a` … `f` | Trimmed text of that step |

One in-progress `Draft` is not a row. It holds six slots, the current index, the furthest opened index, and an epoch that refreshes the field when the step changes. A row is inserted only for a complete chain. Sort: `createdAtMillis` descending, then `id` descending.

## UI / UX

- Capture fills the space above the menu. The field uses `bodyLarge`. The English step name uses `headlineSmall`. The Russian description uses `bodyMedium`.
- The step heading and the A–F indicator scroll inside a capped block when the font scale makes them tall, so the field and the menu stay on screen.
- Bottom menu is icon-only with TalkBack labels. Side targets are at least 56dp; the center circle is 72dp. The bar grows with insets instead of clipping.
- The center icon is a paper plane while saving A–E, a check while finishing F, and a sheet on any other screen.
- Chains and settings have titles. Capture has no screen title; the step heading is the title.
- Edge-to-edge. The menu stays above the navigation bar and the IME.
- Tab changes have no enter or exit animation.
- Dynamic color follows the system theme. Autofill is suppressed on the activity so it does not cover the field.
- Keyboard opens on the capture screen when that toggle is on.

## Out of scope

- Editing a saved chain, search, folders, reminders, widgets, cloud sync, a share-sheet intake, skipping an unopened step, more than one draft, and any API below 36.

## Acceptance criteria

1. Saving non-blank A stores that text, opens B with an empty field, and activates back. Blank or whitespace A does not advance.
2. Back shows A's saved text. Forward from A returns to B and is inactive on a step that has not been opened.
3. Saving F with all six steps filled inserts one chain, newest-first, and the capture screen is a new empty A. The chain is not inserted when an earlier step is empty; the draft lands on that step.
4. The chains card shows all six English names, the smaller Russian descriptions, and the saved text. Copy produces the plain-text format above. Delete removes that chain only.
5. The center control saves only on capture. From chains and settings it opens capture and leaves the draft as it was.
6. At a large font scale the five menu controls stay visible above the keyboard, and the step description remains reachable by scrolling its block.
7. `./gradlew test` passes and `./gradlew assembleRelease` produces a sideload-signed APK.
