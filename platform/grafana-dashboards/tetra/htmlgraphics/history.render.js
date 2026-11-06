// Tetra / 이벤트 인프라 · 주의 · 위험 이력 — onRender: 이벤트 시작 ~ 범위 끝의 요청량 곡선 + 상태 구간 띠(계층을 합쳐 기동 중 · 진행 중 / 주의 /
// 위험) + 세로 상태 이력(주의 · 위험 구간, 최근이 위). 2026-11-05 디자인 — 판정 · 구간 · 끝난 분 계산은 예전 띠 8줄과 같고 그리는 방식만 바꿨다
// Prometheus 계층 = 점 단계 코드(단계 × 100 + 순서 — 50 기동 중 · 100 진행 중 · 2xx 주의 · 3xx 위험, 이름은 codeData.reasons)
// CloudWatch 계층(엣지 · ALB · RDS) = 1분 재료를 계층 상태 칸과 같은 기준으로 판정 — ALB 는 Prometheus 의 Ready 0 · 기동 중과 같은 줄에 겹친다
// 창(2026-11-05 수정 2): 왼쪽 끝 = 이벤트 시작(ev_start — 트래픽 라이브 Q 와 같은 값)이 고른 범위 시작보다 앞이면 거기부터. Prometheus 계층은 변수 hist_w
// 창의 서브쿼리라 그 앞부터 와 있다. 고른 범위 시작 앞은 띠를 옅게, CloudWatch 계층이 그 앞을 못 읽었으면(지난 범위) 회색 + 목록 끝에 안내
// 그래프 창(수정 8): 곡선 · 띠는 codeData.graph_win(30분) 창만 그린다 — 지금 모드 = 최근 30분, 지난 범위 = 위 창(이벤트 시작 ~ 범위 끝) 안에서 요청량이
// 가장 큰 시각 앞 graph_pre(10분) ~ 뒤 20분(창 끝을 넘으면 안쪽으로 밀어 30분을 맞춘다, 전체가 30분보다 짧으면 전체, 요청이 없으면 범위 끝 앞 30분).
// 창 밖 띠는 그래프 양 끝에 '← 기동 중 1' · '주의 2 →'. 오른쪽 목록 · 판정은 그대로 이벤트 시작 ~ 범위 끝 전체(쿼리 그대로 — 창은 받은 점에서 JS 가 고른다)
const hi = htmlNode.hi;
if (!hi) return;
const cfg = codeData;
const now = Date.now();
const to = data.timeRange ? data.timeRange.to.valueOf() : now;
const panelFrom = data.timeRange ? data.timeRange.from.valueOf() : now - 1800000; // CloudWatch 계층이 읽은 구간 시작(지금 모드면 넓힌 창)
const picked = Number(getTemplateSrv().replace('${__from}')); // 고른 범위 시작(대시보드 — 패널 timeFrom 과 상관없다)
const rangeFrom = Number.isFinite(picked) && picked > 0 && picked < to ? picked : panelFrom;
const live = now - to < 90000;
const ok = (x) => x !== null && x !== undefined && !Number.isNaN(x);

// 이름별 점 [[t, v]…] (시각 순, 값 없는 점은 뺀다)
const series = {};
for (const f of data.series || []) {
  const key = cfg.keys[f.refId];
  const tf = f.fields.find((x) => x.type === 'time');
  const vf = f.fields.find((x) => x.type === 'number');
  if (!key || !tf || !vf) continue;
  const t = Array.from(tf.values);
  const v = Array.from(vf.values);
  const pts = series[key] || (series[key] = []);
  for (let i = 0; i < t.length; i++) if (ok(v[i])) pts.push([t[i], v[i]]);
}
for (const k of Object.keys(series)) series[k].sort((a, b) => a[0] - b[0]);

const empty = !(series.alive && series.alive.length);
hi.root.classList.toggle('is-empty', empty);
hi.empty.textContent = empty ? cfg.empty : '';
// 왼쪽 끝 — 이벤트 시작이 고른 범위 시작보다 앞이면(범위에 이벤트가 있을 때만) 이벤트 시작, 아니면 고른 범위 시작
const evStart = series.ev_start && series.ev_start.length ? series.ev_start[0][1] : null;
const from = !empty && evStart !== null && evStart > 0 && evStart < rangeFrom ? evStart : rangeFrom;
const cwFrom = Math.max(from, panelFrom); // CloudWatch 계층이 실제로 읽은 구간 시작

