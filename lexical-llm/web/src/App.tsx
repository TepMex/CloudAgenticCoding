import { useEffect, useMemo, useState } from "react";

type Item = {
  id: string;
  experiment_id?: string;
  profile_id?: string;
  source: string;
  output?: string;
  category?: string;
  kind?: string;
  protected_terms?: string[];
  steps?: Step[];
  metrics?: Record<string, any>;
};

type Step = {
  step: number;
  selected_token?: string;
  original_probability?: number;
  modified_probability?: number;
  constraint_pressure?: number;
  entropy_before?: number;
  entropy_after?: number;
  applied_penalty?: number | string;
  rollback?: boolean;
  top_candidates_before?: { id: number; text: string; p: number }[];
  top_candidates_after?: { id: number; text: string; p: number }[];
};

type Bundle = {
  doctor?: Record<string, any>;
  tokenizer?: Record<string, any>;
  report?: { runs?: any[]; hypotheses?: any[] };
  samples?: { config: any; items: Item[] }[];
  profiles?: Record<string, any>;
  dataset?: Item[];
};

const TABS = [
  ["overview", "Обзор"],
  ["compare", "Сравнение текстов"],
  ["inspector", "Token Inspector"],
  ["analytics", "Аналитика"],
  ["playground", "Playground"],
  ["blind", "Слепая оценка"],
  ["vocab", "Словарь"],
] as const;

function isHan(ch: string) {
  const c = ch.charCodeAt(0);
  return c >= 0x4e00 && c <= 0x9fff;
}

function paint(text: string, profile: any, protectedTerms: string[], byChar: boolean) {
  const knownChars = new Set<string>(profile?.known_characters || []);
  const knownWords = new Set<string>(profile?.known_words || []);
  const protectedSet = [...(protectedTerms || []), ...(profile?.protected_terms || [])].filter(Boolean).sort((a, b) => b.length - a.length);
  const explain = /（=.*?）|\(=.*?\)/g;
  const nodes: { t: string; cls: string }[] = [];
  let i = 0;
  while (i < text.length) {
    const rest = text.slice(i);
    const prot = protectedSet.find((term) => rest.startsWith(term));
    if (prot) {
      nodes.push({ t: prot, cls: "protected" });
      i += prot.length;
      continue;
    }
    const exp = rest.match(/^（=.*?）/);
    if (exp) {
      nodes.push({ t: exp[0], cls: "explain" });
      i += exp[0].length;
      continue;
    }
    if (byChar) {
      const ch = text[i];
      let cls = "";
      if (isHan(ch)) cls = knownChars.has(ch) || profile?.unrestricted ? "known" : "unknown";
      else if (/[A-Za-z]/.test(ch)) cls = "unknown";
      nodes.push({ t: ch, cls });
      i += 1;
      continue;
    }
    let taken = "";
    if (isHan(text[i])) {
      for (let L = Math.min(6, text.length - i); L >= 1; L--) {
        const piece = text.slice(i, i + L);
        if ([...piece].every(isHan) && (knownWords.has(piece) || (L === 1 && knownChars.has(piece)))) {
          taken = piece;
          break;
        }
      }
      if (!taken) {
        let j = i;
        while (j < text.length && isHan(text[j])) j++;
        taken = text.slice(i, j);
        const allKnown = [...taken].every((ch) => knownChars.has(ch) || profile?.unrestricted);
        nodes.push({ t: taken, cls: allKnown ? "partial" : "unknown" });
        i += taken.length;
        continue;
      }
      nodes.push({ t: taken, cls: "known" });
      i += taken.length;
      continue;
    }
    nodes.push({ t: text[i], cls: /[A-Za-z]/.test(text[i]) ? "unknown" : "" });
    i += 1;
  }
  return nodes;
}

async function loadBundle(): Promise<Bundle> {
  for (const url of ["./data/report.json", "/api/report"]) {
    try {
      const res = await fetch(url);
      if (res.ok) {
        const data = await res.json();
        if (data.samples || data.doctor || data.report) return data;
        return { report: data };
      }
    } catch {
      /* next */
    }
  }
  return {};
}

