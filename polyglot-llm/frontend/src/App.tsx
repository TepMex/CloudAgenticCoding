import { useEffect, useMemo, useState } from "react";

type Step = {
  selected_text?: string;
  selected_language?: string;
  selected_token_id?: number;
  raw_probability?: number;
  masked_probability?: number;
  raw_rank?: number;
  constraint_cost?: number;
  entropy_before?: number;
  entropy_after?: number;
  language_mass?: Record<string, number>;
  top_ru?: { id: number; text: string; p: number }[];
  top_zh?: { id: number; text: string; p: number }[];
  top_en?: { id: number; text: string; p: number }[];
};

type Report = {
  doctor?: Record<string, unknown>;
  tokenizer?: Record<string, unknown>;
  experiments?: Record<string, any>;
  experiments_v2?: Record<string, any>;
  compare_v1_v2?: Record<string, any>;
  provenance_v2?: Record<string, any>;
  vocab_browser?: { id: number; t: string; c: string; n: number; raw: string }[];
  hypotheses?: any;
  hypotheses_v2?: any;
};

const TABS = [
  ["report", "Отчёт"],
  ["v2", "Протокол v2"],
  ["playground", "Playground"],
  ["inspector", "Token Inspector"],
  ["experiments", "Experiments"],
  ["adaptation", "Adaptation"],
  ["layers", "Layers"],
  ["branches", "Branches"],
  ["vocab", "Словарь"],
] as const;

function langClass(lang?: string) {
  if (lang === "RU") return "tok ru";
  if (lang === "ZH") return "tok zh";
  if (lang === "EN") return "tok en";
  return "tok neu";
}

async function loadReport(): Promise<Report> {
  const urls = ["./data/report.json", "/api/report"];
  for (const url of urls) {
    try {
      const res = await fetch(url);
      if (res.ok) return await res.json();
    } catch {
      /* try next */
    }
  }
  return {};
}

export default function App() {
  const [tab, setTab] = useState<(typeof TABS)[number][0]>("report");
  const [report, setReport] = useState<Report>({});
  const [live, setLive] = useState(false);

  useEffect(() => {
    loadReport().then(setReport);
    fetch("/api/health")
      .then(async (r) => {
        const type = r.headers.get("content-type") || "";
        if (!r.ok || !type.includes("application/json")) {
          setLive(false);
          return;
        }
        const data = await r.json();
        setLive(Boolean(data.ok));
      })
      .catch(() => setLive(false));
  }, []);

  return (
    <div className="page">
      <header>
        <p className="eyebrow">Исследование polyglot-llm</p>
        <h1>Язык, словарь и связность генерации</h1>
        <p className="lead">
          Локальные эксперименты с ограничением письменности во время авторегрессии.
          На этой странице показаны только сохранённые измерения. Живая генерация доступна при локальном `serve`.
        </p>
        <nav>
          {TABS.map(([id, label]) => (
            <button key={id} className={tab === id ? "active" : ""} onClick={() => setTab(id)}>
              {label}
            </button>
          ))}
        </nav>
      </header>
      <main>
        {tab === "report" && <ReportTab report={report} />}
        {tab === "v2" && <V2Tab report={report} />}
        {tab === "playground" && <Playground live={live} report={report} />}
        {tab === "inspector" && <Inspector report={report} />}
        {tab === "experiments" && <Experiments report={report} />}
        {tab === "adaptation" && <Adaptation report={report} />}
        {tab === "layers" && <Layers report={report} />}
        {tab === "branches" && <Branches report={report} />}
        {tab === "vocab" && <Vocab report={report} />}
      </main>
    </div>
  );
}

