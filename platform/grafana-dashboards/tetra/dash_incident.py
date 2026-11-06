# Tetra / 이벤트 장애 대응 — 경보가 울렸을 때 여는 화면 (인프라 운영팀). 시안 FinalIncident
# ① 증상 = 사용자에게 무엇이 깨졌나(칸 큰 값 = 지금 값, 이름 줄 = 범위 최대 · 기준) · 지금 울리는 경보 · 수집 상태
# ② 계층별 = 판정 칸 6개(Grafana 줄은 데이터로 펼칠 수 없어 줄 밖 — 늘 보인다) + 계층마다 그래프 줄(위 3개 펼침 · 아래 3개 접힘)
# 판정 = 기준을 넘은 항목 수(1 의심 · 2 이상 원인), 기준은 F2 계층 상태 칸 · Console 과 같은 숫자(event_common). 이벤트 밖은 '–'
# 시간: 최근 15분 · 10초 갱신(관제), 지난 이벤트는 위 링크 '이벤트 전체' · '장애 구간'(F2 숨은 변수). 변수 테넌트 → 이벤트(F1 · F2 와 같다)
# 서비스 숫자(재고 · 발급 결과 · 입장 거절 사유)와 Loki 가 필요한 것(실시간 에러 로그 · Kubernetes 이벤트)은 넣지 않는다
from dash_event_infra import APP_POOL_REQ, INFRA_VARIABLES, NONE, R, REDIS_CPU, TG, lst, sql_input
from event_common import (ALIVE, API_PENDING, API_POD, API_READY, APP_POOL_REQ_DANGER, APP_POOL_REQ_STEPS, APP_POOL_REQ_WARN, AT_MAX, CF,
                          CLEANUP, CW_MIN_REQ, EMPTY, ERR_DANGER, ERR_WARN, ERR_WARN_PCT, EV, EXCL, HPA_DESIRED, HPA_MAX, ISSUANCE_ALB, JOB,
                          KEDA_ERRORS, NODE_SLOW, NOT_COLLECTED, NS, OOM_SEL, P95, P95_DANGER, P95_EITHER, P95_WARN, TOMCAT_NOW_PODS, TOMCAT_SAT_PODS, RDS,
                          RDS_CONN_WARN, RDS_CPU_WARN, RDS_MAX_CONNECTIONS, REDIS_CPU_DANGER, REDIS_DOWN, REDIS_DOWN_15S, REDIS_DOWN_60S, REDIS_EXPORTER_UP, REDIS_MEM,
                          REDIS_MEM_WARN, REDIS_POD, REDIS_UP, RESTARTS_SEL, STARTING_RATE, THROTTLE_DANGER, THROTTLE_RUN, TOMCAT_THREADS,
                          WAITING, admitted_per_sec, api_name, at_max_minutes, busy_max, cf_5xx_count, creating_nodes, error_ratio,
                          in_event, pct_or_dash, present, range_max_label, ticket_fail_ratio, tg_search)
from grafana import (ANY_RED, BLUE, CW_LAG, CW_USE1, cw_done, EMPTY_BG, EMPTY_TEXT, GRAY, GREEN, IDLE_LEVEL, NO_VERDICT, NUMBER_ONLY, ORANGE, PROM,
                     PURPLE, RANGE_STEP, RED, TILE_EMPTY, TILE_SHADE, TILE_TEXT, YELLOW, alert_list, bar_buckets, by_name, cw, cw_expr, cw_zero_line,
                     dashboard, drop_empty_series, level_color, line, link, nan_free, of_max, outline_tile, prom, ref_line, row, series, sql,
                     sql_refs, stack, stat, stat_tile, steps, strip, text_labels, tile_target, timeseries, value_map, verdict_cell, worst)

UID = "tetra-incident"
ABOUT = ("경보가 울렸을 때 여는 화면(인프라 운영팀). ① 사용자에게 무엇이 깨졌나 · 울리는 경보 · 수집 상태 → ② 계층마다 판정 칸(늘 보인다) + "
         "그래프 줄(빨강 · 노랑인 계층의 줄만 열면 된다). 시간 범위: 최근 15분 · 10초 갱신, 지난 이벤트는 위 링크 '이벤트 전체' · '장애 구간'. "
         "범위에 고른 이벤트가 없으면 횟수 · 개수는 0(칸 · 0 선, 회색), 지연 · 비율은 비우고(칸 '요청 없음 –'), 판정은 '판정 없음'")
IDLE_TEXT = "요청 없음"  # 지연 · 비율 칸 — 요청이 없거나 범위에 이벤트가 없을 때 이름 줄 '<이름> · 요청 없음', 값 '–'
NOW = (f"큰 값 = 지금(범위 안 마지막 값 — 관제라서 F1 그래프 상세와 반대), 이름 줄 = 범위 최대 · 기준. 범위에 고른 이벤트가 없으면 "
       f"횟수 · 개수는 0(회색), 지연 · 비율은 '{IDLE_TEXT}'")

# ---------- 범위에 고른 이벤트가 없을 때 — 횟수 · 개수는 0(칸 · 0 선), 지연 · 비율은 '요청 없음 –' · 빈 계열, 판정은 회색 ----------
# 이벤트가 범위에 있으면 아래 식은 비어 지금 규칙 그대로(이벤트 중 0 선 · 빈 상태 글자 포함). 공용(RDS · CloudFront)은 그대로
OUT = f"(vector(0) unless on() {ALIVE})"  # 범위에 고른 이벤트가 없으면 범위 안 모든 점에 0
IDLE_CELL = -1  # Stat 칸 · strip 값 — 범위에 이벤트가 없다 → 글자 '0' · 빈 칸 색(값 매핑, 0 이면 기준 색 초록 · 빨강이 칠해진다)


def or0(expr):
    return f"({expr}) or on() {OUT}"


def or_idle(expr):
    return f"({expr}) or on() (vector({IDLE_CELL}) unless on() {ALIVE})"


def idle_level(level):
    """level_color 단계 — 범위에 이벤트가 없으면 IDLE_LEVEL(칸 바탕 = 빈 칸 — 값 0 이 초록 · 빨강으로 보이지 않게)"""
    return f"(({level}) and on() {ALIVE}) or on() (vector({IDLE_LEVEL}) unless on() {ALIVE})"


def ms(seconds):
    return f"{seconds * 1000:g}ms"


def pct(ratio):
    return f"{ratio * 100:g}%"


# ---------- ① 증상 ----------
def entry_level():
    """실제 입장 칸 단계(범위 안 마지막 점) — 주의 = 지금 < 범위 최대 70% 이고 대기가 줄지 않음 · 위험 = 50% 미만이고 대기가 줄지 않음
    또는 Console '커서 1분 정지'(커서 변화 0 · 대기 > 0 · 재고 > 0 — 재고는 판정에만)"""
    adm = admitted_per_sec("1m")
    mx = f"max_over_time(({adm}){RANGE_STEP})"
    flat = f"(deriv(({WAITING})[2m:15s]) >= 0) and on() (({WAITING}) > 0)"  # 대기가 있고 줄지 않는다
    stall = (f"(max(changes(tetra_event_cursor{{{EV}}}[1m])) == 0) and on() (({WAITING}) > 0) "
             f"and on() (max(tetra_event_stock_remaining{{{EV}}}) > 0)")
    level = worst(warn=[f"(({adm}) < 0.7 * {mx}) and on() ({flat})"],
                  danger=[f"(({adm}) < 0.5 * {mx}) and on() ({flat})", stall])
    return f"last_over_time((({level}) and on() ({adm})){R})"


def pod_level():
    """Ready Pod 칸 단계 — 주의 = 지금 KEDA 최대에 닿음(Console 'Pod 최대') · 위험 = 최대에 5분 넘게 붙어 있음"""
    return worst(warn=[f"last_over_time({AT_MAX}{R}) == 1"], danger=[f"{at_max_minutes(R)} >= 5"])