function mean(run: any, key: string) {
  return run?.aggregate?.[key]?.mean;
}

function BarChart({ rows, x, y }: { rows: { x: string; y: number }[]; x: string; y: string }) {
  const max = Math.max(0.001, ...rows.map((r) => r.y));
  return (
    <svg className="chart" viewBox="0 0 640 220" role="img" aria-label={`${x} → ${y}`}>
      {rows.map((r, i) => {
        const w = 600 / Math.max(rows.length, 1);
        const h = (r.y / max) * 160;
        return (
          <g key={r.x}>
            <rect x={20 + i * w} y={180 - h} width={Math.max(8, w - 8)} height={h} fill="#1f4e79" />
            <text x={20 + i * w} y={200} fontSize="10" fill="currentColor">{r.x}</text>
          </g>
        );
      })}
    </svg>
  );
}

export default function App() {
  const [tab, setTab] = useState<(typeof TABS)[number][0]>("overview");
  const [bundle, setBundle] = useState<Bundle>({});
  const [theme, setTheme] = useState<"light" | "dark">("light");
  const [live, setLive] = useState(false);
  const [sampleId, setSampleId] = useState("daily_003");
  const [byChar, setByChar] = useState(false);
  const [profileId, setProfileId] = useState("V1000");
  const [inspectorExp, setInspectorExp] = useState("E02");
  const [stepIdx, setStepIdx] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [playText, setPlayText] = useState("洗衣机甩干时声音很大，楼下的邻居却说没听见。");
  const [playExp, setPlayExp] = useState("E05");
  const [penalty, setPenalty] = useState(2);
  const [coverage, setCoverage] = useState(0.99);
  const [protectedTerms, setProtectedTerms] = useState("");
  const [playOut, setPlayOut] = useState<any>(null);
  const [blind, setBlind] = useState({ ease: "", natural: "", meaning: "", lost: "" });
  const [blindSaved, setBlindSaved] = useState(false);
  const [filterExp, setFilterExp] = useState("all");
  const [filterCat, setFilterCat] = useState("all");
  const [filterPhase, setFilterPhase] = useState("development");

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
  }, [theme]);

  useEffect(() => {
    loadBundle().then(setBundle);
    fetch("/api/health")
      .then(async (r) => {
        const type = r.headers.get("content-type") || "";
        if (!r.ok || !type.includes("application/json")) return;
        const data = await r.json();
        setLive(Boolean(data.ok));
      })
      .catch(() => setLive(false));
  }, []);

  const samples = bundle.samples || [];
  const runs = bundle.report?.runs || [];
  const hypotheses = bundle.report?.hypotheses || [];
  const profile = bundle.profiles?.[profileId] || {};
  const dataset = bundle.dataset || [];
  const currentSource = dataset.find((d) => d.id === sampleId) || dataset[0];
  const phases = Array.from(new Set(samples.map((s) => s.config?.phase).filter(Boolean)));
  const activePhase = phases.includes(filterPhase) ? filterPhase : (phases.includes("development") ? "development" : phases[0] || "smoke");
  const visibleSamples = samples.filter((s) => (!s.config?.phase || s.config.phase === activePhase) && (!s.config?.profile_id || s.config.profile_id === profileId));

  const compareRows = useMemo(() => {
    const rows: Item[] = [];
    for (const sample of visibleSamples) {
      for (const item of sample.items || []) {
        if (item.id === (currentSource?.id || sampleId)) rows.push(item);
      }
    }
    return rows;
  }, [visibleSamples, currentSource, sampleId]);

  const inspectorItem = compareRows.find((r) => r.experiment_id === inspectorExp) || compareRows.find((r) => (r.steps || []).length);
  const steps = inspectorItem?.steps || [];

  useEffect(() => {
    if (!playing) return;
    const id = window.setInterval(() => {
      setStepIdx((v) => (v + 1 >= steps.length ? 0 : v + 1));
    }, 700);
    return () => window.clearInterval(id);
  }, [playing, steps.length]);

  const analyticsRows = visibleSamples
    .map((s) => {
      const items = (s.items || []).filter((it) => filterCat === "all" || it.category === filterCat);
      const cc = items.map((it) => it.metrics?.character_coverage).filter((x) => typeof x === "number") as number[];
      const wc = items.map((it) => it.metrics?.jieba_word_coverage ?? it.metrics?.word_coverage).filter((x) => typeof x === "number") as number[];
      const fp = items.map((it) => it.metrics?.fact_preservation ?? it.facts?.fact_preservation).filter((x) => typeof x === "number") as number[];
      const sim = items.map((it) => it.metrics?.semantic_similarity).filter((x) => typeof x === "number") as number[];
      const avg = (xs: number[]) => (xs.length ? xs.reduce((a, b) => a + b, 0) / xs.length : 0);
      return {
        exp: s.config?.experiment_id,
        profile: s.config?.profile_id,
        cc: avg(cc),
        wc: avg(wc),
        fp: avg(fp),
        sim: avg(sim),
        n: items.length,
      };
    })
    .filter((r) => filterExp === "all" || r.exp === filterExp);

  const penaltyRows = ["E03", "E04", "E05", "E06", "E07", "E08"].map((exp) => {
    const row = analyticsRows.find((r) => r.exp === exp);
    return { exp, penalty: { E03: 0.5, E04: 1, E05: 2, E06: 3, E07: 5, E08: 8 }[exp], ...(row || { cc: 0, wc: 0, fp: 0, sim: 0 }) };
  });

  async function runPlayground() {
    if (!live) {
      setPlayOut({ note: "Локальный backend недоступен. Показаны только сохранённые результаты." });
      return;
    }
    const res = await fetch("/api/generate", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        text: playText,
        profile_id: profileId,
        experiment_id: playExp,
        penalty,
        target_coverage: coverage,
        protected_terms: protectedTerms.split(/[,，\s]+/).filter(Boolean),
      }),
    });
    setPlayOut(await res.json());
  }

  function exportPlay(kind: "txt" | "html" | "json") {
    const text = playOut?.output || "";
    const blob =
      kind === "json"
        ? new Blob([JSON.stringify(playOut, null, 2)], { type: "application/json" })
        : kind === "html"
          ? new Blob([`<meta charset="utf-8"><p>${text}</p>`], { type: "text/html" })
          : new Blob([text], { type: "text/plain" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = `adaptation.${kind}`;
    a.click();
  }

  const blindPair = useMemo(() => {
    const a = compareRows.find((r) => r.experiment_id === "E01");
    const b = compareRows.find((r) => r.experiment_id === "E02") || compareRows.find((r) => r.experiment_id === "E05");
    const flip = (sampleId.charCodeAt(sampleId.length - 1) || 0) % 2 === 0;
    return flip ? { A: a, B: b } : { A: b, B: a };
  }, [compareRows, sampleId]);

  return (
    <div className="page">
      <header>
        <div className="eyebrow">Исследовательская лаборатория</div>
        <h1>lexical-llm</h1>
        <p className="lead">
          Персонализированное упрощение китайского текста ограничением декодирования. Статический отчёт работает без модели;
          живая генерация требует локальный сервер.
        </p>
        <div className="row">
          <button onClick={() => setTheme(theme === "light" ? "dark" : "light")}>{theme === "light" ? "Тёмная тема" : "Светлая тема"}</button>
          <span className="muted">{live ? "Backend доступен" : "Статический режим"}</span>
        </div>
      </header>
      <nav>
        {TABS.map(([id, label]) => (
          <button key={id} className={tab === id ? "active" : ""} onClick={() => setTab(id)}>
            {label}
          </button>
        ))}
      </nav>

      {tab === "overview" && (
        <main>
          <div className="cards">
            <article><div className="muted">Модель</div><strong>{bundle.doctor?.model_id || "нет данных"}</strong></article>
            <article><div className="muted">Профиль</div><strong>V1000</strong></article>
            <article><div className="muted">Сохранённых прогонов</div><strong>{runs.length}</strong></article>
            <article><div className="muted">Целевой протокол</div><strong>{String(bundle.doctor?.target_protocol ?? false)}</strong></article>
          </div>
          <h2>Выводы</h2>
          <p>На development V1000 Hard Mask дал 100% покрытия иероглифов, но в 30 из 69 ответов появилась латиница, а автоматическое сохранение фактов упало с 0.670 у Prompt Only до 0.522. Soft Mask и Dynamic Mask почти не сдвинули покрытие. Constraint pressure у E11 не предсказал потерю фактов. Человеческой оценки нет, целевой GPU-протокол не измерялся.</p>
          <h2>Таблица лидеров</h2>
          <table>
            <thead><tr><th>Фаза</th><th>Эксперимент</th><th>Профиль</th><th>CC</th><th>WC</th><th>Факты</th></tr></thead>
            <tbody>
              {runs.map((run, i) => (
                <tr key={i}>
                  <td>{run.config?.phase}</td>
                  <td>{run.config?.experiment_id}</td>
                  <td>{run.config?.profile_id}</td>
                  <td>{mean(run, "character_coverage")?.toFixed?.(3) ?? "—"}</td>
                  <td>{mean(run, "word_coverage")?.toFixed?.(3) ?? "—"}</td>
                  <td>{mean(run, "fact_preservation")?.toFixed?.(3) ?? "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <h2>Гипотезы</h2>
          <ul>
            {hypotheses.map((h: any) => (
              <li key={h.id}><strong>{h.id}</strong> {h.status} — {h.statement}</li>
            ))}
          </ul>
        </main>
      )}

      {tab === "compare" && (
        <main>
          <div className="row">
            <select value={activePhase} onChange={(e) => setFilterPhase(e.target.value)}>
              {phases.map((phase) => <option key={phase}>{phase}</option>)}
            </select>
            <select value={sampleId} onChange={(e) => setSampleId(e.target.value)}>
              {dataset.map((d) => <option key={d.id} value={d.id}>{d.id}</option>)}
            </select>
            <select value={profileId} onChange={(e) => setProfileId(e.target.value)}>
              {Object.keys(bundle.profiles || { V1000: {} }).map((id) => <option key={id}>{id}</option>)}
            </select>
            <button onClick={() => setByChar(!byChar)}>{byChar ? "Сейчас: иероглифы" : "Сейчас: слова"}</button>
          </div>
          <p className="legend">
            <span className="tok known">знакомое</span>
            <span className="tok partial">известные знаки, неизвестное слово</span>
            <span className="tok unknown">неизвестный знак</span>
            <span className="tok protected">защищённый термин</span>
            <span className="tok explain">пояснение</span>
          </p>
          <article>
            <div className="muted">Оригинал</div>
            <div className="zh">{paint(currentSource?.source || "", profile, currentSource?.protected_terms || [], byChar).map((n, i) => <span key={i} className={`tok ${n.cls}`} title={n.t}>{n.t}</span>)}</div>
          </article>
          {!compareRows.length && <p>Для выбранных фазы, профиля и примера сохранённых генераций нет.</p>}
          {compareRows.map((row) => (
            <article key={`${row.experiment_id}-${row.id}`}>
              <div className="muted">{row.experiment_id} · покрытие иероглифов {(row.metrics?.character_coverage ?? 0).toFixed?.(3)} · латиница в CC не входит</div>
              <div className="zh">{paint(row.output || "", profile, row.protected_terms || [], byChar).map((n, i) => <span key={i} className={`tok ${n.cls}`} title={`${n.t}`}>{n.t}</span>)}</div>
            </article>
          ))}
        </main>
      )}

      {tab === "inspector" && (
        <main>
          <div className="row">
            <select value={inspectorExp} onChange={(e) => { setInspectorExp(e.target.value); setStepIdx(0); }}>
              {["E01", "E02", "E05", "E11", "E12", "E13"].map((id) => <option key={id}>{id}</option>)}
            </select>
            <button onClick={() => setStepIdx(Math.max(0, stepIdx - 1))}>Назад</button>
            <button onClick={() => setStepIdx(Math.min(steps.length - 1, stepIdx + 1))}>Вперёд</button>
            <button onClick={() => setPlaying(!playing)}>{playing ? "Пауза" : "Анимация"}</button>
            <span>шаг {steps.length ? stepIdx + 1 : 0} / {steps.length}</span>
          </div>
          {!steps.length && <p>Для этого примера шаговая телеметрия не сохранена.</p>}
          {steps[stepIdx] && (
            <article>
              <p className="zh">Выбрано: {steps[stepIdx].selected_token}</p>
              <p>Constraint pressure: {steps[stepIdx].constraint_pressure?.toFixed(3)} · энтропия {steps[stepIdx].entropy_before?.toFixed(3)} → {steps[stepIdx].entropy_after?.toFixed(3)}</p>
              <p>Штраф: {String(steps[stepIdx].applied_penalty)} · откат: {String(steps[stepIdx].rollback)}</p>
              <div className="row">
                <div>
                  <h3>Top-10 до ограничения</h3>
                  <ul>{(steps[stepIdx].top_candidates_before || []).map((c) => <li key={c.id}>{c.text} · {c.p.toFixed(3)}</li>)}</ul>
                </div>
                <div>
                  <h3>Top-10 после ограничения</h3>
                  <ul>{(steps[stepIdx].top_candidates_after || []).map((c) => <li key={c.id}>{c.text} · {c.p.toFixed(3)}</li>)}</ul>
                </div>
              </div>
            </article>
          )}
        </main>
      )}

      {tab === "analytics" && (
        <main>
          <div className="row">
            <select value={activePhase} onChange={(e) => setFilterPhase(e.target.value)}>
              {phases.map((phase) => <option key={phase}>{phase}</option>)}
            </select>
            <select value={profileId} onChange={(e) => setProfileId(e.target.value)}>
              {Object.keys(bundle.profiles || { V1000: {} }).map((id) => <option key={id}>{id}</option>)}
            </select>
            <select value={filterExp} onChange={(e) => setFilterExp(e.target.value)}>
              <option value="all">все стратегии</option>
              {Array.from(new Set(visibleSamples.map((s) => s.config?.experiment_id))).map((id) => <option key={id}>{id}</option>)}
            </select>
            <select value={filterCat} onChange={(e) => setFilterCat(e.target.value)}>
              <option value="all">все категории</option>
              {["daily", "dialogue", "nature", "emotion", "action", "abstract", "fantasy", "grammar"].map((c) => <option key={c}>{c}</option>)}
            </select>
          </div>
          <h3>1. Penalty → Character Coverage</h3>
          {penaltyRows.some((r) => r.n) ? <BarChart rows={penaltyRows.filter((r) => r.n).map((r) => ({ x: String(r.penalty), y: r.cc || 0 }))} x="penalty" y="CC" /> : <p className="muted">Для текущего фильтра нет серии мягких штрафов E03–E08.</p>}
          <h3>2. Penalty → Word Coverage</h3>
          {penaltyRows.some((r) => r.n) ? <BarChart rows={penaltyRows.filter((r) => r.n).map((r) => ({ x: String(r.penalty), y: r.wc || 0 }))} x="penalty" y="WC" /> : <p className="muted">Для текущего фильтра нет серии мягких штрафов E03–E08.</p>}
          <h3>3. Penalty → Semantic Similarity</h3>
          {penaltyRows.some((r) => r.n) ? <BarChart rows={penaltyRows.filter((r) => r.n).map((r) => ({ x: String(r.penalty), y: r.sim || 0 }))} x="penalty" y="sim" /> : <p className="muted">Для текущего фильтра нет серии мягких штрафов E03–E08.</p>}
          <h3>4. Penalty → Fact Preservation</h3>
          {penaltyRows.some((r) => r.n) ? <BarChart rows={penaltyRows.filter((r) => r.n).map((r) => ({ x: String(r.penalty), y: r.fp || 0 }))} x="penalty" y="facts" /> : <p className="muted">Для текущего фильтра нет серии мягких штрафов E03–E08.</p>}
          <h3>5–6. Размер словаря → качество и скорость</h3>
          <p className="muted">Сейчас сохранены прогоны профиля V1000. Сравнение V500/V2000 появится после следующих фаз.</p>
          <h3>7. Coverage → Semantic Quality</h3>
          <BarChart rows={analyticsRows.filter((r) => r.n).map((r) => ({ x: r.exp, y: r.fp }))} x="strategy" y="facts" />
          <h3>8. Constraint Pressure → Error Rate</h3>
          <BarChart rows={visibleSamples.filter((s) => filterExp === "all" || s.config?.experiment_id === filterExp).map((s) => {
            const corr = s.aggregate?.pressure_vs_fact_loss?.rho;
            return { x: s.config?.experiment_id, y: typeof corr === "number" ? Math.abs(corr) : 0 };
          })} x="strategy" y="|rho|" />
          <p className="muted">Столбец показывает |Spearman ρ| между constraint pressure и потерей фактов. Это автоматическая корреляция, не человеческая ошибка понимания.</p>
          <h3>9. Pareto frontier</h3>
          <table>
            <thead><tr><th>Стратегия</th><th>CC</th><th>Факты</th></tr></thead>
            <tbody>{analyticsRows.filter((r) => r.n).map((r) => <tr key={r.exp}><td>{r.exp}</td><td>{r.cc.toFixed(3)}</td><td>{typeof r.fp === "number" ? r.fp.toFixed(3) : "—"}</td></tr>)}</tbody>
          </table>
          <h3>10. Heatmap «Размер словаря × Penalty»</h3>
          <p className="muted">Heatmap по нескольким размерам словаря появится после прогонов V500 и V2000. Сейчас доступен только V1000.</p>
          <h3>11. Покрытие иероглифов</h3>
          <BarChart rows={analyticsRows.filter((r) => r.n).map((r) => ({ x: r.exp, y: r.cc }))} x="strategy" y="coverage" />
          <h3>12. Длина текста</h3>
          <BarChart rows={visibleSamples.filter((s) => filterExp === "all" || s.config?.experiment_id === filterExp).map((s) => {
            const items = (s.items || []).filter((it) => filterCat === "all" || it.category === filterCat);
            const ratios = items.map((it) => it.metrics?.length_ratio).filter((x) => typeof x === "number") as number[];
            const avg = ratios.length ? ratios.reduce((a, b) => a + b, 0) / ratios.length : 0;
            return { x: s.config?.experiment_id, y: avg };
          })} x="strategy" y="length" />
          <p className="muted">Шаговая телеметрия сохранялась для E01, E02, E05, E11, E12 и E13. У остальных стратегий pressure не записан.</p>
          <h3>Constraint pressure по стратегиям</h3>
          <BarChart rows={visibleSamples.filter((s) => filterExp === "all" || s.config?.experiment_id === filterExp).map((s) => {
            const items = (s.items || []).filter((it) => filterCat === "all" || it.category === filterCat);
            const vals = items.map((it) => it.metrics?.mean_constraint_pressure).filter((x) => typeof x === "number") as number[];
            const avg = vals.length ? vals.reduce((a, b) => a + b, 0) / vals.length : 0;
            return { x: s.config?.experiment_id, y: avg };
          })} x="strategy" y="pressure" />
        </main>
      )}

      {tab === "playground" && (
        <main>
          <textarea value={playText} onChange={(e) => setPlayText(e.target.value)} />
          <div className="row">
            <select value={playExp} onChange={(e) => setPlayExp(e.target.value)}>
              {Array.from({ length: 23 }, (_, i) => `E${String(i).padStart(2, "0")}`).map((id) => <option key={id}>{id}</option>)}
            </select>
            <label>penalty <input type="range" min={0} max={12} step={0.5} value={penalty} onChange={(e) => setPenalty(Number(e.target.value))} /> {penalty}</label>
            <label>покрытие <input type="range" min={0.9} max={1} step={0.01} value={coverage} onChange={(e) => setCoverage(Number(e.target.value))} /> {coverage}</label>
            <input placeholder="защищённые термины" value={protectedTerms} onChange={(e) => setProtectedTerms(e.target.value)} />
            <button onClick={runPlayground}>Запустить адаптацию</button>
          </div>
          {playOut && (
            <article>
              <div className="zh">{playOut.output || playOut.note}</div>
              {(playOut.metrics?.unknown_words || []).length > 0 && <p>Неизвестные слова: {(playOut.metrics?.unknown_words || []).join("、")}</p>}
              <div className="row">
                <button onClick={() => exportPlay("txt")}>TXT</button>
                <button onClick={() => exportPlay("html")}>HTML</button>
                <button onClick={() => exportPlay("json")}>JSON</button>
              </div>
            </article>
          )}
        </main>
      )}

      {tab === "blind" && (
        <main>
          <article>
            <div className="muted">Оригинал</div>
            <div className="zh">{currentSource?.source}</div>
          </article>
          <div className="cards">
            <article><div className="muted">Вариант A</div><div className="zh">{blindPair.A?.output || "нет данных"}</div></article>
            <article><div className="muted">Вариант B</div><div className="zh">{blindPair.B?.output || "нет данных"}</div></article>
          </div>
          <div className="row">
            <label>Легче понять <select value={blind.ease} onChange={(e) => setBlind({ ...blind, ease: e.target.value })}><option value="">—</option><option>A</option><option>B</option></select></label>
            <label>Естественнее <select value={blind.natural} onChange={(e) => setBlind({ ...blind, natural: e.target.value })}><option value="">—</option><option>A</option><option>B</option></select></label>
            <label>Ближе к смыслу <select value={blind.meaning} onChange={(e) => setBlind({ ...blind, meaning: e.target.value })}><option value="">—</option><option>A</option><option>B</option></select></label>
          </div>
          <textarea placeholder="Какие детали потеряны?" value={blind.lost} onChange={(e) => setBlind({ ...blind, lost: e.target.value })} />
          <button onClick={() => {
            const prev = JSON.parse(localStorage.getItem("lexical-blind") || "[]");
            prev.push({ sampleId, ...blind, ts: Date.now() });
            localStorage.setItem("lexical-blind", JSON.stringify(prev));
            setBlindSaved(true);
          }}>Сохранить локально</button>
          {blindSaved && <span className="muted">Оценка сохранена локально.</span>}
          <button onClick={() => {
            const blob = new Blob([localStorage.getItem("lexical-blind") || "[]"], { type: "application/json" });
            const a = document.createElement("a");
            a.href = URL.createObjectURL(blob);
            a.download = "blind-eval.json";
            a.click();
          }}>Экспорт</button>
        </main>
      )}

      {tab === "vocab" && (
        <main>
          <div className="cards">
            <article><div className="muted">Знакомые иероглифы</div><strong>{(profile.known_characters || []).length}</strong></article>
            <article><div className="muted">Знакомые слова</div><strong>{(profile.known_words || []).length}</strong></article>
            <article><div className="muted">Доля разрешённых токенов</div><strong>{bundle.tokenizer?.profiles?.[profileId]?.allowed_fraction?.toFixed?.(3) ?? "—"}</strong></article>
          </div>
          <h3>Слова из знакомых знаков, которых нет в словаре слов</h3>
          <p>По анализу токенизатора: {bundle.tokenizer?.profiles?.[profileId]?.unknown_words_from_known_characters ?? "—"} многосимвольных токенов.</p>
          <h3>Частые неизвестные слова в сохранённых результатах</h3>
          <p className="muted">Список ниже собран по текущему примеру и фазе {activePhase}.</p>
          <p className="zh">{Array.from(new Set(compareRows.flatMap((r) => r.metrics?.unknown_words || []))).slice(0, 40).join("、") || "нет данных"}</p>
        </main>
      )}
    </div>
  );
}
