# Тайлы местности

Клиентский интерфейс в духе SAS.Planet: точка + масштаб → небольшой квадрат тайлов. Подложка для просмотра и слой сохранения выбираются отдельно. Сохраняются только слои, чьи правила допускают умеренную загрузку и локальный кэш.

При открытии страница никуда не ходит. Подложку включает кнопка «Показать карту»: OpenStreetMap или Esri World Imagery. Тайлы слоя сохранения грузятся отдельной кнопкой. Сохранять можно Esri World Imagery, NASA GIBS и USGS National Map. Сохранить OSM, Google, Bing или Яндекс нельзя.

Экспорт ZIP кладёт исходные тайлы в раскладки SAS.Planet и XYZ, а каждый тайл и склейку — в GeoTIFF EPSG:3857. Рядом автоматически пишутся файлы привязки `.tfw` и `.prj`.

## ArcGIS MapServer

Приложение умеет читать кешированные сервисы ArcGIS REST MapServer в Web Mercator через `{baseUrl}/tile/{z}/{y}/{x}`. Координаты внутри приложения всегда `z, x, y`; в URL ArcGIS порядок `z/y/x`. Расширение `.jpg` или `.png` к URL не добавляется.

Публичный ArcGIS-источник просмотра и сохранения — Esri World Imagery:

`https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer`

USGS Imagery и USGS Topo используют тот же протокол и тоже остаются слоями сохранения.

Метаданные `{baseUrl}?f=json` загружаются только по явному действию пользователя и затем переиспользуются. Проверяются проекция (3857 / 102100 / 102113), тайлы 256×256, начало координат и разрешения LOD. Наличие Export Map, `exportTilesAllowed` или открытого URL само по себе не разрешает архивировать тайлы.

### Как добавить свой ArcGIS-сервис

1. Убедитесь, что сервис кешированный, в Web Mercator и отдаёт тайлы 256×256 по схеме XYZ.
2. Задайте права источника явно: просмотр, постоянный кэш, сохранение области, экспорт.
3. Добавьте запись через `createArcGisSource()` в `src/lib/sources.ts`.

```ts
createArcGisSource({
  id: "usgs-imagery",
  title: "USGS Imagery",
  shortTitle: "USGS фото",
  attribution: "USDA, USGS The National Map: Orthoimagery",
  attributionUrl: "https://www.usgs.gov/programs/national-geospatial-program/national-map",
  host: "basemap.nationalmap.gov",
  baseUrl: "https://basemap.nationalmap.gov/arcgis/rest/services/USGSImageryOnly/MapServer",
  minZoom: 1,
  maxZoom: 16,
  ext: "jpg",
  cacheName: "USGS_Imagery",
  capabilities: { preview: false, persistentCache: true, saveArea: true, exportFiles: true },
  coverage: "us",
  minIntervalMs: 320,
  dailyBudget: 120,
  fallbackTtlMs: 24 * 60 * 60 * 1000,
  note: "Ортофото США. Сохранение разрешено конфигурацией источника.",
})
```

Не включайте сохранение только потому, что MapServer открывается без ключа.

Локальные сетевые лимиты приложения (очередь, пауза, суточный бюджет) — консервативные настройки клиента, а не официальные квоты поставщиков. Для Esri World Imagery сейчас: один запрос на хост, 280 мс между запросами, 500 сетевых тайлов в сутки. Сохранённый квадрат Esri экспортируется в ZIP вместе с GeoTIFF, `.tfw` и `.prj`.

## Запуск

```bash
bun install
bun dev
```

Откройте `http://127.0.0.1:4188`.

Сборка для GitHub Pages:

```bash
bun run build
```

Проверка логики:

```bash
bun test
```

Спецификация: `SPEC.md`.
