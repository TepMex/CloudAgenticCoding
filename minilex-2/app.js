const TABS = [
  ["overview", "Результаты"],
  ["compare", "Сравнение с minilex-1"],
  ["controls", "Контроли"],
  ["curves", "Словарь и признаки"],
  ["atlas", "Атлас признаков"],
  ["anatomy", "Анатомия слова"],
  ["comparewords", "Сравнение слов"],
  ["umap", "UMAP"],
  ["gallery", "Реконструкции"],
  ["guess", "Угадывание"],
  ["constructor", "Конструктор понятий"],
  ["method", "Методология"],
];

const METHOD_RU = {
  sae_l1: "Sparse Autoencoder, L1",
  sae_topk: "Top-K Sparse Autoencoder",
  dictlearn: "Dictionary Learning",
  seminmf: "Semi-NMF",
  pca: "PCA",
  ica: "ICA",
  random: "Случайный базис",
};

const CONTROL_RU = {
  real_random_words: "Реальные эмбеддинги + случайный словарь слов",
  real_gaussian_basis: "Реальные эмбеддинги + случайный гауссовский базис",
  real_cov_basis: "Реальные эмбеддинги + базис со средним и ковариацией fastText",
  gaussian_embeddings: "Случайные гауссовские эмбеддинги + случайный базис",
  cov_embeddings: "Синтетические эмбеддинги с ковариацией fastText + базис того же распределения",
  whitened_real: "Реальные эмбеддинги после центрирования и whitening",
};

let DATA = null;
let tab = "overview";
let WORDS = [];
let DECOMP = new Map();
let FEATURES = new Map();
let EMB = null;
let DECODER = null;
let selectedFeature = 0;
let constructorState = [];

