// Tetra 이벤트 대시보드 · 기본 범위 — onRender 맨 앞(그림 코드의 return 과 상관없이 돈다). 고른 이벤트의 '이벤트 전체'(위 링크와 같은 계산 —
// 데이터 구간 앞뒤 5분, 진행 중이면 끝 = now 라 계속 따라간다)로 시간 범위를 옮긴다. 옮기는 때는 둘뿐:
//   주소에 from · to 없이 열었을 때 — Grafana 가 대시보드 기본 범위를 주소에 적어 두므로 '범위 = 기본값(codeData.range.from · to)'으로 안다
//   이벤트 변수를 바꿨을 때 — 범위는 그대로인데 이벤트만 바뀜(뒤로 가기 · 링크처럼 범위도 같이 바뀌면 그대로)
// 주소에 from · to 가 있거나 사람이 범위를 바꾸면 그대로 두고, 옮기기 전에 범위가 바뀌면 취소한다. 이벤트 범위는 이 패널 쿼리
// (codeData.range.from_ref · to_ref — 값 ms(끝 −1 = 진행 중 → now), 라벨 event_id)에서 읽는다 — event_id 가 지금 변수와 같을 때만(변수를 바꾼 직후 앞 이벤트
// 결과로 옮기지 않게). 하는 일은 변수 읽기와 주소 바꾸기(replace — 뒤로 가기 기록을 늘리지 않는다)뿐, 밖으로 요청하지 않는다
(() => {
  const cfg = codeData.range;
  const loc = htmlGraphics.locationService;
  if (!cfg || !loc) return;
  const event = getTemplateSrv().replace('${event}');
  if (!event || event.indexOf('$') >= 0) return; // 변수를 아직 못 읽었다
  const st = htmlNode.eventRange || (htmlNode.eventRange = { event: null, range: null, pending: null, moves: [] });
  const q = loc.getSearchObject();
  const range = String(q.from) + '|' + String(q.to);
  if (st.event === null) {
    const bare = (q.from === undefined && q.to === undefined) || (q.from === cfg.from && q.to === cfg.to);
    st.pending = bare ? event : null;
  } else if (event !== st.event) {
    st.pending = range === st.range ? event : null;
  } else if (range !== st.range) {
    st.pending = null; // 범위가 바뀌었다(사람 · 링크) — 옮기지 않는다
  }
  st.event = event;
  st.range = range;
  if (st.pending !== event) return;

  const ms = (refId) => {
    for (const f of data.series || []) {
      if (f.refId !== refId) continue;
      const v = f.fields.find((x) => x.type === 'number');
      if (v && v.labels && v.labels.event_id === event && v.values.length) return Math.round(v.values[v.values.length - 1]);
    }
    return null;
  };
  const from = ms(cfg.from_ref);
  const to = ms(cfg.to_ref);
  if (!(from > 0 && (to === -1 || to > from))) return; // 이 이벤트 결과가 아직 없다 — 다음 그림에서
  st.pending = null;
  const now = Date.now();
  st.moves = st.moves.filter((t) => now - t < 60000);
  if (st.moves.length >= 3) return; // 되풀이 막기 — 1분에 세 번까지
  st.moves.push(now);
  const target = { from: String(from), to: to === -1 ? 'now' : String(to) };
  st.range = target.from + '|' + target.to;
  loc.partial(target, true);
})();
