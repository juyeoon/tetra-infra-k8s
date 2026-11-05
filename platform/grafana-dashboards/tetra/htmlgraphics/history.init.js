// Tetra / 이벤트 인프라 · 주의 · 위험 이력 — onInit: 띠 줄 뼈대(SVG)를 패널 크기에 맞춰 만든다. 띠 · 목록은 onRender
// 패널 데이터만 쓴다 — 외부 스크립트 · 네트워크 · 글자 실행 없음(build.py 금지어 검사). 글자는 textContent
// 넓고 낮은 패널(② 폭 16칸 · 높이 7 — 2026-11-05)이면 띠 왼쪽 · 기록 목록 오른쪽, 아니면 띠 위 · 목록 아래. 띠 줄 높이 · 목록 줄 수는 높이에 맞춘다
const svg = htmlNode.querySelector('.hi-svg');
const NS = svg.namespaceURI;
for (const g of svg.children) while (g.firstChild) g.removeChild(g.firstChild);
const layer = (name) => svg.querySelector('.hi-' + name);
const root = htmlNode.querySelector('.hi');

const PW = Math.max(200, Math.round(htmlGraphics.width || 760));
const PH = Math.max(120, Math.round(htmlGraphics.height || 330));
const wide = PW >= 900 && PW / PH >= 2.4;
root.classList.toggle('hi-wide', wide);
const W = wide ? Math.round(PW * 0.54) : PW; // 띠 그림 폭
const names = codeData.layers || [];
const top = 4;
const axisH = 16;
const rowH = wide ? Math.max(14, Math.min(22, Math.floor((PH - top - axisH - 2) / Math.max(1, names.length)))) : 18; // 띠 한 줄(px)
const left = 96; // 계층 이름 칸
const right = W - 8;
const H = top + names.length * rowH + axisH;
svg.setAttribute('viewBox', '0 0 ' + W + ' ' + H);
svg.setAttribute('width', String(W));
svg.setAttribute('height', String(H));
const LINE = 20; // 목록 한 줄(19px + 줄 선)
const rows = Math.max(1, Math.floor(((wide ? PH : PH - H) - 4 - 2 * LINE) / LINE)); // 머리 줄 · '그 앞 n건' 줄을 뺀 기록 줄 수

function el(tag, attrs, parent) {
  const e = document.createElementNS(NS, tag);
  for (const k of Object.keys(attrs)) e.setAttribute(k, String(attrs[k]));
  parent.appendChild(e);
  return e;
}

names.forEach((n, i) => {
  const y = top + i * rowH;
  const t = el('text', { x: 4, y: (y + rowH * 0.5 + 4).toFixed(1) }, layer('names'));
  t.textContent = n;
  el('rect', { x: left, y: y + 2, width: right - left, height: rowH - 4, rx: 2, class: 'hi-track' }, layer('grid'));
});

htmlNode.hi = {
  el: el, layer: layer, svg: svg, W: W, H: H, left: left, right: right, top: top, rowH: rowH, axisY: top + names.length * rowH, rows: rows,
  root: root, list: htmlNode.querySelector('.hi-list'), empty: htmlNode.querySelector('.hi-empty span'),
};
