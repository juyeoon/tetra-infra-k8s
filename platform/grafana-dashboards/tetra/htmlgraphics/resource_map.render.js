// Tetra / 이벤트 인프라 · 자원 지도 — onRender: 이 이벤트 발급 Pod · 풀 노드(공용)를 육각형 하나씩, 가운데부터 바깥으로 한 덩어리
// (나선 — 이어진 칸이 늘 붙어 있어 같은 풀끼리 한 덩어리). 차례 = Pod → codeData.pools(app · redis · system), 그 안은 생긴 차례
// 색 = 범위 끝 기준 최근 5분 안 최악(서버 쿼리가 계산 — codeData.keys), 파랑 = 지금(기동 중 Pod · 생긴 지 codeData.young 초 안 노드)
const rm = htmlNode.rm;
if (!rm) return;
const cfg = codeData;
const now = Date.now();
const to = data.timeRange ? data.timeRange.to.valueOf() : now;
const live = now - to < 90000;
const ok = (x) => x !== null && x !== undefined && !Number.isNaN(x);

// 쿼리 이름 → [{labels, v}] (instant — 계열마다 값 하나)
const q = {};
for (const f of data.series || []) {
  const key = cfg.keys[f.refId];
  const vf = f.fields.find((x) => x.type === 'number');
  if (!key || !vf) continue;
  const vals = Array.from(vf.values).filter(ok);
  if (!vals.length) continue;
  (q[key] = q[key] || []).push({ labels: vf.labels || {}, v: vals[vals.length - 1] });
}
const one = (k) => (q[k] && q[k].length ? q[k][0].v : null);
const byLabel = (k, l) => {
  const m = {};
  for (const s of q[k] || []) if (s.labels[l]) m[s.labels[l]] = s.v;
  return m;
};

const pad = (n) => String(n).padStart(2, '0');
const kst = (ms, date) => {
  const d = new Date(ms + 9 * 3600000);
  return (date ? pad(d.getUTCMonth() + 1) + '-' + pad(d.getUTCDate()) + ' ' : '') +
    pad(d.getUTCHours()) + ':' + pad(d.getUTCMinutes()) + ':' + pad(d.getUTCSeconds());
};
const pct = (v) => Math.round(v * 100) + '%';
const level = (v, warn, danger) => (!ok(v) ? 0 : v >= danger ? 3 : v >= warn ? 2 : 0);

