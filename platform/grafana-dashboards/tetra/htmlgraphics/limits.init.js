// Tetra / 이벤트 인프라 · 자원 한계 — onInit: 줄 뼈대(codeData.names 차례 — 예전 Bar gauge 줄 순서)를 만든다. 값 · 색은 onRender
// 패널 데이터만 쓴다 — 외부 스크립트 · 네트워크 · 글자 실행 없음(build.py 금지어 검사). 글자는 textContent
// 수정 11 — 다시 한 열(수정 8 의 두 열 · 열 제목은 뺐다, ② 를 h11 로 늘려 줄 간격을 넓힌다). 그리드 4칸(이름 · 막대 · 값 · 시각) — 줄은 subgrid 라
// 이름 칸 = 가장 긴 이름, 남는 폭은 막대. 줄 높이 = 남은 높이 ÷ 줄 수
const root = htmlNode.querySelector('.lm');
const grid = htmlNode.querySelector('.lm-grid');
while (grid.firstChild) grid.removeChild(grid.firstChild);
const names = codeData.names || [];
grid.style.gridTemplateRows = 'repeat(' + Math.max(1, names.length) + ', minmax(0, 1fr))';

function div(cls, parent) {
  const d = document.createElement('div');
  d.className = cls;
  parent.appendChild(d);
  return d;
}

const rows = names.map((n, i) => {
  const row = div('lm-row lm-none', grid);
  row.setAttribute('role', 'listitem');
  row.style.gridRow = String(1 + i);
  const name = div('lm-name', row);
  name.textContent = n;
  const track = div('lm-track', row);
  return { row: row, name: name, track: track, fill: div('lm-fill', track), marks: [div('lm-mark', track), div('lm-mark', track)],
    val: div('lm-val', row), time: div('lm-time', row) };
});
htmlNode.lm = { root: root, rows: rows, head: htmlNode.querySelector('.lm-head'), top: htmlNode.querySelector('.lm-top'),
  empty: htmlNode.querySelector('.lm-empty') };
