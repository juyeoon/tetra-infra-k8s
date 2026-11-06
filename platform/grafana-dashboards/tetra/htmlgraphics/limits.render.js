// Tetra / 이벤트 인프라 · 자원 한계 — onRender: 줄마다 값(필드의 범위 최대 — 예전 Bar gauge calc max) · 글자 · 색을 Grafana 필드 표시(field.display —
// 패널 덮어쓰기의 임계값 · 매핑 · 최대 · 단위 그대로, 새로 판정하지 않는다)로 그린다. 상태 = 표시 색이 팔레트(codeData.colors)의 어느 색인지,
// 막대 = 표시의 percent(최소 ~ 최대 사이 자리), 눈금 = 그 줄 임계값 단계의 자리. 시각 = 라벨 at(' · HH:MM:SS'). 맨 위 = 상태가 가장 나쁜 줄(같으면 막대가 긴 줄)
const lm = htmlNode.lm;
if (!lm) return;
const cfg = codeData;
const now = Date.now();
const to = data.timeRange ? data.timeRange.to.valueOf() : now;
const ok = (x) => x !== null && x !== undefined && !Number.isNaN(x);
const pad = (n) => String(n).padStart(2, '0');
const kst = (ms) => {
  const d = new Date(ms + 9 * 3600000);
  return pad(d.getUTCHours()) + ':' + pad(d.getUTCMinutes());
};
lm.head.textContent = '최근 5분 최대 · ' + kst(to) + ' 기준';

const fields = [];
for (const f of data.series || []) for (const fld of f.fields || []) if (fld.type === 'number') fields.push(fld);
const shown = (fld) => String((fld.state && fld.state.displayName) || (fld.config && (fld.config.displayName || fld.config.displayNameFromDS)) || fld.name || '');
const palette = {};
for (const k of Object.keys(cfg.colors || {})) palette[String(cfg.colors[k]).toLowerCase()] = k;
const RANK = { danger: 3, warn: 2, ok: 1 };

const out = [];
(cfg.names || []).forEach((name, i) => {
  const r = lm.rows[i];
  if (!r) return;
  const fld = fields.find((f) => shown(f) === name || shown(f).indexOf(name) === 0);
  let v = null;
  if (fld) for (const x of Array.from(fld.values)) if (ok(x) && (v === null || x > v)) v = x;
  const disp = fld && fld.display ? fld.display(v) : null;
  const text = disp ? (disp.prefix || '') + disp.text + (disp.suffix || '') : '–';
  const state = disp && ok(v) && v !== -1 ? palette[String(disp.color || '').toLowerCase()] || 'none' : 'none';
  const pct = state !== 'none' && disp && ok(disp.percent) ? Math.max(0, Math.min(1, disp.percent)) : 0;
  r.row.className = 'lm-row lm-' + state;
  r.val.textContent = text;
  r.row.title = name + ' ' + text;
  r.fill.style.width = (pct * 100).toFixed(1) + '%';
  r.fill.style.display = state === 'none' ? 'none' : '';
  // 눈금 — 임계값 단계(첫 단계 = 바탕 빼고 앞 두 개)의 자리. percentage 는 최대 대비 %, absolute 는 최소 ~ 최대 사이
  const th = fld && fld.config && fld.config.thresholds ? fld.config.thresholds : null;
  const lo = fld && ok(fld.config.min) ? fld.config.min : 0;
  const hi = fld && ok(fld.config.max) ? fld.config.max : 1;
  const marks = th ? (th.steps || []).slice(1).map((s) => (th.mode === 'percentage' ? s.value / 100 : (s.value - lo) / Math.max(1e-9, hi - lo)))
    .filter((p) => ok(p) && p > 0 && p <= 1.0001) : [];
  r.marks.forEach((m, j) => {
    m.style.display = j < marks.length ? '' : 'none';
    if (j < marks.length) m.style.left = 'calc(' + (Math.min(1, marks[j]) * 100).toFixed(2) + '% - ' + (marks[j] >= 1 ? 1 : 0) + 'px)';
  });
  const at = fld && fld.labels && fld.labels.at ? String(fld.labels.at).replace(/^\s*·\s*/, '') : '';
  const src = fld && fld.labels ? fld.labels.src : undefined; // Tomcat 줄 — 값을 정한 쪽(pool · busy, 수정 4)
  const tip = (cfg.tips || {})[name]; // 마우스 올림 계산 설명(수정 12)
  if (tip && (tip[src] || tip.busy)) r.row.title = name + ' ' + text + ' — ' + (tip[src] || tip.busy);
  r.time.textContent = state === 'none' ? '' : at;
  if (state !== 'none') out.push({ name: name, text: text, state: state, pct: pct, at: at, src: src });
});

// 맨 위 '가장 가까운 한계'
while (lm.top.firstChild) lm.top.removeChild(lm.top.firstChild);
out.sort((a, b) => RANK[b.state] - RANK[a.state] || b.pct - a.pct);
const top = out[0];
lm.top.className = 'lm-top' + (top ? ' lm-' + top.state : '');
if (top) {
  const rs = (cfg.reasons || {})[top.name] || {};
  const busy = top.src === 'busy'; // 바쁜 스레드 쪽이 값을 정한 Tomcat 줄 — 이유 글자도 그쪽(수정 4)
  const why = top.state === 'ok' ? (busy && rs.busy ? rs.busy + ' · 모두 기준 아래' : '모두 기준 아래')
    : (busy && rs['busy_' + top.state]) || rs[top.state] || (top.state === 'warn' ? '주의 기준 넘음' : '위험 기준 넘음');
  for (const [cls, txt] of [['lm-tl', '가장 가까운 한계'], ['lm-tv', top.name + ' ' + top.text], ['lm-tt', top.at], ['lm-tw', why]]) {
    if (!txt) continue;
    const sp = document.createElement('span');
    sp.className = cls;
    sp.textContent = txt;
    lm.top.appendChild(sp);
  }
}
const empty = !fields.length;
lm.root.classList.toggle('is-empty', empty);
lm.empty.textContent = empty ? cfg.empty : '';
