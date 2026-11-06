// Tetra / 이벤트 인프라 · 트래픽 라이브 — onInit: 그림 뼈대(SVG)를 패널 크기에 맞춰 만들고 입자 움직임을 돌린다. 값 · Pod · 흐름은 onRender
// 패널 데이터만 쓴다 — 외부 스크립트 · 네트워크 · 글자 실행 없음(build.py 금지어 검사). 글자는 textContent, 속성은 숫자 · 고정 글자만
// 크기: viewBox 폭 1600 · 높이 = 패널 비율(onInitOnResize — 패널 크기가 바뀌면 다시 그린다). 좌우 여백 3%. 앞쪽 상자를 넓히고 대상 그룹 → Pod 선(10%) ·
// Pod → Valkey · RDS 선(14%)을 줄였다(2026-11-04). 글자는 화면 px(2026-11-05 수정 2). 수정 6 — 패널 w14 → w16(약 150px)만큼 앞쪽 상자 · 끝 상자를
// 넓히고 자리를 비율대로 다시 폈다. 상자 안 여백 위아래 8 · 좌우 10px, 제목 13 · 설명 11(두 줄 고정) · 값 18px, 긴 설명은 상자 title(마우스)
const svg = htmlNode.querySelector('svg');
const NS = svg.namespaceURI;
if (htmlNode.lf && htmlNode.lf.raf) cancelAnimationFrame(htmlNode.lf.raf);
for (const g of svg.children) while (g.firstChild) g.removeChild(g.firstChild);
const layer = (name) => svg.querySelector('.lf-' + name);

const W = 1600;
const pw = Math.max(1, htmlGraphics.width || W);
const ph = Math.max(1, htmlGraphics.height || 480);
const H = Math.round(Math.max(380, Math.min(1600, (W * ph) / pw))); // 수정 9 — ① h16(Pod 32 한 열 — 지금은 13개부터 묶음 상자 2열, L 64 = 32행) · 좁은 화면에서도 비율 그대로(상한 760 → 1600)
svg.setAttribute('viewBox', '0 0 ' + W + ' ' + H);
// 글자 = 화면 px 그대로 — 글자 단계는 grafana.TYPE_SCALE → CSS 변수 --t-*(머리 16 · 상자 제목 13 · 설명 11 · 값 18 · 안내 · Pod 11px).
// viewBox 단위 = px × 1600 ÷ 패널 폭. 선 굵기 · 상자 폭 · 가로 자리는 예전 그대로(u — 0.75 하한 배율)
const s = Math.min(1, Math.max(0.75, pw / W));
const u = (n) => n / s;
const px = (n) => (n * W) / pw;
const css = getComputedStyle(htmlNode.querySelector('.lf'));
const T = (k, d) => parseFloat(css.getPropertyValue('--t-' + k)) || d;
// 수정 13(2026-11-06 사용자) — Pod 아닌 상자(접속 중 · 입구 도착 · 입장 검사 · 이 이벤트 서버 · Valkey · RDS)는 아이콘(위, 18px · 선 1.5px) · 제목 12 ·
// 값 15px 세 줄(가운데), 설명은 마우스 · 포커스 툴팁 — 상자 안 설명 줄(10px)을 뺐다(글자 하한 11px 그대로)
const fs = { head: T('head', 16), time: T('small', 11), pod: T('small', 11), small: T('small', 11), btitle: T('sub', 12), bvalue: 15 };
for (const k of Object.keys(fs)) svg.style.setProperty('--fs-' + k, px(fs[k]).toFixed(1) + 'px');
svg.style.setProperty('--sw', u(2.25).toFixed(2) + 'px'); // 선 굵기 2.25px(화면)

function el(tag, attrs, parent) {
  const e = document.createElementNS(NS, tag);
  for (const k of Object.keys(attrs)) e.setAttribute(k, String(attrs[k]));
  parent.appendChild(e);
  return e;
}

function text(parent, x, y, cls, anchor) {
  return el('text', { x: x, y: y, class: cls, 'text-anchor': anchor || 'start' }, parent);
}

