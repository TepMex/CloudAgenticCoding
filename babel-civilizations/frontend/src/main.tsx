import React, { useEffect, useMemo, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import "./app.css";

const SECTIONS = [
  "Обзор",
  "Мир",
  "Агенты",
  "Коммуникация",
  "Словарь",
  "Семантика",
  "Грамматика",
  "Эволюция",
  "Цивилизации",
  "Эксперименты",
  "Аналитика",
  "Системные ресурсы",
  "Настройки",
] as const;

type Section = (typeof SECTIONS)[number];

type Snapshot = {
  step: number;
  status: string;
  scenario: string;
  intervened: boolean;
  accuracy: number;
  stats: Record<string, number>;
  messages: { step: number; symbols: number[]; text: string; success: boolean }[];
  bodies: { id: number; label: string; kind: string; x: number; y: number; radius: number; heading: number; color: number[] }[];
  agents: {
    id: number;
    role: string;
    energy: number;
    hidden: number[];
    vision: number[];
    vision_w: number;
    vision_h: number;
    hearing: number[];
    touch: number[];
    last_action: string;
    reward_history: number[];
  }[];
  vocabulary: { symbol: number; word: string; count: number; best_attribute: string; best_value: number; confidence: number }[];
  world_width: number;
  world_height: number;
  semantics: [number, number][];
  grammar: [string, number][];
  generation: number;
  notes: string[];
};

type LiveItem = { id: string; snapshot: Snapshot };

function token(): string {
  return localStorage.getItem("babel-token") || "";
}

async function api(path: string, init?: RequestInit) {
  const headers = new Headers(init?.headers);
  if (token()) headers.set("Authorization", `Bearer ${token()}`);
  headers.set("Content-Type", "application/json");
  const res = await fetch(path, { ...init, headers });
  if (!res.ok) throw new Error(await res.text());
  const type = res.headers.get("content-type") || "";
  if (type.includes("application/json")) return res.json();
  return res.text();
}

function App() {
  const [section, setSection] = useState<Section>("Обзор");
  const [items, setItems] = useState<LiveItem[]>([]);
  const [selected, setSelected] = useState<string>("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [resources, setResources] = useState<any>(null);
  const [settings, setSettings] = useState<any>(null);
  const [overview, setOverview] = useState<any>(null);

  useEffect(() => {
    let closed = false;
    let socket: WebSocket | null = null;
    const connect = () => {
      const proto = location.protocol === "https:" ? "wss" : "ws";
      socket = new WebSocket(`${proto}://${location.host}/api/ws`);
      socket.onmessage = (ev) => {
        const data = JSON.parse(ev.data);
        setItems(data.experiments || []);
      };
      socket.onclose = () => {
        if (!closed) setTimeout(connect, 1200);
      };
    };
    connect();
    const timer = setInterval(() => {
      api("/api/overview").then(setOverview).catch((e) => setError(String(e)));
      api("/api/resources").then(setResources).catch(() => undefined);
      api("/api/settings").then(setSettings).catch(() => undefined);
    }, 2000);
    return () => {
      closed = true;
      socket?.close();
      clearInterval(timer);
    };
  }, []);

  const current = items.find((item) => item.id === selected) || items[0];
  useEffect(() => {
    if (!selected && items[0]) setSelected(items[0].id);
  }, [items, selected]);

  return (
    <div className="shell">
      <aside>
        <div className="brand">Babel</div>
        <div className="sub">лаборатория языка</div>
        {SECTIONS.map((name) => (
          <button key={name} className={section === name ? "nav active" : "nav"} onClick={() => { setSection(name); setNotice(""); setError(""); }}>
            {name}
          </button>
        ))}
      </aside>
      <main>
        <header>
          <div>
            <h1>{section}</h1>
            <p>{current ? `${current.snapshot.scenario} · шаг ${current.snapshot.step}` : "нет активных экспериментов"}</p>
          </div>
          <select value={current?.id || ""} onChange={(e) => setSelected(e.target.value)}>
            {items.map((item) => (
              <option key={item.id} value={item.id}>
                {item.snapshot.scenario} · {item.id.slice(0, 8)}
              </option>
            ))}
          </select>
        </header>
        {error ? <div className="error">{error}</div> : null}
        {notice ? <div className="notice">{notice}</div> : null}
        {section === "Обзор" && <Overview overview={overview} items={items} />}
        {section === "Мир" && <WorldView snap={current?.snapshot} id={current?.id} onError={setError} onNotice={setNotice} />}
        {section === "Агенты" && <Agents snap={current?.snapshot} />}
        {section === "Коммуникация" && <Messages snap={current?.snapshot} />}
        {section === "Словарь" && <Vocabulary snap={current?.snapshot} />}
        {section === "Семантика" && <Semantics snap={current?.snapshot} />}
        {section === "Грамматика" && <Grammar snap={current?.snapshot} />}
        {section === "Эволюция" && <Evolution snap={current?.snapshot} />}
        {section === "Цивилизации" && <Civilizations items={items} />}
        {section === "Эксперименты" && <Experiments items={items} onSelect={setSelected} onError={setError} onNotice={setNotice} />}
        {section === "Аналитика" && <Analytics snap={current?.snapshot} id={current?.id} />}
        {section === "Системные ресурсы" && <Resources data={resources} />}
        {section === "Настройки" && <Settings data={settings} />}
      </main>
    </div>
  );
}

function Overview({ overview, items }: { overview: any; items: LiveItem[] }) {
  return (
    <div className="grid">
      <Card title="Активные эксперименты" value={String(overview?.count ?? items.length)} />
      <Card title="Время работы, с" value={String(overview?.uptime_seconds ?? 0)} />
      <Card title="Точность" value={items[0] ? items[0].snapshot.accuracy.toFixed(3) : "—"} />
      <div className="panel wide">
        <h2>Запуски</h2>
        <table>
          <thead>
            <tr><th>Сценарий</th><th>Шаг</th><th>Точность</th><th>Статус</th></tr>
          </thead>
          <tbody>
            {items.map((item) => (
              <tr key={item.id}>
                <td>{item.snapshot.scenario}</td>
                <td>{item.snapshot.step}</td>
                <td>{item.snapshot.accuracy.toFixed(3)}</td>
                <td>{item.snapshot.status}{item.snapshot.intervened ? " · вмешательство" : ""}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

function Card({ title, value }: { title: string; value: string }) {
  return (
    <div className="panel">
      <div className="muted">{title}</div>
      <div className="big">{value}</div>
    </div>
  );
}

function WorldView({ snap, id, onError, onNotice }: { snap?: Snapshot; id?: string; onError: (s: string) => void; onNotice: (s: string) => void }) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const [scale, setScale] = useState(4);
  const [offset, setOffset] = useState({ x: 20, y: 20 });
  const [follow, setFollow] = useState(false);
  const [selectedAgent, setSelectedAgent] = useState<number | null>(null);
  const drag = useRef<{ x: number; y: number } | null>(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas || !snap) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    ctx.fillStyle = "#10151c";
    ctx.fillRect(0, 0, canvas.width, canvas.height);
    const agent = snap.bodies.find((b) => b.kind === "Agent");
    const ox = follow && agent ? canvas.width / 2 - agent.x * scale : offset.x;
    const oy = follow && agent ? canvas.height / 2 - agent.y * scale : offset.y;
    ctx.strokeStyle = "#243140";
    ctx.strokeRect(ox, oy, snap.world_width * scale, snap.world_height * scale);
    for (const body of snap.bodies) {
      ctx.beginPath();
      ctx.fillStyle = `rgb(${body.color.map((c) => Math.round(c * 255)).join(",")})`;
      ctx.arc(ox + body.x * scale, oy + body.y * scale, Math.max(3, body.radius * scale), 0, Math.PI * 2);
      ctx.fill();
      if (body.kind === "Agent") {
        ctx.strokeStyle = selectedAgent === body.id ? "#f0c36a" : "#8fd3c8";
        ctx.beginPath();
        ctx.moveTo(ox + body.x * scale, oy + body.y * scale);
        ctx.lineTo(ox + (body.x + Math.cos(body.heading) * 6) * scale, oy + (body.y + Math.sin(body.heading) * 6) * scale);
        ctx.stroke();
        ctx.beginPath();
        ctx.strokeStyle = "rgba(143,211,200,0.35)";
        ctx.moveTo(ox + body.x * scale, oy + body.y * scale);
        ctx.arc(ox + body.x * scale, oy + body.y * scale, 18 * scale * 0.35, body.heading - 0.8, body.heading + 0.8);
        ctx.stroke();
      }
    }
    const sender = snap.bodies.find((b) => b.kind === "Agent");
    const receiver = snap.bodies.filter((b) => b.kind === "Agent")[1];
    if (sender && receiver) {
      ctx.strokeStyle = "rgba(232, 196, 122, 0.7)";
      ctx.beginPath();
      ctx.moveTo(ox + sender.x * scale, oy + sender.y * scale);
      ctx.lineTo(ox + receiver.x * scale, oy + receiver.y * scale);
      ctx.stroke();
    }
    const last = snap.messages[snap.messages.length - 1];
    if (last && sender) {
      ctx.fillStyle = "#e8e2d6";
      ctx.fillText(last.text, ox + sender.x * scale + 8, oy + sender.y * scale - 8);
    }
  }, [snap, scale, offset, follow, selectedAgent]);

  return (
    <div className="panel">
      <div className="toolbar">
        <button onClick={() => setScale((s) => Math.min(12, s + 0.5))}>Масштаб +</button>
        <button onClick={() => setScale((s) => Math.max(1.5, s - 0.5))}>Масштаб −</button>
        <button onClick={() => setFollow((v) => !v)}>{follow ? "Не следовать" : "Следовать за агентом"}</button>
        <button onClick={() => id && api(`/api/experiments/${id}/pause`, { method: "POST", body: "{}" }).then(() => { onError(""); onNotice("Эксперимент приостановлен"); }).catch((e) => { onNotice(""); onError(String(e)); })}>Пауза</button>
        <button onClick={() => id && api(`/api/experiments/${id}/step`, { method: "POST", body: "{}" }).then(() => { onError(""); onNotice("Выполнен один шаг"); }).catch((e) => { onNotice(""); onError(String(e)); })}>Шаг</button>
      </div>
      <canvas
        ref={canvasRef}
        width={900}
        height={560}
        onWheel={(e) => setScale((s) => Math.max(1.5, Math.min(12, s + (e.deltaY > 0 ? -0.3 : 0.3))))}
        onMouseDown={(e) => { drag.current = { x: e.clientX, y: e.clientY }; }}
        onMouseMove={(e) => {
          if (!drag.current) return;
          const dx = e.clientX - drag.current.x;
          const dy = e.clientY - drag.current.y;
          drag.current = { x: e.clientX, y: e.clientY };
          setOffset((o) => ({ x: o.x + dx, y: o.y + dy }));
        }}
        onMouseUp={() => { drag.current = null; }}
        onClick={(e) => {
          if (!snap) return;
          const rect = (e.target as HTMLCanvasElement).getBoundingClientRect();
          const x = e.clientX - rect.left;
          const y = e.clientY - rect.top;
          const hit = snap.bodies.find((b) => Math.hypot(offset.x + b.x * scale - x, offset.y + b.y * scale - y) < 12);
          if (hit?.kind === "Agent") setSelectedAgent(hit.id);
        }}
      />
      <p className="muted">Поле зрения, линии коммуникации и последнее сообщение показаны поверх мира. Выбранный агент: {selectedAgent ?? "нет"}</p>
      {snap?.agents[0] ? <SensorImage agent={snap.agents[0]} /> : null}
    </div>
  );
}

function SensorImage({ agent }: { agent: Snapshot["agents"][number] }) {
  const ref = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const canvas = ref.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    const w = agent.vision_w || 16;
    const h = agent.vision_h || 16;
    const img = ctx.createImageData(w, h);
    for (let i = 0; i < w * h; i++) {
      img.data[i * 4] = Math.round((agent.vision[i * 3] || 0) * 255);
      img.data[i * 4 + 1] = Math.round((agent.vision[i * 3 + 1] || 0) * 255);
      img.data[i * 4 + 2] = Math.round((agent.vision[i * 3 + 2] || 0) * 255);
      img.data[i * 4 + 3] = 255;
    }
    const tmp = document.createElement("canvas");
    tmp.width = w;
    tmp.height = h;
    tmp.getContext("2d")?.putImageData(img, 0, 0);
    ctx.imageSmoothingEnabled = false;
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    ctx.drawImage(tmp, 0, 0, canvas.width, canvas.height);
  }, [agent]);
  return (
    <div>
      <div className="muted">Пиксели сенсора отправителя</div>
      <canvas ref={ref} width={160} height={160} className="sensor" />
    </div>
  );
}

function Agents({ snap }: { snap?: Snapshot }) {
  const [id, setId] = useState<number | null>(null);
  const agent = snap?.agents.find((a) => a.id === id) || snap?.agents[0];
  return (
    <div className="grid">
      <div className="panel">
        {(snap?.agents || []).map((a) => (
          <button key={a.id} className="nav" onClick={() => setId(a.id)}>{a.role} #{a.id}</button>
        ))}
      </div>
      {agent ? (
        <div className="panel wide">
          <h2>{agent.role}</h2>
          <p>Энергия: {agent.energy.toFixed(2)}</p>
          <p>Последнее действие: {agent.last_action}</p>
          <p>Слух: {agent.hearing.map((v) => v.toFixed(2)).join(" ")}</p>
          <p>Осязание: {agent.touch.map((v) => v.toFixed(2)).join(" ")}</p>
          <p>Скрытое состояние: {agent.hidden.map((v) => v.toFixed(2)).join(" ")}</p>
          <SensorImage agent={agent} />
          <Chart values={agent.reward_history} />
        </div>
      ) : <div className="panel">Нет данных агента</div>}
    </div>
  );
}

function Messages({ snap }: { snap?: Snapshot }) {
  return (
    <div className="panel">
      <table>
        <thead><tr><th>Шаг</th><th>Символы</th><th>Запись</th><th>Успех</th></tr></thead>
        <tbody>
          {(snap?.messages || []).slice().reverse().map((m, i) => (
            <tr key={i}>
              <td>{m.step}</td>
              <td>{m.symbols.join(" ")}</td>
              <td>{m.text}</td>
              <td>{m.success ? "да" : "нет"}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function Vocabulary({ snap }: { snap?: Snapshot }) {
  return (
    <div className="panel">
      <p className="muted">Интерпретации вычисляются только для наблюдения и не участвуют в обучении.</p>
      <table>
        <thead><tr><th>Символ</th><th>Запись</th><th>Частота</th><th>Гипотеза</th><th>Уверенность</th></tr></thead>
        <tbody>
          {(snap?.vocabulary || []).map((v) => (
            <tr key={v.symbol}>
              <td>{v.symbol}</td>
              <td>{v.word}</td>
              <td>{v.count}</td>
              <td>{v.best_attribute} = {v.best_value}</td>
              <td>{v.confidence.toFixed(2)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function Semantics({ snap }: { snap?: Snapshot }) {
  const ref = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const canvas = ref.current;
    if (!canvas || !snap) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    ctx.fillStyle = "#10151c";
    ctx.fillRect(0, 0, canvas.width, canvas.height);
    const pts = snap.semantics;
    if (!pts.length) return;
    const xs = pts.map((p) => p[0]);
    const ys = pts.map((p) => p[1]);
    const minx = Math.min(...xs), maxx = Math.max(...xs), miny = Math.min(...ys), maxy = Math.max(...ys);
    pts.forEach((p, i) => {
      const x = 20 + ((p[0] - minx) / Math.max(1e-3, maxx - minx)) * (canvas.width - 40);
      const y = 20 + ((p[1] - miny) / Math.max(1e-3, maxy - miny)) * (canvas.height - 40);
      ctx.fillStyle = ["#8fd3c8", "#e8c47a", "#d98b8b", "#9aa7d8"][i % 4];
      ctx.beginPath();
      ctx.arc(x, y, 4, 0, Math.PI * 2);
      ctx.fill();
    });
  }, [snap]);
  return <div className="panel"><canvas ref={ref} width={720} height={420} /></div>;
}

function Grammar({ snap }: { snap?: Snapshot }) {
  return (
    <div className="panel">
      <table>
        <thead><tr><th>Конструкция</th><th>Частота</th></tr></thead>
        <tbody>
          {(snap?.grammar || []).map(([name, count]) => (
            <tr key={name}><td>{name}</td><td>{count}</td></tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function Evolution({ snap }: { snap?: Snapshot }) {
  return (
    <div className="panel">
      <p>Поколение: {snap?.generation ?? 0}</p>
      <ul>{(snap?.notes || []).map((n, i) => <li key={i}>{n}</li>)}</ul>
    </div>
  );
}

function Civilizations({ items }: { items: LiveItem[] }) {
  return (
    <div className="panel">
      <table>
        <thead><tr><th>Запуск</th><th>Сценарий</th><th>Точность</th><th>Словарь</th></tr></thead>
        <tbody>
          {items.map((item) => (
            <tr key={item.id}>
              <td>{item.id.slice(0, 8)}</td>
              <td>{item.snapshot.scenario}</td>
              <td>{item.snapshot.accuracy.toFixed(3)}</td>
              <td>{item.snapshot.vocabulary.length}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function Experiments({ items, onSelect, onError, onNotice }: { items: LiveItem[]; onSelect: (id: string) => void; onError: (s: string) => void; onNotice: (s: string) => void }) {
  const act = (path: string, body: string, done: string) =>
    api(path, { method: "POST", body }).then(() => { onError(""); onNotice(done); }).catch((e) => { onNotice(""); onError(String(e)); });
  const [scenario, setScenario] = useState("emergent_naming");
  const [seed, setSeed] = useState(42);
  const [admin, setAdmin] = useState(token());
  return (
    <div className="panel experiments">
      <label>Токен администратора <input value={admin} onChange={(e) => { setAdmin(e.target.value); localStorage.setItem("babel-token", e.target.value); }} /></label>
      <label>Сценарий
        <select value={scenario} onChange={(e) => setScenario(e.target.value)}>
          <option value="emergent_naming">E01 Именование</option>
          <option value="compositional_language">E02 Композиция</option>
          <option value="multimodal_grounding">E03 Мультимодальность</option>
          <option value="spatial_language">E04 Пространство</option>
          <option value="emergent_syntax">E05 Синтаксис</option>
          <option value="cultural_transmission">E06 Передача</option>
          <option value="independent_civilizations">E07 Цивилизации</option>
        </select>
      </label>
      <label>Seed <input type="number" value={seed} onChange={(e) => setSeed(Number(e.target.value))} /></label>
      <button onClick={() => api("/api/experiments", { method: "POST", body: JSON.stringify({ scenario, seed }) }).then((r) => { onSelect(r.id); onError(""); onNotice("Эксперимент создан"); }).catch((e) => onError(String(e)))}>Создать</button>
      <table>
        <thead><tr><th>ID</th><th>Сценарий</th><th>Статус</th><th>Действия</th></tr></thead>
        <tbody>
          {items.map((item) => (
            <tr key={item.id}>
              <td>{item.id.slice(0, 8)}</td>
              <td>{item.snapshot.scenario}</td>
              <td>{item.snapshot.status}{item.snapshot.intervened ? " · вмешательство" : ""}</td>
              <td className="toolbar">
                <button onClick={() => act(`/api/experiments/${item.id}/pause`, "{}", "Эксперимент приостановлен")}>Пауза</button>
                <button onClick={() => act(`/api/experiments/${item.id}/resume`, "{}", "Эксперимент продолжен")}>Продолжить</button>
                <button onClick={() => act(`/api/experiments/${item.id}/checkpoint`, "{}", "Контрольная точка сохранена")}>Контрольная точка</button>
                <button onClick={() => act(`/api/experiments/${item.id}/fork`, JSON.stringify({ name: "alternative_world" }), "Создано ответвление")}>Ответвление</button>
                <button onClick={() => act(`/api/experiments/${item.id}/controls`, "{}", "Контрольные проверки выполнены")}>Контроль</button>
                <button onClick={() => act(`/api/experiments/${item.id}/intervene`, JSON.stringify({ kind: "add_object", detail: "исследователь" }), "Вмешательство записано")}>Добавить объект</button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function Analytics({ snap, id }: { snap?: Snapshot; id?: string }) {
  const [metrics, setMetrics] = useState<any>(null);
  useEffect(() => {
    if (!id) return;
    api(`/api/experiments/${id}/metrics`).then(setMetrics).catch(() => undefined);
  }, [id, snap?.step]);
  const values = useMemo(() => (metrics?.history || []).map((p: [number, number]) => p[1]), [metrics]);
  return (
    <div className="panel">
      <div className="grid">
        <Card title="Успех задачи" value={(snap?.stats.task_success_rate ?? 0).toFixed(3)} />
        <Card title="Энтропия сообщений" value={(snap?.stats.message_entropy ?? 0).toFixed(3)} />
        <Card title="Размер словаря" value={String(snap?.stats.vocabulary_size ?? 0)} />
        <Card title="Взаимная информация" value={(snap?.stats.mutual_information ?? 0).toFixed(3)} />
        <Card title="Топографическое сходство" value={(snap?.stats.topographic_similarity ?? 0).toFixed(3)} />
        <Card title="Средняя длина" value={(snap?.stats.mean_message_length ?? 0).toFixed(2)} />
      </div>
      <Chart values={values.length ? values : [snap?.accuracy || 0]} />
    </div>
  );
}

function Chart({ values }: { values: number[] }) {
  const ref = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const canvas = ref.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    ctx.fillStyle = "#10151c";
    ctx.fillRect(0, 0, canvas.width, canvas.height);
    if (!values.length) return;
    ctx.strokeStyle = "#8fd3c8";
    ctx.beginPath();
    values.forEach((v, i) => {
      const x = (i / Math.max(1, values.length - 1)) * canvas.width;
      const y = canvas.height - Math.max(0, Math.min(1, v)) * (canvas.height - 8) - 4;
      if (i === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    });
    ctx.stroke();
  }, [values]);
  return <canvas ref={ref} width={720} height={180} />;
}

function Resources({ data }: { data: any }) {
  return (
    <div className="grid">
      <Card title="Память процесса" value={`${Math.round((data?.rss_bytes || 0) / 1024 / 1024)} МБ`} />
      <Card title="Диск данных" value={`${Math.round((data?.disk_bytes || 0) / 1024)} КБ`} />
      <Card title="Потоки" value={String(data?.threads ?? "—")} />
      <Card title="Живые эксперименты" value={String(data?.live_experiments ?? 0)} />
    </div>
  );
}

function Settings({ data }: { data: any }) {
  return (
    <div className="panel">
      <p>Адрес: {data?.host}:{data?.port}</p>
      <p>Только локальная сеть: {data?.lan_only ? "да" : "нет"}</p>
      <p>Авторизация: {data?.auth_enabled ? "включена" : "выключена"}</p>
      <p>Режим наблюдателя: {data?.observer_mode ? "включён" : "выключен"}</p>
    </div>
  );
}

createRoot(document.getElementById("root")!).render(<App />);
