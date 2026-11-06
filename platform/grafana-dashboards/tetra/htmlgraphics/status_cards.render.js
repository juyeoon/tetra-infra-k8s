// Tetra / 이벤트 인프라 · 계층 상태 카드 8개 — onRender: 카드마다 쿼리(codeData.cards[].ref — 그 계층의 마지막 쿼리)의 단계(Value) · 부제(sub)를
// 읽어 그린다. 판정은 다시 계산하지 않는다 — 단계 → 상태 칩 · 색(codeData.levels), 부제는 ' · ' 로 나눠 한 조각을 핵심 숫자로(codeData.cards[].lead
// = {단계: 조각 번호}, 없으면 첫 조각 — 쿼리의 부제 글자 틀이 판정 이유를 첫 조각에 둔다), 나머지 조각은 아랫줄. 단계가 없으면(NaN · NULL) '판정 없음' ·
// 핵심 숫자 '–' · 아랫줄 = 부제 그대로(빈 상태 글자 · 최근 5분 데이터 없음)
const sc = htmlNode.sc;
if (!sc) return;
const cfg = codeData;
const ok = (x) => x !== null && x !== undefined && !Number.isNaN(x);

// refId → {v, sub} — Prometheus instant 표는 값 필드의 라벨 sub(SQL 식이 같이 있는 패널은 라벨 계열로 온다) 또는 sub 열, SQL 식은 Value · sub 열
function read(refId) {
  let v = null;
  let sub = null;
  for (const f of data.series || []) {
    if (f.refId !== refId) continue;
    const fs = f.fields || [];
    const num = fs.find((x) => x.type === 'number' && x.name === 'Value') || fs.find((x) => x.type === 'number');
    const str = fs.find((x) => x.type === 'string' && x.name === 'sub');
    if (num && num.values.length) {
      const vals = Array.from(num.values);
      v = vals[vals.length - 1];
    }
    if (str && str.values.length) {
      const vals = Array.from(str.values);
      sub = vals[vals.length - 1];
    } else if (num && num.labels && num.labels.sub !== undefined) {
      sub = num.labels.sub;
    }
  }
  return { v: ok(v) ? Number(v) : null, sub: sub };
}

(cfg.cards || []).forEach((c, i) => {
  const el = sc.cards[i];
  if (!el) return;
  const r = read(c.ref);
  const lv = r.v === null ? null : cfg.levels[String(r.v)];
  const sub = r.sub === null || r.sub === undefined ? '' : String(r.sub);
  el.card.className = 'sc-card sc-' + (lv ? lv[1] : 'none');
  el.chip.textContent = lv ? lv[0] : cfg.none;
  if (!lv) {
    el.key.textContent = '–';
    el.rest.textContent = sub || cfg.empty;
    return;
  }
  const segs = sub.split(' · ');
  let lead = c.lead && c.lead[String(r.v)] !== undefined ? c.lead[String(r.v)] : 0;
  if (lead >= segs.length) lead = 0;
  el.key.textContent = segs[lead] || '–';
  el.rest.textContent = segs.filter((_, j) => j !== lead).join(' · ');
});