// 세로: 시각(11px) · 머리 숫자(16px) 두 줄 바로 아래부터 그림, 맨 아래 범례(한 줄 또는 두 줄 — 아래에서 잰다)
const top = px(fs.time + fs.head + 22);
// 상자(수정 13) — 위 여백 7 · 아이콘 18 · 틈 5 · 제목(기준선 = 글자 0.8) · 값(제목 기준선 + 값 글자 + 2) · 아래 여백 6(값 아래 내림 0.2 를 뺀 자리) ≈ 66px
const PADX = px(10); // 좌우 여백
const ICON = px(18);
const boxHmax = px(7 + 18 + 5 + fs.btitle * 0.8 + fs.bvalue + 2 + fs.bvalue * 0.2 + 6);

// 범례 — 색 이름 대신 색 견본(●·▢) + 뜻(상태어). 한 줄에 안 들어가면 두 줄(뒤 조각부터 둘째 줄로)
const legendParts = [['● ', 'lf-sw-req'], ['요청 · ', ''], ['● ', 'lf-sw-redis'], ['Valkey 명령 · ', ''], ['● ', 'lf-sw-rds'],
  ['DB 커넥션 대여(발급 INSERT) · ', ''], ['점선 상자 = 공용 · ', ''], ['Pod 테두리 ', ''], ['▢ ', 'lf-sw-ok'], ['정상 · ', ''], ['▢ ', 'lf-sw-warn'],
  ['바쁨(CPU ≥ 80%) · ', ''], ['⬚ ', 'lf-sw-info'], ['기동 중', '']];
const legend1 = text(layer('nodes'), 48, 0, 'lf-legend');
const legend2 = text(layer('nodes'), 48, 0, 'lf-legend');
const legendSpans = legendParts.map(([txt, cls]) => {
  const sp = el('tspan', cls ? { class: cls } : {}, legend1);
  sp.textContent = txt;
  return sp;
});
for (let i = legendSpans.length - 1; i > 0 && legend1.getComputedTextLength() > W - 96; i--) legend2.insertBefore(legendSpans[i], legend2.firstChild);
const legendLines = legend2.firstChild ? 2 : 1;
const lineL = px(fs.small + 4);
legend2.setAttribute('y', (H - px(5)).toFixed(1));
legend1.setAttribute('y', (H - px(5) - (legendLines - 1) * lineL).toFixed(1));
const bottom = H - px(10) - legendLines * lineL; // 범례 위
const yc = (top + bottom) / 2;

// 아이콘(수정 13) — 이 파일 안에서 직접 그린 선 그림(24 × 24 칸, 18px 로 줄인다, 선 1.5px · 채움 없음 — CSS .lf-icon). 외부 아이콘 묶음 · 로고는 쓰지 않는다
const ICONS = {
  user: [['circle', { cx: 9, cy: 8, r: 3.2 }], ['path', { d: 'M3 19.5c0-3.4 2.7-5.6 6-5.6s6 2.2 6 5.6' }],
    ['circle', { cx: 16.6, cy: 9.2, r: 2.6 }], ['path', { d: 'M16.2 14.2c2.9.2 4.8 2.1 4.8 4.9' }]], // 사람 둘
  cf: [['circle', { cx: 12, cy: 12, r: 9 }], ['ellipse', { cx: 12, cy: 12, rx: 4, ry: 9 }], ['path', { d: 'M3 12h18M4.6 7.5h14.8M4.6 16.5h14.8' }]], // 지구본
  gate: [['path', { d: 'M12 3l7.5 3v5.4c0 4.4-3.1 8-7.5 9.6-4.4-1.6-7.5-5.2-7.5-9.6V6z' }], ['path', { d: 'M8.6 12.2l2.4 2.4 4.6-4.8' }]], // 방패 + 체크
  tg: [['circle', { cx: 5, cy: 12, r: 2.2 }], ['circle', { cx: 19, cy: 5, r: 2.2 }], ['circle', { cx: 19, cy: 12, r: 2.2 }], ['circle', { cx: 19, cy: 19, r: 2.2 }],
    ['path', { d: 'M7.2 12h9.6M7 11l9.9-5.2M7 13l9.9 5.2' }]], // 한 곳에서 여러 곳으로(분배)
  redis: [['path', { d: 'M12 3.5l9 4.5-9 4.5-9-4.5z' }], ['path', { d: 'M3 12.2l9 4.5 9-4.5' }], ['path', { d: 'M3 16.4l9 4.5 9-4.5' }]], // 겹친 층
  rds: [['ellipse', { cx: 12, cy: 5.8, rx: 7.5, ry: 2.6 }], ['path', { d: 'M4.5 5.8v12.4c0 1.4 3.4 2.6 7.5 2.6s7.5-1.2 7.5-2.6V5.8' }],
    ['path', { d: 'M4.5 12c0 1.4 3.4 2.6 7.5 2.6s7.5-1.2 7.5-2.6' }]], // 원통(DB)
};
function icon(kind, cx, y0, parent) {
  const sc = ICON / 24;
  const g = el('g', { class: 'lf-icon', transform: 'translate(' + (cx - 12 * sc).toFixed(1) + ',' + y0.toFixed(1) + ') scale(' + sc.toFixed(3) + ')' }, parent);
  for (const [tag, attrs] of ICONS[kind]) el(tag, Object.assign({ 'vector-effect': 'non-scaling-stroke' }, attrs), g);
  return g;
}