// 그래프 창 [gs, ge](수정 8) — 요청량 최고 점 = from ~ to 안 곡선 점 중 가장 큰 값(같으면 앞 점), 0 뿐이면 요청 없음
const GW = (cfg.graph_win || 1800) * 1000;
const GPRE = (cfg.graph_pre || 600) * 1000;
let reqTop = null;
for (const p of series.curve || []) if (p[0] >= from && p[0] <= to && p[1] > 0 && (!reqTop || p[1] > reqTop[1])) reqTop = p;
let gs = from;
let ge = to;
if (to - from > GW) {
  if (live || !reqTop) gs = to - GW; // 지금 모드 = 최근 30분, 요청이 없으면 범위 끝 앞 30분
  else gs = Math.min(Math.max(reqTop[0] - GPRE, from), to - GW); // 최고 시각 앞 10분 ~ 뒤 20분, 밖이면 안쪽으로
  ge = gs + GW;
}

const lvOf = (c) => Math.floor(c / 100) + (c % 100 >= 50 ? 0.5 : 0);
const lvClass = (lv) => 'hi-lv' + (lv === 0.5 ? '05' : String(lv));
const pad = (n) => String(n).padStart(2, '0');
const kst = (ms, sec) => {
  const d = new Date(ms + 9 * 3600000);
  return pad(d.getUTCHours()) + ':' + pad(d.getUTCMinutes()) + (sec ? ':' + pad(d.getUTCSeconds()) : '');
};
const commas = (n) => String(Math.round(n)).replace(/\B(?=(\d{3})+(?!\d))/g, ',');
const dur = (ms) => {
  const s = Math.max(1, Math.round(ms / 1000));
  if (s < 60) return s + '초';
  const m = Math.floor(s / 60);
  return m + '분' + (s % 60 ? ' ' + (s % 60) + '초' : '');
};

// 점 간격 — Prometheus 계층(15초, 범위가 길면 Grafana 가 늘린다)
function stepOf(pts, fallback) {
  const d = [];
  for (let i = 1; i < pts.length && d.length < 50; i++) d.push(pts[i][0] - pts[i - 1][0]);
  if (!d.length) return fallback;
  d.sort((a, b) => a - b);
  return d[Math.floor(d.length / 2)];
}

// 이어진 같은 단계의 점 → 구간 {s, e, lv, c(가장 큰 코드), why(그 코드의 이유), sec(시각에 초를 붙일지)}
function runs(entries, step, sec) {
  const out = [];
  let cur = null;
  for (const en of entries) {
    const lv = lvOf(en.c);
    if (cur && lv === cur.lv && en.t - cur.last <= step * 1.5) {
      cur.last = en.t;
      cur.e = en.t + step;
      if (en.c > cur.c) {
        cur.c = en.c;
        cur.why = en.why;
      }
    } else {
      cur = { s: en.t, e: en.t + step, last: en.t, lv: lv, c: en.c, why: en.why, sec: sec };
      out.push(cur);
    }
  }
  return out;
}

// 구간 안 값 계열 최대
function maxIn(key, s, e) {
  let m = null;
  for (const [t, v] of series[key] || []) if (t >= s - 1 && t < e && (m === null || v > m)) m = v;
  return m;
}

// 앱 Pod 이유 값(그 구간 최대) — 코드는 dash_event_infra.APP_REASONS(206 · 307 스로틀, 207 · 308 바쁜 스레드, 208 풀, 205 · 305 · 306 p95,
// 204 · 304 5xx)
function appValue(c, s, e) {
  if (c === 206 || c === 307) {
    const v = maxIn('v_thr', s, e);
    return v === null ? '' : '스로틀 ' + Math.round(v * 100) + '%';
  }
  if (c === 207 || c === 308) {
    const v = maxIn('v_busy', s, e);
    return v === null ? '' : '바쁜 스레드 ' + Math.round(v);
  }
  if (c === 208) {
    const v = maxIn('v_pool', s, e);
    const n = maxIn('v_pods', s, e);
    return v === null ? '' : '풀 최대 ' + Math.round(v) + (n ? '/' + Math.round(n) : '') + ' Pod';
  }
  if (c === 205 || c === 305 || c === 306) {
    const v = maxIn('v_p95', s, e);
    return v === null ? '' : 'p95 ' + commas(v * 1000) + 'ms';
  }
  if (c === 204 || c === 304) {
    const v = maxIn('v_err', s, e);
    return v === null ? '' : '5xx ' + (v * 100).toFixed(1) + '%';
  }
  return '';
}

