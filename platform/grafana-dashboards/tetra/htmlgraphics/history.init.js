// Tetra / 이벤트 인프라 · 주의 · 위험 이력 — onInit: 띠 줄 뼈대(SVG)를 패널 크기에 맞춰 만든다. 띠 · 목록은 onRender
// 패널 데이터만 쓴다 — 외부 스크립트 · 네트워크 · 글자 실행 없음(build.py 금지어 검사). 글자는 textContent
const svg = htmlNode.querySelector('.hi-svg');
const NS = svg.namespaceURI;
for (const g of svg.children) while (g.firstChild) g.removeChild(g.firstChild);
const layer = (name) => svg.querySelector('.hi-' + name);

const W = Math.max(200, Math.round(htmlGraphics.width || 760));
const rowH = 18; // 띠 한 줄(px)
const names = codeData.layers || [];
const left = 96; // 계층 이름 칸
const right = W - 8;
const top = 4;
const axisH = 16;
const H = top + names.length * rowH + axisH;
svg.setAttribute('viewBox', '0 0 ' + W + ' ' + H);
svg.setAttribute('width', String(W));
svg.setAttribute('height', String(H));

function el(tag, attrs, parent) {
  const e = document.createElementNS(NS, tag);
  for (const k of Object.keys(attrs)) e.setAttribute(k, String(attrs[k]));
  parent.appendChild(e);
  return e;
}

names.forEach((n, i) => {
  const y = top + i * rowH;
  const t = el('text', { x: 4, y: (y + rowH * 0.7).toFixed(1) }, layer('names'));
  t.textContent = n;
  el('rect', { x: left, y: y + 2, width: right - left, height: rowH - 4, rx: 2, class: 'hi-track' }, layer('grid'));
});

htmlNode.hi = {
  el: el, layer: layer, svg: svg, W: W, H: H, left: left, right: right, top: top, rowH: rowH, axisY: top + names.length * rowH,
  root: htmlNode.querySelector('.hi'), list: htmlNode.querySelector('.hi-list'), empty: htmlNode.querySelector('.hi-empty span'),
};
