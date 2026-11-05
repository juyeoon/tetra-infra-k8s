// Tetra / 이벤트 인프라 · 주의 · 위험 이력 — onRender: 이벤트 시작 ~ 범위 끝의 계층별 단계 띠 + 기록 목록(주의 · 위험 구간, 최근이 위)
// Prometheus 계층 = 점 단계 코드(단계 × 100 + 순서 — 50 기동 중 · 100 진행 중 · 2xx 주의 · 3xx 위험, 이름은 codeData.reasons)
// CloudWatch 계층(엣지 · ALB · RDS) = 1분 재료를 계층 상태 칸과 같은 기준으로 판정 — ALB 는 Prometheus 의 Ready 0 · 기동 중과 같은 줄에 겹친다
// 창(2026-11-05 수정 2): 왼쪽 끝 = 이벤트 시작(ev_start — 트래픽 라이브 Q 와 같은 값)이 고른 범위 시작보다 앞이면 거기부터. Prometheus 계층은 변수 hist_w
// 창의 서브쿼리라 그 앞부터 와 있다. 고른 범위 시작 앞은 띠를 옅게, CloudWatch 계층이 그 앞을 못 읽었으면(지난 범위) 회색 + 목록 끝에 안내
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

// 띠
const bands = hi.layer('bands');
const grid = hi.layer('grid');
while (bands.firstChild) bands.removeChild(bands.firstChild);
for (const n of Array.from(grid.querySelectorAll('.hi-axis'))) grid.removeChild(n);
const span = Math.max(1, to - from);
const x = (t) => hi.left + ((Math.min(Math.max(t, from), to) - from) / span) * (hi.right - hi.left);
rows.forEach((r, i) => {
  const y = hi.top + i * hi.rowH + 3;
  const h = hi.rowH - 6;
  const ordered = r.runs.slice().sort((a, b) => a.lv - b.lv); // 낮은 단계부터 — 겹치면 나쁜 쪽이 위
  for (const run of ordered) {
    if (run.e <= from || run.s >= to) continue;
    const x0 = x(run.s);
    const w = Math.max(2, x(run.e) - x0);
    hi.el('rect', { x: x0.toFixed(1), y: y, width: w.toFixed(1), height: h, class: lvClass(run.lv) }, bands);
  }
  if (r.cw && live) {
    const s = Math.max(from, now - cfg.cw_lag * 1000);
    hi.el('rect', { x: x(s).toFixed(1), y: y, width: Math.max(0, x(to) - x(s)).toFixed(1), height: h, class: 'hi-lag' }, bands);
  }
  if (r.cw && cwFrom > from + 1000) { // 지난 범위 — CloudWatch 는 고른 범위만 읽었다(그 앞은 회색)
    hi.el('rect', { x: x(from).toFixed(1), y: y, width: Math.max(0, x(cwFrom) - x(from)).toFixed(1), height: h, class: 'hi-nocw' }, bands);
  }
});
// 고른 범위 시작 앞(이벤트 시작 ~ 범위 시작)은 옅게 + 범위 시작 점선 — 지금 보는 범위가 보이게
if (from < rangeFrom) {
  const xs = x(rangeFrom);
  hi.el('rect', { x: hi.left, y: hi.top, width: Math.max(0, xs - hi.left).toFixed(1), height: hi.axisY - hi.top, class: 'hi-before' }, bands);
  hi.el('line', { x1: xs.toFixed(1), x2: xs.toFixed(1), y1: hi.top, y2: hi.axisY, class: 'hi-start' }, bands);
}

// 시간 눈금 — 6개 이하
const choices = [1, 2, 5, 10, 15, 30, 60, 120, 180, 360, 720, 1440].map((m) => m * 60000);
const tick = choices.find((c) => span / c <= 6) || choices[choices.length - 1];
for (let t = Math.ceil((from + 9 * 3600000) / tick) * tick - 9 * 3600000; t <= to; t += tick) {
  const xt = x(t);
  hi.el('line', { x1: xt.toFixed(1), x2: xt.toFixed(1), y1: hi.top, y2: hi.axisY, class: 'hi-axis' }, grid);
  const edge = xt > hi.W - 20; // 오른쪽 끝 눈금 글자가 잘리지 않게 끝을 맞춘다
  const lab = hi.el('text', { x: (edge ? hi.W - 2 : xt).toFixed(1), y: hi.axisY + 12, class: 'hi-tick hi-axis', 'text-anchor': edge ? 'end' : 'middle' },
    grid);
  lab.textContent = kst(t, false);
}

// 기록 목록 — 주의 · 위험 구간, 최근이 위
const list = hi.list;
while (list.firstChild) list.removeChild(list.firstChild);
function line(cells, cls) {
  const d = document.createElement('div');
  d.className = 'hi-row' + (cls ? ' ' + cls : '');
  for (const [txt, c] of cells) {
    const s = document.createElement('span');
    if (c) s.className = c;
    s.textContent = txt;
    d.appendChild(s);
  }
  list.appendChild(d);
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
    recs.push({ s: run.s, layer: cfg.layers[i], lv: run.lv, why: why, len: run.e - run.s, sec: run.sec });
  }
});
recs.sort((a, b) => b.s - a.s);
line([['시각', ''], ['계층', ''], ['등급', ''], ['이유', ''], ['길이', '']], 'hi-head');
if (!recs.length) {
  const d = document.createElement('div');
  d.className = 'hi-none';
  d.textContent = empty ? '' : from < rangeFrom ? '이벤트 시작부터 주의 · 위험 없음' : '범위 안 주의 · 위험 없음';
  list.appendChild(d);
}
const cwNote = !empty && cwFrom > from + 60000; // CloudWatch 계층이 이벤트 시작부터가 아니다(지난 범위)
const maxRows = (hi.rows || cfg.rows) - (cwNote ? 1 : 0); // 패널 높이에 맞춘 줄 수(onInit) — 안내 한 줄 몫을 뺀다
for (const r of recs.slice(0, maxRows)) {
  line([[kst(r.s, r.sec), ''], [r.layer, ''], [r.lv >= 3 ? '위험' : '주의', 'hi-g' + r.lv], [r.why, ''], [dur(r.len), '']]);
}
if (recs.length > maxRows) {
  const d = document.createElement('div');
  d.className = 'hi-more';
  d.textContent = '그 앞 ' + (recs.length - maxRows) + '건 더 — 범위 끝을 앞으로 옮겨 본다';
  list.appendChild(d);
}
if (cwNote) {
  const d = document.createElement('div');
  d.className = 'hi-more';
  d.textContent = 'CloudWatch 계층(엣지 · ALB · RDS)은 ' + kst(cwFrom, false) + ' 부터(고른 범위) — 그 앞은 위 링크 \'이벤트 전체\'';
  list.appendChild(d);
}
