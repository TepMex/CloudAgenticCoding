import { DAY, defaults, mean, sample } from './model.js';
const $ = (id) => document.getElementById(id);
const state = { ...defaults };
const controls = ['interval', 'cost', 'arrivals'];
const params = new URLSearchParams(location.search);
for (const name of controls) {
  if (params.has(name)) {
    $(name).value = params.get(name);
    state[name] = $(name).valueAsNumber;
  }
}
if (params.get('elastic') === '0') state.elastic = false;
const seed = Number(params.get('seed'));
if (Number.isInteger(seed) && seed > 0 && seed <= 1000000) state.seed = seed;

const fmt = (n) => n.toFixed(1).replace('.', ',');
const pct = (n) => fmt(n * 100) + '%';
const plural = (n, one, few, many) =>
  n % 100 >= 11 && n % 100 <= 14
    ? many
    : n % 10 === 1
      ? one
      : n % 10 >= 2 && n % 10 <= 4
        ? few
        : many;
const visits = (n) => n + ' ' + plural(n, 'заход', 'захода', 'заходов');
const time = (t) =>
  [9 + Math.floor(t / 60), t % 60].map((i) => String(i).padStart(2, '0')).join(':');
const byInterval = (d) => (d === 1 ? 'Каждую минуту' : 'Раз в ' + d + ' мин');
let frame,
  elapsed = 0;
const duration = 9600;

function drawTime(minute) {
  $('clock').textContent = time(minute);
  const counts = [];
  for (const id of ['fast', 'slow']) {
    const rail = $(id);
    rail.classList.toggle('playing', minute < DAY);
    rail.style.setProperty('--cursor', (minute / DAY) * 100 + '%');
    let count = 0,
      messages = 0;
    for (const line of rail.children) {
      const seen = Number(line.dataset.tick) <= minute;
      line.classList.toggle('pending', !seen);
      if (seen) {
        count++;
        messages += Number(line.dataset.size);
      }
    }
    counts.push(count);
    $(id + 'Count').textContent =
      messages + ' ' + plural(messages, 'входящее', 'входящих', 'входящих') + ' · ' + visits(count);
  }
  const diff = counts[1] - counts[0];
  $('difference').textContent = (diff < 0 ? '−' : diff > 0 ? '+' : '') + Math.abs(diff);
  $('diffText').textContent =
    diff === 0
      ? 'Разницы в числе заходов пока нет'
      : plural(Math.abs(diff), 'заход', 'захода', 'заходов') +
        ' в чат по сравнению с первым режимом';
}
function playback(running) {
  cancelAnimationFrame(frame);
  frame = 0;
  $('run')
    .querySelector('use')
    .setAttribute('href', running ? '#pause' : '#play');
  $('run').setAttribute(
    'aria-label',
    running ? 'Пауза' : elapsed ? 'Продолжить' : 'Воспроизвести день',
  );
  if (!running) return;
  drawTime(Math.floor((elapsed * DAY) / duration));
  const origin = performance.now() - elapsed;
  let last = -1;
  function tick(now) {
    elapsed = Math.max(0, Math.min(now - origin, duration));
    const minute = Math.floor((DAY * elapsed) / duration);
    if (last !== minute) drawTime(minute);
    last = minute;
    if (elapsed < duration) frame = requestAnimationFrame(tick);
    else {
      elapsed = 0;
      playback(false);
    }
  }
  frame = requestAnimationFrame(tick);
}
$('run').onclick = () => playback(!frame);
$('start').onclick = () => {
  elapsed = 0;
  playback(true);
};
$('shuffle').onclick = () => {
  state.seed = (state.seed % 1000000) + 1;
  renderDay();
};

