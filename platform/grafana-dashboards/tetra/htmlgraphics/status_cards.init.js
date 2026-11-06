// Tetra / 이벤트 인프라 · 계층 상태 카드 8개 — onInit: 카드 뼈대(codeData.cards 차례)를 만든다. 값 · 색은 onRender
// 패널 데이터만 쓴다 — 외부 스크립트 · 네트워크 · 글자 실행 없음(build.py 금지어 검사). 글자는 textContent
// 카드 설명(그 계층의 기준 — 예전 칸의 (i))은 카드 title(마우스를 올리면 보인다)
const root = htmlNode.querySelector('.sc');
while (root.firstChild) root.removeChild(root.firstChild);
const bg = theme && theme.colors && theme.colors.background ? theme.colors.background.primary : '';
if (bg) root.style.setProperty('--panel-bg', bg); // 빈 칸 바탕 = 패널 바탕(테마 background.primary)

function div(cls, parent) {
  const d = document.createElement('div');
  d.className = cls;
  parent.appendChild(d);
  return d;
}

const cards = (codeData.cards || []).map((c) => {
  const card = div('sc-card sc-none', root);
  card.setAttribute('role', 'listitem');
  card.title = c.title + '\n' + c.desc;
  const top = div('sc-top', card);
  const name = div('sc-name', top);
  name.textContent = c.title;
  return { card: card, chip: div('sc-chip', top), key: div('sc-key', card), rest: div('sc-rest', card) };
});
htmlNode.sc = { root: root, cards: cards };
