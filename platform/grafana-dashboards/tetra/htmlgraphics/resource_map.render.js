// Tetra / 이벤트 인프라 · 자원 지도 — onRender: 이 이벤트 발급 Pod(가운데)와 풀 노드(공용, 둘레에 풀끼리)를 육각형 하나씩, 한 덩어리 나선(수정 5).
// Pod 와 노드는 색 테마로 가른다 — Pod = 상태색 채움, 노드 = 어두운 바탕 · 상태색 테두리(정상은 회색). 노드 차례 = codeData.pools(app · redis · system), 그 안은 생긴 차례.
// 툴팁: Pod → 도는 노드, 노드 → 이 이벤트 Pod · 그 밖의 Pod 수(쿼리 placement). 마우스를 올리면 연결된 육각형을 밝게(init 의 highlight)
// 데이터 없음(수정 6) = 판정이 정상인데 최근 5분 수집이 없는 칸 — Pod 는 앱 수집(up, placement k=up — 카드의 alive_rec 를 Pod 마다), 노드는 CPU.
// 판정(s)은 그대로 두고 그리기 · 개수만 정상 대신 '데이터 없음'(nd). 주의 · 위험 · 기동 중 · 새는 그대로(그 판정은 있는 데이터에서 나왔다)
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
const shownPool = (p) => (cfg.pool_shown || {})[p] || p; // 화면 이름(풀 redis → valkey) — 묶음 · 차례는 라벨 값 그대로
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
    group: n.pool, pool: shownPool(n.pool), short: short, s: s, gone: gone, node: n.node, nd: s === 0 && !ok(cpu),
    tip: [[shownPool(n.pool) + ' ' + short, 'rm-tt'], [n.node, 'rm-tsub'], [shownPool(n.pool) + ' 풀 노드 (공용 — 모든 이벤트가 같이 쓴다)', ''],
      [ok(cpu) ? 'CPU 실사용 ' + pct(cpu) + ' — 최근 5분 최대' : young ? 'CPU – (새 노드 — 판정에서 뺀다)' : 'CPU – (수집 없음)', ''],
      ['생긴 시각 ' + kst(n.created * 1000, true) + (gone ? ' · 지금 없음 — 최근 5분 안에 있었다' : ''), ''],
      ['상태 ' + (s === 1 ? '새 노드' : cfg.levels[String(s)]) + why, 'rm-ts' + s]],
  });
}
// ---------- Pod → 노드(kube_pod_info 의 node — 최근 5분 마지막) · 노드마다 Running Pod 수(모든 네임스페이스) — 쿼리 placement 하나(라벨 k) ----------
const podNode = {};
const nodeAll = {};
const podUp = {}; // Pod 별 최근 5분 앱 수집(1 = 한 번이라도 성공) — 없으면 정상 대신 데이터 없음
for (const x of q.placement || []) {
  if (x.labels.k === 'pod' && x.labels.p && x.labels.node) podNode[x.labels.p] = x.labels.node;
  if (x.labels.k === 'node' && x.labels.node) nodeAll[x.labels.node] = x.v;
  if (x.labels.k === 'up' && x.labels.p) podUp[x.labels.p] = x.v;
}
const nodeShort = (node) => {
  const m = /^ip-\d+-\d+-(\d+-\d+)[.]/.exec(node || '');
  return m ? m[1] : String(node || '').split('.')[0];
};
const nodeItem = {};
for (const it of items) if (it.group !== 'pod') nodeItem[it.node] = it;
for (const it of items) {
  if (it.group !== 'pod') continue;
  it.node = podNode[it.short];
  const nd = nodeItem[it.node];
  it.tip.splice(3, 0, ['노드: ' + (nd ? nd.pool + ' ' + nd.short : it.node ? nodeShort(it.node) + ' (최근 5분 안 지도에 없는 노드)' : '– (아직 노드 배정 전)'), '']);
  it.links = nd ? [nd] : [];
  if (nd) (nd.pods = nd.pods || []).push(it);
  it.nd = it.s === 0 && !(podUp[it.short] > 0);
}
for (const it of items) {
  if (it.group === 'pod') continue;
  const mine = it.pods || [];
  const all = nodeAll[it.node];
  const other = ok(all) ? Math.max(0, all - mine.filter((p) => !p.gone).length) + '개' : '–';
  it.tip.splice(3, 0, ['이 이벤트 Pod ' + mine.length + '개 · 그 밖의 Pod ' + other, '']);
  it.links = mine;
}
items.forEach((it, i) => {
  it.i = i;
  if (it.nd) {
    it.tip[it.tip.length - 1] = ['상태 데이터 없음 — 최근 5분 ' + (it.group === 'pod' ? '앱 수집(up)' : 'CPU 수집') + ' 없음(판정하지 않는다)', 'rm-tnd'];
  }
});
const shownS = (it) => (it.nd ? 'nd' : String(it.s)); // 그리기 · 개수의 상태(데이터 없음 = 'nd')
rm.items = items;