UNSCRAPED = (f'(count(((kube_pod_status_ready{{{NS},condition="true"}} == 1) * on(namespace,pod) group_left() '
             f'kube_pod_labels{{{NS},label_tetra_io_event_id="$event",label_tetra_io_component="api"}}) '
             f"unless on(pod) (up{{{JOB}}} == 1)) or on() vector(0))")  # Ready 인데 수집이 안 되는 api Pod 수
# 발급 앱 up 칸이 보는 시점 — Ready Pod 가 있고, 모두 수집되거나 수집 안 되는 Pod 가 1분 넘게 이어진 점(F2 수집 칸 기준).
# 뜨고 내려갈 때 수집 대상이 먼저 빠지는 15~30초는 건너뛴다 — 분자 · 분모 · 색이 모두 이 점들의 마지막을 본다
SETTLED = (f"(({API_READY}) >= 0) and on() ((({UNSCRAPED}) == 0) or on() "
           f"((min_over_time(({UNSCRAPED})[1m:15s]) > 0) and on() (count_over_time(({UNSCRAPED})[1m:15s]) >= 4)))")


def collect_level():
    """발급 앱 up 칸 단계 — 칸이 보는 시점(SETTLED 의 마지막 점)에 Ready 인데 수집이 안 되는 api Pod 가 있으면 주의(1분 넘게 이어진 것만 남아 있다)"""
    return worst(warn=[f"last_over_time(((({UNSCRAPED}) > bool 0) and on() ({SETTLED})){R}) == 1"])


def symptoms():
    def tile(desc, expr, title, labeled, **kw):  # 지연 · 비율 칸 — 값이 없으면(요청 없음 · 범위에 이벤트 없음) 이름 줄 '<이름> · 요청 없음'
        return stat_tile(f"{desc} {NOW}", 4, [tile_target(expr, title, labeled, ALIVE, IDLE_TEXT, idle_out=True)], calc="lastNotNull", **kw)

    err_steps = steps(GREEN, (ERR_WARN, YELLOW), (ERR_DANGER, RED))
    p95 = tile(f"발급(/coupons/claim) · 번호표(/ticket) p95 중 높은 쪽, 창 1m — 새로 생긴 버킷 시리즈도 센다(Console 과 같다). 주의 "
               f"{ms(P95_WARN)} · 위험 {P95_DANGER:g}초(Console · F2 앱 Pod 칸과 같다 — 이벤트 20 꼬리는 번호표였다). 두 API 요청이 없으면 이름 줄에 "
               "'요청 없음'.", P95_EITHER, "발급 · 번호표 p95",
               range_max_label(P95_EITHER, "발급 · 번호표 p95", f"기준 {ms(P95_WARN)}", scale=1000, suffix="ms"), unit="s", thresholds=P95)
    err = tile(f"앱 5xx ÷ 요청(health · actuator 제외, 1m — Console 과 같다). 주의 {pct(ERR_WARN)} · 위험 {pct(ERR_DANGER)}.",
               error_ratio(), "5xx 비율", range_max_label(error_ratio(), "5xx 비율", f"기준 {pct(ERR_WARN)}", scale=100, suffix="%", step=0.1),
               unit="percentunit", decimals=1, thresholds=err_steps)
    ticket = tile(f"번호표(/ticket) 5xx ÷ 번호표 요청(1m). 409(시작 전 · 종료 · 이미 발급) · 401 · 403(세션 · 토큰)은 앱이 정한 정상 거절이라 "
                  f"넣지 않는다 — Console 에 번호표 기준이 없어 5xx 비율과 같은 주의 {pct(ERR_WARN)} · 위험 {pct(ERR_DANGER)}.",
                  ticket_fail_ratio(), "번호표 실패",
                  range_max_label(ticket_fail_ratio(), "번호표 실패", f"기준 {pct(ERR_WARN)}", scale=100, suffix="%", step=0.1),
                  unit="percentunit", decimals=1, thresholds=err_steps)
    adm = or0(admitted_per_sec("1m"))
    entry_color, entry_t = level_color(idle_level(entry_level()), "B", idle=True)
    entry = stat_tile("실제 입장 = min(서빙 커서, 번호표 끝)의 1분 기울기(명/s — Console 입장 그래프와 같은 식). 이름 줄 = 범위 최대 · 지금 대기"
                      "(번호표 끝 − 커서). 주의 = 지금 < 범위 최대의 70% 이고 대기가 줄지 않음, 위험 = 50% 미만이고 대기가 줄지 않음 또는 "
                      f"Console '커서 1분 정지'(대기 · 재고가 있는데 커서가 1분 동안 그대로). 대기가 없으면 느려져도 정상. {NOW}", 4,
                      [tile_target(adm, "실제 입장", range_max_label(adm, "실제 입장", "대기 ${w}", suffix="/s", small=True, extra=[
                          ("w", f"round(last_over_time(({or0(WAITING)}){RANGE_STEP}))")]), ALIVE, NOT_COLLECTED), entry_color],
                      unit="suffix:/s", decimals=None, calc="lastNotNull", transformations=[entry_t])
    minutes = at_max_minutes(RANGE_STEP)
    ready = or0(API_READY)
    pod_name = text_labels(ready, [("at", or0(f"last_over_time({AT_MAX}{RANGE_STEP})")), ("mn", or0(f"ceil({minutes})")),
                                   ("rx", f"round(max_over_time(({ready}){RANGE_STEP}))")],
                           [("name", ["at", "mn", "rx"], [("(.*);(.*);(.*)", "Ready Pod · 최대 ${3}"),
                                                          ("1;(.*);(.*)", "Ready Pod · 최대 도달 ${1}분째")])])
    keda_max, keda_unit = of_max(lst(HPA_MAX), "B")
    pod_color, pod_t = level_color(idle_level(pod_level()), "C", idle=True)
    pods = stat_tile("api Ready Pod / KEDA 최대 Pod(HPA max). 주의 = 지금 KEDA 최대에 닿음(Console 'Pod 최대'), 위험 = 최대에 5분 넘게 "
                     "붙어 있음(더 늘리고 싶은데 막힘 — ② 확장 막힘). 이름 줄 = 최대에 닿아 있으면 이어진 시간(N분째), 아니면 범위 최대 "
                     f"Ready. {NOW}", 4, [tile_target(ready, "Ready Pod", pod_name), keda_max, pod_color],
                     calc="lastNotNull", minmax=(0, None), transformations=[keda_unit, pod_t])
    return [p95, err, ticket, entry, pods]


def alerts_now():
    return alert_list("지금 울리는 경보", "Prometheus 경보 규칙(kube-prometheus-stack)의 firing · pending — Tetra / 플랫폼과 같은 목록. "
                      "Watchdog · InfoInhibitor 는 뺐다. 이벤트 라벨로 거르는 것은 이벤트 경보 규칙(J)이 생긴 뒤에 — 지금은 전체", 16, PROM,
                      '{alertname!~"Watchdog|InfoInhibitor"}')