// 상자 폭(수정 13) = 제목과 값 중 긴 쪽 + 좌우 10px — 값은 가장 긴 예상 숫자 + 단위(SAMPLE)로 잰다(새로고침마다 자리가 흔들리지 않게, 넘치면 fit 이 숫자만 줄인다).
// 수정 14 — 값 줄 = 숫자(15px 굵게) + 한 칸 + 단위(11px #9AABC2) — 단위가 작아진 만큼 상자가 좁아지고 그 폭은 상자 사이 선 구간으로
const SAMPLE = { user: ['99,999', '명'], cf: ['99,999', 'req/s'], gate: ['99,999', '/s'], tg: ['99,999', 'req/s'], redis: ['999,999', '/s'],
  rds: ['9,999', '/ ' + String((codeData && codeData.rds_max) || 630)] };
const TITLES = { user: '접속 중', cf: '입구 도착', gate: '입장 검사', tg: '이 이벤트 서버', redis: '대기열 · 재고 저장소', rds: '발급 기록 DB (공용)' };
// 값 줄 = 숫자 tspan + 단위 tspan(앞에 한 칸) — onRender 도 같은 함수로 넣는다
function setValue(node, num, unit) {
  while (node.firstChild) node.removeChild(node.firstChild);
  el('tspan', { class: 'lf-vnum' }, node).textContent = num;
  if (unit) el('tspan', { class: 'lf-vunit' }, node).textContent = ' ' + unit;
}
function measure(cls, txt) {
  const m = text(layer('nodes'), 0, -100, cls);
  if (Array.isArray(txt)) setValue(m, txt[0], txt[1]);
  else m.textContent = txt;
  const w = m.getComputedTextLength();
  m.parentNode.removeChild(m);
  return w;
}
const BW = {};
for (const k of Object.keys(TITLES)) BW[k] = Math.ceil(Math.max(measure('lf-btitle', TITLES[k]), measure('lf-value', SAMPLE[k])) + 2 * PADX);
BW.end = Math.max(BW.redis, BW.rds);
// 가로 배치(좌우 여백 40) — 사용자 · [CloudFront · api-gate] · 대상 그룹 · (선) · Pod · (선) · [Valkey · RDS]. [x, 폭] viewBox 단위(1920 · w16 에서 1단위 ≈ 0.74px)
// 상자 사이 = 앞 세 구간 g 같게, 이 이벤트 서버 → Pod · Pod → 끝 상자 = g + 207 같게(수정 10 추가의 67 · 274 와 같은 비 — 상자가 줄어든 폭은 다섯 구간에 고르게)
const PODW = 76; // Pod 상자 폭(수정 10 추가 — 값 '29,155' 까지)
// Pod 묶음 상자(Pod 가 codeData.pod_col_max 개를 넘을 때, 2026-11-06) = Pod 상자 두 열 + 열 사이 8px + 안쪽 여백 6px(양쪽)
const PBOX = { pad: px(6), gap: px(8) };
PBOX.w = 2 * PODW + PBOX.gap + 2 * PBOX.pad;
// Pod 자리 폭 regionW(Pod 상자 PODW · 묶음 상자 PBOX.w)에 따른 가로 자리. 앞 세 구간 · 이 이벤트 서버 → Pod 목록은 Pod 상자 기준 규칙(수정 15):
// 서버 → Pod · Pod → 끝 상자를 gapP 로 같게 나눈 뒤 서버 → Pod 를 화면 150px 로 줄이고(그보다 좁은 화면은 그대로) 남는 폭을 앞 세 구간에 고르게.
// 묶음 상자면 앞 세 구간은 그대로, 남는 폭을 서버 → 상자 · 상자 → 끝 상자에 같은 비(150 : gapP — 1920 에서 약 204px)로
function computeX(regionW) {
  const free0 = W - 80 - (BW.user + BW.cf + BW.gate + BW.tg + PODW + BW.end);
  const gap = Math.max(px(20), (free0 - 414) / 5);
  const gapP = (free0 - 3 * gap) / 2;
  const gapTP = Math.min(gapP, px(150));
  const gapF = gap + (gapP - gapTP) / 3;
  const gapIn = regionW === PODW ? gapTP : ((free0 - (regionW - PODW) - 3 * gapF) * gapTP) / (gapTP + gapP);
  const x = { user: [40, BW.user] };
  x.cf = [x.user[0] + BW.user + gapF, BW.cf];
  x.gate = [x.cf[0] + BW.cf + gapF, BW.gate];
  x.tg = [x.gate[0] + BW.gate + gapF, BW.tg];
  x.pods = [x.tg[0] + BW.tg + gapIn, regionW];
  x.end = [W - 40 - BW.end, BW.end];
  const podC = x.pods[0] + regionW / 2;
  x.pods2 = [[podC - 101, PODW], [podC + 25, PODW]]; // 수정 9 — 한 열(12개 이하)로도 줄 간격 하한이 안 되는 좁은 패널이면 두 열(사이 틈 50 = 묶음 선 자리)
  return x;
}
const X = computeX(PODW);

