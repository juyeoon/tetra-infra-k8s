// Tetra / 이벤트 인프라 · 주의 · 위험 이력 — onInit: 패널 크기에 맞춰 곡선 그림(SVG) 크기를 정한다. 곡선 · 띠 · 목록은 onRender
// 패널 데이터만 쓴다 — 외부 스크립트 · 네트워크 · 글자 실행 없음(build.py 금지어 검사). 글자는 textContent
// 넓은 패널(② 폭 13칸 · 높이 7 — 수정 8)이면 왼쪽 60% 곡선 · 오른쪽 상태 이력, 좁으면 곡선 위 · 목록 아래(2026-11-05 디자인).
// 머리(18px)는 패널 전체 폭 한 줄 — 곡선 그림 높이 = 패널 높이 − 머리(좁으면 58% − 머리)
const root = htmlNode.querySelector('.hi');
const svg = htmlNode.querySelector('.hi-svg');
const left = htmlNode.querySelector('.hi-left');
for (const g of svg.children) while (g.firstChild) g.removeChild(g.firstChild);
const bg = theme && theme.colors && theme.colors.background ? theme.colors.background.primary : '';
if (bg) root.style.setProperty('--panel-bg', bg); // 점 고리 · 범위 시작 앞 옅게 = 패널 바탕

const PW = Math.max(200, Math.round(htmlGraphics.width || 760));
const PH = Math.max(120, Math.round(htmlGraphics.height || 330));
const narrow = PW < 700;
root.classList.toggle('hi-narrow', narrow);
const headH = 18;
const W = narrow ? PW - 8 : Math.round((PW - 8) * 0.6); // 곡선 그림 폭(패널 안 여백 4px 씩 뺀 폭의 60%)
const H = Math.max(80, (narrow ? Math.round(PH * 0.58) : PH) - headH);
left.style.width = W + 'px';
svg.setAttribute('viewBox', '0 0 ' + W + ' ' + H);
svg.setAttribute('width', String(W));
svg.setAttribute('height', String(H));

function el(tag, attrs, parent) {
  const e = document.createElementNS(svg.namespaceURI, tag);
  for (const k of Object.keys(attrs)) e.setAttribute(k, String(attrs[k]));
  parent.appendChild(e);
  return e;
}

const labelRow = 14; // 띠 글자 줄(2줄까지)
htmlNode.hi = {
  el: el, svg: svg, root: root, W: W, H: H,
  x0: 4, x1: W - 4, top: 4 + 2 * labelRow + 4, base: H - 17, labelRow: labelRow,
  grid: svg.querySelector('.hi-grid'), bands: svg.querySelector('.hi-bands'), curve: svg.querySelector('.hi-curve'),
  over: svg.querySelector('.hi-over'), labels: svg.querySelector('.hi-labels'),
  range: htmlNode.querySelector('.hi-range'), legend: htmlNode.querySelector('.hi-legend'),
  list: htmlNode.querySelector('.hi-list'), empty: htmlNode.querySelector('.hi-empty span'),
};