def collect():
    up = or0(f"(sum(up{{{JOB}}}) or on() (0 * ({API_READY}))) and on() ({SETTLED})")  # 분자 · 분모 = 같은 시점(SETTLED)
    up_name = "발급 앱 up"
    up_max, up_unit = of_max(lst(f"({API_READY}) and on() ({SETTLED})"), "C", up_name)
    up_color, up_t = level_color(idle_level(collect_level()), "D", up_name, idle=True)
    # exporter 가 0 이면 redis_up 이 사라진다 → 0. 이벤트 정리 중(CLEANUP)은 뺀다 — 끝날 때 exporter 가 먼저 끊긴 점이 마지막 값으로 남지 않게
    redis = f"(({REDIS_UP}) or on() (({REDIS_EXPORTER_UP}) * 0)) unless on() {CLEANUP}"
    redis_name = text_labels(redis, [("x", f"last_over_time((({REDIS_EXPORTER_UP}) unless on() {CLEANUP}){RANGE_STEP})")],
                             [("name", ["x"], [("(.*)", "Valkey up · exporter up ${1}")])])
    # 색 = Valkey up 이 있는 마지막 점에서 끊김 15초 이어짐(주의 — 15초 수집이면 그 점 0, 1초 수집은 끊긴 수집 한두 번을 넘긴다) · 1분 이어짐(위험).
    # 위험은 지난 1분에 끊긴 15초 점이 있던 마지막 점(끊김이 끝나면 0 으로 돌아온다 — 예전 count 식과 같은 자리)
    warn_1 = f"({redis}) * 0 + on() (({REDIS_DOWN_15S}) or on() vector(0))"
    danger_1 = f"({REDIS_DOWN_60S}) or on() (count_over_time(({REDIS_DOWN})[1m:15s]) * 0)"
    redis_color, redis_t = level_color(worst(warn=[f"last_over_time(({warn_1}){R}) == 1"],
                                             danger=[f"last_over_time(({danger_1}){R}) == 1"]), "E", "/^Valkey up.*/",
                                       match="byRegexp")
    p = stat_tile("발급 앱 up = 수집되는 api Pod 수(up 합) / 그 시점 Ready Pod — 같아야 정상, Ready 인데 수집 안 되는 Pod 가 1분 넘게 이어지면 "
                  "노랑(F2 수집 칸과 같다). 뜨고 내려갈 때 수집 대상이 먼저 빠지는 1분 안의 어긋남은 건너뛰고 그 앞 점을 보인다 — 숫자와 색이 같은 "
                  "시점. Valkey up(지표 redis_up) = 1 이어야 정상, 0(redis_up 또는 exporter up — redis-exporter)인 채 15초 이어지면 노랑(15초 수집이면 지금 0, "
                  "1초 수집은 끊긴 수집 한두 번은 넘긴다), 1분 이어지면 빨강(Console "
                  "'Redis 연결 끊김'). 이벤트 정리 중(issuance Deployment 삭제 표시 · 0 으로 줄임)은 빼서 종료 잡음은 울리지 않는다(F2 와 같다). "
                  "수집이 끊기면 아래 그래프가 비어 장애처럼 보인다(이벤트 12 는 exporter(redis-exporter)가 없어 '수집 없음'). 범위에 고른 이벤트가 없으면 "
                  "발급 앱 up 0 · Valkey up '–'(회색)", 8, [
                      tile_target(up, up_name, alive=ALIVE, idle=NOT_COLLECTED),
                      tile_target(redis, "Valkey up", redis_name, ALIVE, NOT_COLLECTED), up_max, up_color, redis_color],
                  calc="lastNotNull", transformations=[up_unit, up_t, redis_t])
    p["title"] = "수집 상태"
    p["transparent"] = False
    return p


# ---------- ② 계층별 판정 ----------
RECENT = 360  # 초 — CloudWatch 칸의 '지금' = 범위 끝 6분 안 최대(1분 지표가 1~3분 늦게 들어온다)


def val(name):
    """SQL — Prometheus 재료(instant, 값 하나)의 값, 없으면 NULL"""
    return f"(SELECT MAX(NULLIF(__value__, {NONE})) FROM {{{name}}})"


END_T = "(SELECT MAX(__value__) FROM {end})"  # 범위 끝 시각(재료 end = vector(time()))


def recent(name, fn="MAX"):
    """SQL — CloudWatch 재료의 최근 값(범위 끝 RECENT 초 안 fn, 범위 끝까지 끝난 분만 — cw_done), 없으면 NULL"""
    return f"(SELECT {fn}(__value__) FROM {{{name}}} WHERE UNIX_TIMESTAMP(time) > {END_T} - {RECENT} AND {cw_done('time', END_T)})"


RECENT_CW = f"UNIX_TIMESTAMP(cv.time) > {END_T} - {RECENT} AND {cw_done('cv.time', END_T)}"  # busy_max · cf_5xx_count 의 '최근' 조건


def last(name):
    """SQL — CloudWatch 재료의 범위 안 마지막 점 값(범위 끝까지 끝난 분 중 — Stat lastNotNull 과 같다), 없으면 NULL"""
    return f"(SELECT __value__ FROM {{{name}}} WHERE __value__ IS NOT NULL AND {cw_done('time', END_T)} ORDER BY time DESC LIMIT 1)"


def done_series(columns):
    """CloudWatch 그래프를 범위 끝까지 끝난 분만(cw_done — 범위 끝 = SQL 안 ${__to}, 쿼리를 늘리지 않는다) — columns = [(열 이름, 숨긴 CloudWatch
    쿼리)], SQL 식이 Time · 열 표 하나로 낸다(재료를 숨기는 까닭은 cw_zero_line 과 같다 — 보이는 CloudWatch 는 SQL 식과 같이 오면 long 형식). 지표 수 그대로"""
    targets = [q for _, q in columns]
    refs = sql_refs(*targets)
    slots = " UNION ".join(f"SELECT time FROM {r} WHERE {cw_done('time')}" for r in refs)
    cols = ", ".join(f"c{i}.__value__ AS `{n}`" for i, (n, _) in enumerate(columns))
    joins = " ".join(f"LEFT JOIN {r} c{i} ON c{i}.time = s.time" for i, r in enumerate(refs))
    return targets + [sql(f"SELECT s.time AS Time, {cols} FROM ({slots}) s {joins} ORDER BY Time")]


def hosts(hide=False):
    """이 테넌트 발급 대상 그룹의 정상 · unhealthy 대상 수(CloudWatch 1분) — ALB 판정 칸과 ALB 줄 오른쪽 칸이 같은 쿼리 · 같은 값(마지막 점)"""
    return {"hl": cw_expr(f"SUM({tg_search('HealthyHostCount', 'Minimum')})", "정상 대상", period="60", hide=hide),
            "unh": cw_expr(f"MAX({tg_search('UnHealthyHostCount', 'Maximum')})", "unhealthy 대상", period="60", hide=hide)}


def num(x):
    return f"FORMAT({x}, 0)"


def pct_sql(x, d=0):
    return f"CONCAT(FORMAT({x} * 100, {d}), '%')"


def ms_sql(x, d=1):
    return f"CONCAT(FORMAT({x} * 1000, {d}), 'ms')"


# 계층 = (이름, 재료 {이름: 쿼리}, 항목 [(이름, 값 SQL, 넘음 조건 SQL(@ = 값, '' = 판정 없음), 글자 SQL(@ = 값)[, 범위에 이벤트가 없을 때
# 글자 SQL — 없으면 횟수 · 개수라 글자 SQL 의 @ = 0])], 설명)
RATIO_IDLE = f"'{IDLE_TEXT} {TILE_EMPTY}'"  # 지연 · 비율 항목 — '요청 없음 –'
SHARED_IDLE = f"'{TILE_EMPTY}'"  # 공용 항목(RDS · CloudFront) — 이벤트와 상관없는 값이라 지금처럼 '–'