// 상자 = 아이콘 · 제목 · 값(가운데). 마우스 · 포커스 = 툴팁(설명 두 줄 · 긴 설명 — onRender 가 lf.boxInfo 에). cy = 상자 가운데(선이 붙는 자리)
function box(key, xKey, cy, cls) {
  const [x, w] = X[xKey];
  const g = el('g', { class: 'lf-box ' + cls, tabindex: 0, role: 'img', 'aria-label': TITLES[key], 'data-k': key }, layer('nodes'));
  const y = cy - boxHmax / 2;
  const rect = el('rect', { x: x, y: y.toFixed(1), width: w, height: boxHmax.toFixed(1), rx: 6 }, g);
  const ic = icon(key, x + w / 2, y + px(7), g);
  const yt = y + px(7 + 18 + 5 + fs.btitle * 0.8);
  const t = text(g, x + w / 2, yt.toFixed(1), 'lf-btitle', 'middle');
  t.textContent = TITLES[key];
  const v = text(g, x + w / 2, (yt + px(fs.bvalue + 2)).toFixed(1), 'lf-value', 'middle');
  return { key: key, g: g, title: t, name: TITLES[key], x: x, w: w, inner: w - 2 * PADX, rect: rect, cy: cy, value: v, icon: ic };
}
// 상자를 세로로 옮긴다(수정 14 추가 — Valkey · RDS 상자는 onRender 가 Pod 목록 높이에 맞춰 1/3 · 2/3 자리로)
function moveBox(b, cy) {
  const y = cy - boxHmax / 2;
  b.rect.setAttribute('y', y.toFixed(1));
  const sc = ICON / 24;
  b.icon.setAttribute('transform', 'translate(' + (b.x + b.w / 2 - 12 * sc).toFixed(1) + ',' + (y + px(7)).toFixed(1) + ') scale(' + sc.toFixed(3) + ')');
  const yt = y + px(7 + 18 + 5 + fs.btitle * 0.8);
  b.title.setAttribute('y', yt.toFixed(1));
  b.value.setAttribute('y', (yt + px(fs.bvalue + 2)).toFixed(1));
  b.cy = cy;
}

