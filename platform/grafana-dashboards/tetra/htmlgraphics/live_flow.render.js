// Tetra / 이벤트 인프라 · 트래픽 라이브 — onRender: 패널 데이터(data.series)로 값 · Pod 상자 · 흐름을 고친다
// 범위 끝이 지금(90초 안)이면 '지금 값' + 움직이는 점, 아니면 멈춘 그림 + '범위 최대 (그 시각)'. codeData.keys = refId → 이름
// 요청량 · Pod 막대 · RDS 점(codeData.recent)은 지금 모드에서 최근 10초(점 간격 5초 × 2) 최대 — 1초 점 최대라 몰림 한 초가 바로 사라지지 않게
const lf = htmlNode.lf;
if (!lf) return;
const cfg = codeData;
const now = Date.now();
const to = data.timeRange ? data.timeRange.to.valueOf() : now;
const from = data.timeRange ? data.timeRange.from.valueOf() : now;
const live = now - to < 90000;
lf.live = live;

// 이름별 계열 {t, v, labels}
const series = {};
for (const f of data.series || []) {
  const key = cfg.keys[f.refId];
  const tf = f.fields.find((x) => x.type === 'time');
  const vf = f.fields.find((x) => x.type === 'number');
  if (!key || !tf || !vf) continue;
  (series[key] = series[key] || []).push({ t: Array.from(tf.values), v: Array.from(vf.values), labels: vf.labels || {} });
}
const ok = (x) => x !== null && x !== undefined && !Number.isNaN(x);

// 지금 = 마지막 값(5분 안 — CloudWatch 는 1~3분 늦다), 최근 최대 키는 마지막 점부터 recent_ms 안 최대. 범위 = 최대와 그 시각
const recent = new Set(cfg.recent || []);
function pick(s, key) {
  let v = null;
  let at = null;
  if (live && recent.has(key)) {
    let last = null;
    for (let i = s.v.length - 1; i >= 0; i--) {
      if (!ok(s.v[i])) continue;
      if (last === null) {
        if (now - s.t[i] >= 300000) break;
        last = s.t[i];
      }
      if (last - s.t[i] >= cfg.recent_ms) break;
      if (v === null || s.v[i] > v) {
        v = s.v[i];
        at = s.t[i];
      }
    }
  } else if (live) {
    for (let i = s.v.length - 1; i >= 0; i--) {
      if (!ok(s.v[i])) continue;
      if (now - s.t[i] < 300000) {
        v = s.v[i];
        at = s.t[i];
      }
      break;
    }
  } else {
    for (let i = 0; i < s.v.length; i++) {
      if (ok(s.v[i]) && (v === null || s.v[i] > v)) {
        v = s.v[i];
        at = s.t[i];
      }
    }
  }
  return { v: v, at: at };
}
const one = (key) => ((series[key] || [])[0] ? pick(series[key][0], key) : { v: null, at: null });
const perPod = (key) => {
  const out = {};
  for (const s of series[key] || []) if (s.labels.p) out[s.labels.p] = pick(s, key).v;
  return out;
};

// 글자
const pad = (n) => String(n).padStart(2, '0');
const kst = (ms) => {
  const d = new Date(ms + 9 * 3600000);
  return pad(d.getUTCHours()) + ':' + pad(d.getUTCMinutes());
};
const commas = (s) => s.replace(/\B(?=(\d{3})+(?!\d))/g, ',');
const n0 = (x) => (ok(x) ? commas(String(Math.round(x))) : '–');
const rate = (x) => (!ok(x) ? '–' : x < 10 ? x.toFixed(1) : n0(x));
const at = (r) => (!live && r.at ? ' (' + kst(r.at) + ')' : '');
const set = (node, s) => {
  node.textContent = s;
};

const rps = one('rps');
const p95 = one('p95');
const errR = one('err');
const ready = one('ready');
const max = one('hpa_max');
const desired = one('hpa_desired');
const sessions = one('sessions');
const empty = !series.ready && !series.rps && !series.sessions;
lf.root.classList.toggle('is-empty', empty);
set(lf.empty, empty ? cfg.empty : '');

