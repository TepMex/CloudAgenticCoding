# minilex-2

Исследование разреженных униполярных семантических признаков русского языка. Проект продолжает minilex-1 и не изменяет его.

Гипотеза: семантическое пространство русского языка можно представить относительно небольшим набором элементарных униполярных признаков, а каждое слово выражается разреженной неотрицательной комбинацией этих признаков. Число признаков может превышать размерность эмбеддингов.

Критерии успеха записаны в `SPEC.md` до получения результатов. Отрицательный результат считается полноценным. Математическая реконструкция, семантическая интерпретируемость и человеческое понимание сообщаются раздельно.

По заранее заданному критерию основная гипотеза поддержана: выбранная конфигурация Sparse Autoencoder размера 512 при 64 активных признаках превосходит случайную геометрию по реконструкции, а бинарные активации сохраняют долю геометрически выраженных слов. Это не означает понятный человеку минимальный язык. Устойчивость признаков между запусками не подтверждена, замена признаков ближайшими реальными словами сильно снижает качество, а многие автоматически семантические признаки опираются на короткие слова. Человеческое понимание остаётся предметом слепого теста.

## Данные

- Частотный словарь лемм Ляшевской и Шарова.
- Предобученные векторы fastText `cc.ru.300`.
- То же разбиение train/test, что в minilex-1: 80/20, стратификация по частотным децилям, seed 42.
- Validation составляет 15% train, стратификация по частотным децилям внутри train, seed 43. Остаток train называется fit.
- Дополнительный повтор использует классический Word2Vec CBOW RusVectores `ruscorpora_upos_cbow_300_20_2019` без символьных признаков.

Все обучаемые преобразования подгоняются только на fit.

## Запуск

```bash
python3 -m pip install -r requirements.txt
mkdir -p data/raw
curl -L -o data/raw/freq_dict_2011.csv https://raw.githubusercontent.com/agricolamz/DS_for_DH/master/data/freq_dict_2011.csv
curl -L -o data/raw/cc.ru.300.vec.gz https://dl.fbaipublicfiles.com/fasttext/vectors-crawl/cc.ru.300.vec.gz
curl -L -o data/raw/ruscorpora_upos_cbow_300_20_2019.model https://rusvectores.org/static/models/rusvectores5/ruscorpora_upos_cbow_300_20_2019.model
curl -L -o data/raw/ruscorpora_upos_cbow_300_20_2019.model.vectors.npy https://rusvectores.org/static/models/rusvectores5/ruscorpora_upos_cbow_300_20_2019.model.vectors.npy
python3 -m experiment.prepare
python3 -m experiment.run --mode pilot
python3 -m experiment.run --mode full
python3 -m experiment.report
```

Расчёт выбирает MPS, если он доступен, иначе CUDA, иначе CPU. Checkpoints пишутся в `results/checkpoints/`.

## Отчёт

```bash
bun run dev
bun run build
```

Сборка копирует `report/` в `dist/`. Опубликованная страница: [tepmex.github.io/CloudAgenticCoding/minilex-2](https://tepmex.github.io/CloudAgenticCoding/minilex-2/).

В отчёте есть «Анатомия слова», «Конструктор понятий», атлас признаков, сравнение разложений и слепой тест угадывания. Результаты теста хранятся в браузере.

Спецификация: `SPEC.md`.