const alive = (one('alive') || 0) > 0;
const aliveRec = (one('alive_rec') || 0) > 0;
const empty = !alive;
const pods = items.filter((it) => it.group === 'pod');
const nodeItems = items.filter((it) => it.group !== 'pod');
rm.root.classList.toggle('is-empty', empty);
rm.empty.textContent = empty ? cfg.empty : '';

// ---------- 머리(맨 윗줄 부제 + 개수 한 줄) · 범례(오른쪽 위 칩에 마우스 — 떠 있는 상자: Pod 묶음 · 노드 묶음, 개수) ----------
rm.time.textContent = live ? '지금까지 최근 5분 최악 · 기동 중 · 새 = 지금' : kst(to - 300000) + ' ~ ' + kst(to) + ' 최악 · 기동 중 · 새 = 끝 시각';
rm.quiet.textContent = !empty && (!aliveRec || !pods.length) ? 'Pod: ' + cfg.quiet : '';
function span(parent, cls, text) {
  const s = document.createElement('span');
  if (cls) s.className = cls;
  if (text) s.textContent = text;
  parent.appendChild(s);
  return s;
}
function div(parent, cls, text) {
  const d = document.createElement('div');
  if (cls) d.className = cls;
  if (text) d.textContent = text;
  parent.appendChild(d);
  return d;
}
// 개수 한 줄 — 'Pod 28 · 노드 8 · 주의 0 · 위험 0'(주의 · 위험 = Pod + 노드, 1 이상이면 그 숫자만 상태색), 데이터 없음이 있으면 끝에
const cnt = (st) => items.filter((it) => shownS(it) === st).length;
const c = rm.count;
while (c.firstChild) c.removeChild(c.firstChild);
if (!empty) {
  const nd = cnt('nd');
  const parts = [['Pod ', String(pods.length), ''], [' · 노드 ', String(nodeItems.length), ''], [' · 주의 ', String(cnt('2')), cnt('2') ? 'rm-c2' : ''],
    [' · 위험 ', String(cnt('3')), cnt('3') ? 'rm-c3' : '']];
  if (nd) parts.push([' · 데이터 없음 ', String(nd), 'rm-cnd']);
  for (const [word, num, cls] of parts) {
    span(c, '', word);
    const b = document.createElement('b');
    if (cls) b.className = cls;
    b.textContent = num;
    c.appendChild(b);
  }
}
const lg = rm.legend;
while (lg.firstChild) lg.removeChild(lg.firstChild);
// 견본 = 그 묶음의 육각형 모양 그대로(Pod = 꽉 찬 상태색, 노드 = 어두운 바탕 · 상태색 테두리, 데이터 없음 = 채움 없음 · 회색 테두리)
const groupsLegend = [
  ['pod', '이 이벤트 Pod', '채움 = 상태', pods, [['0', '정상'], ['2', '주의'], ['3', '위험'], ['1', '기동 중'], ['nd', '데이터 없음']]],
  ['node', '노드 (공용 · ' + cfg.pools.map(shownPool).join(' · ') + ')', '테두리 = 상태, 정상은 회색', nodeItems,
    [['0', '정상'], ['2', '주의'], ['3', '위험'], ['1', '새 노드'], ['nd', '데이터 없음']]],
];
for (const [kind, name, how, list, states] of groupsLegend) {
  const g = div(lg, 'rm-lg');
  const t = div(g, 'rm-lg-title');
  span(t, 'rm-lg-name', name);
  span(t, 'rm-lg-how', how); // 둘째 줄
  const grid = div(g, 'rm-lg-items');
  for (const [s, word] of states) {
    const it = div(grid, 'rm-lg-item');
    span(it, 'rm-sw rm-sw-' + kind + (s === 'nd' ? ' rm-nd' : ' rm-s' + s), '');
    span(it, '', word);
    span(it, 'rm-n', String(list.filter((x) => shownS(x) === s).length));
  }
}
const gone = items.filter((it) => it.gone).length;
div(lg, 'rm-note', '흐림 = 최근 5분 안에 사라짐' + (gone ? ' ' + gone : '') + ' · 글자 = 풀 · 이름(안 들어가면 툴팁)');
div(lg, 'rm-note', '데이터 없음 = 최근 5분 수집 없음(Pod 앱 · 노드 CPU)');