// ---------- 항목 ----------
const podSeen = byLabel('pod_seen', 'p');
const podFull = {};
for (const s of q.pod_seen || []) podFull[s.labels.p] = s.labels.pod || s.labels.p;
const podCpu = byLabel('pod_cpu', 'p');
const podReady = byLabel('pod_ready', 'p');
const podStart = byLabel('pod_starting', 'p');
const podSat = byLabel('pod_sat', 'p'); // Pod 별 포화 코드(206 ~ 208 순간 포화 = 주의, 307 · 308 30초 넘음 = 위험) — 앱 Pod 칸과 같은 점 조건
const podWhy = {}; // p → {pool · busy · thr_t: 시각(초), thr: 스로틀 최대}
for (const x of q.pod_why || []) if (x.labels.p && x.labels.r) (podWhy[x.labels.p] = podWhy[x.labels.p] || {})[x.labels.r] = x.v;
// 포화 이유 글자 — 이름(cfg.sat, 앱 Pod 칸과 같다)의 첫 낱말 뒤에 시각: '순간 포화 13:20:01 · Tomcat 풀 최대', 스로틀이면 끝에 최대 %
function satText(p, code) {
  const name = cfg.sat[String(code)] || '';
  const w = podWhy[p] || {};
  const t = w[cfg.sat_at[String(code)]];
  const cut = name.indexOf(' · ');
  const head = cut < 0 ? name : name.slice(0, cut);
  const tail = cut < 0 ? '' : name.slice(cut);
  return head + (ok(t) ? ' ' + kst(t * 1000) : '') + tail + (cfg.sat_at[String(code)] === 'thr_t' && ok(w.thr) ? ' ' + pct(w.thr) : '');
}
const items = [];
Object.keys(podSeen).sort((a, b) => podSeen[a] - podSeen[b] || (a < b ? -1 : 1)).forEach((p) => {
  const starting = p in podStart;
  const gone = !(p in podReady);
  const cpu = podCpu[p];
  const sc = level(cpu, cfg.pod_warn, cfg.pod_danger); // CPU 기준
  const code = ok(podSat[p]) ? Math.round(podSat[p]) : 0;
  const ss = code ? Math.floor(code / 100) : 0; // 포화 기준
  const s = starting ? 1 : Math.max(sc, ss);
  const r = podReady[p];
  const pending = r < 0 ? ' · Pending(노드를 기다린다)' : '';
  const ready = starting ? '기동 중(생성 3분 안 처음 Ready 전)' + pending : gone ? '지금 없음 — 최근 5분 안에 있었다'
    : r >= 1 ? 'Ready' : 'Ready 아님' + pending;
  const whys = [];
  if (sc >= 2) whys.push('CPU ≥ ' + pct(sc === 3 ? cfg.pod_danger : cfg.pod_warn));
  if (ss >= 2) whys.push(cfg.sat[String(code)] ? cfg.sat[String(code)].split(' · ')[0] : '포화');
  const tip = [['Pod ' + p, 'rm-tt'], [podFull[p], 'rm-tsub'], ['이 이벤트 발급 Pod', ''],
    [ok(cpu) ? 'CPU ' + pct(cpu) + ' — requests 대비, 최근 5분 최대' : starting ? 'CPU – (기동 중 — 판정에서 뺀다)'
      : 'CPU – (Ready 인 점 없음 · Ready 뒤 1분 안 — 판정에서 뺀다)', '']];
  if (code) tip.push([satText(p, code), 'rm-ts' + ss]);
  tip.push([ready, ''], ['상태 ' + (s === 1 ? '기동 중' : cfg.levels[String(s)]) + (whys.length ? ' (' + whys.join(' · ') + ')' : ''), 'rm-ts' + s]);
  items.push({ group: 'pod', pool: 'Pod', short: p, s: s, gone: gone, tip: tip });
});

const nodeNow = byLabel('node_now', 'node');
const nodeCpu = byLabel('node_cpu', 'node');
const poolRank = (p) => {
  const i = cfg.pools.indexOf(p);
  return i < 0 ? cfg.pools.length : i;
};
const nodes = (q.node_seen || []).map((x) => ({ node: x.labels.node, pool: x.labels.label_tetra_io_pool || '?', created: x.v }))
  .filter((n) => n.node)
  .sort((a, b) => poolRank(a.pool) - poolRank(b.pool) || a.created - b.created || (a.node < b.node ? -1 : 1));
for (const n of nodes) {
  const m = /^ip-\d+-\d+-(\d+-\d+)[.]/.exec(n.node);
  const short = m ? m[1] : n.node.split('.')[0];
  const gone = !(n.node in nodeNow);
  const young = !gone && to / 1000 - n.created < cfg.young;
  const cpu = nodeCpu[n.node];
  const s = young ? 1 : level(cpu, cfg.node_warn, cfg.node_danger);
  const why = s === 1 ? ' (생긴 지 ' + Math.round(cfg.young / 60) + '분 안)' : s === 3 ? ' (CPU ≥ ' + pct(cfg.node_danger) + ')'
    : s === 2 ? ' (CPU ≥ ' + pct(cfg.node_warn) + ')' : '';
  items.push({
    group: n.pool, pool: n.pool, short: short, s: s, gone: gone,
    tip: [[n.pool + ' ' + short, 'rm-tt'], [n.node, 'rm-tsub'], [n.pool + ' 풀 노드 (공용 — 모든 이벤트가 같이 쓴다)', ''],
      [ok(cpu) ? 'CPU 실사용 ' + pct(cpu) + ' — 최근 5분 최대' : young ? 'CPU – (새 노드 — 판정에서 뺀다)' : 'CPU – (수집 없음)', ''],
      ['생긴 시각 ' + kst(n.created * 1000, true) + (gone ? ' · 지금 없음 — 최근 5분 안에 있었다' : ''), ''],
      ['상태 ' + (s === 1 ? '새 노드' : cfg.levels[String(s)]) + why, 'rm-ts' + s]],
  });
}
items.forEach((it, i) => {
  it.i = i;
});
rm.items = items;

