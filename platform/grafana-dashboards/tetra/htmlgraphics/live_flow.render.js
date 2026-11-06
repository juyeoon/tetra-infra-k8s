// Tetra / 이벤트 인프라 · 트래픽 라이브 — onRender: 패널 데이터(data.series)로 값 · Pod 상자 · 흐름을 고친다
// 범위 끝이 지금(90초 안)이면 '지금 값' + 움직이는 점, 아니면 멈춘 그림 + '범위 최대 (그 시각)'. codeData.keys = refId → 이름
// 요청량 · Pod 막대 · RDS 점(codeData.recent)은 지금 모드에서 최근 10초(점 간격 5초 × 2) 최대 — 1초 점 최대라 몰림 한 초가 바로 사라지지 않게
// 데이터 없음(수정 6) — 지금 모드에서 범위 끝 최근 5분 앱 수집(alive_rec = 계층 상태 카드와 같은 규칙)이 없으면 이 이벤트 값(머리 요청량 · p95 · Ready ·
// 상태, 접속 중, 이 이벤트 서버, Pod 줄)은 '–' · '마지막 HH:MM' · '판정 없음'. 공용(입구 · 입장 · RDS)은 그대로(제 데이터).
// Valkey 상자(수정 7)는 Valkey 수집(redis_up 1)이 범위 끝에서 5분 넘었으면 '–' · '마지막 HH:MM' — 같은 쿼리의 라벨 k=valkey_last(시각, 초)
const lf = htmlNode.lf;
if (!lf) return;
const cfg = codeData;
const now = Date.now();
const to = data.timeRange ? data.timeRange.to.valueOf() : now;
const from = data.timeRange ? data.timeRange.from.valueOf() : now;
const live = now - to < 90000;
lf.live = live;

