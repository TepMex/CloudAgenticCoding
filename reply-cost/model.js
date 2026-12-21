// All times are in working minutes. Batches are instantaneous and periodic.
export const DAY = 480;
export const defaults = { interval: 20, elastic: true, cost: 2, arrivals: 12, seed: 452 };
export const probability = (w, elastic) => (elastic ? 0.35 + 0.4 * Math.exp(-w / 10) : 0.6);

// Midpoint quadrature on a 3-second grid. All integer intervals align with it.
const step = 0.05;
const density = (x, mu, sd) => Math.exp(-0.5 * ((x - mu) / sd) ** 2);
function normalTable(mu, sd, end) {
  const pdf = Float64Array.from({ length: end / step }, (_, i) =>
    density((i + 0.5) * step, mu, sd),
  );
  const mass = pdf.reduce((a, b) => a + b, 0);
  return pdf.map((x) => x / mass);
}
const reply = normalTable(8, 6, 60);
const deadline = normalTable(45, 40, 400);
const cdf = new Float64Array(deadline.length + 1);
deadline.forEach((p, i) => (cdf[i + 1] = cdf[i] + p));

function moments(d, followup) {
  let late = 0,
    p = 0,
    wait = 0;
  const n = Math.round(d / step);
  for (let i = 0; i < (followup ? reply.length : n); i++) {
    const mass = followup ? reply[i] : 1 / n;
    const j = n - 1 - (i % n);
    const w = (j + 0.5) * step;
    late += (mass * (cdf[j] + cdf[j + 1])) / 2;
    p += mass * probability(w, true);
    wait += mass * w;
  }
  return { late, p, wait };
}
const cache = new Map();
export function mean(d, { elastic, cost, arrivals }) {
  if (!cache.has(d)) cache.set(d, [moments(d, false), moments(d, true)]);
  const [first, next] = cache.get(d);
  const extra = elastic ? first.p / (1 - next.p) : 1.5;
  const messages = arrivals * (1 + extra);
  // Each independent Poisson immigrant can send at most one message
  // to this particular batch. Thinning gives a Poisson batch size.
  const switches = (-DAY / d) * Math.expm1((-messages * d) / DAY);
  const onTime = 1 - (first.late + extra * next.late) / (1 + extra);
  const wait = (first.wait + extra * next.wait) / (1 + extra);
  return { messages, switches, onTime, wait, load: messages + cost * switches };
}

// Mulberry32. The per-thread generator must not continue the arrival stream.
function random(seed) {
  return () => {
    let a = (seed = (seed + 0x6d2b79f5) | 0);
    a = Math.imul(a ^ (a >>> 15), a | 1);
    a ^= a + Math.imul(a ^ (a >>> 7), a | 61);
    return (((a ^ (a >>> 14)) >>> 0) + 0.5) / 4294967296;
  };
}
function delay(rng) {
  let r;
  do {
    r = 8 + 6 * Math.sqrt(-2 * Math.log(rng())) * Math.cos(2 * Math.PI * rng());
  } while (r <= 0);
  return r;
}

// Reuse the same arrivals and per-thread random draws under both policies.
// Include a warmup, then show only batches that were processed in (0,480].
export function sample(d, { elastic, arrivals, seed }) {
  const rng = random(15485863 + seed * 179);
  const batches = new Map();
  let time = -DAY * 8,
    starts = 0;
  while ((time -= (Math.log(rng()) * DAY) / arrivals) <= DAY) {
    if (time > 0) starts++;
    let t = time;
    const thread = random(Math.ceil(rng() * 2147483646));
    for (;;) {
      const tick = Math.ceil(t / d) * d;
      if (tick > DAY) break;
      if (tick > 0) batches.set(tick, 1 + (batches.get(tick) || 0));
      if (thread() >= probability(tick - t, elastic)) break;
      t = tick + delay(thread);
    }
  }
  return { starts, events: [...batches].sort(([a], [b]) => a - b) };
}
