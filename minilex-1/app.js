const METHOD_RU = {
  pca_axes: "PCA, полюса и середины",
  ica_axes: "ICA, полюса и середины",
  kmeans: "K-Means",
  archetypal: "Archetypal Analysis",
  dictlearn: "Dictionary Learning",
  random: "Случайный выбор",
  frequency: "Частотный выбор",
};

const TABS = [
  ["overview", "Вывод"],
  ["method", "Методика"],
  ["axes", "Оси"],
  ["bases", "Базовые слова"],
  ["compare", "Сравнение"],
  ["recon", "Реконструкции"],
  ["cost", "Стоимость"],
  ["cognates", "Однокоренные"],
  ["pilot", "Пилот"],
  ["guess", "Угадывание"],
];

let DATA = null;
let tab = "overview";
let sortState = {};

function esc(s) {
  return String(s).replace(/[&<>"']/g, (c) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  }[c]));
}

function fmt(x, n = 3) {
  if (x === null || x === undefined || Number.isNaN(x)) return "—";
  return Number(x).toFixed(n);
}

function chips(words, cls) {
  return `<div class="words">${words.map((w) => `<span class="chip ${cls || ""}">${esc(w)}</span>`).join("")}</div>`;
}

function table(rows, columns, id) {
  const state = sortState[id] || { key: null, dir: 1 };
  const sorted = rows.slice();
  if (state.key) {
    sorted.sort((a, b) => {
      const av = a[state.key];
      const bv = b[state.key];
      if (typeof av === "number" && typeof bv === "number") return (av - bv) * state.dir;
      return String(av).localeCompare(String(bv), "ru") * state.dir;
    });
  }
  const head = columns.map((c) => `<th data-table="${id}" data-key="${c.key}">${esc(c.label)}</th>`).join("");
  const body = sorted.map((r) => `<tr>${columns.map((c) => `<td>${c.fmt ? c.fmt(r[c.key], r) : esc(r[c.key])}</td>`).join("")}</tr>`).join("");
  return `<div class="scroll"><table><thead><tr>${head}</tr></thead><tbody>${body}</tbody></table></div>`;
}

function metricCols() {
  return [
    { key: "method", label: "Метод", fmt: (v) => esc(METHOD_RU[v] || v) },
    { key: "size", label: "Размер" },
    { key: "length", label: "Длина" },
    { key: "weights", label: "Веса" },
    { key: "cosine_mean", label: "Косинус", fmt: (v) => fmt(v) },
    { key: "recall1", label: "R@1", fmt: (v) => fmt(v) },
    { key: "recall5", label: "R@5", fmt: (v) => fmt(v) },
    { key: "recall10", label: "R@10", fmt: (v) => fmt(v) },
    { key: "mrr", label: "MRR", fmt: (v) => fmt(v) },
    { key: "expressed_share", label: "Выражено", fmt: (v) => fmt(v) },
    { key: "coding_bits_mean", label: "Биты кода", fmt: (v) => fmt(v, 1) },
    { key: "lexical_bits_mean", label: "Биты слов", fmt: (v) => fmt(v, 1) },
    { key: "cognate_definition_share", label: "Однокоренные", fmt: (v) => fmt(v) },
  ];
}

function lineChart(series, xLabel, yLabel) {
  const w = 720, h = 280, pad = 42;
  const xs = [...new Set(series.flatMap((s) => s.points.map((p) => p.x)))].sort((a, b) => a - b);
  const ys = series.flatMap((s) => s.points.map((p) => p.y));
  const ymin = Math.min(0, ...ys);
  const ymax = Math.max(0.05, ...ys) * 1.08;
  const xmin = Math.min(...xs);
  const xmax = Math.max(...xs);
  const X = (x) => pad + ((x - xmin) / Math.max(xmax - xmin, 1)) * (w - pad * 2);
  const Y = (y) => h - pad - ((y - ymin) / Math.max(ymax - ymin, 1e-6)) * (h - pad * 2);
  const colors = ["#8c3a2f", "#1f5c6b", "#1d6b45", "#8a6a12", "#5b4b8a", "#444", "#b85c38"];
  const paths = series.map((s, i) => {
    const d = s.points.map((p, j) => `${j ? "L" : "M"}${X(p.x).toFixed(1)},${Y(p.y).toFixed(1)}`).join(" ");
    return `<path d="${d}" fill="none" stroke="${colors[i % colors.length]}" stroke-width="2"></path>`;
  }).join("");
  const legend = series.map((s, i) => `<span class="chip" style="border-bottom:3px solid ${colors[i % colors.length]}">${esc(s.name)}</span>`).join("");
  const ticks = xs.map((x) => `<text x="${X(x)}" y="${h - 18}" text-anchor="end" font-size="10" transform="rotate(-40 ${X(x)} ${h - 18})">${x}</text>`).join("");
  return `<div>${legend}</div><svg class="chart" viewBox="0 0 ${w} ${h}" role="img" aria-label="${esc(yLabel)}">
    <line x1="${pad}" y1="${h - pad}" x2="${w - pad}" y2="${h - pad}" stroke="#ccc"></line>
    <line x1="${pad}" y1="${pad}" x2="${pad}" y2="${h - pad}" stroke="#ccc"></line>
    ${paths}${ticks}
    <text x="${w / 2}" y="${h - 2}" text-anchor="middle" font-size="12">${esc(xLabel)}</text>
    <text x="14" y="${h / 2}" text-anchor="middle" font-size="12" transform="rotate(-90 14 ${h / 2})">${esc(yLabel)}</text>
  </svg>`;
}

function barChart(items, yLabel) {
  const w = 720, h = 300, pad = 48;
  const max = Math.max(0.05, ...items.map((d) => d.value)) * 1.1;
  const bw = (w - pad * 2) / Math.max(items.length, 1);
  const bars = items.map((d, i) => {
    const bh = (d.value / max) * (h - pad * 2);
    const x = pad + i * bw + 6;
    const y = h - pad - bh;
    return `<rect x="${x}" y="${y}" width="${Math.max(bw - 12, 4)}" height="${bh}" fill="#1f5c6b"></rect>
      <text x="${x + (bw - 12) / 2}" y="${h - 18}" text-anchor="middle" font-size="10">${esc(d.label)}</text>
      <text x="${x + (bw - 12) / 2}" y="${y - 4}" text-anchor="middle" font-size="10">${fmt(d.value, 2)}</text>`;
  }).join("");
  return `<svg class="chart" viewBox="0 0 ${w} ${h}" role="img" aria-label="${esc(yLabel)}">${bars}</svg>`;
}

function histSvg(hist) {
  const w = 420, h = 90, pad = 8;
  const max = Math.max(...hist, 1);
  const bw = (w - pad * 2) / hist.length;
  const bars = hist.map((v, i) => {
    const bh = (v / max) * (h - 16);
    return `<rect x="${pad + i * bw}" y="${h - 8 - bh}" width="${bw - 2}" height="${bh}" fill="#8c3a2f"></rect>`;
  }).join("");
  return `<svg class="chart" viewBox="0 0 ${w} ${h}" aria-label="Распределение проекций">${bars}</svg>`;
}

function overview() {
  const h = DATA.hypothesis;
  const rows = h.candidates.map((c) => ({
    method: c.method,
    size: c.size,
    expressed_share: c.expressed_share,
    frequency_expressed_share: c.frequency_expressed_share,
    random_expressed_share: c.random_expressed_share,
    cognate_block: c.cognate_block,
    family_axes: c.family_axes,
    passed: c.passed ? "да" : "нет",
    failed: Object.entries(c.checks).filter(([, v]) => !v).map(([k]) => k).join(", ") || "—",
  }));
  const diag = DATA.full_meta.axis_diagnostics;
  return `
    <section class="card">
      <h2>Вывод</h2>
      <p class="verdict ${h.supported ? "yes" : "no"}">${esc(h.verdict)}</p>
      <p>${esc(h.criterion)}</p>
      <p class="muted">Геометрическая выразимость не равна понятности определения. Высокий косинус может сочетаться с определением, по которому слово трудно узнать. Это видно в примерах и проверяется тестом угадывания.</p>
      ${table(rows, [
        { key: "method", label: "Метод", fmt: (v) => esc(METHOD_RU[v] || v) },
        { key: "size", label: "Размер" },
        { key: "expressed_share", label: "Доля выраженных", fmt: (v) => fmt(v) },
        { key: "frequency_expressed_share", label: "Частотный", fmt: (v) => fmt(v) },
        { key: "random_expressed_share", label: "Случайный", fmt: (v) => fmt(v) },
        { key: "cognate_block", label: "Без однокоренных", fmt: (v) => fmt(v) },
        { key: "family_axes", label: "Оси-семьи" },
        { key: "passed", label: "Критерий" },
        { key: "failed", label: "Не выполнено" },
      ], "verdict")}
    </section>
    <section class="card">
      <h2>Данные</h2>
      <ul class="plain">
        <li>Очищенных лемм с векторами: ${DATA.meta.n}. Цель была 50 000 самых частотных лемм до исключения имён, мусора и лемм без вектора.</li>
        <li>Train: ${DATA.full_meta.n_train}, test: ${DATA.full_meta.n_test}. Разбиение 80/20 по частотным децилям.</li>
        <li>Векторы: ${esc(DATA.meta.embeddings)}.</li>
        <li>Сетка оценена на ${DATA.full_meta.grid_sample} отложенных словах, основная проверка — на ${DATA.full_meta.headline_sample}.</li>
        <li>PCA: сумма объяснённой дисперсии 128 осей ${fmt(diag.pca_variance_sum)}. Это геометрическая величина.</li>
        <li>Средняя чистота части речи на полюсах: PCA ${fmt(diag.pca_mean_pos_purity)}, ICA ${fmt(diag.ica_mean_pos_purity)}. Высокая чистота указывает на грамматический, а не обязательно смысловой контраст.</li>
        <li>Оси с доминирующей словообразовательной семьёй: PCA ${diag.pca_family_axes}, ICA ${diag.ica_family_axes} из ${diag.n_axes}.</li>
      </ul>
      <p>${esc(DATA.meta.frequency_note)}</p>
    </section>
    <section class="card">
      <h2>Интерпретируемость осей</h2>
      <p>${esc((DATA.interpretability && DATA.interpretability.summary) || "Качественные заметки появятся после просмотра осей.")}</p>
      ${(DATA.interpretability && DATA.interpretability.points ? `<ul class="plain">${DATA.interpretability.points.map((p) => `<li>${esc(p)}</li>`).join("")}</ul>` : "")}
      <p class="muted">Смысловую интерпретируемость нельзя заменить близостью векторов. Ниже, в разделе осей, можно прочитать слова полюсов и середин и оценить контраст самостоятельно.</p>
    </section>`;
}

function methodSection() {
  const notes = DATA.full_meta.notes;
  return `<section class="card">
    <h2>Методика</h2>
    <ul class="plain">
      <li>${esc(DATA.meta.split)}.</li>
      <li>${esc(notes.train_only)}</li>
      <li>PCA и ICA выделены на центрированных векторах train. Для каждой оси взяты слова train с крайними проекциями и слова около медианы.</li>
      <li>Базис размера 256 набирается словами полюсов. Базис размера 384 добавляет слова середин. Другие размеры продолжают тот же порядок отбора.</li>
      <li>Реконструкция — жадный неотрицательный отбор базовых слов. Непрерывные веса решают неотрицательную задачу наименьших квадратов. Дискретные веса округляют их до целых от 1 до 4. Одинаковые веса усредняют выбранные векторы.</li>
      <li>${esc(notes.archetypal)}</li>
      <li>${esc(notes.dictlearn)}</li>
      <li>${esc(notes.evaluation)}</li>
      <li>${esc(notes.interpretability)}</li>
      <li>Информационная стоимость складывается из битов индекса базового слова и битов веса. Лексическая стоимость — сумма ранговых битов слов определения.</li>
      <li>Однокоренные слова определяются эвристикой основы и общего начала. Проверка повторяет реконструкцию, запрещая однокоренные слова цели.</li>
    </ul>
  </section>`;
}

let axisMethod = "ica";
let axisIndex = 0;
let axisSet = "full";

function axesSection() {
    const axes = axisSet === "full"
    ? (axisMethod === "ica" ? DATA.ica_axes : DATA.pca_axes)
    : (axisMethod === "ica" ? DATA.pilot_ica_axes : DATA.pilot_pca_axes);
  if (axisIndex < 0) axisIndex = 0;
  if (axisIndex >= axes.length) axisIndex = axes.length - 1;
  const a = axes[axisIndex] || axes[0];
  const note = DATA.interpretability && DATA.interpretability.axes
    ? DATA.interpretability.axes[`${axisMethod}:${a.axis}`]
    : "";
  return `<section class="card">
    <h2>Оси</h2>
    <div class="controls">
      <label>Набор <select id="axisSet"><option value="full">Полный</option><option value="pilot">Пилот</option></select></label>
      <label>Метод <select id="axisMethod"><option value="ica">ICA</option><option value="pca">PCA</option></select></label>
      <label>Ось <input id="axisIndex" type="number" min="0" max="${axes.length - 1}" value="${axisIndex}"></label>
      <button id="prevAxis" type="button">Назад</button>
      <button id="nextAxis" type="button">Дальше</button>
    </div>
    <p>Ось ${a.axis}. Доля словообразовательной семьи: ${fmt(a.stem_share)}. Чистота части речи: ${fmt(a.pos_purity)}. Эксцесс проекций: ${fmt(a.kurtosis)}. ${a.variance == null ? "" : "Доля дисперсии: " + fmt(a.variance, 4) + "."}</p>
    <p class="muted">Эксцесс и дисперсия описывают форму распределения, а не смысл оси.</p>
    ${note ? `<p>${esc(note)}</p>` : ""}
    <h3>Положительный полюс</h3>${chips(a.positive, "pos")}
    <h3>Отрицательный полюс</h3>${chips(a.negative, "neg")}
    <h3>Середина</h3>${chips(a.middle, "mid")}
    <h3>Проекции слов train</h3>
    ${histSvg(a.hist)}
    <p class="muted">Гистограмма показывает, сколько слов train попало в интервалы проекции. Это визуализация оси, а не доказательство её смысла.</p>
  </section>
  <section class="card">
    <h3>Все оси, кратко</h3>
    ${table(axes.map((x) => ({
      axis: x.axis,
      positive: x.positive.slice(0, 4).join(", "),
      negative: x.negative.slice(0, 4).join(", "),
      middle: x.middle.slice(0, 3).join(", "),
      stem_share: x.stem_share,
      pos_purity: x.pos_purity,
    })), [
      { key: "axis", label: "Ось" },
      { key: "positive", label: "Плюс" },
      { key: "negative", label: "Минус" },
      { key: "middle", label: "Середина" },
      { key: "stem_share", label: "Семья", fmt: (v) => fmt(v) },
      { key: "pos_purity", label: "Часть речи", fmt: (v) => fmt(v) },
    ], "axes")}
  </section>`;
}

let baseKey = "ica_axes:384";

function basesSection() {
  const keys = Object.keys(DATA.bases).sort();
  if (!DATA.bases[baseKey]) baseKey = keys[0];
  const words = DATA.bases[baseKey] || [];
  return `<section class="card">
    <h2>Базовые слова</h2>
    <div class="controls">
      <label>Список <select id="baseKey">${keys.map((k) => `<option value="${esc(k)}" ${k === baseKey ? "selected" : ""}>${esc(k)}</option>`).join("")}</select></label>
      <span class="muted">${words.length} слов</span>
    </div>
    ${chips(words)}
  </section>`;
}

let cmpMetric = "expressed_share";
let cmpLength = 8;
let cmpWeights = "continuous";
let cmpSize = 384;

function compareSection() {
  const rows = DATA.grid.filter((r) => r.length === Number(cmpLength) && r.weights === cmpWeights && r.size === Number(cmpSize));
  const series = Object.keys(METHOD_RU).map((method) => ({
    name: METHOD_RU[method],
    points: DATA.grid
      .filter((r) => r.method === method && r.length === Number(cmpLength) && r.weights === cmpWeights)
      .sort((a, b) => a.size - b.size)
      .map((r) => ({ x: r.size, y: r[cmpMetric] })),
  }));
  const byLen = Object.keys(METHOD_RU).map((method) => ({
    name: METHOD_RU[method],
    points: DATA.grid
      .filter((r) => r.method === method && r.size === Number(cmpSize) && r.weights === cmpWeights)
      .sort((a, b) => a.length - b.length)
      .map((r) => ({ x: r.length, y: r[cmpMetric] })),
  }));
  return `<section class="card">
    <h2>Сравнение методов</h2>
    <div class="controls">
      <label>Метрика <select id="cmpMetric">
        ${["expressed_share", "cosine_mean", "recall1", "recall5", "recall10", "mrr"].map((m) => `<option ${m === cmpMetric ? "selected" : ""}>${m}</option>`).join("")}
      </select></label>
      <label>Длина <select id="cmpLength">${[2, 4, 8, 16, 32].map((n) => `<option ${Number(cmpLength) === n ? "selected" : ""}>${n}</option>`).join("")}</select></label>
      <label>Веса <select id="cmpWeights">${["continuous", "discrete", "equal"].map((m) => `<option ${m === cmpWeights ? "selected" : ""}>${m}</option>`).join("")}</select></label>
      <label>Размер <select id="cmpSize">${[64, 128, 256, 384, 512, 768, 1024, 1536, 2048].map((n) => `<option ${Number(cmpSize) === n ? "selected" : ""}>${n}</option>`).join("")}</select></label>
    </div>
    <h3>Метрика от размера словаря</h3>
    ${lineChart(series, "Размер словаря", cmpMetric)}
    <h3>Метрика от длины определения</h3>
    ${lineChart(byLen, "Длина определения", cmpMetric)}
    <h3>Срез сетки</h3>
    ${table(rows, metricCols(), "compare")}
  </section>
  <section class="card">
    <h2>Типы весов</h2>
    ${barChart(
      ["continuous", "discrete", "equal"].map((mode) => {
        const row = DATA.headline.find((r) => r.method === "ica_axes" && r.size === 384 && r.length === 8 && r.weights === mode);
        return { label: mode, value: row ? row.cosine_mean : 0 };
      }),
      "Косинус ICA 384, длина 8",
    )}
    ${table(DATA.headline.filter((r) => r.method === "ica_axes" && r.size === 384), metricCols(), "weights")}
  </section>`;
}

let exampleFilter = "";

function reconSection() {
  const q = exampleFilter.trim().toLowerCase();
  const examples = DATA.examples.filter((ex) => !q || ex.target.includes(q) || ex.method.includes(q) || ex.definition.some((d) => d.word.includes(q)));
  return `<section class="card">
    <h2>Примеры реконструкций</h2>
    <p class="muted">Определения длины 8 с непрерывными весами, словарь 384. Косинус и ранг описывают геометрию. Понятность видна по самим словам определения.</p>
    <div class="controls"><label>Поиск <input id="exampleFilter" value="${esc(exampleFilter)}"></label></div>
    ${examples.map((ex) => `<div class="example">
      <strong>${esc(ex.target)}</strong> · ${esc(METHOD_RU[ex.method] || ex.method)} · косинус ${fmt(ex.cosine)} · ранг ${ex.rank} · ${ex.cognate ? "есть однокоренное слово" : "без однокоренного слова"}
      <div class="words">${ex.definition.map((d) => `<span class="chip">${esc(d.word)} <span class="muted">${fmt(d.weight, 2)}</span></span>`).join("")}</div>
    </div>`).join("")}
  </section>`;
}

function costSection() {
  const rows = DATA.headline.filter((r) => r.length === 8);
  return `<section class="card">
    <h2>Информационная стоимость</h2>
    <p>Стоимость кода растёт с длиной определения и с числом битов веса. Одинаковые веса не кодируют величину коэффициента. Непрерывные веса стоят дороже дискретных.</p>
    ${barChart(rows.filter((r) => r.weights === "continuous" && r.size === 384).map((r) => ({
      label: (METHOD_RU[r.method] || r.method).split(",")[0].slice(0, 12),
      value: r.coding_bits_mean,
    })), "Биты кода")}
    ${table(DATA.headline, metricCols(), "cost")}
  </section>`;
}

function cognateSection() {
  return `<section class="card">
    <h2>Влияние однокоренных слов</h2>
    <p>Доля определений с однокоренным словом считается эвристикой. Отдельный прогон запрещает такие слова в определении и повторяет реконструкцию длины 8.</p>
    ${table(DATA.ablation.map((r) => ({ ...r, weights: r.cognates })), [
      { key: "method", label: "Метод", fmt: (v) => esc(METHOD_RU[v] || v) },
      { key: "size", label: "Размер" },
      { key: "cognates", label: "Режим" },
      { key: "cosine_mean", label: "Косинус", fmt: (v) => fmt(v) },
      { key: "recall10", label: "R@10", fmt: (v) => fmt(v) },
      { key: "mrr", label: "MRR", fmt: (v) => fmt(v) },
      { key: "expressed_share", label: "Выражено", fmt: (v) => fmt(v) },
      { key: "cognate_definition_share", label: "Доля с однокоренным", fmt: (v) => fmt(v) },
    ], "cognates")}
    ${barChart(DATA.ablation.filter((r) => r.size === 384).map((r) => ({
      label: `${r.method.slice(0, 4)} ${r.cognates === "block_cognates" ? "без" : "с"}`,
      value: r.expressed_share,
    })), "Доля выраженных")}
  </section>`;
}

function pilotSection() {
  return `<section class="card">
    <h2>Пилот на 5000 словах</h2>
    <p>Пилот выполнен до полного эксперимента на 5000 самых частотных очищенных леммах. Train ${DATA.pilot_meta.n_train}, test ${DATA.pilot_meta.n_test}. Время расчёта ${DATA.pilot_meta.elapsed_sec} с.</p>
    ${table(DATA.pilot_headline.filter((r) => r.length === 8 && r.weights === "continuous"), metricCols(), "pilot")}
    <h3>Однокоренные слова на пилоте</h3>
    ${table(DATA.pilot_ablation, [
      { key: "method", label: "Метод", fmt: (v) => esc(METHOD_RU[v] || v) },
      { key: "size", label: "Размер" },
      { key: "cognates", label: "Режим" },
      { key: "cosine_mean", label: "Косинус", fmt: (v) => fmt(v) },
      { key: "expressed_share", label: "Выражено", fmt: (v) => fmt(v) },
      { key: "cognate_definition_share", label: "Однокоренные", fmt: (v) => fmt(v) },
    ], "pilotAbl")}
  </section>`;
}

function normGuess(s) {
  return s.trim().toLowerCase().replace(/ё/g, "е").replace(/[^а-яе-]/g, "");
}

function guessSection() {
  const saved = JSON.parse(localStorage.getItem("minilex-guess") || '{"i":0,"answers":[]}');
  const items = DATA.guess_items;
  const i = Math.min(saved.i, items.length);
  const done = saved.answers.length;
  const correct = saved.answers.filter((a) => a.correct).length;
  const understood = saved.answers.filter((a) => a.clarity >= 4).length;
  if (i >= items.length) {
    return `<section class="card guess-box">
      <h2>Тест угадывания</h2>
      <p class="score">Угадано ${correct} из ${done}. Оценено как понятное: ${understood} из ${done}.</p>
      <p>Точное совпадение с леммой считается верным ответом. Понятность оценивается человеком до показа ответа и не заменяется косинусом.</p>
      <button id="guessReset" type="button">Начать заново</button>
      ${table(saved.answers.map((a, idx) => ({ n: idx + 1, ...a, correct: a.correct ? "да" : "нет" })), [
        { key: "n", label: "№" },
        { key: "guess", label: "Ответ" },
        { key: "target", label: "Слово" },
        { key: "correct", label: "Верно" },
        { key: "clarity", label: "Понятность" },
      ], "guessDone")}
    </section>`;
  }
  const item = items[i];
  const last = saved.answers[saved.answers.length - 1];
  const reveal = saved.reveal ? `<p>Целевое слово: <strong>${esc(last.target)}</strong>. ${last.correct ? '<span class="ok">Ответ совпал.</span>' : '<span class="no">Ответ не совпал.</span>'}</p>` : "";
  return `<section class="card guess-box">
    <h2>Тест угадывания</h2>
    <p>Задание ${i + 1} из ${items.length}. По определению из базовых слов назовите загаданную лемму. Сначала оцените понятность, затем введите ответ.</p>
    <div class="words">${item.definition.map((w) => `<span class="chip">${esc(w)}</span>`).join("")}</div>
    <label>Понятность от 1 до 5 <input id="clarity" type="number" min="1" max="5" value="3"></label>
    <label>Ваш ответ <input id="guessInput" autocomplete="off"></label>
    <button id="guessSubmit" type="button">Проверить</button>
    ${reveal}
    <p class="muted">Результаты хранятся только в этом браузере. Косинус этого примера: ${fmt(item.cosine)}, ранг ${item.rank}. Эти числа не показываются как оценка понятности.</p>
    <button id="guessReset" type="button">Сбросить тест</button>
  </section>`;
}

function render() {
  const nav = document.getElementById("nav");
  nav.innerHTML = TABS.map(([id, label]) => `<button type="button" data-tab="${id}" class="${tab === id ? "active" : ""}">${label}</button>`).join("");
  const app = document.getElementById("app");
  const views = {
    overview, method: methodSection, axes: axesSection, bases: basesSection,
    compare: compareSection, recon: reconSection, cost: costSection,
    cognates: cognateSection, pilot: pilotSection, guess: guessSection,
  };
  app.innerHTML = views[tab]();
  bind();
}

function bind() {
  document.querySelectorAll("nav button").forEach((b) => b.addEventListener("click", () => {
    tab = b.dataset.tab;
    render();
  }));
  document.querySelectorAll("th[data-table]").forEach((th) => th.addEventListener("click", () => {
    const id = th.dataset.table;
    const key = th.dataset.key;
    const prev = sortState[id] || { key: null, dir: 1 };
    sortState[id] = { key, dir: prev.key === key ? -prev.dir : 1 };
    render();
  }));
  const axisSetEl = document.getElementById("axisSet");
  if (axisSetEl) {
    axisSetEl.value = axisSet;
    axisSetEl.addEventListener("change", () => { axisSet = axisSetEl.value; axisIndex = 0; render(); });
    const axisMethodEl = document.getElementById("axisMethod");
    axisMethodEl.value = axisMethod;
    axisMethodEl.addEventListener("change", () => { axisMethod = axisMethodEl.value; axisIndex = 0; render(); });
    document.getElementById("axisIndex").addEventListener("change", (e) => { axisIndex = Number(e.target.value) || 0; render(); });
    document.getElementById("prevAxis").addEventListener("click", () => { axisIndex = Math.max(0, axisIndex - 1); render(); });
    document.getElementById("nextAxis").addEventListener("click", () => {
      const axes = axisSet === "full"
        ? (axisMethod === "ica" ? DATA.ica_axes : DATA.pca_axes)
        : (axisMethod === "ica" ? DATA.pilot_ica_axes : DATA.pilot_pca_axes);
      axisIndex = Math.min(axes.length - 1, axisIndex + 1);
      render();
    });
  }
  const baseKeyEl = document.getElementById("baseKey");
  if (baseKeyEl) baseKeyEl.addEventListener("change", () => { baseKey = baseKeyEl.value; render(); });
  ["cmpMetric", "cmpLength", "cmpWeights", "cmpSize"].forEach((id) => {
    const el = document.getElementById(id);
    if (!el) return;
    el.addEventListener("change", () => {
      cmpMetric = document.getElementById("cmpMetric").value;
      cmpLength = document.getElementById("cmpLength").value;
      cmpWeights = document.getElementById("cmpWeights").value;
      cmpSize = document.getElementById("cmpSize").value;
      render();
    });
  });
  const exampleFilterEl = document.getElementById("exampleFilter");
  if (exampleFilterEl) exampleFilterEl.addEventListener("input", () => {
    exampleFilter = exampleFilterEl.value;
    const pos = exampleFilterEl.selectionStart;
    render();
    const again = document.getElementById("exampleFilter");
    if (again) {
      again.focus();
      again.setSelectionRange(pos, pos);
    }
  });
  const submit = document.getElementById("guessSubmit");
  if (submit) submit.addEventListener("click", () => {
    const saved = JSON.parse(localStorage.getItem("minilex-guess") || '{"i":0,"answers":[]}');
    const item = DATA.guess_items[saved.i];
    const guess = document.getElementById("guessInput").value;
    const clarity = Number(document.getElementById("clarity").value) || 0;
    const correct = normGuess(guess) === normGuess(item.target);
    saved.answers.push({ guess, target: item.target, correct, clarity });
    saved.reveal = true;
    saved.i += 1;
    localStorage.setItem("minilex-guess", JSON.stringify(saved));
    render();
  });
  const reset = document.getElementById("guessReset");
  if (reset) reset.addEventListener("click", () => {
    localStorage.removeItem("minilex-guess");
    render();
  });
}

fetch("data.json").then((r) => r.json()).then((data) => {
  DATA = data;
  render();
}).catch((err) => {
  document.getElementById("app").textContent = "Не удалось загрузить data.json: " + err;
});