// 머리 줄
lf.clock = live
  ? () => {
      const d = new Date(Date.now() + 9 * 3600000);
      set(lf.t.time, '실시간 · ' + pad(d.getUTCHours()) + '시 ' + pad(d.getUTCMinutes()) + '분 ' + pad(d.getUTCSeconds()) + '초 KST');
    }
  : null;
if (live) lf.clock();
else set(lf.t.time, '범위 최대 · ' + kst(from) + '–' + kst(to) + ' KST');
set(lf.t.rps, '요청량 ' + rate(rps.v) + ' req/s' + at(rps));
const p95lv = !ok(p95.v) ? 0 : p95.v >= cfg.p95_danger ? 3 : p95.v >= cfg.p95_warn ? 2 : 0;
set(lf.t.p95, 'p95 ' + (ok(p95.v) ? n0(p95.v * 1000) + 'ms' : '–') + ' · 기준 ' + n0(cfg.p95_warn * 1000) + 'ms' + at(p95));
lf.t.p95.setAttribute('class', 'lf-head lf-lv' + p95lv);
set(lf.t.pods, 'Ready Pod ' + n0(ready.v) + ' / ' + n0(max.v) + at(ready));

// 상태 — 위험(5xx ≥ 2% · p95 ≥ 2초) > 주의(5xx ≥ 1% · p95 ≥ 500ms · Pod 최대) > 확장 중(KEDA 목표 > Ready) > 정상
let lv = 0;
if ((ok(errR.v) && errR.v >= cfg.err_danger) || p95lv === 3) lv = 3;
else if ((ok(errR.v) && errR.v >= cfg.err_warn) || p95lv === 2 || (ok(ready.v) && ok(max.v) && max.v > 0 && ready.v >= max.v)) lv = 2;
else if (ok(desired.v) && ok(ready.v) && desired.v > ready.v) lv = 1;
const words = ['정상', '확장 중', '주의', '위험'];
set(lf.t.state, empty ? '–' : words[lv]);
lf.t.state.setAttribute('class', 'lf-head lf-lv' + lv);
lf.t.stateDot.setAttribute('class', 'lf-state-dot lf-lv' + lv);
// 머리 줄 자리 — 글자 길이를 재서 요청량 · p95 · Ready Pod · 상태를 왼쪽부터 차례로(지난 범위는 '(시각)'이 붙어 길어진다)
// 좌우 여백 48 안에 들지 않으면(좁은 패널) 큰 글자만 그만큼 줄인다
const gap = lf.u(44);
const heads = [lf.t.rps, lf.t.p95, lf.t.pods, lf.t.state];
function placeHead() {
  let hx = 48;
  for (const node of heads.slice(0, 3)) {
    node.setAttribute('x', hx.toFixed(1));
    hx += (node.getComputedTextLength() || 260) + gap;
  }
  lf.t.stateDot.setAttribute('cx', (hx + lf.u(8)).toFixed(1));
  lf.t.state.setAttribute('x', (hx + lf.u(22)).toFixed(1));
}
lf.svg.style.setProperty('--fs-head', lf.headFs.toFixed(1) + 'px');
const textW = heads.reduce((a, n) => a + (n.getComputedTextLength() || 0), 0);
const room = lf.W - 96 - 3 * gap - lf.u(22);
if (textW > room) lf.svg.style.setProperty('--fs-head', ((lf.headFs * room) / textW).toFixed(1) + 'px');
placeHead();

