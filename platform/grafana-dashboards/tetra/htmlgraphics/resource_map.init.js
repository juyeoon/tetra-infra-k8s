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
  count: htmlNode.querySelector('.rm-count'), head: htmlNode.querySelector('.rm-head'), chip: htmlNode.querySelector('.rm-chip'),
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
// 연결된 육각형 밝게 — Pod 에 올리면 그 Pod 가 도는 노드, 노드에 올리면 그 노드의 이 이벤트 Pod(item.links, onRender 가 채운다)
function highlight(it) {
  for (const g of htmlNode.rm.hexes.querySelectorAll('.rm-link')) g.classList.remove('rm-link');
  for (const l of (it && it.links) || []) if (l.g) l.g.classList.add('rm-link');
}
function hideTip() {
  tip.style.display = 'none';
  tip.dataset.i = '';
  htmlNode.rm.hover = null;
  highlight(null);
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
  highlight(it);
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
  highlight(it);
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

// 트래픽 라이브와 문서 이벤트(수정 10 추가 — 같은 화면 안에서만, 밖으로 보내지 않는다):
// 'tetra-infra:pods' = Pod 짧은 이름 → 노드 글자(이 패널 쿼리 placement 에서, onRender 끝에 보낸다) · 'tetra-infra:ask' = 다시 보내 달라 ·
// 'tetra-infra:hover' = 트래픽 라이브에서 마우스를 올린 Pod(p, 없으면 null) — 같은 Pod 육각형 테두리를 밝게(rm-ext)
rm.ext = (htmlNode.rmBus && htmlNode.rmBus.ext) || null;
rm.applyExt = () => {
  const r = htmlNode.rm;
  for (const g of r.hexes.querySelectorAll('.rm-ext')) g.classList.remove('rm-ext');
  const it = r.ext ? (r.items || []).find((x) => x.group === 'pod' && x.short === r.ext) : null;
  if (it && it.g) it.g.classList.add('rm-ext');
};
rm.sendPods = () => {
  const r = htmlNode.rm;
  if (r && r.podNodes) document.dispatchEvent(new CustomEvent('tetra-infra:pods', { detail: { nodes: r.podNodes } }));
};
const onAsk = () => htmlNode.rm.sendPods();
const onHover = (ev) => {
  htmlNode.rm.ext = (ev.detail && ev.detail.p) || null;
  htmlNode.rm.applyExt();
};
if (htmlNode.rmBus) { // onInitOnResize — 앞 처리기를 뗀다
  document.removeEventListener('tetra-infra:ask', htmlNode.rmBus.onAsk);
  document.removeEventListener('tetra-infra:hover', htmlNode.rmBus.onHover);
}
document.addEventListener('tetra-infra:ask', onAsk);
document.addEventListener('tetra-infra:hover', onHover);
htmlNode.rmBus = { onAsk: onAsk, onHover: onHover, get ext() { return htmlNode.rm ? htmlNode.rm.ext : null; } };
htmlNode.onpanelwillunmount = () => {
  document.removeEventListener('tetra-infra:ask', onAsk);
  document.removeEventListener('tetra-infra:hover', onHover);
};