// 글자가 상자보다 넓으면(좁은 패널) 그 글자만 줄인다(화면 11px 까지) — onRender 가 값을 넣은 뒤에도 부른다
function fit(node, maxW) {
  node.style.fontSize = '';
  const len = node.getComputedTextLength();
  if (len > maxW) node.style.fontSize = Math.max(px(fs.small), (parseFloat(getComputedStyle(node).fontSize) * maxW) / len).toFixed(1) + 'px';
}


// 머리 줄 — 위: 시각(작은 글자), 아래: 요청량 · 발급 p95 · Ready Pod · 상태(가로 자리는 onRender 가 글자 길이를 재서 정한다)
const head = layer('headline');
const hy = px(fs.time + fs.head + 10);
const t = {
  time: text(head, 48, px(fs.time + 3).toFixed(1), 'lf-time'),
  rps: text(head, 48, hy.toFixed(1), 'lf-head lf-rps'),
  p95: text(head, 400, hy.toFixed(1), 'lf-head'),
  pods: text(head, 900, hy.toFixed(1), 'lf-head lf-white'),
  stateDot: el('circle', { cx: 1300, cy: (hy - px(fs.head * 0.35)).toFixed(1), r: px(5).toFixed(1), class: 'lf-state-dot' }, head),
  state: text(head, 1320, hy.toFixed(1), 'lf-head'),
};

// 공용 구간 묶음(점선 — 입구 도착 · 입장 검사를 감싼다) · 상자 — Valkey · RDS 상자는 가운데 위아래
const gTop = yc - boxHmax / 2 - px(fs.small + 7); // 수정 10 — 묶음 여백도 78%(위 9 → 7 · 아래 8 → 6 · 좌우 12 → 9)
const gBottom = yc + boxHmax / 2 + px(6);
const gL = X.cf[0] - 9;
const gR = X.gate[0] + X.gate[1] + 9;
const groupRect = el('rect', { x: gL, y: gTop.toFixed(1), width: gR - gL, height: (gBottom - gTop).toFixed(1), rx: 8, class: 'lf-group' }, layer('nodes'));
const groupCap = text(layer('nodes'), (gL + gR) / 2, (gTop + px(fs.small + 2)).toFixed(1), 'lf-caption', 'middle');
groupCap.textContent = '공용 구간';
const redisY = yc - boxHmax / 2 - px(5);
const rdsY = yc + boxHmax / 2 + px(5);
const nodes = {
  user: box('user', 'user', yc, 'lf-front'),
  cf: box('cf', 'cf', yc, 'lf-front lf-shared'),
  gate: box('gate', 'gate', yc, 'lf-front lf-shared'),
  tg: box('tg', 'tg', yc, 'lf-front'),
  redis: box('redis', 'end', redisY, 'lf-redis'),
  rds: box('rds', 'end', rdsY, 'lf-rds'),
};
const mainPath = el('path', { d: 'M' + (X.user[0] + X.user[1]) + ',' + yc.toFixed(1) + ' L' + X.tg[0] + ',' + yc.toFixed(1), class: 'lf-link' }, layer('links'));
// 가로 자리 다시 나누기 — onRender 가 Pod 수에 따라 Pod 자리 폭(Pod 상자 · 묶음 상자)을 알려 준다. 바뀔 때만 앞 상자 · 공용 구간 묶음 · 첫 선 · 끝 상자를 옮긴다
let regionNow = PODW;
function moveX(b, x, w) {
  b.x = x;
  b.w = w;
  b.inner = w - 2 * PADX;
  b.rect.setAttribute('x', x.toFixed(1));
  b.rect.setAttribute('width', w.toFixed(1));
  b.title.setAttribute('x', (x + w / 2).toFixed(1));
  b.value.setAttribute('x', (x + w / 2).toFixed(1));
  moveBox(b, b.cy); // 아이콘 자리까지
}
function relayout(regionW) {
  if (regionW === regionNow) return;
  regionNow = regionW;
  Object.assign(X, computeX(regionW));
  for (const k of ['user', 'cf', 'gate', 'tg']) moveX(nodes[k], X[k][0], X[k][1]);
  moveX(nodes.redis, X.end[0], X.end[1]);
  moveX(nodes.rds, X.end[0], X.end[1]);
  const l = X.cf[0] - 9;
  const r = X.gate[0] + X.gate[1] + 9;
  groupRect.setAttribute('x', l.toFixed(1));
  groupRect.setAttribute('width', (r - l).toFixed(1));
  groupCap.setAttribute('x', ((l + r) / 2).toFixed(1));
  mainPath.setAttribute('d', 'M' + (X.user[0] + X.user[1]).toFixed(1) + ',' + yc.toFixed(1) + ' L' + X.tg[0].toFixed(1) + ',' + yc.toFixed(1));
}

