# kontur-dnya

Android-журнал **Контур дня**: первые 16 часов после пробуждения, разбитые по 15 минут. Время пробуждения синхронизируется из Xiaomi Fitness / Mi Band (тот же неофициальный облачный API, что в [ideal-timing](../ideal-timing)). В каждой ячейке — одно занятие из постепенно наполняемого справочника и ценности из настроек. Правится только последний синхронизированный день, более ранние открываются как архив. День копируется в буфер; в настройках — все журналы сразу или один Markdown-файл.

См. [SPEC.md](./SPEC.md).

## Requirements

- Android 14 (API 34+)
- Аккаунт Xiaomi с данными сна / пробуждения в Mi Fitness

## Build

```bash
cd kontur-dnya
./gradlew assembleRelease test
```

APK: `app/build/outputs/apk/release/app-release.apk`

## Install

Скачайте `kontur-dnya.apk` со страницы GitHub Pages и установите. Подпись sideload общая с остальными Android-приложениями монорепозитория.

## Note

Неофициальный API, приложение не связано с Xiaomi. Протокол входа и шифрования совпадает с [ideal-timing](../ideal-timing).