const alive = (one('alive') || 0) > 0;
const aliveRec = (one('alive_rec') || 0) > 0;
const empty = !alive;
const npod = items.filter((it) => it.group === 'pod').length;
rm.root.classList.toggle('is-empty', empty);
rm.empty.textContent = empty ? cfg.empty : '';

// ---------- 머리(왼쪽 위) · 범례(왼쪽 아래) ----------
rm.time.textContent = live ? '지금까지 최근 5분 최악 · 파랑 = 지금' : kst(to - 300000) + ' ~ ' + kst(to) + ' 최악 · 파랑 = 끝 시각';
rm.quiet.textContent = !empty && (!aliveRec || !npod) ? 'Pod: ' + cfg.quiet : '';

function span(parent, cls, text) {
  const s = document.createElement('span');
  if (cls) s.className = cls;
  if (text) s.textContent = text;
  parent.appendChild(s);
  return s;
}
const lg = rm.legend;
while (lg.firstChild) lg.removeChild(lg.firstChild);
const counts = document.createElement('div');
counts.className = 'rm-counts';
for (const s of [0, 2, 3, 1]) {
  const d = document.createElement('div');
  span(d, 'rm-sw rm-c' + s, '');
  span(d, '', cfg.levels[String(s)]);
  span(d, 'rm-n', String(items.filter((it) => it.s === s).length));
  counts.appendChild(d);
}
lg.appendChild(counts);
const per = cfg.pools.map((p) => p + ' ' + items.filter((it) => it.group === p).length).join(' · ');
const l1 = document.createElement('div');
span(l1, 'rm-line', '');
span(l1, '', '이 이벤트 Pod ' + npod);
lg.appendChild(l1);
const l2 = document.createElement('div');
span(l2, 'rm-line rm-line-shared', '');
span(l2, '', '공용 노드 ' + (items.length - npod) + ' — ' + per);
lg.appendChild(l2);
const gone = items.filter((it) => it.gone).length;
const l3 = document.createElement('div');
l3.className = 'rm-note';
l3.textContent = '글자 = 풀 · 이름' + (gone ? ' · 흐림 = 사라짐 ' + gone : '');
lg.appendChild(l3);

// ---------- 나선 칸(축 좌표 q · r, 윗변이 평평한 육각형). 고리마다 앞 고리 끝 칸 옆에서 시작해 시계 방향 ----------
const DIRS = [[1, 0], [0, 1], [-1, 1], [-1, 0], [0, -1], [1, -1]]; // 꼭짓점 k → k+1 변 너머 이웃(= 북 꼭짓점에서 시계 방향 걸음)
const adj = (a, b) => {
  const dq = a[0] - b[0];
  const dr = a[1] - b[1];
  return Math.max(Math.abs(dq), Math.abs(dr), Math.abs(dq + dr)) === 1;
};
const cells = [[0, 0]];
for (let k = 1; cells.length < items.length; k++) {
  const ring = [];
  let c = [0, -k];
  for (const d of DIRS) {
    for (let i = 0; i < k; i++) {
      ring.push(c);
      c = [c[0] + d[0], c[1] + d[1]];
    }
  }
  const prev = cells[cells.length - 1];
  let j = ring.findIndex((cc, i) => adj(cc, prev) && !adj(ring[(i + ring.length - 1) % ring.length], prev));
  if (j < 0) j = 0;
  for (let i = 0; i < ring.length && cells.length < items.length; i++) cells.push(ring[(j + i) % ring.length]);
}
const R3 = Math.sqrt(3);
const ux = (c) => 1.5 * c[0];
const uy = (c) => R3 * (c[1] + c[0] / 2);