// 상자 값
const cf = one('cf_req');
const gate = one('gate');
set(lf.nodes.user.value, n0(sessions.v) + '명');
set(lf.nodes.cf.value, rate(ok(cf.v) ? cf.v / 60 : null) + ' req/s');
set(lf.nodes.gate.value, '실행 ' + rate(ok(gate.v) ? gate.v / 60 : null) + '/s');
set(lf.nodes.tg.value, rate(rps.v) + ' req/s');
// 대상 그룹 아래 = 요청량의 수집 간격(1초 수집이면 '1초', 15초면 '15초 평균') · 5xx(1분)
const scrape = one('scrape');
const scrapeTxt = !ok(scrape.v) ? '' : scrape.v <= 1.5 ? '1초 · ' : Math.round(scrape.v) + '초 평균 · ';
set(lf.err, scrapeTxt + '5xx ' + (ok(errR.v) ? (errR.v * 100).toFixed(1) : '–') + '%');
lf.err.setAttribute('class', ok(errR.v) && errR.v > 0 ? 'lf-err' : 'lf-note'); // 0 이면 회색, 있으면 빨강
const rcpu = one('redis_cpu');
const ops = one('redis_ops');
set(lf.nodes.redis.label, 'Redis · CPU ' + (ok(rcpu.v) ? n0(rcpu.v * 100) + '%' : '–'));
set(lf.nodes.redis.value, '명령 ' + n0(ops.v) + '/s');
const conn = one('rds_conn');
const dcpu = one('rds_cpu');
set(lf.nodes.rds.label, 'RDS (공용) · CPU ' + (ok(dcpu.v) ? n0(dcpu.v) + '%' : '–'));
set(lf.nodes.rds.value, '연결 ' + n0(conn.v) + ' / ' + cfg.rds_max);
const evConn = one('rds_ev');
set(lf.rdsNote, ok(evConn.v) ? '이 이벤트 연결 ' + n0(evConn.v) : '');
for (const b of Object.values(lf.nodes)) {
  lf.fit(b.label, b.w - lf.u(12));
  lf.fit(b.value, b.w - lf.u(12));
}