function renderDay() {
  elapsed = 0;
  playback(false);
  const a = sample(1, state),
    b = sample(state.interval, state);
  $('starts').textContent = 'Новых диалогов за день — ' + a.starts + '.';
  $('strategy').textContent = byInterval(state.interval);
  for (const [id, day] of [
    ['fast', a],
    ['slow', b],
  ]) {
    $(id).innerHTML = day.events
      .map(
        ([t, n]) =>
          '<i style="left:' +
          (100 * t) / DAY +
          '%" title="' +
          time(t) +
          ' · сообщений: ' +
          n +
          '" data-size="' +
          n +
          '" data-tick="' +
          t +
          '" ' +
          (n > 1 ? 'data-batch' : '') +
          '></i>',
      )
      .join('');
  }
  drawTime(DAY);
  $('carry').textContent = 'Считаем разобранные сообщения. Остаток очереди переходит на завтра.';
}

function chat(now) {
  $('now').setAttribute('aria-pressed', String(now));
  $('later').setAttribute('aria-pressed', String(!now));
  $('explain').textContent = now
    ? 'Ссылка помогла. Заодно Аня задала ещё два вопроса, пока вы оба в чате.'
    : 'За время ожидания Аня нашла версию сама. В другой ситуации она могла бы просто потерять 20 минут.';
  const lines = [
    ['Где у нас документация по API?', 0, false],
    ...(now
      ? [
          ['В вики → Интеграции', 1, true],
          ['Спасибо! У нас уже вторая версия?', 3, false],
          ['И есть пример запроса?', 4, false],
        ]
      : [
          ['В вики → Интеграции', 20, true],
          ['Спасибо, я уже нашла и проверила версию', 21, false],
        ]),
  ];
  $('dialog').innerHTML = lines
    .map(
      ([s, t, mine], i) =>
        '<p class="' +
        (mine ? 'mine' : '') +
        '" style="animation-delay:' +
        i * 0.14 +
        's">' +
        s +
        '<small>' +
        time(60 + t) +
        '</small></p>',
    )
    .join('');
}
$('now').onclick = () => chat(true);
$('later').onclick = () => chat(false);
chat(true);

const left = 44,
  right = 13;