def layers():
    cw60 = {"period": "60", "hide": True}
    rds = {"DBInstanceIdentifier": RDS}
    pod_text = (f"CONCAT(FORMAT(@, 0), ' / ', COALESCE(FORMAT({val('kmax')}, 0), '–'), CASE WHEN @ >= {val('kmax')} AND "
                f"{val('atmin')} > 0 THEN CONCAT(' · ', FORMAT({val('atmin')}, 0), '분') ELSE '' END)")
    unhealthy_text = f"CONCAT(FORMAT(@, 0), ' / ', FORMAT(@ + COALESCE({last('hl')}, 0), 0))"
    pend5 = (f"last_over_time(((min_over_time(({API_PENDING})[5m:15s]) > bool 0) * "
             f"(count_over_time(({API_PENDING})[5m:15s]) >= bool 20)){R})")  # Pending 이 5분 내내 있었다(Console) — 마지막 점
    redis_lat = f"sum(rate(redis_commands_duration_seconds_total{{{EV}}}[1m])) / sum(rate(redis_commands_total{{{EV}}}[1m]))"
    cf_now = busy_max("{cf5}", "{cfreq}", where=RECENT_CW)  # 최근 6분 안 분당 요청 CW_MIN_REQ 이상인 분의 최대 — 없으면 NULL('–')
    return [
        ("앱 Pod 포화", {
            "thr": sql_input(lst(nan_free(THROTTLE_RUN))),
            # Tomcat 순간 포화 Pod 수(수정 12 — F2 앱 Pod 칸과 같은 규칙: 바쁜 스레드 = 최대인 수집 점 · 풀이 아래 → 최대) 범위 끝 최근 5분 최대.
            # 1~2초 몰림이 15초 점 하나에만 걸려 '지금 점'으로는 거의 안 보여서 칸과 같은 5분 창
            "tom": sql_input(f'max(label_replace(max_over_time(({TOMCAT_SAT_PODS} or on() (0 * max(up{{{JOB}}})))[300s:15s]), "w", "rec", "", "") '
                             f'or label_replace({TOMCAT_NOW_PODS}, "w", "now", "", ""))'),  # + 범위 끝 그 자리(1초 수집 Pod 의 마지막 15초 점 뒤 몰림 — F2 칸과 같다)
            "pods": sql_input(lst(f"count(up{{{JOB}}})")),
            "ready": sql_input(lst(API_READY)), "kmax": sql_input(lst(HPA_MAX)), "atmin": sql_input(f"ceil({at_max_minutes(R)})"),
            "hik": sql_input(lst(f"max(hikaricp_connections_pending{{{JOB}}})"))}, [
            ("CPU 스로틀", val("thr"), f"@ >= {THROTTLE_DANGER}", pct_sql("@"), RATIO_IDLE),
            ("Tomcat 순간 포화", val("tom"), "@ >= 1", f"CONCAT(FORMAT(@, 0), ' / ', COALESCE(FORMAT({val('pods')}, 0), '–'), ' Pod')"),
            ("Pod 최대 도달", val("ready"), f"@ >= {val('kmax')}", pod_text),
            ("Hikari 대기", val("hik"), "@ > 0", num("@"))],
         f"CPU 스로틀(가장 높은 Pod, 1m) ≥ {pct(THROTTLE_DANGER)}(PoC R3) · Tomcat 순간 포화 Pod ≥ 1(최근 5분 — 바쁜 스레드 = 최대 설정인 수집 점, "
         "1초 수집이면 1~2초 몰림까지 · 풀이 최대 아래였다가 최대에 닿음. 풀을 처음부터 최대로 채워 두는 앱은 풀만으로는 걸리지 않는다. 값 = 그런 Pod / 전체) · "
         "Ready Pod ≥ KEDA 최대(Console 'Pod 최대', 닿아 있던 분) · Hikari 대기(가장 높은 Pod) > 0 — "
         "F2 앱 Pod 칸과 같은 기준. 기동 중 Pod(생성 3분 안 처음 Ready 전, 스로틀은 Ready 뒤 1분까지)는 뺀다"),
        ("확장 막힘", {
            "pend": sql_input(lst(API_PENDING)), "pend5": sql_input(pend5),
            "keda": sql_input(f"sum(increase({KEDA_ERRORS}[$__range]))"),
            "req": sql_input(lst(APP_POOL_REQ)), "nodes": sql_input(lst(creating_nodes())),
            "slow": sql_input(lst(creating_nodes(NODE_SLOW)))}, [
            ("Pending Pod", val("pend"), f"{val('pend5')} = 1", num("@")),
            ("KEDA 스케일러 오류", val("keda"), "@ >= 1", num("@")),
            ("app 풀 CPU Requests", val("req"), f"@ >= {APP_POOL_REQ_WARN}", pct_sql("@"), RATIO_IDLE),
            ("노드 생성 중", val("nodes"), f"{val('slow')} >= 1", num("@"))],
         "api Pending Pod 가 5분 내내 있음(Console) · KEDA 스케일러 오류 범위 합 ≥ 1(10-29 이후 이벤트만 수집 — 전에는 '–') · app 풀 CPU "
         f"Requests ÷ 할당 가능(클러스터 전체) ≥ {pct(APP_POOL_REQ_WARN)}(F2 자원 한계 주의) · 생긴 지 {NODE_SLOW // 60}분 넘었는데 Ready 가 아닌 app 노드(보통 "
         "21~46초에 Ready). 값 = 지금(Pending · 노드 = 지금 수, 오류 = 범위 합)"),
        ("ALB · 앞단", {
            "end": sql_input("vector(time())"),
            "t5": cw_expr(f"SUM({tg_search('HTTPCode_Target_5XX_Count', 'Sum')})", "대상 5xx", **cw60),
            "e5": cw("AWS/ApplicationELB", "HTTPCode_ELB_5XX_Count", TG, "Sum", "ELB 5xx", **cw60),
            **hosts(hide=True),
            "cf5": cw("AWS/CloudFront", "5xxErrorRate", CF, "Average", "CloudFront 5xx", ds=CW_USE1, **cw60),
            "cfreq": cw("AWS/CloudFront", "Requests", CF, "Sum", "CloudFront 요청", ds=CW_USE1, **cw60)}, [
            ("대상 5xx /분", f"COALESCE({recent('t5')}, 0)", "@ >= 1", num("@")),
            ("ELB 5xx", f"COALESCE({recent('e5')}, 0)", "@ >= 1", num("@")),
            ("unhealthy 대상", last("unh"), "@ >= 1", unhealthy_text, "'0 / 0'"),
            ("CloudFront 5xx (공용)", f"COALESCE({cf_now}, 0)", f"@ >= {ERR_WARN_PCT:g}",
             f"CONCAT({pct_or_dash(cf_now)}, ' · ', CAST({cf_5xx_count('{cf5}', '{cfreq}', RECENT_CW)} AS SIGNED), '건')", SHARED_IDLE)],
         "CloudWatch 1분 — 값 = 범위 끝 6분 안 최대(1~3분 늦게 들어온다). 대상 5xx(앱이 낸 것, 이 테넌트 발급 대상 그룹) ≥ 1/분 · ELB 5xx"
         "(ALB 가 직접 — 대상 없음 · 시간 초과, ALB 전체) ≥ 1 · unhealthy 대상 ≥ 1(값 = unhealthy / 전체, 범위 안 마지막 점 — 대상 그룹 "
         "지표는 이벤트가 끝나면 끊겨 ALB 줄 오른쪽 칸과 같은 값) · CloudFront 5xx 비율(배포 하나 · "
         f"모든 테넌트) ≥ {pct(ERR_WARN)} — F2 ALB · 엣지 칸 주의와 같다. CloudFront 는 분당 요청 {CW_MIN_REQ}건 미만인 분을 뺀다 — 입장 전 "
         "health 요청에 api-gate 가 준 503 한두 건이 50% 로 잡혀서(그런 분만 있으면 '–', 판정은 넘지 않음). 옆 건수 = 최근 6분 5xx 합(모든 분)"),
        ("Valkey", {
            "cpu": sql_input(lst(REDIS_CPU)), "mem": sql_input(lst(REDIS_MEM)),
            "oom": sql_input(f'round(sum(increase(redis_errors_total{{{EV},err=~"OOM.*"}}[$__range]))) '
                             f"or on() (0 * max(last_over_time(redis_up{{{EV}}}[$__range])))"),  # OOM 시리즈는 생길 때만
            "rej": sql_input(f"round(sum(increase(redis_rejected_connections_total{{{EV}}}[$__range])))"),
            "lat": sql_input(lst(nan_free(redis_lat)))}, [
            ("CPU", val("cpu"), f"@ >= {REDIS_CPU_DANGER}", pct_sql("@"), RATIO_IDLE),
            ("메모리", val("mem"), f"@ >= {REDIS_MEM_WARN}", pct_sql("@"), RATIO_IDLE),
            ("OOM", val("oom"), "@ >= 1", num("@")),
            ("거부", val("rej"), "@ >= 1", num("@")),
            ("평균 지연", val("lat"), "", ms_sql("@", 2), RATIO_IDLE)],
         f"CPU(1코어 = 단일 스레드 상한) ≥ {pct(REDIS_CPU_DANGER)} · 메모리 ÷ maxmemory ≥ {pct(REDIS_MEM_WARN)}(Console) · OOM 명령 · 거부된 연결 "
         "범위 합 ≥ 1 — F2 Valkey 칸과 같다. 평균 지연은 숫자만(exporter 에 백분위수가 없고 기준이 정해지지 않았다). exporter(redis-exporter)가 없던 "
         "이벤트(12)는 CPU 만"),
        ("DB (공용)", {
            "end": sql_input("vector(time())"),
            "cpu": cw("AWS/RDS", "CPUUtilization", rds, "Average", "CPU", **cw60),
            "conn": cw("AWS/RDS", "DatabaseConnections", rds, "Maximum", "연결", **cw60),
            "wl": cw("AWS/RDS", "WriteLatency", rds, "Average", "쓰기 지연", **cw60)}, [
            ("RDS CPU", recent("cpu"), f"@ >= {RDS_CPU_WARN}", "CONCAT(FORMAT(@, 0), '%')", SHARED_IDLE),
            ("연결", recent("conn"), f"@ >= {round(RDS_MAX_CONNECTIONS * RDS_CONN_WARN)}", f"CONCAT(FORMAT(@, 0), ' / {RDS_MAX_CONNECTIONS}')", SHARED_IDLE),
            ("쓰기 지연", recent("wl"), "", ms_sql("@"), SHARED_IDLE)],
         f"{RDS}(모든 테넌트 공용), CloudWatch 1분 — 값 = 범위 끝 6분 안 최대. CPU ≥ {RDS_CPU_WARN}%(Console) · 연결 ≥ "
         f"{round(RDS_MAX_CONNECTIONS * RDS_CONN_WARN)}(max_connections {RDS_MAX_CONNECTIONS} 의 {pct(RDS_CONN_WARN)}, F2 RDS 칸 주의). 쓰기 지연은 숫자만"),
        ("앱 오류 · 재시작", {
            "e5": sql_input(lst(nan_free(error_ratio()))),
            "rst": sql_input(f"round(sum(increase({RESTARTS_SEL}[$__range])))"),
            "oom": sql_input(f"sum(max_over_time({OOM_SEL}[$__range])) or on() vector(0)"),
            "rdy": sql_input(f'count(max by (pod) (max_over_time(((sum by (pod) (increase(prober_probe_total{{{NS},{API_POD},'
                             f'probe_type="Readiness",result="failed"}}[1m])) > 0) unless on(pod) {STARTING_RATE})[$__range:15s]))) '
                             "or on() vector(0)")}, [
            ("5xx 비율", val("e5"), f"@ >= {ERR_WARN}", pct_sql("@", 1), RATIO_IDLE),
            ("재시작", val("rst"), "@ >= 1", num("@")),
            ("OOMKilled", val("oom"), "@ >= 1", num("@")),
            ("Readiness 실패", val("rdy"), "@ >= 1", num("@"))],
         f"앱 5xx ÷ 요청(지금, 1m) ≥ {pct(ERR_WARN)}(Console 주의) · api · Valkey 컨테이너 재시작 범위 합 ≥ 1 · OOMKilled 컨테이너 ≥ 1 · "
         "Readiness 실패한 api Pod(kubelet probe, 범위 안) ≥ 1 — 기동 중(생성 3분 안 처음 Ready 전 + Ready 뒤 1분) 실패는 뺀다(웜업 중에는 "
         "readiness 가 DOWN 이라 늘 몇 번 실패한다)"),
    ]