// Prometheus 계층: 코드 계열 → 점(이유 이름은 codeData.reasons)
function promEntries(key, layerKey) {
  return (series[key] || []).map(([t, c]) => ({ t: t, c: Math.round(c), why: (cfg.reasons[layerKey] || {})[String(Math.round(c))] || '' }));
}

// CloudWatch 1분 재료 → 분 시각별 값
// 범위 끝까지 끝난 분만(점 시각 = 분 시작, 값 = 그 분 전체) — 범위 끝이 13:20:10 이면 13:20 점은 쓰지 않는다(칸의 cw_done 과 같다)
function minutes(keys) {
  const m = new Map();
  const done = to - (cfg.cw_period || 60) * 1000;
  for (const k of keys) {
    for (const [t, v] of series[k] || []) {
      if (t > done) continue;
      const key = Math.floor(t / 60000) * 60000;
      const row = m.get(key) || {};
      row[k] = (row[k] || 0) + v; // 같은 분 여러 계열(SEARCH)이면 더한다(합 · 하나뿐인 최대 계열)
      m.set(key, row);
    }
  }
  return Array.from(m.entries()).sort((a, b) => a[0] - b[0]);
}

function edgeEntries() {
  return minutes(['cf5', 'cfreq', 'fexe', 'fval', 'fthr', 'kvs']).map(([t, r]) => {
    const busy = (r.cfreq || 0) >= cfg.cw_min_req;
    const r5 = r.cf5 || 0;
    const fe = (r.fexe || 0) + (r.fval || 0);
    if ((busy && r5 >= cfg.err_danger_pct) || (r.fthr || 0) >= 1)
      return { t: t, c: 301, why: (r.fthr || 0) >= 1 ? 'api-gate 스로틀 ' + Math.round(r.fthr) : '5xx ' + r5.toFixed(1) + '%' };
    if ((busy && r5 >= cfg.err_warn_pct) || fe >= 1 || (r.kvs || 0) >= 1)
      return { t: t, c: 201, why: fe >= 1 ? 'Function 오류 ' + Math.round(fe) : (r.kvs || 0) >= 1 ? 'KVS 오류 ' + Math.round(r.kvs) : '5xx ' + r5.toFixed(1) + '%' };
    return { t: t, c: 0, why: '' };
  });
}

function albEntries() {
  return minutes(['elb5', 't5', 'req', 'p99']).map(([t, r]) => {
    const req = r.req || 0;
    const busy = req >= cfg.cw_min_req;
    const p99 = r.p99;
    const t5 = r.t5 || 0;
    const reqTxt = ' (요청 ' + commas(req) + '/분)';
    if ((r.elb5 || 0) >= 1) return { t: t, c: 301, why: 'ELB 5xx ' + Math.round(r.elb5) };
    if (req > 0 && t5 / req >= cfg.err_danger) return { t: t, c: 302, why: '대상 5xx ' + Math.round(t5) + reqTxt };
    if (busy && ok(p99) && p99 >= cfg.p95_danger) return { t: t, c: 303, why: 'p99 ' + commas(p99 * 1000) + 'ms' + reqTxt };
    if (t5 >= 1) return { t: t, c: 201, why: '대상 5xx ' + Math.round(t5) + reqTxt };
    if (busy && ok(p99) && p99 >= cfg.p95_warn) return { t: t, c: 202, why: 'p99 ' + commas(p99 * 1000) + 'ms' + reqTxt };
    return { t: t, c: 0, why: '' };
  });
}

function rdsEntries() {
  return minutes(['rds_cpu', 'rds_conn']).map(([t, r]) => {
    const conn = r.rds_conn;
    const cpu = r.rds_cpu;
    if (ok(conn) && conn >= cfg.rds_conn_danger) return { t: t, c: 301, why: '연결 ' + Math.round(conn) };
    if (ok(cpu) && cpu >= cfg.rds_cpu_warn) return { t: t, c: 201, why: 'CPU ' + Math.round(cpu) + '%' };
    if (ok(conn) && conn >= cfg.rds_conn_warn) return { t: t, c: 202, why: '연결 ' + Math.round(conn) };
    return { t: t, c: 0, why: '' };
  });
}

