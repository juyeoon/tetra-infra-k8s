// Tetra / 이벤트 인프라 · 자원 지도 — onInit: 패널 크기 · 툴팁(마우스)을 잡는다. 육각형은 onRender(개수에 따라 크기가 바뀐다)
// 패널 데이터만 쓴다 — 외부 스크립트 · 네트워크 · 글자 실행 없음(build.py 금지어 검사). 글자는 textContent
const svg = htmlNode.querySelector('.rm-svg');
const NS = svg.namespaceURI;
for (const g of svg.children) while (g.firstChild) g.removeChild(g.firstChild);
const W = Math.max(200, Math.round(htmlGraphics.width || 760));
const H = Math.max(120, Math.round(htmlGraphics.height || 330));
svg.setAttribute('viewBox', '0 0 ' + W + ' ' + H);
const root = htmlNode.querySelector('.rm');
const tip = htmlNode.querySelector('.rm-tip');

function el(tag, attrs, parent) {
  const e = document.createElementNS(NS, tag);
  for (const k of Object.keys(attrs)) e.setAttribute(k, String(attrs[k]));
  parent.appendChild(e);
  return e;
}

const rm = {
  el: el, svg: svg, W: W, H: H, root: root, tip: tip, items: [],
  hexes: svg.querySelector('.rm-hexes'), edges: svg.querySelector('.rm-edges'),
  time: htmlNode.querySelector('.rm-time'), quiet: htmlNode.querySelector('.rm-quiet'),
  legend: htmlNode.querySelector('.rm-legend'), empty: htmlNode.querySelector('.rm-empty span'),
};
htmlNode.rm = rm;

// 툴팁 — 육각형(data-i = rm.items 번호) 위에서 마우스 옆에. 패널 밖으로 나가지 않게 왼쪽 · 위로 접는다.
// 새로고침(onRender)은 툴팁을 닫지 않고 같은 번호의 새 값으로 다시 채운다(rm.refreshTip)
function fillTip(it) {
  while (tip.firstChild) tip.removeChild(tip.firstChild);
  for (const ln of it.tip) {
    const d = document.createElement('div');
    if (ln[1]) d.className = ln[1];
    d.textContent = ln[0];
    tip.appendChild(d);
  }
  tip.dataset.i = String(it.i);
}
function place(cx, cy) {
  tip.style.display = 'block';
  const box = root.getBoundingClientRect();
  const tw = tip.offsetWidth;
  const th = tip.offsetHeight;
  let x = cx - box.left + 14;
  let y = cy - box.top + 14;
  if (x + tw > box.width - 4) x = cx - box.left - tw - 14;
  if (y + th > box.height - 4) y = box.height - th - 4;
  tip.style.left = Math.max(4, x) + 'px';
  tip.style.top = Math.max(4, y) + 'px';
}
function hideTip() {
  tip.style.display = 'none';
  tip.dataset.i = '';
  htmlNode.rm.hover = null;
}
function showTip(ev) {
  const g = ev.target && ev.target.closest ? ev.target.closest('.rm-hex') : null;
  const it = g ? htmlNode.rm.items[Number(g.getAttribute('data-i'))] : null;
  if (!it) {
    hideTip();
    return;
  }
  if (tip.dataset.i !== String(it.i)) fillTip(it);
  htmlNode.rm.hover = { i: it.i, x: ev.clientX, y: ev.clientY };
  place(ev.clientX, ev.clientY);
}
rm.refreshTip = () => {
  const h = htmlNode.rm.hover;
  const it = h ? htmlNode.rm.items[h.i] : null;
  if (!it) {
    hideTip();
    return;
  }
  fillTip(it);
  place(h.x, h.y);
};
if (htmlNode.rmTip) {
  // onInitOnResize — 크기가 바뀌어 다시 돌면 앞 처리기를 떼고 붙인다
  svg.removeEventListener('mousemove', htmlNode.rmTip[0]);
  svg.removeEventListener('mouseleave', htmlNode.rmTip[1]);
}
svg.addEventListener('mousemove', showTip);
svg.addEventListener('mouseleave', hideTip);
htmlNode.rmTip = [showTip, hideTip];