def layer_sql(defs):
    """계층 정의들 → (재료 쿼리 목록, {재료 이름: refId}, SQL FROM 절). FROM 의 표 s 열 = alive · x<k>_<i>(계층 k 항목 i 의 값) ·
    e<k>_<i>(넘음 0/1) · n<k>(넘은 수) · none<k>(값이 모두 없음). 표를 겹친 FROM — SQL 식은 WITH 가 앞 WITH 를 읽지 못한다"""
    inputs = {"alive": prom(ALIVE, instant=True, table=True, hide=True)}  # 범위에 이벤트 앱이 있었다 — 없으면 0행
    renamed = []
    for k, (_, ins, items, _) in enumerate(defs):
        names = {n: n if n == "end" else f"l{k}_{n}" for n in ins}  # 계층마다 재료 이름이 겹친다(cpu 등) — end(범위 끝 시각)만 같이 쓴다

        def own(s, names=names):
            for n, m in names.items():
                s = s.replace(f"{{{n}}}", f"{{{m}}}")
            return s

        inputs.update({names[n]: q for n, q in ins.items()})
        renamed.append([(own(value), own(over)) for _, value, over, *_ in items])
    targets = [dict(q) for q in inputs.values()]  # 패널마다 새 쿼리 — dashboard() 가 refId 를 쿼리에 적는다(판정 칸 · 가장 의심되는 곳이 같은 정의)
    ref = dict(zip(inputs, sql_refs(*targets)))
    xs, es, ss = ["(SELECT COUNT(*) FROM {alive}) AS alive"], [], []
    for k, items in enumerate(renamed):
        for i, (value, over) in enumerate(items, 1):
            x = f"x{k}_{i}"
            xs.append(f"{value} AS {x}")
            es.append(f"CASE WHEN {over.replace('@', x)} THEN 1 ELSE 0 END AS e{k}_{i}" if over else f"0 AS e{k}_{i}")
        ss.append(f"{' + '.join(f'e{k}_{i}' for i in range(1, len(items) + 1))} AS n{k}")
        ss.append(f"CASE WHEN {' AND '.join(f'x{k}_{i} IS NULL' for i in range(1, len(items) + 1))} THEN 1 ELSE 0 END AS none{k}")
    cols = ["alive"] + [f"x{k}_{i}" for k, d in enumerate(defs) for i in range(1, len(d[2]) + 1)]
    from_ = (f"FROM (SELECT {', '.join(cols + [c.split(' AS ')[-1] for c in es])}, {', '.join(ss)} "
             f"FROM (SELECT {', '.join(cols + es)} FROM (SELECT {', '.join(xs)}) v) e) s")
    return targets, ref, from_


def score(k):
    """SQL — 계층 k 의 판정 값(VERDICTS: 넘은 수 0 · 1 · 2 이상 → 0 · 1 · 2)"""
    return f"CASE WHEN n{k} >= 2 THEN 2 ELSE n{k} END"


def verdict(layer):
    name, _, items, desc = layer
    targets, ref, from_ = layer_sql([layer])
    out = [f"CASE WHEN alive = 0 THEN {NO_VERDICT} WHEN none0 = 1 THEN -1 ELSE {score(0)} END AS lv"]
    for i, (_, _, over, text, *idle) in enumerate(items, 1):
        x = f"x0_{i}"
        for n in layer[1]:  # 글자 식 안 재료 이름도 계층 이름으로(layer_sql 과 같다)
            text = text.replace(f"{{{n}}}", f"{{{n if n == 'end' else 'l0_' + n}}}")
        idle = idle[0] if idle else text.replace("@", "0")  # 범위에 이벤트가 없을 때 — 횟수 · 개수는 0
        out.append(f"CASE WHEN alive = 0 THEN {idle} ELSE COALESCE({text.replace('@', x)}, '{TILE_EMPTY}') END AS v{i}")
        mark = f"CASE WHEN e0_{i} = 1 THEN {score(0)} ELSE 0 END" if over else str(NUMBER_ONLY)
        out.append(f"CASE WHEN alive = 0 THEN {NUMBER_ONLY} WHEN {x} IS NULL THEN NULL ELSE {mark} END AS m{i}")  # 이벤트 없음 = 회색 글자
    q = f"SELECT {', '.join(out)} {from_}".format(**ref)
    return verdict_cell(name, f"{name} — 판정 = 아래 기준을 넘은 항목 1개 의심 · 2개 이상 원인, 넘은 값은 판정 색. {desc}. 값은 범위 안 마지막 값"
                        "(관제 — 지금). 범위에 고른 이벤트가 없으면 '판정 없음'(회색 — 횟수 · 개수 0, 지연 · 비율 '요청 없음 –', 공용 '–'), "
                        "이벤트는 있는데 항목이 모두 비면 '수집 없음'", 4, targets + [sql(q)], [n for n, *_ in items])