function esc(s) {
  return String(s ?? "").replace(/[&<>"']/g, (c) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  }[c]));
}

function fmt(x, n = 3) {
  if (x === null || x === undefined || Number.isNaN(Number(x))) return "—";
  return Number(x).toFixed(n);
}

function chips(words) {
  return `<div class="words">${(words || []).map((w) => `<span class="chip">${esc(w)}</span>`).join("")}</div>`;
}

function normWord(s) {
  return String(s || "").trim().toLowerCase().replaceAll("ё", "е");
}

function table(rows, columns) {
  const head = columns.map((c) => `<th>${esc(c.label)}</th>`).join("");
  const body = rows.map((r) => `<tr>${columns.map((c) => `<td>${c.fmt ? c.fmt(r[c.key], r) : esc(r[c.key])}</td>`).join("")}</tr>`).join("");
  return `<div class="scroll"><table><thead><tr>${head}</tr></thead><tbody>${body}</tbody></table></div>`;
}

function lineChart(series, xlabel, ylabel) {
  const w = 720, h = 280, pad = 42;
  const xs = series.flatMap((s) => s.points.map((p) => p.x));
  const ys = series.flatMap((s) => s.points.map((p) => p.y));
  if (!xs.length) return "<p class='muted'>Нет точек для графика.</p>";
  const minX = Math.min(...xs), maxX = Math.max(...xs);
  const minY = Math.min(...ys), maxY = Math.max(...ys);
  const sx = (x) => pad + ((x - minX) / Math.max(maxX - minX, 1e-9)) * (w - pad * 2);
  const sy = (y) => h - pad - ((y - minY) / Math.max(maxY - minY, 1e-9)) * (h - pad * 2);
  const colors = ["#1f4d45", "#8a4b2f", "#2f5d8a", "#6b4d8a", "#8a6a2f", "#3d6b2f", "#8a2f4d"];
  const paths = series.map((s, i) => {
    const d = s.points.map((p, j) => `${j ? "L" : "M"}${sx(p.x).toFixed(1)},${sy(p.y).toFixed(1)}`).join(" ");
    return `<path d="${d}" fill="none" stroke="${colors[i % colors.length]}" stroke-width="2"></path>`;
  }).join("");
  const legend = series.map((s, i) => `<span class="chip" style="border-bottom: 3px solid ${colors[i % colors.length]}">${esc(s.name)}</span>`).join(" ");
  return `<div>${legend}</div><svg class="chart" viewBox="0 0 ${w} ${h}" role="img" aria-label="${esc(ylabel)}">
    <text x="${pad}" y="18" font-size="12">${esc(ylabel)}</text>
    <text x="${w - 160}" y="${h - 10}" font-size="12">${esc(xlabel)}</text>
    <text x="8" y="${sy(maxY)}" font-size="11">${fmt(maxY)}</text>
    <text x="8" y="${sy(minY)}" font-size="11">${fmt(minY)}</text>
    ${paths}
  </svg>`;
}

function renderNav() {
  document.getElementById("nav").innerHTML = TABS.map(([id, label]) =>
    `<button data-tab="${id}" class="${tab === id ? "active" : ""}">${esc(label)}</button>`
  ).join("");
}

function overview() {
  const h = DATA.hypothesis;
  const sel = DATA.selected;
  const test = DATA.selected_test;
  const answers = DATA.answers;
  const checks = Object.entries(h.checks).map(([name, item]) => {
    const state = name === "H9" ? item.status : (item.supported ? "поддержана" : "не поддержана");
    return `<tr><td>${esc(name)}</td><td>${esc(state)}</td></tr>`;
  }).join("");
  return `<section class="card">
    <h2>Основные результаты и выводы</h2>
    <p class="verdict ${h.H0_supported ? "yes" : "no"}">${esc(h.verdict)}</p>
    <div class="kpi">
      <div><span class="muted">Выбранный метод</span><strong>${esc(METHOD_RU[sel.method] || sel.method)}</strong></div>
      <div><span class="muted">Размер словаря</span><strong>${esc(sel.requested_size)}</strong></div>
      <div><span class="muted">Активных признаков</span><strong>${esc(sel.k)}</strong></div>
      <div><span class="muted">Средний косинус test</span><strong>${fmt(test.cosine_mean)}</strong></div>
      <div><span class="muted">Доля выраженных слов</span><strong>${fmt(test.expressed_share)}</strong></div>
      <div><span class="muted">Recall@10</span><strong>${fmt(test.recall10)}</strong></div>
    </div>
    <p class="muted">Выбор сделан на validation. Итоговые числа ниже относятся к отложенной выборке test. Косинус не считается доказательством понятности.</p>
    <table><thead><tr><th>Гипотеза</th><th>Итог по заранее заданному критерию</th></tr></thead><tbody>${checks}</tbody></table>
  </section>
  <section class="card">
    <h2>Ответы на исследовательские вопросы</h2>
    <ol>
      ${[1,2,3,4,5,6,7,8,9].map((i) => `<li>${esc(answers[String(i)])}</li>`).join("")}
    </ol>
    <h3>Разделение уровней</h3>
    <ul class="plain">
      <li>${esc(answers.separation.reconstruction)}</li>
      <li>${esc(answers.separation.interpretability)}</li>
      <li>${esc(answers.separation.human)}</li>
    </ul>
  </section>
  <section class="card">
    <h2>Классы признаков выбранной модели</h2>
    ${table(Object.entries(DATA.class_counts).map(([name, count]) => ({ name, count })), [
      { key: "name", label: "Класс" },
      { key: "count", label: "Число признаков" },
    ])}
    <p class="muted">Автоматическая точность ближайшего слова к реконструкции: ${fmt(DATA.auto_guess_accuracy)}. Это геометрическая величина, а не человеческое угадывание.</p>
    <p>У ${esc(DATA.short_top_features)} из ${esc(DATA.feature_count)} признаков не меньше половины из десяти самых активных слов имеют длину не больше трёх букв. Автоматический класс поэтому не равен понятному человеческому имени. Признаки между запусками совпали слабо: устойчивость H6 не поддержана. Замена признаков ближайшими реальными словами заметно снижает геометрическое качество.</p>
  </section>`;
}

function compareMinilex() {
  const m = DATA.minilex1;
  const rows = (m.candidates || []).map((c) => ({
    method: c.method,
    size: c.size,
    expressed: c.expressed_share,
    random: c.random_expressed_share,
    frequency: c.frequency_expressed_share,
    passed: c.passed ? "да" : "нет",
  }));
  return `<section class="card">
    <h2>Сравнение с minilex-1</h2>
    <p>${esc(m.note || "")}</p>
    <p>${esc(m.verdict || "")}</p>
    ${table(rows, [
      { key: "method", label: "Метод minilex-1" },
      { key: "size", label: "Размер" },
      { key: "expressed", label: "Доля выраженных", fmt: (v) => fmt(v) },
      { key: "random", label: "Случайный базис", fmt: (v) => fmt(v) },
      { key: "frequency", label: "Частотный базис", fmt: (v) => fmt(v) },
      { key: "passed", label: "Критерий" },
    ])}
    <p>minilex-2 проверяет униполярные латентные признаки, а не словарь реальных базовых слов. Сравнение показывает, объясняется ли геометрическое качество структурой пространства или конкретным способом выделения признаков.</p>
    <p>Выбранная конфигурация minilex-2: ${esc(METHOD_RU[DATA.selected.method] || DATA.selected.method)}, размер ${esc(DATA.selected.requested_size)}, до ${esc(DATA.selected.k)} активных признаков, доля выраженных слов на test ${fmt(DATA.selected_test.expressed_share)}, средний косинус ${fmt(DATA.selected_test.cosine_mean)}.</p>
  </section>`;
}

function controls() {
  const rows = DATA.controls.map((c) => ({
    name: CONTROL_RU[c.control] || c.control,
    size: c.size,
    k: c.k,
    cosine: c.cosine_mean.mean,
    low: c.cosine_mean.low,
    high: c.cosine_mean.high,
    expressed: c.expressed_share.mean,
    exprLow: c.expressed_share.low,
    exprHigh: c.expressed_share.high,
    n: c.n_seeds,
  }));
  const w2v = DATA.word2vec;
  return `<section class="card">
    <h2>Контрольные эксперименты</h2>
    <p>Случайные контроли повторены с несколькими seed. Показаны средние и 95% доверительные интервалы. Цель — отделить качество реконструкции от статистической геометрии пространства.</p>
    ${table(rows, [
      { key: "name", label: "Контроль" },
      { key: "size", label: "Размер" },
      { key: "k", label: "k" },
      { key: "cosine", label: "Косинус", fmt: (v) => fmt(v) },
      { key: "low", label: "ДИ низ", fmt: (v) => fmt(v) },
      { key: "high", label: "ДИ верх", fmt: (v) => fmt(v) },
      { key: "expressed", label: "Выраженные", fmt: (v) => fmt(v) },
      { key: "n", label: "Seed" },
    ])}
  </section>
  <section class="card">
    <h2>Повтор на Word2Vec</h2>
    ${w2v && w2v.available ? `<p>${esc(w2v.note || "")} Модель: ${esc(w2v.model)}. Слов в словаре сравнения: ${esc(w2v.n_vocab)}.</p>
      ${table((w2v.grid || []).filter((r) => r.split === "test"), [
        { key: "method", label: "Метод", fmt: (v) => esc(METHOD_RU[v] || v) },
        { key: "requested_size", label: "Размер" },
        { key: "k", label: "k" },
        { key: "cosine_mean", label: "Косинус", fmt: (v) => fmt(v) },
        { key: "expressed_share", label: "Выраженные", fmt: (v) => fmt(v) },
        { key: "recall10", label: "Recall@10", fmt: (v) => fmt(v) },
      ])}` : `<p>Повтор на Word2Vec не выполнен: ${esc((w2v && w2v.reason) || "нет данных")}.</p>`}
  </section>`;
}

function curves() {
  const methods = [...new Set(DATA.grid.filter((r) => r.split === "test").map((r) => r.method))];
  const k = DATA.selected.k;
  const series = methods.map((method) => ({
    name: METHOD_RU[method] || method,
    points: DATA.grid
      .filter((r) => r.split === "test" && r.method === method && r.k === k && r.activation === "continuous")
      .sort((a, b) => a.requested_size - b.requested_size)
      .map((r) => ({ x: r.requested_size, y: r.cosine_mean })),
  })).filter((s) => s.points.length);
  const method = DATA.selected.method;
  const size = DATA.selected.requested_size;
  const kseries = [{
    name: METHOD_RU[method] || method,
    points: DATA.grid
      .filter((r) => r.split === "test" && r.method === method && r.requested_size === size && r.activation === "continuous")
      .sort((a, b) => a.k - b.k)
      .map((r) => ({ x: r.k, y: r.cosine_mean })),
  }];
  const actRows = DATA.activations.filter((r) => r.method === method && r.requested_size === size);
  return `<section class="card">
    <h2>Качество и размер словаря</h2>
    <p>Средний косинус на test при ${esc(k)} активных признаках, выбранных для итоговой конфигурации.</p>
    ${lineChart(series, "размер словаря", "средний косинус")}
  </section>
  <section class="card">
    <h2>Качество и число активных признаков</h2>
    ${lineChart(kseries, "активные признаки", "средний косинус")}
    ${table(DATA.grid.filter((r) => r.split === "test" && r.method === method && r.requested_size === size), [
      { key: "k", label: "k" },
      { key: "cosine_mean", label: "Косинус", fmt: (v) => fmt(v) },
      { key: "cosine_median", label: "Медиана", fmt: (v) => fmt(v) },
      { key: "expressed_share", label: "Выраженные", fmt: (v) => fmt(v) },
      { key: "recall1", label: "R@1", fmt: (v) => fmt(v) },
      { key: "recall5", label: "R@5", fmt: (v) => fmt(v) },
      { key: "recall10", label: "R@10", fmt: (v) => fmt(v) },
      { key: "mrr", label: "MRR", fmt: (v) => fmt(v) },
      { key: "explained_variance", label: "EV", fmt: (v) => fmt(v) },
      { key: "mse", label: "MSE", fmt: (v) => fmt(v, 4) },
      { key: "word_bits_mean", label: "Биты слова", fmt: (v) => fmt(v, 1) },
      { key: "compression_ratio", label: "Сжатие", fmt: (v) => fmt(v) },
      { key: "index_bits", label: "Биты индекса", fmt: (v) => fmt(v, 1) },
    ])}
  </section>
  <section class="card">
    <h2>Непрерывные, квантованные и бинарные активации</h2>
    ${table(actRows, [
      { key: "k", label: "k" },
      { key: "activation", label: "Активации" },
      { key: "cosine_mean", label: "Косинус", fmt: (v) => fmt(v) },
      { key: "expressed_share", label: "Выраженные", fmt: (v) => fmt(v) },
      { key: "recall10", label: "Recall@10", fmt: (v) => fmt(v) },
      { key: "word_bits_mean", label: "Биты", fmt: (v) => fmt(v, 1) },
    ])}
  </section>
  <section class="card">
    <h2>Переход от латентных признаков к реальным словам</h2>
    ${table(Object.entries(DATA.language).map(([activation, item]) => ({
      activation,
      latent: item.latent.cosine_mean,
      words: item.representatives.cosine_mean,
      drop: item.cosine_drop,
      ratio: item.expressed_ratio,
      latExp: item.latent.expressed_share,
      wordExp: item.representatives.expressed_share,
    })), [
      { key: "activation", label: "Активации" },
      { key: "latent", label: "Косинус признаков", fmt: (v) => fmt(v) },
      { key: "words", label: "Косинус представителей", fmt: (v) => fmt(v) },
      { key: "drop", label: "Потеря косинуса", fmt: (v) => fmt(v) },
      { key: "latExp", label: "Выраженные, признаки", fmt: (v) => fmt(v) },
      { key: "wordExp", label: "Выраженные, слова", fmt: (v) => fmt(v) },
      { key: "ratio", label: "Отношение долей", fmt: (v) => fmt(v) },
    ])}
  </section>`;
}

function atlas() {
  const q = (document.getElementById("atlas-q") || {}).value || "";
  const cls = (document.getElementById("atlas-class") || {}).value || "";
  const classes = [...new Set(DATA.features.map((f) => f.class))];
  const rows = DATA.features.filter((f) => {
    if (cls && f.class !== cls) return false;
    if (!q) return true;
    const blob = `${f.name} ${f.class} ${(f.top30 || []).join(" ")}`.toLowerCase();
    return blob.includes(q.toLowerCase());
  });
  const current = FEATURES.get(Number(selectedFeature)) || rows[0] || DATA.features[0];
  const detail = current ? `<div class="example">
    <h3>${esc(current.name)} · признак ${esc(current.index)}</h3>
    <p>${esc(current.class)}. Частота активации ${fmt(current.activation_freq, 4)}. Доля однокоренных ${fmt(current.cognate_share)}. Согласованность Word2Vec: ${fmt(current.independent_coherence)}.</p>
    <p class="muted">30 слов с максимальной активацией</p>${chips(current.top30)}
    <p class="muted">10 характерных слов</p>${chips(current.characteristic)}
    <p class="muted">Ближайшие слова к вектору декодера</p>${chips((current.nearest || []).map((n) => `${n.word} (${fmt(n.cosine)})`))}
    <p class="muted">Части речи: ${esc(JSON.stringify(current.pos || {}))}</p>
    <p class="muted">Префикс ${fmt(current.prefix_share)}, суффикс ${fmt(current.suffix_share)}, символьное сходство ${fmt(current.char_jaccard)}</p>
    <div class="hist" title="гистограмма активаций">${(current.hist || []).map((v) => `<span style="height:${Math.max(4, v)}px"></span>`).join("")}</div>
  </div>` : "";
  return `<section class="card">
    <h2>Интерактивный атлас семантических признаков</h2>
    <div class="controls">
      <input id="atlas-q" placeholder="Поиск по имени или словам" value="${esc(q)}">
      <select id="atlas-class"><option value="">Все классы</option>${classes.map((c) => `<option ${c === cls ? "selected" : ""}>${esc(c)}</option>`).join("")}</select>
    </div>
    <p class="muted">Показано ${rows.length} из ${DATA.features.length} признаков. Имена эвристические: LLM для именования была недоступна.</p>
    <div class="grid2">
      <div class="scroll feature-list">${rows.slice(0, 250).map((f) => `<div class="feature-item ${current && f.index === current.index ? "active" : ""}" data-feature="${f.index}"><strong>${esc(f.name)}</strong><div class="small muted">${esc(f.class)} · ${fmt(f.activation_freq, 4)}</div></div>`).join("")}</div>
      <div>${detail}</div>
    </div>
  </section>`;
}

function anatomyHtml(word) {
  const item = DECOMP.get(normWord(word));
  if (!item) return `<p>Слова «${esc(word)}» нет в словаре эксперимента.</p>`;
  const parts = item.f.map(([idx, weight]) => {
    const f = FEATURES.get(idx);
    return `<div class="example">
      <div><strong>${esc(f ? f.name : "признак " + idx)}</strong> <span class="weight">${fmt(weight, 3)}</span></div>
      <div class="small muted">${esc(f ? f.class : "")} · представитель: ${esc(DATA.representatives[idx] || "")}</div>
      ${chips(f ? f.characteristic : [])}
      <div class="bar"><span style="width:${Math.min(100, Math.abs(weight) * 40)}%"></span></div>
    </div>`;
  }).join("");
  const names = item.f.map(([idx]) => (FEATURES.get(idx) || {}).name || `признак ${idx}`).join(" + ");
  const reps = item.f.map(([idx]) => DATA.representatives[idx] || "").join(" + ");
  return `<h3>${esc(item.w)}</h3>
    <p>Косинус реконструкции ${fmt(item.c)}. Ближайшее слово к реконструкции: <strong>${esc(item.n)}</strong>.</p>
    <p><strong>A. Латентные признаки:</strong> ${esc(names)}</p>
    <p><strong>B. Реальные слова:</strong> ${esc(reps)}</p>
    <p><strong>C. Названия:</strong> ${esc(names)}</p>
    ${parts || "<p>Активных признаков нет.</p>"}`;
}

function anatomy() {
  return `<section class="card">
    <h2>Анатомия слова</h2>
    <p>Введите слово из словаря. Отчёт покажет семантические составляющие, веса, характерные примеры и реконструкцию.</p>
    <div class="controls">
      <input id="anatomy-q" placeholder="например, библиотека" value="библиотека">
      <button id="anatomy-go">Показать разложение</button>
    </div>
    <div id="anatomy-out">${anatomyHtml("библиотека")}</div>
  </section>
  <section class="card">
    <h2>Поиск слова</h2>
    <div class="controls"><input id="search-q" placeholder="Начните вводить слово"></div>
    <div id="search-out" class="words"></div>
  </section>`;
}

function compareWords() {
  return `<section class="card">
    <h2>Сравнение разложений нескольких слов</h2>
    <div class="controls">
      <input id="cmp-q" placeholder="слова через пробел или запятую" value="котёнок ледник библиотека" style="min-width:280px">
      <button id="cmp-go">Сравнить</button>
    </div>
    <div id="cmp-out"></div>
  </section>`;
}

function renderCompare(text) {
  const words = text.split(/[\s,;]+/).map((w) => w.trim()).filter(Boolean).slice(0, 6);
  const items = words.map((w) => ({ w, item: DECOMP.get(normWord(w)) }));
  const counts = new Map();
  items.forEach(({ item }) => {
    if (!item) return;
    item.f.forEach(([idx]) => counts.set(idx, (counts.get(idx) || 0) + 1));
  });
  return items.map(({ w, item }) => {
    if (!item) return `<div class="example"><strong>${esc(w)}</strong><p>Нет в словаре.</p></div>`;
    return `<div class="example"><strong>${esc(item.w)}</strong> · косинус ${fmt(item.c)} · ближайшее ${esc(item.n)}
      <div class="words">${item.f.map(([idx, weight]) => {
        const shared = (counts.get(idx) || 0) > 1;
        const f = FEATURES.get(idx);
        return `<span class="chip" style="${shared ? "outline:2px solid #1f4d45" : ""}">${esc(f ? f.name : idx)} ${fmt(weight, 2)}</span>`;
      }).join("")}</div></div>`;
  }).join("") + `<p class="muted">Общие признаки выделены рамкой.</p>`;
}

function umapView() {
  return `<section class="card">
    <h2>Визуализация признаков</h2>
    <p>Метод проекции: ${esc(DATA.embed_method)}. Точка — признак выбранной модели. Нажмите точку, чтобы открыть её в атласе.</p>
    <canvas id="umap-canvas" width="900" height="560"></canvas>
    <div id="umap-info" class="muted">Наведите или нажмите точку.</div>
  </section>`;
}

function drawUmap() {
  const canvas = document.getElementById("umap-canvas");
  if (!canvas) return;
  const ctx = canvas.getContext("2d");
  const pts = DATA.features.filter((f) => f.x !== undefined);
  if (!pts.length) return;
  const xs = pts.map((p) => p.x), ys = pts.map((p) => p.y);
  const minX = Math.min(...xs), maxX = Math.max(...xs), minY = Math.min(...ys), maxY = Math.max(...ys);
  const colors = {
    category: "#1f4d45", property: "#8a4b2f", action: "#2f5d8a", space_time: "#6b4d8a",
    emotion: "#8a2f4d", grammar: "#8a6a2f", morphology: "#5d675f", mixed: "#b0a89a",
  };
  ctx.clearRect(0, 0, canvas.width, canvas.height);
  const placed = pts.map((p) => {
    const x = 30 + ((p.x - minX) / Math.max(maxX - minX, 1e-9)) * (canvas.width - 60);
    const y = 30 + ((p.y - minY) / Math.max(maxY - minY, 1e-9)) * (canvas.height - 60);
    ctx.beginPath();
    ctx.fillStyle = colors[p.class_id] || "#333";
    ctx.arc(x, y, p.dead ? 2 : 4, 0, Math.PI * 2);
    ctx.fill();
    return { ...p, cx: x, cy: y };
  });
  canvas.onclick = (ev) => {
    const rect = canvas.getBoundingClientRect();
    const x = (ev.clientX - rect.left) * (canvas.width / rect.width);
    const y = (ev.clientY - rect.top) * (canvas.height / rect.height);
    let best = null, bestD = 1e9;
    placed.forEach((p) => {
      const d = (p.cx - x) ** 2 + (p.cy - y) ** 2;
      if (d < bestD) { bestD = d; best = p; }
    });
    if (best) {
      document.getElementById("umap-info").textContent = `${best.name} · ${best.class} · ${(best.characteristic || []).slice(0, 6).join(", ")}`;
      selectedFeature = best.index;
    }
  };
}

function gallery() {
  const block = (title, rows) => `<h3>${esc(title)}</h3>` + rows.map((r) => `<div class="example">
    <strong>${esc(r.word)}</strong> · косинус ${fmt(r.cosine)} · ранг ${esc(r.rank)} · ближайшее ${esc(r.nearest)}
    <div class="words">${r.parts.map((p) => `<span class="chip">${esc(p.name)} ${fmt(p.weight, 2)}</span>`).join("")}</div>
    <div class="small muted">Представители: ${esc(r.parts.map((p) => p.representative).join(", "))}</div>
  </div>`).join("");
  return `<section class="card">
    <h2>Галерея удачных и неудачных реконструкций</h2>
    <p class="muted">Удачность здесь означает геометрическую близость реконструкции, а не понятность человеку.</p>
    ${block("Наибольший косинус", DATA.gallery_good)}
    ${block("Средняя область", DATA.gallery_mid)}
    ${block("Наименьший косинус", DATA.gallery_bad)}
  </section>`;
}

function guess() {
  const saved = JSON.parse(localStorage.getItem("minilex2-guess") || "[]");
  return `<section class="card">
    <h2>Слепой тест угадывания слов человеком</h2>
    <p>Показаны названия признаков или слова-представители. Целевое слово скрыто до ответа. Результаты хранятся в браузере.</p>
    <div class="controls">
      <label>Подсказка
        <select id="guess-mode">
          <option value="names">Названия признаков</option>
          <option value="representatives">Реальные слова</option>
        </select>
      </label>
      <button id="guess-next">Новое задание</button>
    </div>
    <div id="guess-box" class="guess-box"></div>
    <p id="guess-score" class="muted">Ответов: ${saved.length}. Точных совпадений: ${saved.filter((x) => x.ok).length}.</p>
  </section>`;
}

function showGuess() {
  const box = document.getElementById("guess-box");
  if (!box || !DATA.guess_items.length) return;
  const mode = document.getElementById("guess-mode").value;
  const item = DATA.guess_items[Math.floor(Math.random() * DATA.guess_items.length)];
  const prompt = mode === "names" ? item.names : item.representatives;
  box.innerHTML = `${chips(prompt)}
    <input id="guess-answer" placeholder="Ваш ответ">
    <label>Насколько определение понятно до ответа?
      <select id="guess-clarity"><option>понятно</option><option>частично</option><option>непонятно</option></select>
    </label>
    <button id="guess-submit">Ответить</button>
    <div id="guess-result"></div>`;
  document.getElementById("guess-submit").onclick = () => {
    const answer = document.getElementById("guess-answer").value;
    const ok = normWord(answer) === normWord(item.target);
    const saved = JSON.parse(localStorage.getItem("minilex2-guess") || "[]");
    saved.push({ answer, target: item.target, ok, clarity: document.getElementById("guess-clarity").value, mode });
    localStorage.setItem("minilex2-guess", JSON.stringify(saved));
    document.getElementById("guess-result").innerHTML = `<p class="${ok ? "ok" : "no"}">${ok ? "Совпадает" : "Не совпадает"}. Целевое слово: <strong>${esc(item.target)}</strong>. Косинус реконструкции ${fmt(item.cosine)}, ранг ${esc(item.rank)}.</p>`;
    document.getElementById("guess-score").textContent = `Ответов: ${saved.length}. Точных совпадений: ${saved.filter((x) => x.ok).length}.`;
  };
}

function constructorView() {
  const options = DATA.features.slice().sort((a, b) => b.activation_freq - a.activation_freq).slice(0, 180);
  return `<section class="card">
    <h2>Конструктор понятий</h2>
    <p>Выберите семантические признаки, задайте интенсивность и сразу увидите ближайшие слова к полученной комбинации.</p>
    <div class="controls">
      <select id="ctor-feature">${options.map((f) => `<option value="${f.index}">${esc(f.name)} · ${esc(f.class)}</option>`).join("")}</select>
      <button id="ctor-add">Добавить признак</button>
      <button id="ctor-clear">Очистить</button>
    </div>
    <div id="ctor-sliders"></div>
    <div id="ctor-near"></div>
  </section>`;
}

function renderConstructor() {
  const box = document.getElementById("ctor-sliders");
  if (!box) return;
  box.innerHTML = constructorState.map((item, i) => {
    const f = FEATURES.get(item.index);
    return `<div class="slider-row">
      <span>${esc(f ? f.name : item.index)} <span class="small muted">${esc((f && f.characteristic || []).slice(0, 4).join(", "))}</span></span>
      <input type="range" min="0" max="2" step="0.05" value="${item.weight}" data-ctor="${i}">
      <span>${fmt(item.weight, 2)}</span>
    </div>`;
  }).join("") || "<p class='muted'>Признаки ещё не выбраны.</p>";
  box.querySelectorAll("input[data-ctor]").forEach((input) => {
    input.oninput = () => {
      constructorState[Number(input.dataset.ctor)].weight = Number(input.value);
      updateConstructor();
      renderConstructor();
    };
  });
  updateConstructor();
}

function updateConstructor() {
  const out = document.getElementById("ctor-near");
  if (!out) return;
  if (!DECODER || !EMB) {
    out.textContent = "Векторы для конструктора ещё загружаются.";
    return;
  }
  if (!constructorState.length) {
    out.innerHTML = "";
    return;
  }
  const dim = DECODER.dim;
  const vec = new Float32Array(dim);
  for (let d = 0; d < dim; d++) vec[d] = DECODER.mean[d];
  constructorState.forEach((item) => {
    const row = DECODER.rows[item.index];
    if (!row) return;
    for (let d = 0; d < dim; d++) vec[d] += item.weight * row[d];
  });
  let norm = 0;
  for (let d = 0; d < dim; d++) norm += vec[d] * vec[d];
  norm = Math.sqrt(norm) || 1;
  const scores = [];
  for (let i = 0; i < EMB.n; i++) {
    let dot = 0, nn = 0;
    const scale = EMB.scales[i] / 127;
    const base = i * dim;
    for (let d = 0; d < dim; d++) {
      const v = EMB.data[base + d] * scale;
      dot += vec[d] * v;
      nn += v * v;
    }
    scores.push([dot / (norm * Math.sqrt(nn) || 1), i]);
  }
  scores.sort((a, b) => b[0] - a[0]);
  out.innerHTML = `<p>Ближайшие слова к комбинации:</p>` + chips(scores.slice(0, 16).map(([s, i]) => `${WORDS[i]} (${fmt(s)})`));
}

function method() {
  return `<section class="card">
    <h2>Методология, ограничения и сырые результаты</h2>
    <ul class="plain">
      <li>Данные и разбиение train/test совпадают с minilex-1. Validation выделена из train.</li>
      <li>${esc(DATA.notes.train_only)}</li>
      <li>${esc(DATA.notes.selection)}</li>
      <li>${esc(DATA.notes.test)}</li>
      <li>${esc(DATA.notes.ica)}</li>
      <li>${esc(DATA.notes.semantic)}</li>
      <li>${esc(DATA.notes.human)}</li>
      <li>Устройство расчёта: ${esc(DATA.device)}. Время полного эксперимента: ${fmt(DATA.elapsed_full, 1)} с. Время пилота: ${fmt(DATA.elapsed_pilot, 1)} с.</li>
      <li>Словарь: ${esc(DATA.n_vocab)} лемм. Fit: ${esc(DATA.n_fit)}. Validation: ${esc(DATA.n_validation)}. Test: ${esc(DATA.n_test)}. Оценка сетки на test: ${esc(DATA.test_eval)} слов.</li>
      <li>LLM: ${esc(DATA.llm.reason)}</li>
    </ul>
    <h3>Ограничения</h3>
    <ul class="plain">
      <li>Геометрическая реконструкция fastText не равна смыслу слова.</li>
      <li>Эвристика однокоренности ошибается в обе стороны.</li>
      <li>Имена признаков собраны из характерных слов и не проверены независимой разметкой.</li>
      <li>Слепой тест хранит ответы только в браузере читателя.</li>
      <li>ICA не строится шире размерности эмбеддингов.</li>
    </ul>
    <h3>Сырые результаты</h3>
    <ul class="plain">
      <li><a href="raw/full_grid.csv">full_grid.csv</a></li>
      <li><a href="raw/full_controls.csv">full_controls.csv</a></li>
      <li><a href="raw/full_activations.csv">full_activations.csv</a></li>
      <li><a href="raw/full_diagnostics.csv">full_diagnostics.csv</a></li>
      <li><a href="raw/hypothesis.json">hypothesis.json</a></li>
      <li><a href="raw/answers.json">answers.json</a></li>
      <li><a href="raw/full_timings.json">full_timings.json</a></li>
      <li><a href="raw/llm_responses.json">llm_responses.json</a></li>
      <li><a href="raw/pilot_grid.csv">pilot_grid.csv</a></li>
      <li><a href="data.json">data.json</a></li>
    </ul>
    <h3>Устойчивость</h3>
    ${table(DATA.stability, [
      { key: "seed_a", label: "Seed A" },
      { key: "seed_b", label: "Seed B" },
      { key: "decoder_cosine_mean", label: "Косинус декодера", fmt: (v) => fmt(v) },
      { key: "top10_jaccard_mean", label: "Jaccard", fmt: (v) => fmt(v) },
      { key: "activation_corr_mean", label: "Корреляция активаций", fmt: (v) => fmt(v) },
      { key: "share_cosine_ge_070", label: "Доля ≥ 0.70", fmt: (v) => fmt(v) },
    ])}
    <h3>Диагностика автоэнкодеров и других базисов</h3>
    ${table(DATA.diagnostics.filter((d) => d.method === "sae_l1" || d.method === "sae_topk"), [
      { key: "method", label: "Метод", fmt: (v) => esc(METHOD_RU[v] || v) },
      { key: "requested_size", label: "Размер" },
      { key: "decoder_norm_mean", label: "Норма декодера", fmt: (v) => fmt(v) },
      { key: "dead_share", label: "Мёртвые", fmt: (v) => fmt(v) },
      { key: "activation_freq_mean", label: "Частота", fmt: (v) => fmt(v, 4) },
      { key: "duplicate_pair_share", label: "Дубли", fmt: (v) => fmt(v) },
      { key: "duplicate_nearest_cosine_mean", label: "Близость дублей", fmt: (v) => fmt(v) },
    ])}
  </section>`;
}

function render() {
  renderNav();
  const app = document.getElementById("app");
  const views = {
    overview, compare: compareMinilex, controls, curves, atlas, anatomy,
    comparewords: compareWords, umap: umapView, gallery, guess, constructor: constructorView, method,
  };
  app.innerHTML = views[tab]();
  bind();
}

function bind() {
  if (tab === "atlas") {
    const q = document.getElementById("atlas-q");
    const c = document.getElementById("atlas-class");
    const refreshAtlas = () => {
      const query = (document.getElementById("atlas-q") || {}).value || "";
      const cls = (document.getElementById("atlas-class") || {}).value || "";
      const caret = document.getElementById("atlas-q") ? document.getElementById("atlas-q").selectionStart : 0;
      render();
      const next = document.getElementById("atlas-q");
      if (next) {
        next.value = query;
        next.focus();
        next.setSelectionRange(caret, caret);
      }
      const nextClass = document.getElementById("atlas-class");
      if (nextClass) nextClass.value = cls;
    };
    if (q) q.oninput = refreshAtlas;
    if (c) c.onchange = refreshAtlas;
    document.querySelectorAll("[data-feature]").forEach((el) => {
      el.onclick = () => {
        selectedFeature = Number(el.dataset.feature);
        const query = (document.getElementById("atlas-q") || {}).value || "";
        const cls = (document.getElementById("atlas-class") || {}).value || "";
        render();
        const next = document.getElementById("atlas-q");
        if (next) next.value = query;
        const nextClass = document.getElementById("atlas-class");
        if (nextClass) nextClass.value = cls;
      };
    });
  }
  if (tab === "anatomy") {
    const go = () => {
      const word = document.getElementById("anatomy-q").value;
      document.getElementById("anatomy-out").innerHTML = anatomyHtml(word);
    };
    document.getElementById("anatomy-go").onclick = go;
    document.getElementById("anatomy-q").onkeydown = (e) => { if (e.key === "Enter") go(); };
    document.getElementById("search-q").oninput = (e) => {
      const q = normWord(e.target.value);
      const hits = !q ? [] : WORDS.filter((w) => normWord(w).startsWith(q)).slice(0, 24);
      document.getElementById("search-out").innerHTML = hits.map((w) => `<button data-word="${esc(w)}">${esc(w)}</button>`).join("");
      document.querySelectorAll("[data-word]").forEach((btn) => {
        btn.onclick = () => {
          document.getElementById("anatomy-q").value = btn.dataset.word;
          document.getElementById("anatomy-out").innerHTML = anatomyHtml(btn.dataset.word);
        };
      });
    };
  }
  if (tab === "comparewords") {
    const go = () => {
      document.getElementById("cmp-out").innerHTML = renderCompare(document.getElementById("cmp-q").value);
    };
    document.getElementById("cmp-go").onclick = go;
    go();
  }
  if (tab === "umap") drawUmap();
  if (tab === "guess") {
    document.getElementById("guess-next").onclick = showGuess;
    document.getElementById("guess-mode").onchange = showGuess;
    showGuess();
  }
  if (tab === "constructor") {
    document.getElementById("ctor-add").onclick = () => {
      const index = Number(document.getElementById("ctor-feature").value);
      if (!constructorState.some((x) => x.index === index)) constructorState.push({ index, weight: 1 });
      renderConstructor();
    };
    document.getElementById("ctor-clear").onclick = () => { constructorState = []; renderConstructor(); };
    renderConstructor();
  }
}

document.getElementById("nav").addEventListener("click", (e) => {
  const btn = e.target.closest("button[data-tab]");
  if (!btn) return;
  tab = btn.dataset.tab;
  render();
});

async function loadBinary() {
  const embBuf = await (await fetch("embeddings.i8")).arrayBuffer();
  const view = new DataView(embBuf);
  const n = view.getUint32(0, true);
  const dim = view.getUint32(4, true);
  const scales = new Float32Array(embBuf, 8, n);
  const data = new Int8Array(embBuf, 8 + n * 4, n * dim);
  EMB = { n, dim, scales, data };
  const decBuf = await (await fetch("decoder.f32")).arrayBuffer();
  const dv = new DataView(decBuf);
  const rowsN = dv.getUint32(0, true);
  const ddim = dv.getUint32(4, true);
  const floats = new Float32Array(decBuf, 8);
  const mean = floats.slice(0, ddim);
  const rows = [];
  for (let i = 0; i < rowsN; i++) rows.push(floats.slice(ddim + i * ddim, ddim + (i + 1) * ddim));
  DECODER = { dim: ddim, mean, rows };
}

async function boot() {
  DATA = await (await fetch("data.json")).json();
  WORDS = await (await fetch("words.json")).json();
  DATA.features.forEach((f) => FEATURES.set(f.index, f));
  DATA.decompositions.forEach((d) => DECOMP.set(normWord(d.w), d));
  if (DATA.features[0]) selectedFeature = DATA.features[0].index;
  render();
  try { await loadBinary(); } catch (err) { console.error(err); }
}

boot().catch((err) => {
  document.getElementById("app").textContent = "Не удалось загрузить результаты: " + err;
});