// 크기 — 왼쪽 글자 칸(머리 · 범례) 오른쪽에 들어가는 가장 큰 반지름(최대 codeData.max_r)
rm.hexes.replaceChildren();
rm.edges.replaceChildren();
const leftW = Math.max(rm.legend.offsetWidth, rm.time.offsetWidth, rm.quiet.offsetWidth) + 18;
let ax = leftW;
let aw = rm.W - leftW - 6;
let ay = 6;
let ah = rm.H - 12;
if (aw < rm.W * 0.45) {
  // 좁은 패널 — 글자 칸 위아래를 비우고 폭 전체
  ax = 6;
  aw = rm.W - 12;
  ay = rm.time.offsetHeight + rm.quiet.offsetHeight + 8;
  ah = rm.H - ay - rm.legend.offsetHeight - 8;
}
const n = items.length;
const minX = n ? Math.min(...cells.map(ux)) - 1 : -1;
const maxX = n ? Math.max(...cells.map(ux)) + 1 : 1;
const minY = n ? Math.min(...cells.map(uy)) - R3 / 2 : -1;
const maxY = n ? Math.max(...cells.map(uy)) + R3 / 2 : 1;
const size = Math.max(4, Math.min(cfg.max_r, aw / (maxX - minX), ah / (maxY - minY)));
const ox = ax + aw / 2 - ((minX + maxX) / 2) * size;
const oy = ay + ah / 2 - ((minY + maxY) / 2) * size;
const px = (c) => ox + ux(c) * size;
const py = (c) => oy + uy(c) * size;
const corner = (c, k, r) => [px(c) + r * Math.cos((Math.PI / 3) * k), py(c) + r * Math.sin((Math.PI / 3) * k)];

// 육각형 · 글자(풀 + 짧은 이름 — 안 들어가면 9px 까지 줄여 보고, 그래도 안 되면 풀만, 그것도 안 들어가면 없음)
const gap = Math.min(1.5, size * 0.08);
const fs = Math.max(9, Math.min(11, Math.round(size * 0.38)));
const inner = (f) => 2 * (size - gap) - f / R3 - 6; // 글자 높이 가장자리에서 육각형 폭
items.forEach((it, i) => {
  const c = cells[i];
  const g = rm.el('g', { class: 'rm-hex rm-s' + it.s + (it.gone ? ' rm-gone' : ''), 'data-i': i }, rm.hexes);
  const pts = [0, 1, 2, 3, 4, 5].map((k) => corner(c, k, size - gap).map((v) => v.toFixed(1)).join(',')).join(' ');
  rm.el('polygon', { points: pts }, g);
  const t = rm.el('text', { x: px(c).toFixed(1), y: py(c).toFixed(1) }, g);
  t.textContent = it.pool + ' ' + it.short;
  let f = fs;
  t.style.fontSize = f + 'px';
  while (f > 9 && t.getComputedTextLength() > inner(f)) {
    f -= 1;
    t.style.fontSize = f + 'px';
  }
  if (t.getComputedTextLength() > inner(f)) {
    t.style.fontSize = fs + 'px';
    t.textContent = it.pool;
    if (t.getComputedTextLength() > inner(fs)) t.textContent = '';
  }
});

// 풀 경계 — 같은 풀이 아닌 이웃과 맞닿은 변. 변 하나는 한 번만(Pod 쪽이면 실선, 노드끼리는 점선)
const at = new Map(cells.map((c, i) => [c[0] + ',' + c[1], i]));
const drawn = new Set();
const lines = [];
items.forEach((it, i) => {
  const c = cells[i];
  for (let k = 0; k < 6; k++) {
    const nb = at.get(c[0] + DIRS[k][0] + ',' + (c[1] + DIRS[k][1]));
    const other = nb === undefined ? null : items[nb];
    if (other && other.group === it.group) continue;
    const a = corner(c, k, size);
    const b = corner(c, (k + 1) % 6, size);
    const key = [a, b].map((p) => p.map((v) => Math.round(v)).join(',')).sort().join('|');
    if (drawn.has(key)) continue;
    drawn.add(key);
    const solid = it.group === 'pod' || (other && other.group === 'pod');
    lines.push([solid, 'M' + a[0].toFixed(1) + ',' + a[1].toFixed(1) + ' L' + b[0].toFixed(1) + ',' + b[1].toFixed(1)]);
  }
});
lines.sort((x, y) => Number(x[0]) - Number(y[0])); // 점선 먼저, 실선(Pod)이 위
for (const [solid, d] of lines) rm.el('path', { d: d, class: 'rm-edge' + (solid ? '' : ' rm-edge-shared') }, rm.edges);
rm.refreshTip(); // 툴팁이 열려 있으면 새 값으로(닫지 않는다)
