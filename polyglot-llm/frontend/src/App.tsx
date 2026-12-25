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
  vocab_browser?: { id: number; t: string; c: string; n: number; raw: string }[];
  hypotheses?: any;
};

const TABS = [
  ["report", "Отчёт"],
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