// 이름별 계열 {t, v, labels}
// CloudWatch 1분 점(codeData.cw_done — 입구 도착 · 입장 검사)은 범위 끝까지 끝난 분만(점 시각 + 60초 ≤ 범위 끝) — 칸 · 이력의 cw_done 과 같다
const cwDone = new Set(cfg.cw_done || []);
const series = {};
for (const f of data.series || []) {
  const key = cfg.keys[f.refId];
  const tf = f.fields.find((x) => x.type === 'time');
  const vf = f.fields.find((x) => x.type === 'number');
  if (!key || !tf || !vf) continue;
  let t = Array.from(tf.values);
  let v = Array.from(vf.values);
  if (cwDone.has(key)) {
    const keep = t.map((x) => x + cfg.cw_period * 1000 <= to);
    t = t.filter((_, i) => keep[i]);
    v = v.filter((_, i) => keep[i]);
  }
  (series[key] = series[key] || []).push({ t: t, v: v, labels: vf.labels || {} });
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
const rec = {}; // 쿼리 alive_rec 라벨 k → 값(app = 최근 5분 앱 up 최대, valkey_last = Valkey 마지막 수집 시각 초)
for (const s of series.alive_rec || []) {
  const v = s.v.filter(ok);
  if (v.length) rec[s.labels.k || 'app'] = v[v.length - 1];
}
const noData = live && !empty && !(ok(rec.app) && rec.app > 0);
const vkNo = live && !empty && !(ok(rec.valkey_last) && to / 1000 - rec.valkey_last < 300);
const vkLastTxt = ok(rec.valkey_last) ? '마지막 ' + kst(rec.valkey_last * 1000) : '최근 5분 데이터 없음';
// 그 계열의 마지막 점 시각 → '마지막 HH:MM'
const lastTxt = (key) => {
  const s0 = (series[key] || [])[0];
  if (s0) for (let i = s0.v.length - 1; i >= 0; i--) if (ok(s0.v[i])) return '마지막 ' + kst(s0.t[i]);
  return '최근 5분 데이터 없음';
};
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
set(lf.t.rps, '요청량 ' + (noData ? '– · ' + lastTxt('rps') : rate(rps.v) + ' req/s' + at(rps)));
const p95lv = !ok(p95.v) ? 0 : p95.v >= cfg.p95_danger ? 3 : p95.v >= cfg.p95_warn ? 2 : 0;
set(lf.t.p95, 'p95 ' + (!noData && ok(p95.v) ? n0(p95.v * 1000) + 'ms' : '–') + ' · 기준 ' + n0(cfg.p95_warn * 1000) + 'ms' + at(p95));
lf.t.p95.setAttribute('class', 'lf-head lf-lv' + (noData ? 0 : p95lv));
set(lf.t.pods, 'Ready Pod ' + (noData ? '– / ' + n0(max.v) + ' · ' + lastTxt('ready') : n0(ready.v) + ' / ' + n0(max.v) + at(ready)));

// 상태 — 위험(5xx ≥ 2% · p95 ≥ 2초) > 주의(5xx ≥ 1% · p95 ≥ 500ms · Pod 최대) > 확장 중(KEDA 목표 > Ready) > 정상
let lv = 0;
if ((ok(errR.v) && errR.v >= cfg.err_danger) || p95lv === 3) lv = 3;
else if ((ok(errR.v) && errR.v >= cfg.err_warn) || p95lv === 2 || (ok(ready.v) && ok(max.v) && max.v > 0 && ready.v >= max.v)) lv = 2;
else if (ok(desired.v) && ok(ready.v) && desired.v > ready.v) lv = 1;
const words = ['정상', '확장 중', '주의', '위험'];
set(lf.t.state, empty ? '–' : noData ? '판정 없음' : words[lv]);
lf.t.state.setAttribute('class', 'lf-head lf-lv' + (noData ? 'nd' : lv));
lf.t.stateDot.setAttribute('class', 'lf-state-dot lf-lv' + (noData ? 'nd' : lv));
// 머리 줄 자리 — 글자 길이를 재서 요청량 · p95 · Ready Pod · 상태를 왼쪽부터 차례로(지난 범위는 '(시각)'이 붙어 길어진다)
// 좌우 여백 48 안에 들지 않으면(좁은 패널) 큰 글자만 그만큼 줄인다
const gap = lf.px(24); // 머리 숫자 사이(화면 24px)
const heads = [lf.t.rps, lf.t.p95, lf.t.pods, lf.t.state];
function placeHead() {
  let hx = 48;
  for (const node of heads.slice(0, 3)) {
    node.setAttribute('x', hx.toFixed(1));
    hx += (node.getComputedTextLength() || 260) + gap;
  }
  lf.t.stateDot.setAttribute('cx', (hx + lf.px(5)).toFixed(1));
  lf.t.state.setAttribute('x', (hx + lf.px(14)).toFixed(1));
}
lf.svg.style.setProperty('--fs-head', lf.headFs.toFixed(1) + 'px');
const textW = heads.reduce((a, n) => a + (n.getComputedTextLength() || 0), 0);
const room = lf.W - 96 - 3 * gap - lf.px(14);
if (textW > room) lf.svg.style.setProperty('--fs-head', ((lf.headFs * room) / textW).toFixed(1) + 'px');
placeHead();

// 상자 값(수정 13 — 아이콘 · 제목 · 값, 설명은 툴팁). 값 줄 앞말(실행 · 명령 · 연결)은 설명이 말하니 뺐다(단위는 남김)
const cf = one('cf_req');
const gate = one('gate');
const scrape = one('scrape');
const rcpu = one('redis_cpu');
const ops = one('redis_ops');
const conn = one('rds_conn');
const dcpu = one('rds_cpu');
const nPods = Object.values(perPod('pod_ready')).filter(ok).length; // Pod 상자 수와 같다
// 값 줄(수정 14) = 숫자(15px 굵게) + 한 칸 + 단위(11px 회색) — 데이터 없음 '–' 은 단위 없이(지금 규칙 그대로)
lf.setValue(lf.nodes.user.value, noData ? '–' : n0(sessions.v), noData ? '' : '명');
lf.setValue(lf.nodes.cf.value, rate(ok(cf.v) ? cf.v / 60 : null), 'req/s');
lf.setValue(lf.nodes.gate.value, rate(ok(gate.v) ? gate.v / 60 : null), '/s');
lf.setValue(lf.nodes.tg.value, noData ? '–' : rate(rps.v), noData ? '' : 'req/s');
lf.setValue(lf.nodes.redis.value, vkNo ? '–' : n0(ops.v), vkNo ? '' : '/s');
lf.setValue(lf.nodes.rds.value, n0(conn.v), '/ ' + cfg.rds_max);
// 이 이벤트 서버 = 5xx(1분, 0 보다 크면 위험색) · 요청량의 수집 간격 평균(1초 수집이면 '1초 평균', 15초면 '15초 평균')
const scrapeS = !noData && ok(scrape.v) ? (scrape.v <= 1.5 ? 1 : Math.round(scrape.v)) : null;
const errOk = !noData && ok(errR.v);
const errTxt = '5xx ' + (errOk ? (errR.v * 100).toFixed(1) + '%' : '–');
const pct0 = (x, k) => (ok(x) ? n0(x * k) + '%' : '–');
const evConn = one('rds_ev');
const evTxt = ok(evConn.v) ? ' · 이 이벤트 ' + n0(evConn.v) : '';
// 상자 툴팁(수정 13 — 상자 안 설명 줄을 뺐다): 설명 1(굵게) · 설명 2(값 · 색 조각 [글자, class]) · 긴 설명. 예전 설명 줄의 값(5xx · 수집 간격 평균 · Valkey CPU ·
// RDS CPU · 이 이벤트 연결 · 마지막 시각)은 모두 여기에 — 자리 제약이 없어 수정 10 에서 줄인 문구는 원래대로
const descs = {
  user: ['활성 세션 수', [[noData ? lastTxt('sessions') : 'Valkey 세션 기준', '']],
    '활성 세션 수 — 이 이벤트 Valkey 세션 기준(tetra_event_sessions_active)'],
  cf: ['CloudFront 요청', [['공용 · 1분 평균', '']],
    'CloudFront Requests — 공용 구간이라 모든 테넌트 합, CloudWatch 1분 합 ÷ 60, 범위 끝까지 끝난 분만'],
  gate: ['api-gate 실행', [['공용 · 1분 평균', '']],
    'api-gate(CloudFront Function) 실행 수 — 공용, CloudWatch 1분 합 ÷ 60, 범위 끝까지 끝난 분만'], // 'Function' 바로 뒤 여는 괄호는 build.py JS 금지어
  tg: ['ALB → Pod ' + (noData ? '' : nPods + '개 ') + '합', [[errTxt, errOk && errR.v > 0 ? 'lf-bad' : ''], [scrapeS ? ' · ' + scrapeS + '초 평균' : '', '']],
    'ALB 대상 그룹 → 이 이벤트 Pod 합 요청량(앱 지표) · 5xx 비율(1분) — 요청량 = Pod 마다 마지막 수집 간격의 평균(1초 수집이면 1초 평균)'],
  redis: ['Valkey 명령 수', [[vkNo ? 'CPU – · ' + vkLastTxt : 'CPU ' + pct0(rcpu.v, 100), '']],
    'Valkey 명령 수/s(이 이벤트) · CPU(코어 — 100% = 단일 스레드 상한) — 지금 모드에서 최근 5분 Valkey 수집(redis_up)이 없으면 – · 마지막 시각'],
  rds: ['RDS 연결 수', [['CPU ' + pct0(dcpu.v, 1) + evTxt, '']],
    'RDS 연결 수 / 최대 ' + cfg.rds_max + ' · CPU — 공용(CloudWatch 1분), 이 이벤트 = 이 이벤트 Hikari 연결 수'],
};
for (const [k, b] of Object.entries(lf.nodes)) {
  const [d1, d2, long] = descs[k];
  lf.boxInfo[k] = { d1: d1, d2: d2, long: long };
  b.g.setAttribute('aria-label', b.name + ' ' + b.value.textContent + ' — ' + d1 + ' ' + d2.map((x) => x[0]).join(''));
  lf.fit(b.title, b.inner);
  lf.fit(b.value, b.inner);
}
if (lf.hoverBox) lf.showBox(lf.hoverBox.k, lf.hoverBox.x, lf.hoverBox.y); // 새로고침 — 열려 있던 상자 툴팁은 새 값으로

// Pod 상자 — 지금: 마지막 Ready(1 정상 · 0 기동 중), 범위: 범위 안에 있던 Pod 모두(값은 범위 최대)
const readyBy = perPod('pod_ready');
const rpsBy = perPod('pod_rps');
const cpuBy = perPod('pod_cpu');
const dbBy = perPod('rds_pod'); // Pod별 DB 커넥션 대여/s
const names = noData ? [] : Object.keys(readyBy).filter((p) => ok(readyBy[p])).sort(); // 데이터 없음이면 Pod 줄 없음(가운데에 안내) — 모두 그린다(수정 9)
const podLayer = lf.layer('pods');
const links = lf.layer('links');
const dotLayer = lf.layer('dots');
while (podLayer.firstChild) podLayer.removeChild(podLayer.firstChild);
while (dotLayer.firstChild) dotLayer.removeChild(dotLayer.firstChild);
while (links.children.length > 1) links.removeChild(links.lastChild); // 첫 path = 사용자 → 대상 그룹(뼈대)
// Pod 목록 모양(2026-11-06) — codeData.pod_col_max(12)개 이하면 한 열 · Pod 마다 선, 넘으면 묶음 상자 안 두 열 · 행마다 선(아래 boxMode).
// 묶음 상자는 Pod 상자 두 열이라 넓어 가로 자리를 다시 나눈다(앞 세 구간 그대로, 남는 폭을 서버 → 상자 · 상자 → 끝 상자에 150 : 204)
const boxMode = names.length > cfg.pod_col_max;
lf.relayout(boxMode ? lf.PBOX.w : lf.PODW);
// 세로(수정 9): Pod 줄 간격 = 남는 높이(머리 줄 아래 ~ 범례 위) ÷ Pod 수(묶음 상자면 행 수), 화면 codeData.pod_row(14 ~ 24px) — Pod 목록 · 앞 상자 ·
// Valkey · RDS 는 그림 세로 가운데. 한 열이 14px 로 다 안 들어가는 좁은 패널이면 두 열(X.pods2) — 열 위 · 아래에 묶음 선 자리(화면 18px씩)를 남긴다.
// '+N' 은 쓰지 않는다(두 열 · 묶음 상자로도 14px 가 안 되면 줄 간격을 그만큼 줄인다). 상자 높이 = 줄 간격 − 3px(18px 아래는 − 2px, 24px 까지).
// 막대(Pod 요청량)는 글자 뒤 — 작은 상자(16px 아래)는 막대를 바닥에 붙이고 가늘게(글자 아랫부분 g · q · j 가 막대에 잘리지 않게)
const u = lf.u;
const rowPx = cfg.pod_row || [14, 24];
const minRow = lf.px(rowPx[0]);
const maxRow = lf.px(rowPx[1]);
const avail = lf.bottom - lf.top - 2 * lf.px(13); // 수정 10 추가 — 목록 위 단위 'Pod · req/s' 자리(위아래 같게 빼 Pod 묶음은 그대로 가운데)
const two = !boxMode && names.length * minRow > avail;
const lane = two ? lf.px(18) : 0;
const perCol = two ? Math.ceil(names.length / 2) : names.length;
const rowH = perCol ? Math.min(maxRow, (avail - 2 * lane) / perCol) : maxRow;
const boxh = Math.min(rowH - lf.px(rowH >= lf.px(18) ? 3 : 2), lf.px(24));
const top = lf.yc - (perCol * rowH) / 2;
const cols = two ? lf.X.pods2 : [lf.X.pods];
// Valkey · RDS 상자 자리(수정 14 추가) — Pod 목록(묶음 상자면 그 상자) 위에서 1/3 · 2/3 높이에 상자 가운데(빨간 묶음은 위로, 보라 묶음은 아래로 따로 퍼지게).
// Pod 가 적어 목록이 짧아도 두 상자 사이 빈 간격은 화면 60px 이상, 상자는 머리 줄 아래 ~ 범례 위 안
function placeEnd(blockTop, blockH) {
  let ry = blockTop + blockH / 3;
  let dy = blockTop + (blockH * 2) / 3;
  const sep = lf.boxH + lf.px(61); // 60px 이상(반올림 몫 1px)
  if (dy - ry < sep) {
    ry = lf.yc - sep / 2;
    dy = lf.yc + sep / 2;
  }
  lf.redisY = Math.max(lf.top + lf.boxH / 2, ry);
  lf.rdsY = Math.min(lf.bottom - lf.boxH / 2, dy);
  lf.moveBox(lf.nodes.redis, lf.redisY);
  lf.moveBox(lf.nodes.rds, lf.rdsY);
}
if (!boxMode) placeEnd(top, perCol * rowH);
const maxRps = Math.max(0.0001, ...names.map((p) => rpsBy[p] || 0));
const podInfo = {}; // Pod 이름 → 툴팁 내용(수정 10 추가)
const flows = [];
function flow(d, cls, dotCls, n, ms, phase) {
  const path = lf.el('path', { d: d, class: 'lf-link ' + cls }, links);
  if (!live || n <= 0) return;
  const dots = [];
  for (let i = 0; i < n; i++) dots.push(lf.el('circle', { r: u(4).toFixed(1), class: dotCls, cx: -10, cy: -10 }, dotLayer));
  flows.push({ path: path, len: path.getTotalLength(), dots: dots, ms: ms, phase: phase });
}
const density = (x, k, lo, hi) => (ok(x) && x > 0 ? Math.max(lo, Math.min(hi, Math.round(k * Math.log10(x + 1) + lo))) : 0);
const f1 = (x) => x.toFixed(1);
// 꺾은선 → 모서리를 반지름 r 로 둥글린 path 조각(' L … Q …') — 첫 점은 앞 조각의 끝(M 은 부르는 쪽)
function rounded(pts, r) {
  let d = '';
  for (let i = 1; i < pts.length; i++) {
    const [x0, y0] = pts[i - 1];
    const [x1, y1] = pts[i];
    if (i === pts.length - 1) {
      d += ' L' + f1(x1) + ',' + f1(y1);
      break;
    }
    const [x2, y2] = pts[i + 1];
    const l1 = Math.hypot(x1 - x0, y1 - y0) || 1;
    const l2 = Math.hypot(x2 - x1, y2 - y1) || 1;
    const rr = Math.min(r, l1 / 2, l2 / 2);
    d += ' L' + f1(x1 - ((x1 - x0) / l1) * rr) + ',' + f1(y1 - ((y1 - y0) / l1) * rr) + ' Q' + f1(x1) + ',' + f1(y1) + ' ' +
      f1(x1 + ((x2 - x1) / l2) * rr) + ',' + f1(y1 + ((y2 - y1) / l2) * rr);
  }
  return d;
}
const tgR = lf.X.tg[0] + lf.X.tg[1];
const endL = lf.X.end[0];
const yc0 = lf.yc;
const curve = (x0, y0, x1, y1) => 'M' + f1(x0) + ',' + f1(y0) + ' C' + f1((x0 + x1) / 2) + ',' + f1(y0) + ' ' + f1((x0 + x1) / 2) + ',' + f1(y1) + ' ' +
  f1(x1) + ',' + f1(y1);
// 두 열 묶음 선 자리 — 왼쪽 열 → Valkey 는 오른쪽 열 위로(yt), → RDS 는 아래로(yb), 대상 그룹 → 오른쪽 열은 왼쪽 열 위로(ytb, yt 보다 위)
// 두 열 사이 틈: 왼쪽 열 나가는 선(gxr Valkey · gxp RDS) · 오른쪽 열 들어오는 선(gxb). 교차는 ytb 줄이 gxb 에서 yt 줄을 한 번 넘는 것뿐
const c1 = cols[0];
const c2 = cols[cols.length - 1];
const yt = top - lane * 0.45;
const ytb = top - lane * 0.9;
const yb = top + perCol * rowH + lane * 0.5;
const gxr = c1[0] + c1[1] + lf.px(10);
const gxp = c1[0] + c1[1] + lf.px(16);
const gxb = c2[0] - lf.px(10);
const xr2 = c2[0] + c2[1] + lf.px(6);
const rad = lf.px(6);
// Pod 상자 하나 — 값만(이름은 툴팁) · 테두리 = 상태 · 아랫줄 막대 = 요청량(이 순간 Pod 최대 대비). 한 열 · 묶음 상자 칸 같은 모양. 기동 중이면 true
function podBox(p, x0, y, wid, h, parent) {
  const small = h < lf.px(16);
  const starting = readyBy[p] < 1; // 범위 모드는 범위 최대 — 한 번도 Ready 가 아니었던 Pod 만
  const busy = ok(cpuBy[p]) && cpuBy[p] >= cfg.busy;
  const g = lf.el('g', { class: 'lf-pod' + (starting ? ' starting' : busy ? ' busy' : ''), tabindex: 0, 'data-p': p,
    'aria-label': 'Pod ' + p + ' ' + (starting ? '기동 중' : rate(rpsBy[p]) + ' req/s') }, parent);
  lf.el('rect', { x: x0, y: f1(y), width: wid, height: f1(h), rx: 4 }, g);
  // 툴팁 내용(수정 10 추가) — 상태 = 테두리와 같은 규칙(기동 중 · 바쁨 · 정상), 지난 범위면 범위 최대
  podInfo[p] = { rate: starting ? '요청 없음' : rate(rpsBy[p]) + ' req/s' + (live ? '' : ' (범위 최대)'), lv: starting ? 1 : busy ? 2 : 0,
    state: starting ? '기동 중' : busy ? '바쁨 (CPU ≥ ' + Math.round(cfg.busy * 100) + '%)' : '정상' };
  g.addEventListener('mouseenter', (ev) => lf.showPod(p, ev.clientX, ev.clientY));
  g.addEventListener('mousemove', (ev) => lf.showPod(p, ev.clientX, ev.clientY));
  g.addEventListener('mouseleave', () => lf.hidePod());
  g.addEventListener('focus', () => {
    const r = g.getBoundingClientRect();
    lf.showPod(p, r.right, r.top + r.height / 2);
  });
  g.addEventListener('blur', () => lf.hidePod());
  if (!starting) {
    const w = ((wid - lf.px(14)) * (rpsBy[p] || 0)) / maxRps;
    const by = f1(y + h - lf.px(small ? 1.75 : 2.5));
    lf.el('line', { x1: x0 + lf.px(7), x2: f1(x0 + lf.px(7) + w), y1: by, y2: by, class: 'lf-bar', 'stroke-width': f1(lf.px(small ? 1.5 : 2)) }, g);
  }
  const ty = f1(y + h / 2 + lf.px(lf.fs.pod) * (small ? 0.2 : 0.25)); // 글자 세로 가운데(위로 조금 — 아래에 막대)
  lf.text(g, x0 + wid / 2, ty, 'lf-pod-v', 'middle').textContent = starting ? '기동 중' : rate(rpsBy[p]); // 값만(11px 굵게)
  return starting;
}
(boxMode ? [] : names).forEach((p, i) => {
  const c = two && i >= perCol ? 1 : 0;
  const [x0, wid] = cols[c];
  const xr = x0 + wid;
  const y = top + (i - c * perCol) * rowH + (rowH - boxh) / 2;
  const yp = y + boxh / 2;
  if (podBox(p, x0, y, wid, boxh, podLayer)) return; // 기동 중 — 선 없음
  const phase = (i * 0.37) % 1; // Pod 마다 점이 겹치지 않게
  const nIn = density(rpsBy[p], 3, 1, 8);
  const nRedis = density(vkNo ? null : ops.v / Math.max(1, names.length), 2, 1, 4);
  const nRds = density(dbBy[p], 2, 1, 4); // 대여가 없으면(0) 선만
  // 들어오는 선 — 한 열(또는 왼쪽 열) = 대상 그룹에서 Pod 마다 부채꼴, 오른쪽 열 = 왼쪽 열 위로 넘어 틈(gxb)에서 내려온다
  if (c === 0) flow(curve(tgR, yc0, x0, yp), '', 'lf-dot', nIn, 1500, phase);
  else flow(curve(tgR, yc0, c1[0], ytb) + rounded([[c1[0], ytb], [gxb, ytb], [gxb, yp], [x0, yp]], rad), '', 'lf-dot', nIn, 1500, phase);
  // 나가는 선 — 한 열(또는 오른쪽 열) = Pod 마다 Valkey · RDS 로 부채꼴, 왼쪽 열 = 틈에서 묶어 오른쪽 열 위(Valkey) · 아래(RDS)로 돌아간다
  if (!two || c === 1) {
    flow(curve(xr, yp, endL, lf.redisY), 'lf-link-redis', 'lf-dot-redis', nRedis, 1800, phase);
    flow(curve(xr, yp, endL, lf.rdsY), 'lf-link-rds', 'lf-dot-rds', nRds, 1800, phase);
  } else {
    flow('M' + f1(xr) + ',' + f1(yp) + rounded([[xr, yp], [gxr, yp], [gxr, yt], [xr2, yt]], rad) + curve(xr2, yt, endL, lf.redisY).replace(/^M[^C]*/, ''),
      'lf-link-redis', 'lf-dot-redis', nRedis, 1800, phase);
    flow('M' + f1(xr) + ',' + f1(yp) + rounded([[xr, yp], [gxp, yp], [gxp, yb], [xr2, yb]], rad) + curve(xr2, yb, endL, lf.rdsY).replace(/^M[^C]*/, ''),
      'lf-link-rds', 'lf-dot-rds', nRds, 1800, phase);
  }
});
if (noData) {
  lf.text(podLayer, lf.X.pods[0] + lf.X.pods[1] / 2, lf.yc.toFixed(1), 'lf-legend', 'middle').textContent = 'Pod: 최근 5분 데이터 없음 · ' + lastTxt('ready');
} else if (names.length && !boxMode) { // 단위 한 번 — Pod 목록(두 열이면 두 열) 위 가운데
  const ux = (c1[0] + c2[0] + c2[1]) / 2;
  lf.text(podLayer, f1(ux), f1(top - lane - lf.px(5)), 'lf-unit', 'middle').textContent = 'Pod · req/s';
}
if (boxMode) {
  // 묶음 상자(2026-11-06) — 얇은 테두리(정상색 0.55 · 둥근 8px) · 안쪽 여백 6px 안에 Pod 상자 두 열(열 사이 8px, 칸 = 한 열 Pod 상자와 같은 모양 · 폭 · 높이 규칙).
  // 이름 순서로 왼쪽 열 위 → 아래, 다음 오른쪽 열(홀수면 마지막 행은 왼쪽 하나). 줄 간격 = 남는 높이 ÷ 행 수(24px 까지 — 32 = 16행도 24px, L 64 = 32행은 13.6px,
  // 더 많으면 행을 늘리고 간격을 줄인다). 목록 위 'Pod N개 · req/s', 평균 · 범위는 묶음 상자 툴팁. 선은 행마다 하나(들어옴 · Valkey · DB) —
  // 점 밀도 = 그 행 두 Pod 합(Valkey 는 명령 수 ÷ Pod 수 × 그 행 Pod 수), 그 행이 모두 기동 중이면 선 없음(한 열과 같다)
  const n = names.length;
  const rows = Math.ceil(n / 2);
  const [bx, bw] = lf.X.pods;
  const pad = lf.PBOX.pad;
  const pw = lf.PODW;
  const pitch = Math.min(maxRow, (avail - 2 * pad) / rows);
  const cellH = Math.min(pitch - lf.px(pitch >= lf.px(18) ? 3 : 2), lf.px(24));
  const bh = rows * pitch + 2 * pad;
  const btop = lf.yc - bh / 2;
  const grp = lf.el('g', { class: 'lf-pbox' }, podLayer);
  const brect = lf.el('rect', { x: f1(bx), y: f1(btop), width: f1(bw), height: f1(bh), rx: f1(lf.px(8)), class: 'lf-pbox-rect' }, grp);
  lf.text(grp, f1(bx + bw / 2), f1(btop - lf.px(5)), 'lf-unit', 'middle').textContent = 'Pod ' + n + '개 · req/s';
  const run = names.filter((p) => readyBy[p] >= 1 && ok(rpsBy[p])).map((p) => rpsBy[p]); // 기동 중 뺀 Pod
  lf.boxInfo.pbox = { d1: '이 이벤트 Pod ' + n + '개',
    d2: [[run.length ? '평균 ' + rate(run.reduce((a, b) => a + b, 0) / run.length) + ' · ' + rate(Math.min(...run)) + '~' + rate(Math.max(...run)) + ' req/s' +
      (live ? '' : ' (범위 최대)') : '요청 없음', '']],
    long: '이름 순서로 왼쪽 열 → 오른쪽 열 · 칸 = Pod req/s · 테두리 = 상태(정상 · 바쁨 · 기동 중) · 선은 행마다 하나(점 = 그 행 두 Pod 합) — Pod 이름 · 노드는 칸에 마우스' };
  brect.addEventListener('mouseenter', (ev) => lf.showBox('pbox', ev.clientX, ev.clientY));
  brect.addEventListener('mousemove', (ev) => lf.showBox('pbox', ev.clientX, ev.clientY));
  brect.addEventListener('mouseleave', () => lf.hideBox());
  const rowY = (r) => btop + pad + (r + 0.5) * pitch;
  names.forEach((p, i) => {
    const c = i < rows ? 0 : 1;
    podBox(p, bx + pad + c * (pw + lf.PBOX.gap), rowY(i - c * rows) - cellH / 2, pw, cellH, grp);
  });
  placeEnd(btop, bh);
  for (let r = 0; r < rows; r++) {
    const ps = [names[r], names[r + rows]].filter((p) => p !== undefined && readyBy[p] >= 1);
    if (!ps.length) continue;
    const y = rowY(r);
    const phase = (r * 0.37) % 1;
    const sumR = ps.reduce((a, p) => a + (rpsBy[p] || 0), 0);
    const sumD = ps.reduce((a, p) => a + (dbBy[p] || 0), 0);
    flow(curve(tgR, yc0, bx, y), '', 'lf-dot', density(sumR, 3, 1, 8), 1500, phase);
    flow(curve(bx + bw, y, endL, lf.redisY), 'lf-link-redis', 'lf-dot-redis', density(vkNo ? null : (ops.v / Math.max(1, n)) * ps.length, 2, 1, 4), 1800, phase);
    flow(curve(bx + bw, y, endL, lf.rdsY), 'lf-link-rds', 'lf-dot-rds', density(sumD, 2, 1, 4), 1800, phase);
  }
} else {
  delete lf.boxInfo.pbox;
}
if (lf.hoverBox && lf.hoverBox.k === 'pbox') { // 새로고침 — 묶음 상자 툴팁은 새 값으로(묶음 상자가 없어졌으면 닫는다)
  if (lf.boxInfo.pbox) lf.showBox('pbox', lf.hoverBox.x, lf.hoverBox.y);
  else lf.hideBox();
}
lf.podInfo = podInfo;
if (lf.hover) { // 새로고침 — 열려 있던 툴팁은 같은 Pod 의 새 값으로(그 Pod 가 없어졌으면 닫는다)
  if (podInfo[lf.hover.p]) lf.showPod(lf.hover.p, lf.hover.x, lf.hover.y);
  else lf.hidePod();
}

// 사용자 → 대상 그룹 흐름(뼈대의 첫 path)
const main = links.firstChild;
if (live && main) {
  const n = noData ? 0 : density(rps.v, 6, 3, 30);
  const dots = [];
  for (let i = 0; i < n; i++) dots.push(lf.el('circle', { r: u(4.5).toFixed(1), class: 'lf-dot', cx: -10, cy: -10 }, dotLayer));
  flows.push({ path: main, len: main.getTotalLength(), dots: dots, ms: 2500, phase: 0 });
}
lf.flows = flows;
