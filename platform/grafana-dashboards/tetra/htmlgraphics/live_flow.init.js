// Tetra / 이벤트 인프라 · 트래픽 라이브 — onInit: 그림 뼈대(SVG)를 패널 크기에 맞춰 만들고 입자 움직임을 돌린다. 값 · Pod · 흐름은 onRender
// 패널 데이터만 쓴다 — 외부 스크립트 · 네트워크 · 글자 실행 없음(build.py 금지어 검사). 글자는 textContent, 속성은 숫자 · 고정 글자만
// 크기: viewBox 폭 1600 · 높이 = 패널 비율(onInitOnResize — 패널 크기가 바뀌면 다시 그린다). 좌우 여백 3%. 패널은 폭 14칸(1920 화면 약 1,090px)이라
// 글자는 아래 0.75 하한 덕에 1920 전체 폭 때의 약 77% — 앞쪽 상자를 넓히고 대상 그룹 → Pod 선(10%) · Pod → Redis · RDS 선(14%)을 줄였다(2026-11-04)
const svg = htmlNode.querySelector('svg');
const NS = svg.namespaceURI;
if (htmlNode.lf && htmlNode.lf.raf) cancelAnimationFrame(htmlNode.lf.raf);
for (const g of svg.children) while (g.firstChild) g.removeChild(g.firstChild);
const layer = (name) => svg.querySelector('.lf-' + name);

const W = 1600;
const pw = Math.max(1, htmlGraphics.width || W);
const ph = Math.max(1, htmlGraphics.height || 480);
const H = Math.round(Math.max(380, Math.min(760, (W * ph) / pw)));
svg.setAttribute('viewBox', '0 0 ' + W + ' ' + H);
// 글자 px → viewBox 단위: 패널이 1600 보다 좁아도(0.75 배까지) 화면 글자 크기를 지킨다
const s = Math.min(1, Math.max(0.75, pw / W));
const u = (px) => px / s;
const sizes = { head: 26, time: 14, label: 14, value: 24, flabel: 12, fvalue: 20, pod: 13, small: 13 }; // flabel · fvalue = 앞쪽 상자
for (const k of Object.keys(sizes)) svg.style.setProperty('--fs-' + k, u(sizes[k]).toFixed(1) + 'px');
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

// 가로 배치(좌우 여백 3%) — 사용자 · [CloudFront · api-gate] · 대상 그룹 · (선 246) · Pod · (선 248) · [Redis · RDS]
const X = { user: [40, 112], cf: [170, 172], gate: [350, 172], tg: [556, 160], pods: [880, 240], end: [1340, 220] };
const top = u(70); // 머리 줄(시각 · 큰 값 두 줄) 아래
const bottom = H - u(30); // 범례 위
const yc = (top + bottom) / 2;
const boxH = u(84);

function box(key, y, cls, label) {
  const [x, w] = X[key];
  const g = el('g', { class: 'lf-box ' + cls }, layer('nodes'));
  el('rect', { x: x, y: y.toFixed(1), width: w, height: boxH.toFixed(1), rx: 8 }, g);
  const l = text(g, x + w / 2, (y + u(30)).toFixed(1), 'lf-label', 'middle');
  l.textContent = label;
  return { label: l, value: text(g, x + w / 2, (y + u(66)).toFixed(1), 'lf-value', 'middle'), w: w };
}

// 글자가 상자보다 넓으면(좁은 패널) 그 글자만 줄인다 — onRender 가 값을 넣은 뒤에도 부른다
function fit(node, maxW) {
  node.style.fontSize = '';
  const len = node.getComputedTextLength();
  if (len > maxW) node.style.fontSize = ((parseFloat(getComputedStyle(node).fontSize) * maxW) / len).toFixed(1) + 'px';
}

// 머리 줄 — 위: 시각(작은 글자), 아래: 요청량 · 발급 p95 · Ready Pod · 상태(가로 자리는 onRender 가 글자 길이를 재서 정한다)
const head = layer('headline');
const hy = u(54);
const t = {
  time: text(head, 48, u(20).toFixed(1), 'lf-time'),
  rps: text(head, 48, hy.toFixed(1), 'lf-head lf-rps'),
  p95: text(head, 400, hy.toFixed(1), 'lf-head'),
  pods: text(head, 900, hy.toFixed(1), 'lf-head lf-white'),
  stateDot: el('circle', { cx: 1300, cy: (hy - u(9)).toFixed(1), r: u(8).toFixed(1), class: 'lf-state-dot' }, head),
  state: text(head, 1320, hy.toFixed(1), 'lf-head'),
};

// 공용 구간 묶음(점선) · 상자
const gTop = yc - boxH / 2 - u(30);
const gBottom = yc + boxH / 2 + u(18);
el('rect', { x: 160, y: gTop.toFixed(1), width: 372, height: (gBottom - gTop).toFixed(1), rx: 10, class: 'lf-group' }, layer('nodes'));
text(layer('nodes'), 346, (gTop + u(20)).toFixed(1), 'lf-caption', 'middle').textContent = '공용 구간';
const by = yc - boxH / 2;
const nodes = {
  user: box('user', by, 'lf-front', '사용자 · 접속 중'),
  cf: box('cf', by, 'lf-front lf-shared', 'CloudFront (공용 · 1분)'),
  gate: box('gate', by, 'lf-front lf-shared', 'api-gate (공용 · 1분)'),
  tg: box('tg', by, 'lf-front', '대상 그룹 (Pod 합)'),
  redis: box('end', yc - boxH - u(16), 'lf-redis', 'Redis'),
  rds: box('end', yc + u(16), 'lf-rds', 'RDS (공용)'),
};
const err = text(layer('nodes'), X.tg[0] + X.tg[1] / 2, (by + boxH + u(26)).toFixed(1), 'lf-note', 'middle'); // '1초 · 5xx 0.0%'
const rdsNote = text(layer('nodes'), X.end[0] + X.end[1] / 2, (yc + u(16) + boxH + u(22)).toFixed(1), 'lf-note', 'middle'); // 이 이벤트 연결
el('path', { d: 'M' + (X.user[0] + X.user[1]) + ',' + yc.toFixed(1) + ' L' + X.tg[0] + ',' + yc.toFixed(1), class: 'lf-link' }, layer('links'));
text(layer('nodes'), 48, (H - u(10)).toFixed(1), 'lf-legend').textContent =
  '파란 점 = 요청 · 빨간 점 = Redis 명령 · 보라 점 = DB 커넥션 대여(발급 INSERT) · 점선 상자 = 공용 · Pod 테두리: 초록 정상 · 노랑 CPU ≥ 80% · 점선 기동 중';

htmlNode.lf = {
  t: t, nodes: nodes, err: err, rdsNote: rdsNote, el: el, text: text, fit: fit, layer: layer, flows: [], live: false, raf: 0, clockAt: 0, u: u, svg: svg,
  W: W, H: H, headFs: u(sizes.head),
  X: X, yc: yc, top: top, bottom: bottom, redisY: yc - boxH / 2 - u(16), rdsY: yc + boxH / 2 + u(16),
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
htmlNode.onpanelwillunmount = () => {
  if (htmlNode.lf) cancelAnimationFrame(htmlNode.lf.raf);
};