function ReportTab({ report }: { report: Report }) {
  const doctor = report.doctor || {};
  const tok = report.tokenizer || {};
  const experiments = report.experiments || {};
  return (
    <section>
      <h2>Среда</h2>
      <div className="cards">
        <article>
          <h3>Модель</h3>
          <p>{String(doctor.model_id || doctor.resolved_model || "нет данных")}</p>
        </article>
        <article>
          <h3>Устройство</h3>
          <p>{String(doctor.device || "нет данных")}</p>
        </article>
        <article>
          <h3>Целевой протокол</h3>
          <p>{String(doctor.target_model || "Qwen/Qwen3-4B")} · NF4</p>
        </article>
      </div>
      <h2>Токенизатор</h2>
      <pre>{JSON.stringify(tok.category_counts || tok, null, 2)}</pre>
      <h2>Гипотезы</h2>
      <table>
        <thead>
          <tr>
            <th>ID</th>
            <th>Статус</th>
            <th>Заметка</th>
          </tr>
        </thead>
        <tbody>
          {Array.from({ length: 19 }, (_, i) => `E${String(i).padStart(2, "0")}`).map((id) => (
            <tr key={id}>
              <td>{id}</td>
              <td>{experiments[id]?.hypothesis_status || "NOT_TESTED"}</td>
              <td>{experiments[id]?.notes || "эксперимент не сохранён"}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}

function fmt(value: unknown, digits = 3) {
  const n = Number(value);
  return Number.isFinite(n) ? n.toFixed(digits) : "—";
}

function LineChart({
  points,
  yKey,
  ciLow,
  ciHigh,
  xKey = "layer",
}: {
  points: any[];
  yKey: string;
  ciLow?: string;
  ciHigh?: string;
  xKey?: string;
}) {
  const width = 640;
  const height = 240;
  const pad = 42;
  if (!points.length) return <p className="note">Нет сохранённой кривой.</p>;
  const xs = points.map((p) => Number(p[xKey]));
  const ys = points.flatMap((p) => [Number(p[yKey]), ciLow ? Number(p[ciLow]) : Number(p[yKey]), ciHigh ? Number(p[ciHigh]) : Number(p[yKey])]).filter(Number.isFinite);
  const minX = Math.min(...xs);
  const maxX = Math.max(...xs);
  const minY = Math.min(...ys, 0);
  const maxY = Math.max(...ys, 0.01);
  const sx = (x: number) => pad + ((x - minX) / Math.max(maxX - minX, 1e-9)) * (width - pad * 2);
  const sy = (y: number) => height - pad - ((y - minY) / Math.max(maxY - minY, 1e-9)) * (height - pad * 2);
  const line = points.map((p) => `${sx(Number(p[xKey]))},${sy(Number(p[yKey]))}`).join(" ");
  const band =
    ciLow && ciHigh
      ? [
          ...points.map((p) => `${sx(Number(p[xKey]))},${sy(Number(p[ciHigh]))}`),
          ...points
            .slice()
            .reverse()
            .map((p) => `${sx(Number(p[xKey]))},${sy(Number(p[ciLow]))}`),
        ].join(" ")
      : "";
  const xTicks = [minX, (minX + maxX) / 2, maxX];
  const yTicks = [minY, (minY + maxY) / 2, maxY];
  return (
    <svg className="chart" viewBox={`0 0 ${width} ${height}`} role="img">
      <line x1={pad} y1={height - pad} x2={width - pad} y2={height - pad} stroke="#ddd4c6" />
      <line x1={pad} y1={pad} x2={pad} y2={height - pad} stroke="#ddd4c6" />
      {xTicks.map((tick) => (
        <text key={`x-${tick}`} x={sx(tick)} y={height - 12} fontSize="10" textAnchor="middle">
          {Number(tick).toFixed(tick % 1 ? 1 : 0)}
        </text>
      ))}
      {yTicks.map((tick) => (
        <text key={`y-${tick}`} x={4} y={sy(tick) + 3} fontSize="10">
          {Number(tick).toFixed(3)}
        </text>
      ))}
      {band && <polygon points={band} fill="#d9e6f5" />}
      <polyline points={line} fill="none" stroke="#1d4f91" strokeWidth="2" />
      <text x={pad} y={16} fontSize="11">
        {yKey} · {xKey}
      </text>
    </svg>
  );
}

function Heatmap({ rows }: { rows: any[] }) {
  const xs = [...new Set(rows.map((r) => r.block_a))].sort((a, b) => a - b);
  const ys = [...new Set(rows.map((r) => r.block_b))].sort((a, b) => a - b);
  const lookup = new Map(rows.map((r) => [`${r.block_a}:${r.block_b}`, r]));
  const max = Math.max(...rows.map((r) => Number(r.accuracy) || 0), 0.001);
  return (
    <div className="heat" style={{ gridTemplateColumns: `80px repeat(${xs.length}, minmax(48px, 1fr))` }}>
      <span />
      {xs.map((x) => (
        <span key={`h-${x}`}>{x}</span>
      ))}
      {ys.map((y) => (
        <div key={`r-${y}`} style={{ display: "contents" }}>
          <span>{y}</span>
          {xs.map((x) => {
            const cell = lookup.get(`${x}:${y}`);
            const acc = Number(cell?.accuracy);
            const t = Number.isFinite(acc) ? acc / max : 0;
            return (
              <span key={`${x}:${y}`} style={{ background: cell ? `rgba(29,79,145,${0.12 + 0.75 * t})` : "#f4f1ea" }}>
                {cell ? fmt(acc) : "—"}
              </span>
            );
          })}
        </div>
      ))}
    </div>
  );
}

function PcaPlot({ points }: { points: any[] }) {
  if (!points.length) return <p className="note">PCA не сохранён.</p>;
  const xs = points.map((p) => Number(p.x));
  const ys = points.map((p) => Number(p.y));
  const minX = Math.min(...xs);
  const maxX = Math.max(...xs);
  const minY = Math.min(...ys);
  const maxY = Math.max(...ys);
  const color: Record<string, string> = { ru: "#1d4f91", zh: "#b42318", en: "#1f7a4d" };
  return (
    <svg className="pca" viewBox="0 0 640 280" role="img">
      {points.map((p, i) => {
        const x = 24 + ((Number(p.x) - minX) / Math.max(maxX - minX, 1e-9)) * 592;
        const y = 256 - ((Number(p.y) - minY) / Math.max(maxY - minY, 1e-9)) * 232;
        return <circle key={i} cx={x} cy={y} r={p.lang === "zh" ? 4 : 3} fill={color[p.lang] || "#6b7280"} opacity={0.75} />;
      })}
    </svg>
  );
}

function ZhText({ text, chars }: { text?: string; chars: Set<string> }) {
  return (
    <span>
      {[...(text || "")].map((ch, i) => {
        const han = /[\u4e00-\u9fff]/.test(ch);
        if (!han) return <span key={i}>{ch}</span>;
        return (
          <span key={i} className={chars.has(ch) ? "zh-known" : "zh-unknown"}>
            {ch}
          </span>
        );
      })}
    </span>
  );
}

function V2Tab({ report }: { report: Report }) {
  const v2 = report.experiments_v2 || {};
  const [showFailed, setShowFailed] = useState(true);
  const [hidePreliminary, setHidePreliminary] = useState(false);
  const [norm, setNorm] = useState<"abs" | "group">("abs");
  const [pool, setPool] = useState("mean");
  const [corpus, setCorpus] = useState<"synthetic" | "natural">("synthetic");
  const [e09Kind, setE09Kind] = useState<"translation" | "cloze">("translation");
  const [exampleId, setExampleId] = useState("E11v2");
  const [modelView, setModelView] = useState("measured");
  const e11 = v2.E11v2;
  const e09 = v2.E09v2;
  const e03 = v2.E03v2;
  const e13 = v2.E13v2;
  const e19 = v2.E19;
  const e02 = v2.E02v2;
  const e08 = v2.E08v2;
  const e18 = v2.E18v2;
  const hold = corpus === "natural" ? e11?.natural_xnli : e11?.synthetic_holdout;
  const curve = hold?.curve || [];
  const ids = ["E11v2", "E09v2", "E02v2", "E08v2", "E03v2", "E18v2", "E13v2", "E19"];
  const rows = ids.filter((id) => {
    const item = v2[id];
    if (!item) return showFailed;
    if (hidePreliminary && item.preliminary) return false;
    if (!showFailed && (item.hypothesis_status === "INCONCLUSIVE" || item.hypothesis_status === "NOT_TESTED")) return false;
    return true;
  });
  const tables = e09Kind === "cloze" ? e09?.interactive_tables_cloze || [] : e09?.interactive_tables || [];
  const chars = new Set<string>(e13?.lexicon?.chars || []);
  const diag = e11?.diagnostics || [];
  const pca = hold?.pca || e11?.synthetic_holdout?.pca;
  const example = v2[exampleId];
  return (
    <section>
      <h2>Polyglot v2</h2>
      <p className="note">
        Предварительные smoke/pilot измерения отделены от confirmatory. Модель: {String(report.provenance_v2?.model_id || "нет данных")} ·
        квантизация {String(report.provenance_v2?.quantization || "нет данных")} · устройство {String(report.provenance_v2?.device || "нет данных")}.
        CPU fallback: {String(report.provenance_v2?.cpu_fallback)}.
      </p>
      <div className="row">
        <label>
          Модель и квантизация
          <select value={modelView} onChange={(e) => setModelView(e.target.value)}>
            <option value="measured">
              {String(report.provenance_v2?.model_id || "Qwen/Qwen3-0.6B")} / {String(report.provenance_v2?.quantization || "none")} / измерено
            </option>
            <option value="target">Qwen/Qwen3-4B / nf4 / не измерялось в этом запуске</option>
          </select>
        </label>
        <label>
          <input type="checkbox" checked={showFailed} onChange={(e) => setShowFailed(e.target.checked)} /> показать незавершённые и inconclusive
        </label>
        <label>
          <input type="checkbox" checked={hidePreliminary} onChange={(e) => setHidePreliminary(e.target.checked)} /> скрыть preliminary
        </label>
        <label>
          Нормализация E09
          <select value={norm} onChange={(e) => setNorm(e.target.value as "abs" | "group")}>
            <option value="abs">абсолютная масса языка</option>
            <option value="group">ранг внутри языка</option>
          </select>
        </label>
        <label>
          Серия E09
          <select value={e09Kind} onChange={(e) => setE09Kind(e.target.value as "translation" | "cloze")}>
            <option value="translation">translation control</option>
            <option value="cloze">cloze</option>
          </select>
        </label>
        <label>
          Корпус E11
          <select value={corpus} onChange={(e) => setCorpus(e.target.value as "synthetic" | "natural")}>
            <option value="synthetic">синтетический holdout</option>
            <option value="natural">XNLI</option>
          </select>
        </label>
        <label>
          Pooling E11
          <select value={pool} onChange={(e) => setPool(e.target.value)}>
            <option value="mean">mean</option>
            <option value="last">last</option>
            <option value="last_lexical">last_lexical</option>
            <option value="mean_no_special">mean_no_special</option>
          </select>
        </label>
      </div>
      {modelView === "target" && (
        <p className="note">Целевая конфигурация Qwen3-4B NF4 в этом запуске не измерялась. Ниже показаны только сохранённые CPU-результаты Qwen3-0.6B.</p>
      )}
      <h3>Сравнение статусов v1 / v2</h3>
      <table>
        <thead>
          <tr>
            <th>ID</th>
            <th>v1</th>
            <th>v2</th>
            <th>n actual / requested</th>
            <th>независимые наблюдения</th>
            <th>preliminary</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((id) => {
            const v1id = id.replace("v2", "");
            const plan = v2[id]?.n_plan || v2[id]?.n_plan_synthetic;
            const nInd = v2[id]?.metrics?.n_independent || v2[id]?.metrics?.n_independent_groups || plan?.n_actual;
            return (
              <tr key={id}>
                <td>{id}</td>
                <td>{report.experiments?.[v1id]?.hypothesis_status || report.compare_v1_v2?.v1_experiments?.[v1id]?.status || "—"}</td>
                <td>{v2[id]?.hypothesis_status || "NOT_TESTED"}</td>
                <td>{plan ? `${plan.n_actual} / ${plan.n_requested}` : "—"}</td>
                <td>{nInd ?? "—"}</td>
                <td>{String(v2[id]?.preliminary ?? "—")}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
      {!rows.length && <p className="note">После фильтра не осталось строк. Все текущие v2-запуски preliminary, поэтому confirmatory-таблица пуста.</p>}
      <h3>Контроль и экспериментальные условия</h3>
      <div className="cards">
        <article>
          <strong>E09 ZH Top-5</strong>
          <p>translation {fmt(e09?.translation?.zh_top5)} · permutation {fmt(e09?.translation?.permutation_zh_top5_mean)}</p>
          <p>cloze ZH {fmt(e09?.cloze?.zh_top5)} · cloze EN {fmt(e09?.cloze?.en_top5)}</p>
        </article>
        <article>
          <strong>E02 C vs E</strong>
          <p>C {fmt(e02?.conditions_AE?.C)} · E {fmt(e02?.conditions_AE?.E)}</p>
          <p>SR free {fmt(e02?.sender_receiver?.metrics?.free?.accuracy)} · shuffle {fmt(e02?.sender_receiver?.metrics?.corrupt?.accuracy)}</p>
        </article>
        <article>
          <strong>E08 release</strong>
          <p>ABAB {fmt(e08?.periodic?.mean_release_match)} · reverse {fmt(e08?.reverse_control?.mean_release_match_to_abab)}</p>
        </article>
        <article>
          <strong>E18 / E19</strong>
          <p>lang {fmt(e18?.metrics?.lang)} · random {fmt(e18?.metrics?.random_mean)}</p>
          <p>E19 α=1 {fmt(e19?.metrics?.holdout_recall_alpha1)} · random {fmt(e19?.metrics?.random_recall_alpha1)}</p>
        </article>
      </div>
      <h3>E11v2: согласованность по слоям</h3>
      <p>
        Корпус: {corpus}. Основной pooling прогона: {hold?.pooling || "mean"}. Выбранный pooling в фильтре: {pool}. Диагностика pooling сохранена отдельно на синтетической выборке n=8.
      </p>
      <LineChart
        points={curve.map((row: any) => ({ ...row, ci_low: row.S_l_ci?.low, ci_high: row.S_l_ci?.high }))}
        yKey="S_l_ru_zh"
        ciLow="ci_low"
        ciHigh="ci_high"
      />
      <LineChart points={curve} yKey="ru->zh.recall@1" />
      <table>
        <thead>
          <tr>
            <th>Pooling</th>
            <th>chat</th>
            <th>n</th>
            <th>best layer</th>
            <th>R@1 RU→ZH</th>
          </tr>
        </thead>
        <tbody>
          {diag.map((row: any, i: number) => (
            <tr key={i} className={row.pooling === pool && !row.chat ? "hit" : ""}>
              <td>{row.pooling}</td>
              <td>{String(row.chat)}</td>
              <td>{row.n}</td>
              <td>{row.best_layer}</td>
              <td>{fmt(row["best_ru_zh_recall@1"])}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="note">PCA корпуса {corpus}, слой {pca?.layer}: цвет кодирует язык. Визуальная кластеризация не является статистическим доказательством.</p>
      <PcaPlot points={pca?.points || []} />
      <h3>E09v2: таблица кандидатов</h3>
      <p>
        {norm === "abs"
          ? "Показаны top-токены и абсолютная вероятностная масса языка."
          : "Показаны top-токены и ранг эталона внутри языковой группы."}{" "}
        Правильные переводы подсвечены.
      </p>
      {tables.slice(0, 3).map((table: any) => (
        <article key={table.sample_id}>
          <p>
            <span className="badge">{table.sample_id}</span>
            {table.prompt}
          </p>
          <p>
            gold RU {table.gold?.ru} · ZH {table.gold?.zh} · EN {table.gold?.en}
          </p>
          <p>
            {norm === "abs"
              ? `mass RU ${fmt(table.mass?.ru, 4)} · ZH ${fmt(table.mass?.zh, 4)} · EN ${fmt(table.mass?.en, 4)}`
              : `rank RU ${table.rank?.ru ?? "—"} · ZH ${table.rank?.zh ?? "—"} · EN ${table.rank?.en ?? "—"}`}
          </p>
          <table>
            <thead>
              <tr>
                <th>Rank</th>
                <th>RU</th>
                <th>ZH</th>
                <th>EN</th>
              </tr>
            </thead>
            <tbody>
              {(table.rows || []).map((row: any) => (
                <tr key={row.rank}>
                  <td>{row.rank}</td>
                  <td className={row.RU_hit ? "hit" : ""}>{row.RU}</td>
                  <td className={row.ZH_hit ? "hit" : ""}>{row.ZH}</td>
                  <td className={row.EN_hit ? "hit" : ""}>{row.EN}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </article>
      ))}
      <h3>E03v2 heatmap расписаний</h3>
      <p>
        Плотность RU/ZH synthetic {fmt(e03?.density?.synthetic_ru_zh?.ratio_a_over_b)} · XNLI {fmt(e03?.density?.xnli_ru_zh?.ratio_a_over_b)}. Ось X — блок RU, ось Y — блок ZH.
        На CPU smoke accuracy всех измеренных расписаний равна 0; пустые клетки не запускались.
      </p>
      <Heatmap rows={e03?.heatmap_ru_zh || []} />
      <h3>E13v2: оригинал и упрощение</h3>
      <p>Зелёный — известный иероглиф словаря, красный — неизвестный. Источник словаря: {e13?.lexicon?.source}.</p>
      {(e13?.synthetic?.examples || []).slice(0, 2).map((ex: any) => (
        <article key={ex.sample_id}>
          <p>
            <strong>Оригинал.</strong> <ZhText text={ex.original} chars={chars} />
          </p>
          <p>
            <strong>Свободное упрощение.</strong> <ZhText text={ex.free} chars={chars} />
          </p>
          <p>
            <strong>Hard char.</strong> <ZhText text={ex.hard_char} chars={chars} />
          </p>
          <p>
            <strong>Hard word.</strong> <ZhText text={ex.hard_word} chars={chars} />
          </p>
          {ex.hard_char === ex.hard_word && <p className="note">На этом примере hard char и hard word дали одинаковый текст.</p>}
          <p>Утечка неизвестных иероглифов: {(ex.char_leak || []).join(" ") || "нет"}</p>
          <p>
            QA original {fmt(ex.qa_original)} · free {fmt(ex.qa_free)} · char mask {fmt(ex.qa_char)}
          </p>
        </article>
      ))}
      <h3>E19: языковой вектор</h3>
      <LineChart points={e19?.holdout_geometry || []} yKey="recall@1" xKey="alpha" />
      <table>
        <thead>
          <tr>
            <th>Условие</th>
            <th>R@1</th>
            <th>cosine</th>
          </tr>
        </thead>
        <tbody>
          {Object.entries(e19?.controls || {}).map(([name, row]: any) => (
            <tr key={name}>
              <td>{name}</td>
              <td>{fmt(row.recall_1 || row["recall@1"])}</td>
              <td>{fmt(row.cosine_to_target)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {(e19?.causal || []).slice(0, 2).map((ex: any) => (
        <article key={ex.sample_id}>
          <p>
            <strong>База.</strong> {ex.base?.text}
          </p>
          <p>
            <strong>+shift.</strong> {ex.plus_shift?.text}
          </p>
          <p>
            <strong>Случайный вектор.</strong> {ex.random?.text}
          </p>
        </article>
      ))}
      <h3>Исходные примеры</h3>
      <label>
        Эксперимент
        <select value={exampleId} onChange={(e) => setExampleId(e.target.value)}>
          {ids.map((id) => (
            <option key={id}>{id}</option>
          ))}
        </select>
      </label>
      <pre>{JSON.stringify(examplePreview(exampleId, example), null, 2)}</pre>
    </section>
  );
}

function examplePreview(id: string, payload: any) {
  if (!payload) return { id, status: "NOT_TESTED" };
  if (id === "E09v2") return payload.translation?.examples?.[0] || payload.interactive_tables?.[0];
  if (id === "E11v2") return { sample_ids: payload.synthetic_holdout?.sample_ids?.slice(0, 8), groups: payload.synthetic_holdout?.groups?.slice(0, 8) };
  if (id === "E02v2") return payload.conditions_AE?.examples?.[0] || payload.sender_receiver?.examples?.[0];
  if (id === "E08v2") return payload.periodic?.examples?.[0];
  if (id === "E13v2") return payload.synthetic?.examples?.[0];
  if (id === "E19") return payload.causal?.[0];
  if (id === "E03v2") return { density: payload.density, schedule: payload.heatmap_ru_zh?.[0] };
  if (id === "E18v2") return { language_alternation: payload.language_alternation, random_size_matched: payload.random_size_matched };
  return payload.metrics;
}

function Playground({ live, report }: { live: boolean; report: Report }) {
  const [prompt, setPrompt] = useState("Реши задачу. Вычисли 7 + 5. Ответь одним числом.");
  const [language, setLanguage] = useState("ZH");
  const [block, setBlock] = useState(1);
  const [temperature, setTemperature] = useState(0);
  const [lambda, setLambda] = useState(0);
  const [steps, setSteps] = useState<Step[]>([]);
  const [text, setText] = useState("");
  const [hover, setHover] = useState<Step | null>(null);
  const example = report.experiments?.E02?.examples?.[0];

  async function run() {
    if (!live) {
      setText(example?.text || "Живая модель недоступна в статическом отчёте. Показан сохранённый пример, если он есть.");
      setSteps([]);
      return;
    }
    const schedule =
      language === "ANY"
        ? { type: "none" }
        : language.includes("-")
          ? {
              type: "cyclic",
              pattern: language.split("-").map((lang) => ({ language: lang, tokens: block })),
              neutral_tokens: "free",
            }
          : { type: "monolingual", pattern: [{ language, tokens: 1 }], neutral_tokens: "free" };
    try {
      const res = await fetch("/api/generate", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          prompt,
          schedule,
          temperature,
          mask_mode: lambda > 0 ? "soft" : "hard",
          soft_lambda: lambda,
          max_new_tokens: 48,
        }),
      });
      const type = res.headers.get("content-type") || "";
      if (!res.ok || !type.includes("application/json")) {
        setText("Живая генерация недоступна в статическом отчёте.");
        setSteps([]);
        return;
      }
      const data = await res.json();
      setText(data.text || "");
      setSteps(data.steps || []);
    } catch {
      setText("Живая генерация недоступна в статическом отчёте.");
      setSteps([]);
    }
  }

  return (
    <section>
      <h2>Playground</h2>
      {!live && <p className="note">Статический отчёт: генерация модели здесь не запускается. Кнопка показывает сохранённый пример.</p>}
      <label>
        Промпт
        <textarea value={prompt} onChange={(e) => setPrompt(e.target.value)} rows={4} />
      </label>
      <div className="row">
        <label>
          Языки
          <select value={language} onChange={(e) => setLanguage(e.target.value)}>
            <option value="ANY">без ограничений</option>
            <option value="RU">RU</option>
            <option value="ZH">ZH</option>
            <option value="EN">EN</option>
            <option value="RU-ZH">RU-ZH</option>
            <option value="RU-EN">RU-EN</option>
            <option value="EN-ZH">EN-ZH</option>
            <option value="RU-ZH-EN">RU-ZH-EN</option>
          </select>
        </label>
        <label>
          Блок
          <input type="number" min={1} value={block} onChange={(e) => setBlock(Number(e.target.value))} />
        </label>
        <label>
          Температура
          <input type="number" step={0.1} value={temperature} onChange={(e) => setTemperature(Number(e.target.value))} />
        </label>
        <label>
          λ
          <input type="number" step={0.5} value={lambda} onChange={(e) => setLambda(Number(e.target.value))} />
        </label>
        <button onClick={run}>Сгенерировать</button>
      </div>
      <div className="tokens">
        {steps.map((step, i) => (
          <span key={i} className={langClass(step.selected_language)} onMouseEnter={() => setHover(step)}>
            {step.selected_text}
          </span>
        ))}
      </div>
      {hover && (
        <aside className="hovercard">
          <div>ID: {hover.selected_token_id}</div>
          <div>p raw: {hover.raw_probability?.toFixed(4)}</div>
          <div>p masked: {hover.masked_probability?.toFixed(4)}</div>
          <div>rank: {hover.raw_rank}</div>
          <div>cost: {hover.constraint_cost?.toFixed(3)}</div>
        </aside>
      )}
      <pre>{text}</pre>
    </section>
  );
}

function Inspector({ report }: { report: Report }) {
  const steps: Step[] = report.experiments?.E00?.examples ? [] : [];
  const e09 = report.experiments?.E09?.examples?.[0];
  return (
    <section>
      <h2>Token Inspector</h2>
      <p>Параллельные кандидаты RU / ZH / EN из сохранённого зонда E09 или живой генерации.</p>
      <pre>{JSON.stringify(e09 || { note: "нет сохранённого зонда" }, null, 2)}</pre>
      <p className="note">Продолжение с альтернативного токена доступно в локальном serve через Token Inspector API.</p>
      {steps.length === 0 ? null : null}
    </section>
  );
}

function Experiments({ report }: { report: Report }) {
  const experiments = report.experiments || {};
  return (
    <section>
      <h2>Experiments E00–E18</h2>
      <table>
        <thead>
          <tr>
            <th>ID</th>
            <th>Статус</th>
            <th>Выборка</th>
            <th>Модель</th>
          </tr>
        </thead>
        <tbody>
          {Array.from({ length: 19 }, (_, i) => `E${String(i).padStart(2, "0")}`).map((id) => (
            <tr key={id}>
              <td>{id}</td>
              <td>{experiments[id]?.hypothesis_status || "NOT_TESTED"}</td>
              <td>{experiments[id]?.suite || "—"}</td>
              <td>{experiments[id]?.model_id || "—"}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}

function Adaptation({ report }: { report: Report }) {
  const series = report.experiments?.E08?.metrics?.cost_preview || [];
  return (
    <section>
      <h2>Adaptation</h2>
      <p>Стоимость ограничения по шагам из E08. Снижение стоимости само по себе не считается распознаванием паттерна.</p>
      <pre>{JSON.stringify(series, null, 2)}</pre>
    </section>
  );
}

function Layers({ report }: { report: Report }) {
  const curve = report.experiments?.E11?.metrics?.curve || [];
  const lens = report.experiments?.E11?.metrics?.logit_lens || {};
  return (
    <section>
      <h2>Layers</h2>
      <table>
        <thead>
          <tr>
            <th>Слой</th>
            <th>CKA RU-ZH</th>
            <th>CKA RU-EN</th>
            <th>Retrieval RU-ZH</th>
            <th>Retrieval RU-EN</th>
          </tr>
        </thead>
        <tbody>
          {curve.map((row: any) => (
            <tr key={row.layer}>
              <td>{row.layer}</td>
              <td>{Number(row.cka_ru_zh).toFixed(3)}</td>
              <td>{Number(row.cka_ru_en).toFixed(3)}</td>
              <td>{Number(row.retrieval_ru_zh).toFixed(3)}</td>
              <td>{Number(row.retrieval_ru_en).toFixed(3)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <h3>Logit Lens</h3>
      <pre>{JSON.stringify(lens, null, 2)}</pre>
    </section>
  );
}

function Branches({ report }: { report: Report }) {
  const metrics = report.experiments?.E10?.metrics || {};
  return (
    <section>
      <h2>Branches</h2>
      <pre>{JSON.stringify(metrics, null, 2)}</pre>
    </section>
  );
}

function Vocab({ report }: { report: Report }) {
  const [q, setQ] = useState("");
  const [cat, setCat] = useState("ALL");
  const rows = report.vocab_browser || [];
  const filtered = useMemo(
    () =>
      rows.filter((row) => (cat === "ALL" || row.c === cat) && (!q || row.t.includes(q) || row.raw.includes(q) || String(row.id) === q)).slice(0, 200),
    [rows, q, cat],
  );
  return (
    <section>
      <h2>Браузер словаря</h2>
      <div className="row">
        <input placeholder="поиск" value={q} onChange={(e) => setQ(e.target.value)} />
        <select value={cat} onChange={(e) => setCat(e.target.value)}>
          {["ALL", "RU", "ZH", "EN", "NUM", "PUNCT", "SPACE", "MIXED", "BYTE", "SPECIAL", "OTHER"].map((c) => (
            <option key={c}>{c}</option>
          ))}
        </select>
      </div>
      <table>
        <thead>
          <tr>
            <th>ID</th>
            <th>Текст</th>
            <th>Категория</th>
            <th>Символы</th>
          </tr>
        </thead>
        <tbody>
          {filtered.map((row) => (
            <tr key={row.id}>
              <td>{row.id}</td>
              <td>{row.t}</td>
              <td>{row.c}</td>
              <td>{row.n}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}