htmlNode.lf = {
  t: t, nodes: nodes, el: el, text: text, fit: fit, px: px, fs: fs, layer: layer, setValue: setValue,
  flows: [], live: false, raf: 0, clockAt: 0, u: u, svg: svg, W: W, H: H, headFs: px(fs.head),
  X: X, yc: yc, top: top, bottom: bottom, redisY: redisY, rdsY: rdsY, boxH: boxHmax, moveBox: moveBox,
  relayout: relayout, PODW: PODW, PBOX: PBOX,
  root: htmlNode.querySelector('.lf'), empty: htmlNode.querySelector('.lf-empty span'),
};

// 입자 — 흐름(path)마다 점 n 개가 ms 동안 한 바퀴. 범위 끝이 지금일 때만 움직인다
let last = 0;
function frame(ts) {
  const lf = htmlNode.lf;
  if (!lf || !svg.isConnected) return;
  const dt = last ? Math.min(ts - last, 100) : 16;
  last = ts;
  if (lf.live) {
    for (const f of lf.flows) {
      f.phase = (f.phase + dt / f.ms) % 1;
      for (let i = 0; i < f.dots.length; i++) {
        const p = f.path.getPointAtLength(((f.phase + i / f.dots.length) % 1) * f.len);
        f.dots[i].setAttribute('cx', p.x.toFixed(1));
        f.dots[i].setAttribute('cy', p.y.toFixed(1));
      }
    }
    if (ts - lf.clockAt > 1000 && lf.clock) {
      lf.clockAt = ts;
      lf.clock();
    }
  }
  lf.raf = requestAnimationFrame(frame);
}
htmlNode.lf.raf = requestAnimationFrame(frame);
// Pod 툴팁(수정 10 추가) — 마우스 · 포커스. 내용 = 이름 · 요청량 · 상태(onRender 가 lf.podInfo 에), 노드 = 자원 지도 패널이 문서 이벤트
// 'tetra-infra:pods' 로 알려 준 Pod → 노드(자원 지도 쿼리 placement — 이 패널 쿼리는 그대로, 지도가 없으면 노드 줄은 뺀다).
// 마우스를 올린 Pod 는 'tetra-infra:hover' 로 알려 자원 지도가 같은 Pod 육각형을 밝게 한다. 이벤트는 같은 화면(문서) 안에서만 돈다 — 밖으로 보내지 않는다
const tipEl = htmlNode.querySelector('.lf-tip');
const rootEl = htmlNode.querySelector('.lf');
const lf = htmlNode.lf;
lf.podInfo = {};
lf.podNode = (htmlNode.lfPrev && htmlNode.lfPrev.podNode) || {};
lf.hover = null;
function tipLine(txt, cls) {
  const d = document.createElement('div');
  if (cls) d.className = cls;
  d.textContent = txt;
  tipEl.appendChild(d);
}
function place(cx, cy) {
  tipEl.style.display = 'block';
  const box = rootEl.getBoundingClientRect();
  let x = cx - box.left + 14;
  let y = cy - box.top + 14;
  if (x + tipEl.offsetWidth > box.width - 4) x = cx - box.left - tipEl.offsetWidth - 14;
  if (y + tipEl.offsetHeight > box.height - 4) y = box.height - tipEl.offsetHeight - 4;
  tipEl.style.left = Math.max(4, x) + 'px';
  tipEl.style.top = Math.max(4, y) + 'px';
}
// 상자 툴팁(수정 13) — 1줄 설명 1(12px 굵게) · 2줄 설명 2(값 · 색 조각 그대로) · 3줄 긴 설명(11px #9AABC2). 내용은 onRender 가 lf.boxInfo 에
lf.boxInfo = {};
lf.hoverBox = null;
lf.showBox = (k, cx, cy) => {
  const info = lf.boxInfo[k];
  if (!info) return;
  if (lf.hover) lf.hidePod();
  while (tipEl.firstChild) tipEl.removeChild(tipEl.firstChild);
  tipLine(info.d1, 'lf-tt');
  const line = document.createElement('div');
  line.className = 'lf-tdesc';
  for (const [txt, cls] of info.d2) {
    const sp = document.createElement('span');
    if (cls) sp.className = cls;
    sp.textContent = txt;
    line.appendChild(sp);
  }
  tipEl.appendChild(line);
  tipLine(info.long, 'lf-tdesc lf-tlong');
  place(cx, cy);
  lf.hoverBox = { k: k, x: cx, y: cy };
};
lf.hideBox = () => {
  tipEl.style.display = 'none';
  lf.hoverBox = null;
};
for (const b of Object.values(lf.nodes)) {
  b.g.addEventListener('mouseenter', (ev) => lf.showBox(b.key, ev.clientX, ev.clientY));
  b.g.addEventListener('mousemove', (ev) => lf.showBox(b.key, ev.clientX, ev.clientY));
  b.g.addEventListener('mouseleave', () => lf.hideBox());
  b.g.addEventListener('focus', () => {
    const r = b.rect.getBoundingClientRect();
    lf.showBox(b.key, r.right, r.top + r.height / 2);
  });
  b.g.addEventListener('blur', () => lf.hideBox());
}
lf.showPod = (p, cx, cy) => {
  const info = lf.podInfo[p];
  if (!info) {
    lf.hidePod();
    return;
  }
  while (tipEl.firstChild) tipEl.removeChild(tipEl.firstChild);
  tipLine('Pod ' + p, 'lf-tt');
  const line = document.createElement('div');
  const a = document.createElement('span');
  a.textContent = info.rate;
  const b = document.createElement('span');
  b.className = 'lf-ts' + info.lv;
  b.textContent = ' · ' + info.state;
  line.appendChild(a);
  line.appendChild(b);
  tipEl.appendChild(line);
  if (lf.podNode[p]) tipLine('노드 ' + lf.podNode[p], '');
  if (info.note) tipLine(info.note, 'lf-tsub');
  lf.hoverBox = null;
  place(cx, cy);
  if (!lf.hover || lf.hover.p !== p) document.dispatchEvent(new CustomEvent('tetra-infra:hover', { detail: { p: p } }));
  lf.hover = { p: p, x: cx, y: cy };
};
lf.hidePod = () => {
  tipEl.style.display = 'none';
  if (lf.hover) document.dispatchEvent(new CustomEvent('tetra-infra:hover', { detail: { p: null } }));
  lf.hover = null;
};
const onPods = (ev) => {
  lf.podNode = (ev.detail && ev.detail.nodes) || {};
  if (lf.hover) lf.showPod(lf.hover.p, lf.hover.x, lf.hover.y);
};
if (htmlNode.lfPrev) document.removeEventListener('tetra-infra:pods', htmlNode.lfPrev.onPods); // onInitOnResize — 앞 처리기를 뗀다
document.addEventListener('tetra-infra:pods', onPods);
htmlNode.lfPrev = { onPods: onPods, get podNode() { return htmlNode.lf ? htmlNode.lf.podNode : {}; } };
document.dispatchEvent(new CustomEvent('tetra-infra:ask')); // 자원 지도가 먼저 그려졌으면 다시 알려 달라
htmlNode.onpanelwillunmount = () => {
  if (htmlNode.lf) cancelAnimationFrame(htmlNode.lf.raf);
  document.removeEventListener('tetra-infra:pods', onPods);
  if (htmlNode.lf && htmlNode.lf.hover) document.dispatchEvent(new CustomEvent('tetra-infra:hover', { detail: { p: null } }));
};