const step = stepOf(series.c_app || series.alive || [], 15000);
// 줄 순서 = codeData.layers (수집 · 엣지 · ALB · 앱 Pod · Redis · RDS · 확장 · 플랫폼)
const rows = [
  { runs: runs(promEntries('c_collect', 'collect'), step, true) },
  { runs: runs(edgeEntries(), 60000, false), cw: true },
  { runs: runs(albEntries(), 60000, false).concat(runs(promEntries('c_alb', 'alb'), step, true)), cw: true },
  { runs: runs(promEntries('c_app', 'app'), step, true), app: true },
  { runs: runs(promEntries('c_redis', 'redis'), step, true) },
  { runs: runs(rdsEntries(), 60000, false), cw: true },
  { runs: runs(promEntries('c_scale', 'scale'), step, true) },
  { runs: runs(promEntries('c_platform', 'platform'), step, true) },
];

// ---------- 그리기 ----------
const el = hi.el;
for (const g of [hi.grid, hi.bands, hi.curve, hi.over, hi.labels]) while (g.firstChild) g.removeChild(g.firstChild);
const span = Math.max(1, ge - gs);
const X = (t) => hi.x0 + ((Math.min(Math.max(t, gs), ge) - gs) / span) * (hi.x1 - hi.x0);
// 머리 — 그래프 창 + 목록 범위(이벤트 시작('이벤트 전체' 시작, ev_start) ~ 범위 끝. 왼쪽 끝은 늘 이벤트 시작이거나 그보다 앞(고른 범위가 더 앞이면))
hi.range.textContent = empty ? '' : '그래프 ' + kst(gs, false) + ' ~ ' + kst(ge, false) + ' (' + dur(ge - gs) + ') · 목록 ' +
  (evStart !== null ? '이벤트 시작 ' + kst(evStart, false) : '범위 시작 ' + kst(from, false)) + ' ~ 범위 끝 ' + kst(to, false);
if (!hi.legend.firstChild) {
  for (const [cls, txt] of [['hi-sw hi-sw-line', '요청량 (req/s)'], ['hi-sw hi-sw-warn', '주의'], ['hi-sw hi-sw-danger', '위험'],
    ['hi-sw hi-sw-info', '기동 중 · 진행 중']]) {
    const sp = document.createElement('span');
    const sw = document.createElement('i');
    sw.className = cls;
    sp.appendChild(sw);
    sp.appendChild(document.createTextNode(txt));
    hi.legend.appendChild(sp);
  }
}

// 시각 눈금 · 격자(6개 이하) · 바닥선
const choices = [1, 2, 5, 10, 15, 30, 60, 120, 180, 360, 720, 1440].map((m) => m * 60000);
const tick = choices.find((c) => span / c <= 6) || choices[choices.length - 1];
for (let t = Math.ceil((gs + 9 * 3600000) / tick) * tick - 9 * 3600000; t <= ge; t += tick) {
  const xt = X(t);
  el('line', { x1: xt.toFixed(1), x2: xt.toFixed(1), y1: hi.top, y2: hi.base }, hi.grid);
  const edge = xt > hi.W - 22;
  el('text', { x: (edge ? hi.W - 2 : Math.max(16, xt)).toFixed(1), y: hi.base + 13, class: 'hi-tick', 'text-anchor': edge ? 'end' : 'middle' },
    hi.grid).textContent = kst(t, false);
}
el('line', { x1: hi.x0, x2: hi.x1, y1: hi.base, y2: hi.base, class: 'hi-base' }, hi.grid);