// ---------- 나선 칸(축 좌표 q · r, 윗변이 평평한 육각형) — 한 덩어리: 가운데 이 이벤트 Pod, 둘레에 노드(풀끼리). 고리마다 앞 고리 끝 칸 옆에서 시작해 시계 방향 ----------
const DIRS = [[1, 0], [0, 1], [-1, 1], [-1, 0], [0, -1], [1, -1]];
const adj = (a, b) => {
  const dq = a[0] - b[0];
  const dr = a[1] - b[1];
  return Math.max(Math.abs(dq), Math.abs(dr), Math.abs(dq + dr)) === 1;
};
const order = pods.concat(nodeItems); // 그리는 차례 = Pod(가운데) → app → valkey → system
const cells = order.length ? [[0, 0]] : [];
for (let k = 1; cells.length < order.length; k++) {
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
  for (let i = 0; i < ring.length && cells.length < order.length; i++) cells.push(ring[(j + i) % ring.length]);
}
const R3 = Math.sqrt(3);
const ux = (c) => 1.5 * c[0];
const uy = (c) => R3 * (c[1] + c[0] / 2);

// 크기 — 머리(부제 · 개수 · 칩) 아래 폭 전체에 들어가는 가장 큰 반지름(최대 codeData.max_r), 덩어리는 그 가운데(수정 6 — 범례는 칩)
rm.hexes.replaceChildren();
rm.edges.replaceChildren();
const ax = 4;
const aw = rm.W - 8;
const ay = Math.max(rm.head.offsetTop + rm.head.offsetHeight, rm.chip.offsetTop + rm.chip.offsetHeight) + 6;
const ah = rm.H - ay - 4;
const n = order.length;
const minX = n ? Math.min(...cells.map(ux)) - 1 : -1;
const maxX = n ? Math.max(...cells.map(ux)) + 1 : 1;
const minY = n ? Math.min(...cells.map(uy)) - R3 / 2 : -1;
const maxY = n ? Math.max(...cells.map(uy)) + R3 / 2 : 1;
// 수정 9 — ① 이 커진 만큼(codeData.grow_px) 키우되 예전 높이(h10)에서의 크기의 grow_max(1.2)배까지. 덩어리는 세로 가운데
const sizeAt = (h) => Math.max(4, Math.min(cfg.max_r, aw / (maxX - minX), h / (maxY - minY)));
const size = Math.min(sizeAt(ah), sizeAt(Math.max(1, ah - (cfg.grow_px || 0))) * (cfg.grow_max || 1));
const ox = ax + aw / 2 - ((minX + maxX) / 2) * size;
const oy = ay + ah / 2 - ((minY + maxY) / 2) * size;
const px = (c) => ox + ux(c) * size;
const py = (c) => oy + uy(c) * size;
const corner = (c, k, r) => [px(c) + r * Math.cos((Math.PI / 3) * k), py(c) + r * Math.sin((Math.PI / 3) * k)];

// 육각형 · 글자 — Pod = 상태색 채움 · 밝은 실선 테두리, 노드(공용) = 어두운 바탕 · 상태색 테두리(정상은 회색) — 색 테마로 구분(점선 없음)
// 글자: 풀 + 짧은 이름 — 글자 하한(--t-small 11px)에서 안 들어가면 풀만, 그것도 안 들어가면 없음(이름은 툴팁)
const gap = Math.min(2, size * 0.1); // 육각형 사이 틈 — 테두리가 서로 닿지 않게
const fs = parseFloat(getComputedStyle(rm.root).getPropertyValue('--t-small')) || 11;
const inner = (f) => 2 * (size - gap) - f / R3 - 8; // 글자 높이 가장자리에서 육각형 폭(테두리 몫을 뺀다)
order.forEach((it, i) => {
  const c = cells[i];
  const kind = it.group === 'pod' ? 'rm-pod' : 'rm-node';
  const el = rm.el('g', { class: 'rm-hex ' + kind + (it.nd ? ' rm-nd' : ' rm-s' + it.s) + (it.gone ? ' rm-gone' : ''), 'data-i': it.i }, rm.hexes);
  const pts = [0, 1, 2, 3, 4, 5].map((k) => corner(c, k, size - gap).map((v) => v.toFixed(1)).join(',')).join(' ');
  rm.el('polygon', { points: pts }, el);
  const t = rm.el('text', { x: px(c).toFixed(1), y: py(c).toFixed(1) }, el);
  t.textContent = it.pool + ' ' + it.short;
  t.style.fontSize = fs + 'px';
  if (t.getComputedTextLength() > inner(fs)) {
    t.textContent = it.pool;
    if (t.getComputedTextLength() > inner(fs)) t.textContent = '';
  }
  it.g = el;
});
rm.refreshTip(); // 툴팁이 열려 있으면 새 값으로(닫지 않는다) — 연결된 육각형 밝게도 다시
// 트래픽 라이브에 Pod → 노드 알리기 · 그쪽 마우스 Pod 밝게 다시(수정 10 추가 — init 의 문서 이벤트)
const podNodes = {};
for (const it of items) if (it.group === 'pod' && it.links && it.links[0]) podNodes[it.short] = it.links[0].pool + ' ' + it.links[0].short;
rm.podNodes = podNodes;
if (rm.sendPods) rm.sendPods();
if (rm.applyExt) rm.applyExt();