def nowrap(text):
    """줄이 바뀌지 않는 글자 — 낱말 잇기(U+2060) · 줄바꿈 없는 공백(U+00A0). 한글은 음절 사이에서도 줄이 바뀐다"""
    return "⁠".join(text.replace(" ", " "))


# 가장 의심되는 곳 — 범위에 이벤트가 없을 때 큰 글자 · 부제(SQL 글자, '' = 작은따옴표). 큰 글자(24px)는 칸 폭에 한 줄로 들지 않아 부제(두 줄)에 —
# 뒤 절은 한 덩어리로 묶어 ' · ' 뒤에서 줄이 바뀐다
NO_EVENT = (TILE_EMPTY, ("이 구간에 이벤트 없음 · " + nowrap("위 '이벤트 전체'로 이동")).replace("'", "''"))


def suspect(defs):
    """가장 의심되는 곳 — 계층 판정 값(정상 0 · 의심 1 · 원인 2)이 가장 큰 계층, 같으면 ② 순서가 앞인 계층. 모두 정상이면 '없음'(초록)"""
    targets, ref, from_ = layer_sql(defs)
    ks = range(len(defs))
    judged = [sum(1 for it in d[2] if it[2]) for d in defs]
    top = " ".join(f"WHEN sc{k} = mx THEN '{d[0]}'" for k, d in enumerate(defs))  # 같으면 ② 순서가 앞인 계층
    sub = " ".join(f"WHEN sc{k} = mx THEN CONCAT('기준 {judged[k]}개 중 ', CAST(n{k} AS CHAR), '개 넘음')" for k in ks)
    mx = (f"CASE WHEN {' OR '.join(f'sc{k} = 2' for k in ks)} THEN 2 WHEN {' OR '.join(f'sc{k} = 1' for k in ks)} THEN 1 "
          "ELSE 0 END")  # SQL 식은 GREATEST 를 허용하지 않는다 — 판정 값은 0 · 1 · 2 뿐
    scores = ", ".join(f"{score(k)} AS sc{k}, n{k}" for k in ks)
    q = (f"SELECT CASE WHEN alive = 0 THEN NULL ELSE mx END AS Value, "
         f"CASE WHEN alive = 0 THEN '{NO_EVENT[0]}' WHEN mx = 0 THEN '없음' {top} END AS top, "
         f"CASE WHEN alive = 0 THEN '{NO_EVENT[1]}' WHEN mx = 0 THEN '{len(defs)}계층 모두 정상' {sub} END AS sub "
         f"FROM (SELECT alive, {', '.join(f'sc{k}, n{k}' for k in ks)}, {mx} AS mx FROM (SELECT alive, {scores} {from_}) t) u"
         ).format(**ref)
    return outline_tile("가장 의심되는 곳", "② 계층 판정 칸과 같은 식 — 판정 값(정상 0 · 의심 1 · 원인 2)이 가장 큰 계층, 같으면 ② 순서가 앞인 "
                        "계층. 모두 정상이면 '없음'(초록), 범위에 고른 이벤트가 없으면 '–' · '이 구간에 이벤트 없음'(회색 — 위 링크 '이벤트 전체'로). "
                        "부제 = 그 계층에서 기준을 넘은 항목 수", 4, targets + [sql(q)])


# ---------- ② 계층별 그래프 줄 ----------
def app_saturation():
    # 스로틀은 기동 중 Pod(처음 Ready + 1분까지)를 뺀다 — ② 판정과 같다. Tomcat 은 점 간격 안 최대(15초 점 하나로는 2~3초 몰림을 놓친다)
    thr = (f'rate(container_cpu_cfs_throttled_periods_total{{{NS},{API_POD},container="api"}}[$__rate_interval])',
           f'rate(container_cpu_cfs_periods_total{{{NS},{API_POD},container="api"}}[$__rate_interval])')
    tom = (f"max_over_time(tomcat_threads_busy_threads{{{JOB}}}[$__interval])", f"tomcat_threads_config_max_threads{{{JOB}}}")

    def per_pod(num, den, fn, starting=None):
        r = f"sum by (pod) ({num}) / sum by (pod) ({den})"
        return f"{fn}(({r}) unless on(pod) {starting})" if starting else f"{fn}({r})"

    sat = timeseries(f"CPU 스로틀 · Tomcat 사용률 · 기준 {pct(THROTTLE_DANGER)}", "CPU 스로틀 = limit 때문에 멈춘 주기 비율, Tomcat 사용률 = 바쁜 "
                     f"스레드 ÷ 최대({TOMCAT_THREADS}). 평균(실선)과 가장 높은 Pod(점선). 점선 기준 = 스로틀 {pct(THROTTLE_DANGER)}(PoC R3 포화). "
                     "하나만 튀면 부하 분산, 모두 오르면 Pod 가 모자라다. 스로틀은 기동 중 Pod(생성 3분 안 처음 Ready 전 + Ready 뒤 1분)를 뺀다(② 판정과 "
                     "같다), Tomcat 은 점 간격 안 최대(바쁜 스레드)", 12, [
                         prom(per_pod(*thr, "avg", STARTING_RATE), "스로틀 평균", interval="15s"),
                         prom(per_pod(*thr, "max", STARTING_RATE), "스로틀 · 가장 높은 Pod", interval="15s"),
                         prom(per_pod(*tom, "avg"), "Tomcat 평균", interval="15s"), prom(per_pod(*tom, "max"), "Tomcat · 가장 높은 Pod", interval="15s")],
                     unit="percentunit", thresholds=steps(GREEN, (THROTTLE_DANGER, RED)), threshold_lines=True, minmax=(0, None),
                     no_value=EMPTY, overrides=[
                         series("스로틀 평균", RED, fill=10), series("스로틀 · 가장 높은 Pod", RED, dashed=True, fill=0),
                         series("Tomcat 평균", YELLOW, fill=0), series("Tomcat · 가장 높은 Pod", YELLOW, dashed=True, fill=0)])
    pods = timeseries("Ready Pod · KEDA 목표 · KEDA 최대", "KEDA 목표가 KEDA 최대(빨간 점선)를 넘어 계속 오르면 더 늘리고 싶은데 막힌 것 — "
                      "Ready Pod 가 최대에 붙어 있으면 ② 확장 막힘 · 앱 Pod 포화를 같이 본다", 12, [
                          prom(or0(HPA_DESIRED), "KEDA 목표"), prom(or0(API_READY), "Ready Pod"), prom(or0(HPA_MAX), "KEDA 최대")],
                      count=True, step=True, no_value=EMPTY, overrides=[
                          ref_line("KEDA 목표"), series("Ready Pod", GREEN, fill=20), ref_line("KEDA 최대", RED)])
    return row("앱 Pod 포화", [line(8, sat, pods)])