// 상태 구간 띠 — 계층을 합친 구간(위험 > 주의 > 기동 중 · 진행 중), 세로 전체. 겹치면 높은 단계만 칠한다
const klass = (lv) => (lv >= 3 ? 'danger' : lv >= 2 ? 'warn' : lv > 0 ? 'info' : null);
const all = [];
rows.forEach((r, i) => {
  for (const run of r.runs) {
    const k = klass(run.lv);
    if (k && run.e > from && run.s < to) all.push({ s: Math.max(run.s, from), e: Math.min(run.e, to), k: k, lv: run.lv, layer: i });
  }
});
function merged(k) {
  const xs = all.filter((a) => a.k === k).sort((a, b) => a.s - b.s);
  const out = [];
  for (const a of xs) {
    const last = out[out.length - 1];
    if (last && a.s <= last.e + 1000) {
      last.e = Math.max(last.e, a.e);
      last.parts.push(a);
    } else out.push({ s: a.s, e: a.e, k: k, parts: [a] });
  }
  return out;
}
function minus(list, cover) { // list 구간에서 cover 구간을 뺀 조각 [[s, e]…]
  let pieces = list.map((a) => [a.s, a.e]);
  for (const c of cover) {
    const next = [];
    for (const [s, e] of pieces) {
      if (c.e <= s || c.s >= e) next.push([s, e]);
      else {
        if (c.s > s) next.push([s, c.s]);
        if (c.e < e) next.push([c.e, e]);
      }
    }
    pieces = next;
  }
  return pieces;
}
const bands = { danger: merged('danger'), warn: merged('warn'), info: merged('info') };
const paint = {
  danger: bands.danger.map((b) => [b.s, b.e]), warn: minus(bands.warn, bands.danger), info: minus(bands.info, bands.danger.concat(bands.warn)),
};
for (const k of ['info', 'warn', 'danger']) {
  for (const [s, e] of paint[k]) {
    if (e <= gs || s >= ge) continue; // 그래프 창 밖(수정 8 — 양 끝 표시로)
    const x0 = X(s);
    el('rect', { x: x0.toFixed(1), y: hi.top, width: Math.max(2, X(e) - x0).toFixed(1), height: hi.base - hi.top, class: 'hi-b-' + k }, hi.bands);
  }
}

// 요청량 곡선 — 그래프 창(수정 8), 300칸 안팎으로 묶어(칸마다 최대) 선 + 아래 면. 값이 없는 칸이 이어지면 끊는다
const req = (series.curve || []).filter(([t]) => t >= gs && t <= ge);
const BUCKETS = 300;
const bw = span / BUCKETS;
const bucket = [];
for (const [t, v] of req) {
  const i = Math.min(BUCKETS - 1, Math.floor((t - gs) / bw));
  if (!bucket[i] || v > bucket[i][1]) bucket[i] = [t, v];
}
let peak = null;
for (const p of bucket) if (p && (!peak || p[1] > peak[1])) peak = p;
const ymax = Math.max(1, (peak ? peak[1] : 0) * 1.08);
const Y = (v) => hi.base - (v / ymax) * (hi.base - hi.top);
const segs = [];
let cur = [];
bucket.forEach((p, i) => {
  if (!p) return;
  if (cur.length && i - cur[cur.length - 1].i > Math.max(2, Math.ceil(60000 / bw))) {
    segs.push(cur);
    cur = [];
  }
  cur.push({ i: i, p: p });
});
if (cur.length) segs.push(cur);
for (const sg of segs) {
  const line = sg.map((q, j) => (j ? 'L' : 'M') + X(q.p[0]).toFixed(1) + ',' + Y(q.p[1]).toFixed(1)).join(' ');
  const a = X(sg[0].p[0]).toFixed(1);
  const b = X(sg[sg.length - 1].p[0]).toFixed(1);
  el('path', { d: line + ' L' + b + ',' + hi.base + ' L' + a + ',' + hi.base + ' Z', class: 'hi-area' }, hi.curve);
  el('path', { d: line, class: 'hi-line' }, hi.curve);
}

// 범위 시작 앞(이벤트 시작 ~ 고른 범위 시작)은 곡선 · 띠를 옅게 + 범위 시작 점선 — 그래프 창에 걸릴 때만(수정 8, 점선은 창 안일 때).
// 지금 모드 CloudWatch 끝 3분(아직 안 들어왔을 수 있다)은 바닥에 회색 줄
if (from < rangeFrom && rangeFrom > gs) {
  const xs = X(rangeFrom);
  el('rect', { x: hi.x0, y: hi.top - 2, width: Math.max(0, xs - hi.x0).toFixed(1), height: hi.base - hi.top + 2, class: 'hi-before' }, hi.over);
  if (rangeFrom < ge) el('line', { x1: xs.toFixed(1), x2: xs.toFixed(1), y1: hi.top - 2, y2: hi.base, class: 'hi-start' }, hi.over);
}
if (live && !empty) {
  const s = Math.max(gs, now - cfg.cw_lag * 1000);
  el('rect', { x: X(s).toFixed(1), y: hi.base - 3, width: Math.max(0, X(to) - X(s)).toFixed(1), height: 3, class: 'hi-lag' }, hi.over);
}