// Pod 상자 — 지금: 마지막 Ready(1 정상 · 0 기동 중), 범위: 범위 안에 있던 Pod 모두(값은 범위 최대)
const readyBy = perPod('pod_ready');
const rpsBy = perPod('pod_rps');
const cpuBy = perPod('pod_cpu');
const dbBy = perPod('rds_pod'); // Pod별 DB 커넥션 대여/s
const names = Object.keys(readyBy).filter((p) => ok(readyBy[p])).sort();
const shown = names.slice(0, cfg.max_pods);  // 그 안에서도 높이에 들어가는 만큼(아래)
const podLayer = lf.layer('pods');
const links = lf.layer('links');
const dotLayer = lf.layer('dots');
while (podLayer.firstChild) podLayer.removeChild(podLayer.firstChild);
while (dotLayer.firstChild) dotLayer.removeChild(dotLayer.firstChild);
while (links.children.length > 1) links.removeChild(links.lastChild); // 첫 path = 사용자 → 대상 그룹(뼈대)
// 세로: Pod 열이 그림 높이의 60% 안팎(머리 줄 아래 ~ 범례 위 안) — 줄 높이 22px(화면) 이상 · 60px 이하, 넘치면 '+n Pod'
// 상자 높이는 30px 까지 — 남는 높이는 줄 사이로(선이 퍼져 보이게)
const u = lf.u;
const [px, pwid] = lf.X.pods;
const minRow = u(22);
const avail = lf.bottom - lf.top;
const fit = Math.max(1, Math.floor(avail / minRow));
const rows = shown.slice(0, names.length > fit ? fit - 1 : fit);
const col = Math.min(avail, lf.H * 0.63); // 줄 사이 여백을 빼면 상자 위 ~ 아래가 60% 안팎
const rowH = rows.length ? Math.max(minRow, Math.min(u(60), col / rows.length)) : minRow;
const boxh = Math.min(rowH - u(4), u(30));
const top = lf.yc - (rows.length * rowH) / 2;
const maxRps = Math.max(0.0001, ...rows.map((p) => rpsBy[p] || 0));
const flows = [];
function flow(d, cls, dotCls, n, ms, phase) {
  const path = lf.el('path', { d: d, class: 'lf-link ' + cls }, links);
  if (!live || n <= 0) return;
  const dots = [];
  for (let i = 0; i < n; i++) dots.push(lf.el('circle', { r: u(4).toFixed(1), class: dotCls, cx: -10, cy: -10 }, dotLayer));
  flows.push({ path: path, len: path.getTotalLength(), dots: dots, ms: ms, phase: phase });
}
const density = (x, k, lo, hi) => (ok(x) && x > 0 ? Math.max(lo, Math.min(hi, Math.round(k * Math.log10(x + 1) + lo))) : 0);
const tgR = lf.X.tg[0] + lf.X.tg[1];
const endL = lf.X.end[0];
const podR = px + pwid;
const yc0 = lf.yc.toFixed(1);
rows.forEach((p, i) => {
  const y = top + i * rowH + (rowH - boxh) / 2;
  const h = boxh;
  const yc = (y + h / 2).toFixed(1);
  const starting = readyBy[p] < 1; // 범위 모드는 범위 최대 — 한 번도 Ready 가 아니었던 Pod 만
  const busy = ok(cpuBy[p]) && cpuBy[p] >= cfg.busy;
  const g = lf.el('g', { class: 'lf-pod' + (starting ? ' starting' : busy ? ' busy' : '') }, podLayer);
  lf.el('rect', { x: px, y: y.toFixed(1), width: pwid, height: h.toFixed(1), rx: 4 }, g);
  const ty = (y + h / 2 + u(13) * 0.2).toFixed(1); // 글자 세로 가운데(위로 조금 — 아래에 막대)
  lf.text(g, px + u(10), ty, 'lf-pod-name').textContent = 'Pod ' + p + (starting ? ' · 기동 중' : '');
  lf.text(g, podR - u(10), ty, '', 'end').textContent = starting ? '' : rate(rpsBy[p]) + ' req/s';
  if (!starting) {
    const w = ((pwid - u(20)) * (rpsBy[p] || 0)) / maxRps;
    const by = (y + h - u(4)).toFixed(1);
    lf.el('line', { x1: px + u(10), x2: (px + u(10) + w).toFixed(1), y1: by, y2: by, class: 'lf-bar', 'stroke-width': u(3).toFixed(1) }, g);
  }
  const phase = (i * 0.37) % 1; // Pod 마다 점이 겹치지 않게
  if (!starting) {
    const mid = (tgR + px) / 2;
    flow('M' + tgR + ',' + yc0 + ' C' + mid + ',' + yc0 + ' ' + mid + ',' + yc + ' ' + px + ',' + yc, '', 'lf-dot', density(rpsBy[p], 3, 1, 8), 1500, phase);
    const mid2 = (podR + endL) / 2;
    flow('M' + podR + ',' + yc + ' C' + mid2 + ',' + yc + ' ' + mid2 + ',' + lf.redisY.toFixed(1) + ' ' + endL + ',' + lf.redisY.toFixed(1),
      'lf-link-redis', 'lf-dot-redis', density(ops.v / Math.max(1, rows.length), 2, 1, 4), 1800, phase);
    flow('M' + podR + ',' + yc + ' C' + mid2 + ',' + yc + ' ' + mid2 + ',' + lf.rdsY.toFixed(1) + ' ' + endL + ',' + lf.rdsY.toFixed(1),
      'lf-link-rds', 'lf-dot-rds', density(dbBy[p], 2, 1, 4), 1800, phase); // 대여가 없으면(0) 선만
  }
});
if (names.length > rows.length) {
  lf.text(podLayer, px + pwid / 2, (top + rows.length * rowH + u(14)).toFixed(1), 'lf-legend', 'middle').textContent =
    '+' + (names.length - rows.length) + ' Pod';
}

// 사용자 → 대상 그룹 흐름(뼈대의 첫 path)
const main = links.firstChild;
if (live && main) {
  const n = density(rps.v, 6, 3, 30);
  const dots = [];
  for (let i = 0; i < n; i++) dots.push(lf.el('circle', { r: u(4.5).toFixed(1), class: 'lf-dot', cx: -10, cy: -10 }, dotLayer));
  flows.push({ path: main, len: main.getTotalLength(), dots: dots, ms: 2500, phase: 0 });
}
lf.flows = flows;