def scale_blocked():
    req = timeseries(f"app 풀 CPU Requests · Pending Pod · 기준 {pct(APP_POOL_REQ_WARN)}", "app 풀 CPU Requests = Running Pod 요청 ÷ 할당 "
                     "가능(클러스터 전체, 이 이벤트가 있을 때만) — 차면 다음 Pod 는 새 노드를 기다린다. 점선 = 주의 "
                     f"{pct(APP_POOL_REQ_WARN)} · 위험 {pct(APP_POOL_REQ_DANGER)}(F2 자원 한계와 같다). Pending Pod = 이 이벤트 api Pod(오른쪽 축). "
                     "Requests 가 오르는데 Pending 이 오래 남으면 노드가 늦다", 12, [
                         prom(in_event(APP_POOL_REQ), "app 풀 CPU Requests"), prom(f"{API_PENDING} or on() {present()} or on() {OUT}", "Pending Pod")],
                     unit="percentunit", minmax=(0, None), no_value=EMPTY, overrides=[
                         series("app 풀 CPU Requests", PURPLE, fill=20, thresholds=APP_POOL_REQ_STEPS, threshold_lines=True),
                         series("Pending Pod", ORANGE, fill=0, right=True, unit="none", count=True)])

    def claims(metric):
        return prom(or0(in_event(f'round(sum(increase(karpenter_{metric}_total{{nodepool="app"}}[$__range])))')), instant=True)

    nodeclaim = bar_buckets("NodeClaim 생성 · 종료 · 정리", "범위 안 app 풀 NodeClaim 수(클러스터 전체, 이 이벤트가 있을 때만) — 생성 = Karpenter 가 "
                            "띄운 노드, 종료 = 끝난 노드, 정리(disrupted) = 비어서 · 덜 써서 정리한 노드. Pod 최대를 늘리면 Requests 가 더 올라 노드가 더 "
                            "필요해진다. Karpenter 지표 수집(10-29) 전 이벤트는 비어 있다. 범위에 고른 이벤트가 없으면 0", 12, [
                                {**claims("nodeclaims_created"), "legendFormat": "생성"},
                                {**claims("nodeclaims_terminated"), "legendFormat": "종료"},
                                {**claims("nodeclaims_disrupted"), "legendFormat": "정리"}],
                            {"생성": PURPLE, "종료": GRAY, "정리": ORANGE}, empty=EMPTY)
    return row("확장 막힘", [line(8, req, nodeclaim)])


def alb_front():
    t5 = cw_expr(f"SUM({tg_search('HTTPCode_Target_5XX_Count', 'Sum')})", "대상 5xx/분", period="60", hide=True)
    e5 = cw("AWS/ApplicationELB", "HTTPCode_ELB_5XX_Count", {"LoadBalancer": ISSUANCE_ALB}, "Sum", "ELB 5xx/분", period="60", hide=True)
    five = timeseries("대상 5xx · ELB 5xx", "/분, CloudWatch 1분. 대상 5xx = 앱이 낸 5xx(이 테넌트 발급 대상 그룹 — 이름에 이벤트 id 가 없어 테넌트 "
                      "토큰 + 시간 범위, 같은 테넌트 이벤트가 겹치면 섞임) → 원인은 앱 쪽(앱 Pod 포화 · 앱 오류 줄). ELB 5xx = ALB 가 직접 만든 것"
                      "(대상 없음 · 시간 초과, ALB 전체) → Pod 가 Ready 에서 빠졌거나 응답이 늦다. 이벤트 중 둘 다 없는 분은 회색 0 선(CloudWatch 는 0 인 "
                      f"분에 점을 주지 않는다) — 범위 끝 {CW_LAG // 60}분은 아직 안 들어왔을 수 있어 긋지 않는다. 범위에 고른 이벤트가 없으면 범위 전체에 0 선", 12,
                      cw_zero_line([("대상 5xx/분", t5), ("ELB 5xx/분", e5)], "5xx 없음", ["대상 5xx/분", "ELB 5xx/분"], f"{present()} or on() {OUT}",
                                   done=True),
                      count=True, no_value=EMPTY, transformations=drop_empty_series(), overrides=[
                          series("대상 5xx/분", ORANGE, fill=30), series("ELB 5xx/분", RED, fill=0), series("5xx 없음", GRAY, fill=0)])

    shade_ok, shade_bad = steps(TILE_SHADE[RED], (1, TILE_SHADE[GREEN])), steps(TILE_SHADE[GREEN], (1, TILE_SHADE[RED]))  # 흰 글자 칸 배경
    empty_bg = {"type": "special", "options": {"match": "null+nan", "result": {"text": TILE_EMPTY, "color": EMPTY_BG, "index": 0}}}  # 요약 칸과 같은 빈 칸
    inputs = [*hosts(hide=True).values(), prom(ALIVE, instant=True, table=True, hide=True)]  # 재료(숨김) — 범위에 이벤트 앱이 없으면 ALIVE 0행
    *hs, alive = sql_refs(*inputs)
    last_points = ", ".join(f"CASE WHEN (SELECT COUNT(*) FROM {alive}) = 0 THEN {IDLE_CELL} ELSE (SELECT __value__ FROM {r} WHERE "
                            f"__value__ IS NOT NULL AND {cw_done('time')} ORDER BY time DESC LIMIT 1) END AS `{q['label']}`" for r, q in zip(hs, inputs))
    cells = stat("", "이 테넌트 발급 대상 그룹의 정상 · unhealthy 대상 수(CloudWatch 1분, 범위 안 마지막 값 — ② ALB 판정 칸과 같은 쿼리 · 같은 값). "
                 "정상 0 이면 빨강, unhealthy 1 이상이면 빨강 — Pod readiness gate 로 정상 대상 ≈ Ready Pod. unhealthy 는 readiness 실패 · "
                 "기동 중에 늘어난다. 범위에 고른 이벤트가 없으면 0(회색)", 12, inputs + [sql(f"SELECT {last_points}")],
                 thresholds=shade_ok, no_value=TILE_EMPTY, color_mode="background_solid",
                 mappings=[empty_bg] + value_map((IDLE_CELL, "0", EMPTY_BG)),
                 overrides=[by_name("unhealthy 대상", ("thresholds", shade_bad))], transparent=True, text_size=(12, TILE_TEXT[1]))
    return row("ALB · 앞단", [line(8, five, cells)])


def redis_layer():
    cpu = f'sum(rate(container_cpu_usage_seconds_total{{{NS},{REDIS_POD},container="redis"}}[$__rate_interval]))'
    usage = timeseries("Valkey CPU · 메모리", f"CPU = Valkey 컨테이너 CPU(1코어 = 100%, 단일 스레드 상한 — 점선 {pct(REDIS_CPU_DANGER)}), 메모리 = "
                       f"used_memory ÷ maxmemory(noeviction — 차면 쓰기 오류, 점선 {pct(REDIS_MEM_WARN)} Console). exporter(redis-exporter)가 없던 이벤트(12)는 "
                       "CPU 만", 12, [prom(cpu, f"CPU · 기준 {pct(REDIS_CPU_DANGER)}"), prom(REDIS_MEM, f"메모리 · 기준 {pct(REDIS_MEM_WARN)}")],
                       unit="percentunit", minmax=(0, None), no_value=EMPTY, overrides=[
                           series(f"CPU · 기준 {pct(REDIS_CPU_DANGER)}", RED, fill=20, thresholds=steps(GREEN, (REDIS_CPU_DANGER, RED)),
                                  threshold_lines=True),
                           series(f"메모리 · 기준 {pct(REDIS_MEM_WARN)}", "#73BFB8", fill=0, thresholds=steps(GREEN, (REDIS_MEM_WARN, YELLOW)),
                                  threshold_lines=True)])
    ops = timeseries("Valkey 명령 · 평균 지연", "처리한 명령/s(왼쪽)와 명령당 평균 처리 시간(오른쪽 축, duration ÷ count — exporter 는 백분위수가 없다)",
                     12, [prom(or0(f"sum(rate(redis_commands_processed_total{{{EV}}}[$__rate_interval]))"), "명령/s"),
                          prom(f"sum(rate(redis_commands_duration_seconds_total{{{EV}}}[$__rate_interval])) / "
                               f"sum(rate(redis_commands_total{{{EV}}}[$__rate_interval]))", "평균 지연")],
                     unit="ops", minmax=(0, None), no_value=EMPTY, overrides=[
                         series("명령/s", BLUE, fill=30), series("평균 지연", ORANGE, fill=0, right=True, unit="s")])
    errors = strip("범위 안 OOM 명령(메모리 부족으로 거절된 쓰기) · 거부된 연결 합 — 1 이상이면 빨강. err=ERR 는 exporter 자체 명령 오류라 뺐다. 범위에 고른 "
                   "이벤트가 없으면 회색 0", 12, [
                       prom(or_idle(f'round(sum(increase(redis_errors_total{{{EV},err=~"OOM.*"}}[$__range]))) '
                                    f"or on() (0 * max(last_over_time(redis_up{{{EV}}}[$__range])))"), "OOM", instant=True),  # OOM 시리즈는 생길 때만
                       prom(or_idle(f"round(sum(increase(redis_rejected_connections_total{{{EV}}}[$__range])))"), "거부", instant=True)],
                   thresholds=ANY_RED, empty=EMPTY, mappings=value_map((IDLE_CELL, "0", EMPTY_TEXT)))  # 범위에 이벤트가 없으면 회색 0
    return row("Valkey", [line(8, usage, stack(12, (6, ops), (2, errors)))], collapsed=True)