// 띠 위 글자 — '주의 · ALB 1분 · 앱 Pod 15초'(단계 · 계층 짧은 이름 · 그 계층이 띠 안에 있던 길이). 위험 → 주의 → 기동 중 차례로 자리를 잡고(2줄),
// 앞 글자와 겹치면 둘째 줄, 자리가 없으면 끝을 줄이거나 뺀다(전체는 오른쪽 목록)
const placed = [[], []];
function fitText(node, maxW) { // 넘치면 말줄임 + 전체 글은 마우스를 올리면(SVG title)
  const full = node.textContent;
  if (node.getComputedTextLength() <= maxW) return;
  for (let n = full.length - 1; n > 0; n--) {
    node.textContent = full.slice(0, n).replace(/[\s·]+$/, '') + '…';
    if (node.getComputedTextLength() <= maxW) {
      el('title', {}, node).textContent = full;
      return;
    }
  }
  node.textContent = '';
}
const words = { danger: '위험', warn: '주의', info: '기동 중' };
const hidden = (b, k) => k !== 'danger' && minus([b], k === 'warn' ? bands.danger : bands.danger.concat(bands.warn)).length === 0; // 다 가려졌다
const wordOf = (b, k) => (k === 'info' && b.parts.every((a) => a.lv === 1) ? '진행 중' : words[k]);

// 그래프 창 밖 띠(수정 8) — 창 앞 · 뒤에 통째로 있는 띠(보이는 단계만)를 단계 · 글자별로 세어 왼쪽 끝 '← 기동 중 1', 오른쪽 끝 '주의 2 →'(11px 상태색).
// 창에 걸친 띠는 창 안에 잘려 보이므로 세지 않는다. 띠 글자 첫 줄에 자리를 먼저 잡는다(띠 글자가 피한다)
const outs = { L: [], R: [] };
for (const k of ['danger', 'warn', 'info']) {
  for (const b of bands[k]) {
    if (hidden(b, k)) continue;
    const side = b.e <= gs ? 'L' : b.s >= ge ? 'R' : null;
    if (!side) continue;
    const w = wordOf(b, k);
    const hit = outs[side].find((o) => o.w === w);
    if (hit) hit.n += 1;
    else outs[side].push({ k: k, w: w, n: 1 });
  }
}
for (const side of ['L', 'R']) {
  const items = outs[side];
  if (!items.length) continue;
  const t = el('text', { x: (side === 'L' ? hi.x0 : hi.x1).toFixed(1), y: (4 + hi.labelRow - 3).toFixed(1), class: 'hi-out',
    'text-anchor': side === 'L' ? 'start' : 'end' }, hi.labels);
  items.forEach((o, j) => {
    if (j) el('tspan', { class: 'hi-sep' }, t).textContent = ' · ';
    el('tspan', { class: 'hi-lab-' + o.k }, t).textContent = (side === 'L' && j === 0 ? '← ' : '') + o.w + ' ' + o.n +
      (side === 'R' && j === items.length - 1 ? ' →' : '');
  });
  el('title', {}, t).textContent = '그래프 창 ' + (side === 'L' ? '앞' : '뒤') + '에 ' + items.map((o) => o.w + ' ' + o.n).join(' · ') +
    ' — 자세한 건 오른쪽 상태 이력';
  const w = t.getComputedTextLength();
  placed[0].push(side === 'L' ? [hi.x0, hi.x0 + w] : [hi.x1 - w, hi.x1]);
}