function chart() {
  const width = $('plot').clientWidth;
  const plotWidth = width - left - right;
  const x = (d) => left + ((d - 1) * plotWidth) / 59;
  const y = (n) => 218 - n * 202;
  const base = mean(1, state);
  const points = Array.from({ length: 60 }, (_, i) => mean(i + 1, state));
  const d = state.interval;
  const target = points[d - 1];
  const paths = [
    ['#e5471e', (p) => p.load / base.load],
    ['#006c57', (p) => p.onTime],
  ];
  const grid = [0, 0.25, 0.5, 0.75, 1]
    .map(
      (n) =>
        '<path stroke="#d3cfc4" d="M' +
        left +
        ' ' +
        y(n) +
        'h' +
        plotWidth +
        '"/><text x="0" y="' +
        (y(n) + 4) +
        '">' +
        100 * n +
        '%</text>',
    )
    .join('');
  const labels = [1, 10, 20, 30, 40, 50, 60]
    .map((i) => '<text x="' + x(i) + '" y="242" text-anchor="middle">' + i + '</text>')
    .join('');
  const curves = paths
    .map(([color, get], k) => {
      const coords = points.map((p, i) => x(i + 1) + ',' + y(get(p))).join(' ');
      return (
        '<polyline stroke="' +
        color +
        '" stroke-width="3.5" ' +
        (k ? 'stroke-dasharray="7 6"' : '') +
        ' points="' +
        coords +
        '"/>' +
        '<circle r="6" cx="' +
        x(d) +
        '" cy="' +
        y(get(target)) +
        '" fill="' +
        color +
        '" stroke="#faf6ec" stroke-width="2"/>'
      );
    })
    .join('');
  $('plot').innerHTML =
    '<svg viewBox="0 0 ' +
    width +
    ' 250" role="img" aria-label="По горизонтали интервал проверки в минутах. Сплошная линия — относительная нагрузка, пунктир — доля ответов в срок.">' +
    grid +
    labels +
    '<path stroke="#20211f" stroke-dasharray="3 4" d="M' +
    x(d) +
    ' 6V218"/>' +
    curves +
    '</svg>';
  $('load').textContent = pct(target.load / base.load);
  $('service').textContent = pct(target.onTime);
  $('second').textContent = byInterval(d);
  $('results').innerHTML = [
    ['Входящие', 'messages'],
    ['Заходы с сообщениями', 'switches'],
    ['Нагрузка, у. е.', 'load'],
    ['Ожидание, мин', 'wait'],
    ['Ответы в срок', 'onTime', pct],
  ]
    .map(
      ([label, key, f = fmt]) =>
        '<tr><td>' +
        label +
        '</td><td>' +
        f(base[key]) +
        '</td><td>' +
        f(target[key]) +
        '</td></tr>',
    )
    .join('');
  const delta = (base.onTime - target.onTime) * 100;
  const result =
    'Нагрузка снизилась на ' +
    pct(1 - target.load / base.load) +
    ', а доля ответов в срок — на ' +
    fmt(delta) +
    ' п. п.';
  $('insight').textContent =
    d === 1
      ? 'Оба режима совпали. Сдвиньте ползунок вправо, чтобы разнести проверки во времени.'
      : !state.elastic && state.cost === 0
        ? 'Линия нагрузки стала горизонтальной. Если коллеги всё равно напишут столько же, а переключения бесплатны, откладывание ответа ничего не экономит.'
        : result +
          ' ' +
          (!state.elastic
            ? 'Число сообщений одинаковое. Весь выигрыш дают более редкие заходы.'
            : state.cost === 0
              ? 'Экономия осталась только потому, что в этой версии модели коллеги реже продолжают диалог.'
              : 'Отключите влияние скорости на диалог, затем обнулите цену переключения. Что останется от выигрыша?');
}
function render() {
  $('elastic').checked = state.elastic;
  $('assumption').textContent = state.elastic
    ? 'Шанс продолжения падает с 75% до 35% по мере ожидания.'
    : 'Шанс продолжения всегда 60%, при любой скорости ответа.';
  for (const id of [...controls, 'pace']) {
    const value = state[id === 'pace' ? 'interval' : id],
      el = $(id);
    el.value = value;
    el.style.setProperty('--pct', (100 * (value - el.min)) / (el.max - el.min) + '%');
    $(id + 'Val').textContent =
      String(value).replace('.', ',') + (['pace', 'interval'].includes(id) ? ' мин' : '');
  }
  renderDay();
  chart();
}
for (const id of [...controls, 'pace', 'elastic']) {
  $(id).oninput = () => {
    state[id === 'pace' ? 'interval' : id] = id === 'elastic' ? $(id).checked : $(id).valueAsNumber;
    render();
  };
}
function selectPoint(e) {
  const box = $('plot').getBoundingClientRect();
  const t = (e.clientX - box.left - left) / (box.width - left - right);
  state.interval = Math.max(1, Math.min(60, 1 + Math.round(t * 59)));
  render();
}
$('plot').onpointerdown = (e) => {
  $('plot').setPointerCapture(e.pointerId);
  selectPoint(e);
};
$('plot').onpointermove = (e) => {
  if ($('plot').hasPointerCapture(e.pointerId)) selectPoint(e);
};
$('restore').onclick = () => {
  Object.assign(state, defaults);
  render();
};
let copied;
$('share').onclick = async () => {
  const url = new URL(location.href);
  url.search = new URLSearchParams({ ...state, elastic: Number(state.elastic) });
  url.hash = 'day';
  try {
    await navigator.clipboard.writeText(url.href);
    $('share').querySelector('span').textContent = 'Скопировано';
    clearTimeout(copied);
    copied = setTimeout(() => ($('share').querySelector('span').textContent = 'Поделиться'), 2200);
  } catch {
    $('url').value = url.href;
    $('fallback').showModal();
    $('url').select();
  }
};
render();
new ResizeObserver(chart).observe($('plot'));