def db_layer():
    rds = {"DBInstanceIdentifier": RDS}
    load = timeseries(f"RDS CPU · 연결 (공용) · 기준 {RDS_CPU_WARN}%", f"{RDS} CPU 사용률(왼쪽 축 %, 점선 = Console 주의 {RDS_CPU_WARN}%)과 연결 수"
                      f"(오른쪽 축, max_connections {RDS_MAX_CONNECTIONS}) — 발급 INSERT 가 몰리는 시각에 같이 본다. 공용 DB(모든 테넌트). CloudWatch "
                      "서울 1분(범위 끝까지 끝난 분만)", 12, done_series([("CPU", cw("AWS/RDS", "CPUUtilization", rds, "Average", "CPU", period="60", hide=True)),
                                                                ("연결", cw("AWS/RDS", "DatabaseConnections", rds, "Maximum", "연결", period="60",
                                                                            hide=True))]),
                      no_value=EMPTY, transformations=drop_empty_series(), overrides=[
                          series("CPU", GREEN, unit="percent", minmax=(0, None), thresholds=steps(GREEN, (RDS_CPU_WARN, YELLOW)),  # 연결(보라)과 나눔
                                 threshold_lines=True),
                          series("연결", PURPLE, right=True, unit="none", decimals=0, minmax=(0, None))])
    write = timeseries("RDS 쓰기 지연 (공용)", "쓰기 한 번의 평균 디스크 지연(CloudWatch WriteLatency, 1분) — 발급 INSERT 경로. 기준은 아직 없다"
                       "(숫자만). 공용 DB, 범위 끝까지 끝난 분만", 12,
                       done_series([("쓰기 지연", cw("AWS/RDS", "WriteLatency", rds, "Average", "쓰기 지연", period="60", hide=True))]),
                       unit="s", minmax=(0, None), no_value=EMPTY, transformations=drop_empty_series(),
                       overrides=[series("쓰기 지연", ORANGE, fill=20)])
    return row("DB (공용)", [line(8, load, write)], collapsed=True)


def app_errors():
    def by_api(cls):
        sel = f'{EV},uri!~"{EXCL}",status=~"{cls[0]}.."'
        return prom(api_name(f"sum by (uri) (rate(http_server_requests_seconds_count{{{sel}}}[$__rate_interval]))"), f"{{{{api}}}} {cls}")

    errs = f'http_server_requests_seconds_count{{{EV},uri!~"{EXCL}",status=~"4..|5.."}}'
    none = (f'(label_replace({present()}, "api", "4xx · 5xx 없음", "", "") unless on() sum(rate({errs}[$__rate_interval]))) '
            f'or on() label_replace({OUT}, "api", "4xx · 5xx 없음", "", "")')  # 범위에 고른 이벤트가 없어도 0 선
    codes = timeseries("API별 5xx · 4xx", "API(uri)별 5xx · 4xx 응답/s(health · actuator 제외). 5xx = 앱 오류, 4xx = 401 · 403(세션 · 토큰) · "
                       "409(시작 전 · 종료 · 이미 발급) 같은 정상 거절이 대부분 — 갑자기 늘면 세션 저장소(Valkey)를 본다. 한 건도 없으면(범위에 이벤트가 없어도) "
                       "회색 0 선", 12, [
                           by_api("5xx"), by_api("4xx"), prom(none, "{{api}}")],
                       unit="reqps", minmax=(0, None), no_value=EMPTY, overrides=[series("4xx · 5xx 없음", GRAY, fill=0)])
    restarts = timeseries("재시작 · OOMKilled · Readiness 실패", "1분마다 — api · Valkey 컨테이너 재시작 수, 마지막 종료 이유가 OOMKilled 인 컨테이너 수, "
                          "Readiness probe 가 실패한 횟수(kubelet, api Pod). Readiness 가 실패하면 ALB 대상에서 빠져 ELB 5xx 가 날 수 있다. "
                          "Readiness 실패는 기동 중(생성 3분 안 처음 Ready 전 + Ready 뒤 1분 — 웜업 중에는 readiness 가 DOWN 이라 늘 몇 번 실패한다) "
                          "Pod 를 뺀다", 12, [
                              prom(f"round(sum(increase({RESTARTS_SEL}[$__interval]))) or on() {present()} or on() {OUT}", "재시작", interval="1m"),
                              prom(f"sum({OOM_SEL}) or on() {present()} or on() {OUT}", "OOMKilled", interval="1m"),
                              prom(f'round(sum(sum by (pod) (increase(prober_probe_total{{{NS},{API_POD},probe_type="Readiness",result="failed"}}'
                                   f"[$__interval])) unless on(pod) {STARTING_RATE})) or on() {present()} or on() {OUT}", "Readiness 실패",
                                   interval="1m")],
                          count=True, no_value=EMPTY, overrides=[series("재시작", YELLOW), series("OOMKilled", RED),
                                                                 series("Readiness 실패", BLUE)])  # 재시작 주의 · OOM 위험 · Readiness 정보(수정 1)
    return row("앱 오류 · 재시작", [line(8, codes, restarts)], collapsed=True)


def build():
    defs = layers()
    return dashboard(
        UID, "Tetra / 이벤트 장애 대응", ABOUT, [
            row("① 증상", [line(4, *symptoms(), suspect(defs)), line(5, alerts_now(), collect())]),
            row("② 계층별", [line(5, *[verdict(d) for d in defs])]),
            app_saturation(), scale_blocked(), alb_front(), redis_layer(), db_layer(), app_errors()],
        links=[link("tetra-event-infra", "Tetra / 이벤트 인프라", "var-tenant=${tenant}&var-event=${event}"),
               link("tetra-event-graph", "Tetra / 이벤트 그래프 상세", "var-tenant=${tenant}&var-event=${event}"),
               link(UID, "이벤트 전체", "var-tenant=${tenant}&var-event=${event}&from=${ev_from}&to=${ev_to}", keep_time=False,
                    tooltip="이 이벤트 데이터 구간(앞뒤 5분, 진행 중이면 지금까지)으로"),
               link(UID, "장애 구간", "var-tenant=${tenant}&var-event=${event}&from=${inc_from}&to=${inc_to}", keep_time=False,
                    tooltip="앱 5xx ≥ 2% 또는 발급 p95 ≥ 2초인 첫 시각 ~ 마지막 시각(앞뒤 5분), 없으면 이벤트 전체")],
        tags=["tetra", "event"], time_from="now-15m", refresh="10s", variables=INFRA_VARIABLES,
        quick_ranges=[("최근 15분", "now-15m"), ("최근 30분", "now-30m"), ("최근 1시간", "now-1h")])