for (const k of ['danger', 'warn', 'info']) {
  for (const b of bands[k]) {
    if (hidden(b, k)) continue;
    if (b.e <= gs || b.s >= ge) continue; // 그래프 창 밖 — 위 양 끝 표시
    const per = {};
    for (const a of b.parts) per[a.layer] = (per[a.layer] || 0) + (a.e - a.s);
    const word = wordOf(b, k);
    const txt = word + ' · ' + Object.keys(per).map((i) => cfg.short[i] + ' ' + dur(per[i])).join(' · ');
    const xa = X(b.s) + 3; // 띠 오른쪽으로 쓰는 시작점
    const xe = X(b.s) - 3; // 오른쪽에 자리가 없으면(범위 끝에 붙은 띠) 띠 왼쪽으로 — 끝을 여기에 맞춘다
    for (let row = 0; row < 2; row++) {
      const taken = placed[row];
      const y = (4 + hi.labelRow * (row + 1) - 3).toFixed(1);
      const right = taken.filter((r) => r[0] > xa).reduce((m, r) => Math.min(m, r[0] - 8), hi.x1);
      const left = taken.filter((r) => r[1] < xe).reduce((m, r) => Math.max(m, r[1] + 8), hi.x0);
      const freeR = !taken.some((r) => xa < r[1] + 8 && xa + 40 > r[0]) && right - xa >= 40;
      const freeL = !taken.some((r) => xe - 40 < r[1] + 8 && xe > r[0]) && xe - left >= 40;
      if (!freeR && !freeL) continue; // 그 줄에 자리가 없다
      const toRight = freeR && (right - xa >= 120 || !freeL || right - xa >= xe - left);
      const t = el('text', { x: (toRight ? xa : xe).toFixed(1), y: y, class: 'hi-lab hi-lab-' + k, 'text-anchor': toRight ? 'start' : 'end' },
        hi.labels);
      t.textContent = txt;
      fitText(t, toRight ? right - xa : xe - left);
      if (!t.textContent) {
        hi.labels.removeChild(t);
        continue;
      }
      const w = t.getComputedTextLength();
      taken.push(toRight ? [xa, xa + w] : [xe - w, xe]);
      break;
    }
  }
}

// 최고점 — 점 + '702 req/s · 20:40'
if (peak && peak[1] > 0) {
  const px = X(peak[0]);
  const py = Y(peak[1]);
  el('circle', { cx: px.toFixed(1), cy: py.toFixed(1), r: 3.5, class: 'hi-peak' }, hi.labels);
  const right = px < hi.x1 - 130;
  const t = el('text', { x: (right ? px + 7 : px - 7).toFixed(1), y: (py + 4).toFixed(1), class: 'hi-peak-t', 'text-anchor': right ? 'start' : 'end' },
    hi.labels);
  t.textContent = (peak[1] < 10 ? peak[1].toFixed(1) : commas(peak[1])) + ' req/s · ' + kst(peak[0], false);
}

// ---------- 상태 이력(오른쪽) — 주의 · 위험 구간, 최근이 위. 넘치면 목록 안에서 스크롤(새로고침 때 스크롤 자리를 지킨다) ----------
const list = hi.list;
const scroll = list.scrollTop;
while (list.firstChild) list.removeChild(list.firstChild);
function div(cls, parent, txt) {
  const d = document.createElement('div');
  d.className = cls;
  if (txt !== undefined) d.textContent = txt;
  parent.appendChild(d);
  return d;
}
const recs = [];
rows.forEach((r, i) => {
  for (const run of r.runs) {
    if (run.lv < 2 || run.e <= from || run.s >= to) continue;
    let why = run.why;
    if (r.app) {
      const v = appValue(run.c, run.s, run.e);
      if (v) why += ' · ' + v;
    }
    recs.push({ s: run.s, e: run.e, layer: cfg.layers[i], lv: run.lv, why: why, len: run.e - run.s, sec: run.sec });
  }
});
recs.sort((a, b) => b.s - a.s);
if (!recs.length) div('hi-none', list, empty ? '' : from < rangeFrom ? '이벤트 시작부터 주의 · 위험 없음' : '범위 안 주의 · 위험 없음'); // 목록 칸 가운데 13px
for (const r of recs.slice(0, 300)) {
  const k = r.lv >= 3 ? 'danger' : 'warn';
  const item = div('hi-item', list);
  div('hi-time', item, kst(r.s, r.sec));
  div('hi-dot hi-d-' + k, div('hi-rail', item));
  const body = div('hi-body', item);
  const l1 = div('hi-l1', body);
  div('hi-layer', l1, r.layer);
  div('hi-chip hi-chip-' + k, l1, r.lv >= 3 ? '위험' : '주의');
  const why = div('hi-why', body, r.why || '–');
  why.title = r.why || '';
  div('hi-len', body, dur(r.len) + ' · ' + kst(r.s, r.sec) + ' ~ ' + kst(r.e, r.sec));
}
if (!empty && cwFrom > from + 60000) { // CloudWatch 계층이 이벤트 시작부터가 아니다(지난 범위)
  div('hi-note', list, 'CloudWatch 계층(엣지 · ALB · RDS)은 ' + kst(cwFrom, false) + ' 부터(고른 범위) — 그 앞은 위 링크 \'이벤트 전체\'');
}
list.scrollTop = scroll;
