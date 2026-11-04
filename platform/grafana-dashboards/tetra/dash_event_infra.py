# Tetra / 이벤트 인프라 — 이벤트 하나를 받치는 인프라가 버티는지(관제)와 언제 무엇이 바뀌었는지(이력)를 본다 (인프라 운영팀). 시안 FinalOps
# 서비스 숫자(재고 · 발급 결과 · 분당 발급 · 입장 거절 사유)는 넣지 않는다 — Console OPS-05. 요청량 · 접속 중은 부하를 설명하는 값이라 넣는다
# 시간: 관제 = 최근 30분 · 10초 갱신, 이력 = 위 링크 '이벤트 전체' · '장애 구간'(숨은 변수가 Prometheus 로 계산한 ms). 변수 테넌트 → 이벤트(F1 과 같다)
# 주소에 from · to 없이 열거나 이벤트를 바꾸면 트래픽 라이브 패널(htmlgraphics/event_range.js)이 범위를 '이벤트 전체'로 옮긴다
# CloudFront · api-gate · RDS 는 공용 구간 — 이벤트별 숫자가 없어 '공용 · 전체'. CloudWatch 칸은 SQL 서버 식으로 판정(이벤트 밖은 '–')
# 칸 값은 범위 안 가장 나쁜 값(최대). 기준은 Console TrafficRules · F1 상수(event_common). Loki 가 필요한 것(k8s 이벤트 로그 · 주석)은 Loki 뒤에
from dash_platform import ADDONS_OK, NODE_CPU, RUNNING, SYSTEM_READY
from event_common import (ALIVE, API_GATE, API_PENDING, API_POD, API_READY, APP_NODES, APP_PODS, APP_POOL_REQ_DANGER,
                          APP_POOL_REQ_STEPS, CF, CLAIM_P95, CLEANUP, CW_MIN_REQ, EMPTY, ERR_DANGER, ERR_DANGER_PCT, ERR_WARN, ERR_WARN_PCT, EV,
                          EXCL, HPA_DESIRED, HPA_MAX, ISSUANCE_ALB, JOB, KEDA_ERRORS, NS, OOM_SEL,
                          P95_DANGER, P95_WARN, RDS, RDS_CONN_DANGER, RDS_CONN_WARN, RDS_CPU_WARN, RDS_MAX_CONNECTIONS, REDIS_CPU_DANGER,
                          REDIS_DOWN_1M, REDIS_MEM, REDIS_MEM_WARN, REDIS_POD, REDIS_UP, REQ, RESTARTS_SEL, SESSIONS, SPAN, THROTTLE, THROTTLE_DANGER,
                          TOMCAT_THREADS, VARIABLES, api_name, busy_max, cf_5xx_count, claim_heatmap, error_ratio, first_seen, in_event,
                          last_seen, pct_or_dash, pods, present, quantile, redis_errors, rps, short_pod, startup_dist, startup_scaled, tg_search)
from grafana import (ANY_RED, BLUE, CW_USE1, GREEN, HEAT_BLUE, ORANGE, PURPLE, RED, TILE_EMPTY, TRANSPARENT, YELLOW, bar_lcd, by_name, cw,
                     cw_expr, dashboard, gray_empty, html_graphics, line, link, marked_cell, nan_free, of_max, polystat,
                     prom, query_var, ref_at, ref_line, row, series, sql, sql_refs, stack, status_tile, steps, strip, table,
                     text_labels, timeline, timeseries, value_map, worst)

UID = "tetra-event-infra"
ABOUT = ("보는 사람 = 인프라 운영팀. 서비스 운영팀은 Console OPS-05(입장 · 재고 · 발급 결과 · 진행 단계)를 본다. 여기는 이벤트 하나를 받치는 "
         "인프라가 버티는지(관제)와, 문제가 생겼을 때 언제 무엇이 바뀌었는지(이력)를 본다. 발급 결과 · 재고 · 분당 발급처럼 서비스 숫자는 "
         "넣지 않고, 부하를 설명하는 값(요청량 · 접속 중)만 둔다. 시간 범위: 주소에 범위 없이 열거나 이벤트를 바꾸면 그 이벤트 '이벤트 전체'(트래픽 "
         "라이브 패널이 옮긴다 — 주소의 범위 · 직접 바꾼 범위는 그대로), 관제 = 최근 30분 · 10초 갱신, 이력 = 위 링크 '이벤트 전체' · '장애 구간'")
R = "[$__range:15s]"  # 범위 전체를 15초마다(앱 수집 간격) — instant 쿼리의 범위 최대 · 마지막 값


def pk(x):
    """범위 안 최대(instant 쿼리)"""
    return f"max_over_time(({x}){R})"


def lst(x):
    """범위 안 마지막 값(instant 쿼리) — 이벤트가 끝났어도 마지막 값"""
    return f"last_over_time(({x}){R})"


NONE = -1  # SQL 재료 Prometheus 쿼리의 '값 없음' 줄 — 0행이면 __value__ 열이 없어 SQL 이 실패한다. SQL 은 NULLIF 로 지운다


def sql_input(expr, label=""):
    """SQL 식의 재료 Prometheus instant 표(숨김) — 결과가 없으면 값 NONE 한 줄(label 이 있으면 그 라벨 = '–')"""
    none = f'label_replace(vector({NONE}), "{label}", "–", "", "")' if label else f"vector({NONE})"
    return prom(f"({expr}) or on() {none}", instant=True, table=True, hide=True)


def or_dash(x):
    """값이 없으면 -1 — text_labels(dash=…) 가 '–' 로 바꾼다(다른 글자는 그대로 나오게)"""
    return f"({x} or on() vector(-1))"


# ---------- 변수 — 테넌트 → 이벤트(F1 과 같다) + 숨은 변수(이벤트 · 장애 구간 ms, 위 링크의 from · to) ----------
SEL = 'tenant_id="$tenant",event_id="$event"'
BAD = f"(({error_ratio()}) >= {ERR_DANGER}) or (({CLAIM_P95}) >= {P95_DANGER})"  # 장애 = Console '위험'(5xx ≥ 2% · 발급 p95 ≥ 2초)


def ms_label(expr):
    """값 하나(초) → 라벨 ms = 그 값 × 1000(정수) — 숨은 변수가 정규식으로 읽는다"""
    return text_labels("vector(1)", [("ms", f"round(({expr}) * 1000)")], [], keep=("ms",))


def ms_var(name, label, expr, description):
    """숨은 변수 — 값 = 라벨 ms(정수 ms 또는 'now')"""
    return query_var(name, label, f"query_result({expr})", regex='/ms="(?<value>[0-9]+|now)"/', hide=True, description=description)


# 진행 중 = 이 이벤트 마지막 데이터가 지금에서 LIVE_FOR 안 — 끝 = now(링크 · 기본 범위가 계속 따라간다), 끝났으면 마지막 데이터 + 5분
# 지금 = Prometheus 가 받은 가장 새 샘플 시각(prometheus_tsdb_head_max_time) — 숨은 변수는 범위 끝에서 계산되므로 time() 을 쓰면 지난 범위
# (장애 구간 등)를 보다가 누른 '이벤트 전체'가 끝난 이벤트도 진행 중으로 본다. 앞뒤 14일 창이라 범위 끝이 지나간 날이어도 지금 값
LIVE_FOR = 120  # 초 — 이벤트 목록 '진행 중'(event_common.LIVE 2m)과 같다
NEWEST = f"max(last_over_time(prometheus_tsdb_head_max_time{SPAN})) / 1000"
EV_LAST = last_seen(SEL)
EV_LIVE = f"((scalar({NEWEST}) - {EV_LAST}) < {LIVE_FOR})"  # 진행 중이면 한 줄(라벨 tenant_id · event_id)
NOW_MS = 'label_replace(vector(1), "ms", "now", "", "")'
EV_FROM = ms_label(f"{first_seen(SEL)} - 300")
EV_TO = f"({ms_label(f'{EV_LAST} + 300')} unless on() {EV_LIVE}) or on() ({NOW_MS} and on() {EV_LIVE})"
EV_RANGE = [f"round(({first_seen(SEL)} - 300) * 1000)",
            f"(round(({EV_LAST} + 300) * 1000) unless {EV_LIVE}) or ({EV_LAST} * 0 - 1 and {EV_LIVE})"]  # 같은 계산(진행 중 끝 = −1),
# 라벨 event_id 그대로 — 트래픽 라이브 패널의 기본 범위 스크립트(htmlgraphics/event_range.js)가 읽는다(변수는 이벤트를 바꾼 직후 앞 이벤트 값일 수 있다)
TIME_FROM = "now-30m"  # 대시보드 기본 범위(관제) — 스크립트가 안 돌 때 그대로. 스크립트는 '범위 = 이 값'이면 주소에 from · to 없이 연 것으로 본다
INC_FROM = ms_label(f"min_over_time((timestamp({BAD}))[28d:1m] offset -14d) - 300")
INC_TO = ms_label(f"max_over_time((timestamp({BAD}))[28d:1m] offset -14d) + 300")
INFRA_VARIABLES = [v for v in VARIABLES if v["name"] != "api"] + [
    ms_var("ev_from", "이벤트 시작(ms)", EV_FROM, "이벤트 데이터 구간 시작 − 5분 — 위 링크 '이벤트 전체'"),
    ms_var("ev_to", "이벤트 끝(ms)", EV_TO, f"이벤트 데이터 구간 끝 + 5분 — 진행 중(마지막 데이터가 지금에서 {LIVE_FOR // 60}분 안)이면 now"),
    ms_var("inc_from", "장애 시작(ms)", f"{INC_FROM} or on() {EV_FROM}",
           "앱 5xx ≥ 2% 또는 발급 p95 ≥ 2초(1분 창)인 첫 시각 − 5분 — 없으면 이벤트 시작. 위 링크 '장애 구간'"),
    ms_var("inc_to", "장애 끝(ms)", f"{INC_TO} or on() {EV_TO}", "그 마지막 시각 + 5분 — 없으면 이벤트 끝"),
]


# ---------- ① 요청 흐름 · 계층 상태 (관제) ----------
LIVE_KEYS = ["sessions", "rps", "p95", "err", "ready", "hpa_max", "hpa_desired", "pod_rps", "pod_ready", "pod_cpu", "redis_cpu",
             "redis_ops", "cf_req", "gate", "rds_conn", "rds_cpu"]  # 트래픽 라이브 쿼리 순서 = codeData.keys(refId → 이름)
REDIS_CPU = f'sum(rate(container_cpu_usage_seconds_total{{{NS},{REDIS_POD},container="redis"}}[1m]))'  # 코어(1 = 단일 스레드 상한)
POD_READY = f'sum by (pod) (kube_pod_status_ready{{{NS},condition="true"}} * on(namespace,pod) group_left() {pods("api")})'
POD_CPU = (f'sum by (pod) (rate(container_cpu_usage_seconds_total{{{NS},{API_POD},container="api"}}[1m])) / sum by (pod) '
           f'(kube_pod_container_resource_requests{{{NS},{API_POD},container="api",resource="cpu"}})')
BUSY = 0.8  # Pod 테두리 노랑 · 벌집 노랑 — CPU ÷ requests 80% 이상(시안 범례)
STARTUP_WARN = 90  # 초 — 확장 Pod 기동(생성 → Ready) 주의(테스트 15 뒤 다시 본다)


def live_flow():
    targets = [
        prom(SESSIONS, "접속 중", interval="15s"), prom(rps(), "요청량", interval="15s"), prom(CLAIM_P95, "발급 p95", interval="15s"),
        prom(error_ratio(), "5xx 비율", interval="15s"), prom(API_READY, "Ready Pod", interval="15s"),
        prom(HPA_MAX, "KEDA 최대", interval="15s"), prom(HPA_DESIRED, "KEDA 목표", interval="15s"),
        prom(short_pod(f"sum by (pod) (rate({REQ}[1m]))"), "{{p}}", interval="15s"),
        prom(short_pod(POD_READY), "{{p}}", interval="15s"), prom(short_pod(POD_CPU), "{{p}}", interval="15s"),
        prom(REDIS_CPU, "Redis CPU", interval="15s"), prom(f"sum(rate(redis_commands_processed_total{{{EV}}}[1m]))", "Redis 명령/s", interval="15s"),
        cw("AWS/CloudFront", "Requests", CF, "Sum", "CloudFront 요청/분", period="60", ds=CW_USE1),
        cw("AWS/CloudFront", "FunctionInvocations", API_GATE, "Sum", "Function 실행/분", period="60", ds=CW_USE1),
        cw("AWS/RDS", "DatabaseConnections", {"DBInstanceIdentifier": RDS}, "Maximum", "RDS 연결", period="60"),
        cw("AWS/RDS", "CPUUtilization", {"DBInstanceIdentifier": RDS}, "Average", "RDS CPU", period="60")]
    keys = dict(zip(sql_refs(*targets), LIVE_KEYS))
    targets += [prom(e, instant=True) for e in EV_RANGE]  # 그림은 쓰지 않는다(keys 밖) — 기본 범위 스크립트만
    from_ref, to_ref = sql_refs(*targets)[-2:]
    code = {"keys": keys, "empty": EMPTY, "p95_warn": P95_WARN, "p95_danger": P95_DANGER,
            "err_warn": ERR_WARN, "err_danger": ERR_DANGER, "busy": BUSY, "rds_max": RDS_MAX_CONNECTIONS, "max_pods": 12,
            "range": {"from": TIME_FROM, "to": "now", "from_ref": from_ref, "to_ref": to_ref}}
    return html_graphics("트래픽 라이브 · 이벤트 $event", "요청이 흐르는 길: 사용자(접속 중) → CloudFront · api-gate(공용 구간 — 이벤트별 지표가 "
                         "없어 모든 테넌트 합, CloudWatch 1분) → 대상 그룹(이 이벤트가 받은 요청 · 5xx 비율, 앱 지표) → Pod(Ready 수만큼, 막대 = "
                         "Pod별 요청량, 테두리 초록 정상 · 노랑 CPU ≥ 80% · 점선 기동 중) → Redis(CPU · 명령/s) · RDS(공용, 연결 · CPU). 범위 끝이 "
                         "지금이면 움직이는 점과 지금 값, 지난 범위면 멈춘 그림과 범위 최대(괄호 = 그 시각, 한국). 상태 = 위험(5xx ≥ 2% · p95 ≥ "
                         "2초) · 주의(5xx ≥ 1% · p95 ≥ 500ms · Pod 최대) · 확장 중(KEDA 목표 > Ready) · 정상. 주소에 시간 범위 없이 열거나 이벤트를 "
                         "바꾸면 이 패널이 시간 범위를 그 이벤트 '이벤트 전체'로 옮긴다(주소의 범위 · 직접 바꾼 범위는 그대로). 패널 플러그인 HTML "
                         "graphics — JS 는 이 저장소 tetra/htmlgraphics/", 24, targets,
                         {"html": "htmlgraphics/live_flow.html", "css": "htmlgraphics/live_flow.css",
                          "onInit": "htmlgraphics/live_flow.init.js",
                          "onRender": ["htmlgraphics/event_range.js", "htmlgraphics/live_flow.render.js"]}, code)


WORST = "칸 단계 = 범위 안 가장 나쁜 값"


def gated_tile(title, desc, level, nums, texts):
    """Prometheus 칸 — 단계(worst) · 부제(text_labels, 값이 없으면 '–'). 범위에 이벤트 앱이 없으면 단계 NaN('–') · 부제 = 빈 상태 글자"""
    names = [n for n, _ in nums]
    labeled = text_labels(f"({level}) and on() {ALIVE}", [(n, or_dash(e)) for n, e in nums], texts, dash=names)
    return status_tile(title, f"{desc}. {WORST}", 3, [prom(f'{labeled} or on() label_replace(vector(NaN), "sub", "{EMPTY}", "", "")',
                                             instant=True, table=True)])


def sql_tile(title, desc, inputs, cols, value, sub):
    """CloudWatch 칸 — inputs(숨긴 재료 쿼리) + ALIVE 를 SQL 식이 읽는다. cols = {열: SQL 식(재료 refId 는 {0} {1} … 자리)},
    value · sub = 단계 · 부제 식(cols 이름을 쓴다). 범위에 이벤트 앱이 없으면 단계 NULL('–') · 부제 = 빈 상태 글자"""
    targets = inputs + [prom(ALIVE, instant=True, table=True, hide=True)]
    refs = sql_refs(*targets)
    v = ", ".join(f"{e.format(*refs)} AS {c}" for c, e in cols.items())
    q = (f"WITH v AS (SELECT (SELECT COUNT(*) FROM {refs[-1]}) AS alive, {v}) "
         f"SELECT CASE WHEN alive = 0 THEN NULL ELSE {value} END AS Value, "
         f"CASE WHEN alive = 0 THEN '{EMPTY}' ELSE {sub} END AS sub FROM v")
    return status_tile(title, f"{desc}. {WORST}", 3, targets + [sql(q)])


def agg(fn, i, default="0"):
    """재료 {i} 의 __value__ 집계(MAX · SUM …), 0행이면 default — sql_tile 의 cols 식"""
    return f"COALESCE((SELECT {fn}(NULLIF(__value__, {NONE})) FROM {{{i}}}), {default})"


def level_sql(danger, warn):
    """SQL 단계 식 — danger · warn = 조건 목록(OR)"""
    return f"CASE WHEN {' OR '.join(danger)} THEN 3 WHEN {' OR '.join(warn)} THEN 2 ELSE 0 END"


API_MEM = (f'max(sum by (pod) (container_memory_working_set_bytes{{{NS},{API_POD},container="api"}}) / sum by (pod) '
           f'(kube_pod_container_resource_limits{{{NS},{API_POD},container="api",resource="memory"}}))')
POD_AT_MAX = f"{pk(API_READY)} >= {pk(HPA_MAX)}"  # Pod 최대(Console 주의) — Ready 가 KEDA 최대에 닿았다
TG = {"LoadBalancer": ISSUANCE_ALB}


def lasting(x, window, points):
    """x 가 window 내내(15초 점 points 개 모두) 0 보다 컸던 적이 범위 안에 있다 — 서브쿼리 min 은 빈 점을 건너뛰어 개수도 본다
    (이벤트 끝에 Pod 가 내려가는 15~30초 동안 Ready 인데 수집이 끊긴 것 · Pod 가 뜰 때 첫 수집 전 같은 잠깐의 차이는 거른다)"""
    w = f"[{window}:15s]"
    return f"max_over_time(((min_over_time(({x}){w}) > 0) and (count_over_time(({x}){w}) >= {points})){R}) > 0"


REDIS_DOWN_LASTED = f"max_over_time((({REDIS_DOWN_1M}) >= 4){R}) > 0"  # 범위 안에 Redis 끊김이 1분 이어진 적이 있다(이벤트 정리 중 제외)


def tiles():
    up_sum = f"sum(up{{{JOB}}})"
    unscraped = (f'count(((kube_pod_status_ready{{{NS},condition="true"}} == 1) * on(namespace,pod) group_left() {pods("api")}) '
                 f"unless on(pod) (up{{{JOB}}} == 1))")  # Ready 인데 수집이 안 되는 api Pod
    collect = gated_tile("수집", "Ready api Pod 가 1분 넘게 수집되지 않으면(up) 주의, redis_up · redis-exporter up 이 0 인 채 1분 이어지면 위험"
                         "(Console 'Redis 연결 끊김' — 이벤트 정리 중(issuance Deployment 삭제 표시 · 0 으로 줄임)은 빼서 종료 잡음은 울리지 않는다) — "
                         "끊기면 모든 패널이 비어 장애처럼 보인다. 부제 = 범위 최대(redis_up 은 범위 끝, 정리 중 제외)",
                         worst(warn=[lasting(unscraped, "1m", 4)], danger=[REDIS_DOWN_LASTED]),
                         [("u", f"round({pk(up_sum)})"), ("r", f"round({pk(API_READY)})"), ("x", lst(f"({REDIS_UP}) unless on() {CLEANUP}"))],
                         [("sub", ["u", "r", "x"], [("(.*);(.*);(.*)", "앱 up ${1}/${2} · redis_up ${3}")])])
    cf = {"DistributionId": CF["DistributionId"], "Region": "Global"}
    edge = sql_tile("엣지 (공용)", f"CloudFront(배포 하나 · 모든 테넌트 합) 5xx 비율 1분 최대 — 주의 1% · 위험 2%(Console 5xx 기준). 분당 요청 "
                    f"{CW_MIN_REQ}건 미만인 분은 판정 · 최대에서 뺀다 — 입장 전 health 요청에 api-gate 가 준 503 한두 건이 50% 로 잡혀서(그런 분만 "
                    "있으면 '–'). 건수 = 범위 안 5xx 합(모든 분). api-gate Function 오류(실행 · 검증) · KVS 읽기 오류 1 이상 주의, 스로틀 1 이상 "
                    "위험. 컴퓨트(실행 시간 ÷ 한도, 평소에도 34~78%)는 판정하지 않고 숫자만 — 5xx 가 1% 이상 · 100건 이상이거나 오류가 "
                    "있으면 부제에서 뺀다(한 줄에 들게 — 컴퓨트는 ④ api-gate 줄). CloudWatch us-east-1 1분, 범위에 이 이벤트가 있을 때만", [
                        cw("AWS/CloudFront", "5xxErrorRate", cf, "Average", "5xx", period="60", ds=CW_USE1, hide=True),
                        cw("AWS/CloudFront", "FunctionComputeUtilization", API_GATE, "Maximum", "컴퓨트", period="60", ds=CW_USE1, hide=True),
                        cw("AWS/CloudFront", "FunctionExecutionErrors", API_GATE, "Sum", "실행 오류", period="60", ds=CW_USE1, hide=True),
                        cw("AWS/CloudFront", "FunctionValidationErrors", API_GATE, "Sum", "검증 오류", period="60", ds=CW_USE1, hide=True),
                        cw("AWS/CloudFront", "FunctionThrottles", API_GATE, "Sum", "스로틀", period="60", ds=CW_USE1, hide=True),
                        cw("AWS/CloudFront", "KvsReadErrors", API_GATE, "Sum", "KVS 오류", period="60", ds=CW_USE1, hide=True),
                        cw("AWS/CloudFront", "Requests", cf, "Sum", "요청", period="60", ds=CW_USE1, hide=True)],
                    {"e5": busy_max("{0}", "{6}"), "n5": cf_5xx_count("{0}", "{6}"), "cu": agg("MAX", 1),
                     "fe": f"{agg('SUM', 2)} + {agg('SUM', 3)}", "th": agg("SUM", 4), "kv": agg("SUM", 5)},
                    level_sql([f"COALESCE(e5, 0) >= {ERR_DANGER_PCT:g}", "th >= 1"], [f"COALESCE(e5, 0) >= {ERR_WARN_PCT:g}", "fe >= 1", "kv >= 1"]),
                    f"CONCAT('5xx ', {pct_or_dash('e5')}, ' · ', CAST(n5 AS SIGNED), '건', "
                    "CASE WHEN fe + kv > 0 THEN CONCAT(' · 오류 ', CAST(fe + kv AS SIGNED)) "
                    f"WHEN n5 >= 100 OR COALESCE(e5, 0) >= {ERR_WARN_PCT:g} THEN '' "
                    "ELSE CONCAT(' · 컴퓨트 ', CAST(ROUND(cu) AS SIGNED), '%') END)")  # 컴퓨트(숫자만)는 5xx · 오류가 조용할 때만 — 칸 부제 한 줄(1600px)
    alb = sql_tile("ALB 대상 그룹", "이 테넌트 발급 대상 그룹(이름에 이벤트 id 가 없어 테넌트 토큰 + 시간 범위 — 같은 테넌트 이벤트가 겹치면 섞임). "
                   "위험 = ALB 가 직접 만든 5xx(ELB 5xx — ALB 전체, 대상 없음 · 응답 없음) 1 이상 · 대상 5xx ÷ 요청 ≥ 2% · p99 ≥ 2초 · 앱이 "
                   "떠 있는데 Ready 0. 주의 = 대상 5xx 1분 1 이상 · p99 ≥ 500ms. p99 = 대상 그룹 요청이 분당 "
                   f"{CW_MIN_REQ}건 이상인 분의 1분 최대(적은 분은 느린 한 건이 곧 p99 라 뺀다, 그런 분만 있으면 '–'). Ready = Prometheus(readiness "
                   "gate 로 ALB 정상 대상과 같다). 부제(한 줄) = 범위 끝 Ready / KEDA 최대 · 5xx 범위 합(ELB + 대상) · p99", [
                       cw("AWS/ApplicationELB", "HTTPCode_ELB_5XX_Count", TG, "Sum", "ELB 5xx", period="60", hide=True),
                       cw_expr(f"SUM({tg_search('HTTPCode_Target_5XX_Count', 'Sum')})", "대상 5xx", period="60", hide=True),
                       cw_expr(f"SUM({tg_search('RequestCount', 'Sum')})", "요청", period="60", hide=True),
                       cw_expr(f"MAX({tg_search('TargetResponseTime', 'p99')})", "p99", period="60", hide=True),
                       sql_input(lst(API_READY)), sql_input(lst(HPA_MAX)), sql_input(f"max(up{{{JOB}}})")],
                   {"elb": agg("SUM", 0), "t5m": agg("MAX", 1), "t5": agg("SUM", 1), "req": agg("SUM", 2), "p99": busy_max("{3}", "{2}"),
                    "ready": agg("MAX", 4, "NULL"), "mx": agg("MAX", 5, "NULL"), "up_now": agg("MAX", 6)},
                   level_sql(["elb >= 1", f"(req > 0 AND t5 / req >= {ERR_DANGER:g})", f"COALESCE(p99, 0) >= {P95_DANGER}",
                              "(up_now > 0 AND COALESCE(ready, 0) = 0)"],
                             ["t5m >= 1", f"COALESCE(p99, 0) >= {P95_WARN}"]),
                   "CONCAT(COALESCE(CAST(ready AS SIGNED), '–'), '/', COALESCE(CAST(mx AS SIGNED), '–'), ' · 5xx ', "
                   "CAST(elb + t5 AS SIGNED), ' · p99 ', COALESCE(CONCAT(CAST(ROUND(p99 * 1000) AS SIGNED), 'ms'), '–'))")
    err, p95, thr = pk(nan_free(error_ratio())), pk(nan_free(CLAIM_P95)), pk(nan_free(THROTTLE))
    app = gated_tile("앱 Pod", f"위험 = 5xx ≥ 2% · 발급 p95 ≥ 2초 · CPU 스로틀 ≥ {THROTTLE_DANGER:.0%}(PoC R3) · Tomcat 바쁜 스레드 ≥ "
                     f"{TOMCAT_THREADS} · Hikari 타임아웃 · "
                     "OOMKilled · 메모리 ≥ 85%. 주의 = 5xx ≥ 1% · p95 ≥ 500ms · Pod 최대(Ready = KEDA 최대) · 재시작 · Hikari 대기. "
                     "부제(한 줄) = 범위 끝 Ready / KEDA 최대 · 발급 p95 · 5xx 범위 최대(1분 창)",
                     worst(warn=[f"{err} >= {ERR_WARN}", f"{p95} >= {P95_WARN}", POD_AT_MAX,
                                 f"round(sum(increase(kube_pod_container_status_restarts_total{{{NS},{API_POD}}}[$__range]))) >= 1",
                                 f"{pk(f'max(hikaricp_connections_pending{{{JOB}}})')} > 0"],
                           danger=[f"{err} >= {ERR_DANGER}", f"{p95} >= {P95_DANGER}", f"{thr} >= {THROTTLE_DANGER}",
                                   f"{pk(f'max(tomcat_threads_busy_threads{{{JOB}}})')} >= {TOMCAT_THREADS}",
                                   f"sum(increase(hikaricp_connections_timeout_total{{{JOB}}}[$__range])) >= 1",
                                   f'sum(max_over_time(kube_pod_container_status_last_terminated_reason{{{NS},{API_POD},'
                                   f'reason="OOMKilled"}}[$__range])) >= 1', f"{pk(API_MEM)} >= 0.85"]),
                     [("r", f"round({lst(API_READY)})"), ("m", f"round({lst(HPA_MAX)})"), ("p", f"round({p95} * 1000)"),
                      ("e", f"round({err} * 100, 0.1)")],
                     [("sub", ["r", "m", "p", "e"], [("(.*);(.*);(.*);(.*)", "${1}/${2} · p95 ${3}ms · 5xx ${4}%"),
                                                     ("(.*);(.*);–;(.*)", "${1}/${2} · p95 – · 5xx ${3}%")])])
    redis_restarts = f'kube_pod_container_status_restarts_total{{{NS},{REDIS_POD},container="redis"}}'
    redis = gated_tile("Redis", "위험 = redis_up · redis-exporter up 0 이 1분 이어짐(수집 칸과 같다 — 이벤트 정리 중 제외) · OOM · 거부된 연결 · "
                       f"CPU ≥ {REDIS_CPU_DANGER:.0%}(단일 스레드 1코어). 주의 = 메모리 ≥ {REDIS_MEM_WARN:.0%}(Console) · 재시작. 부제 = 범위 최대(연결은 범위 끝)",
                       worst(warn=[f"{pk(REDIS_MEM)} >= {REDIS_MEM_WARN}", f"round(sum(increase({redis_restarts}[$__range]))) >= 1"],
                             danger=[REDIS_DOWN_LASTED, f"{pk(redis_errors('1m'))} > 0", f"{pk(REDIS_CPU)} >= {REDIS_CPU_DANGER}"]),
                       [("c", f"round({pk(REDIS_CPU)} * 100)"), ("m", f"round({pk(REDIS_MEM)} * 100)"),
                        ("n", f"round({lst(f'max(redis_connected_clients{{{EV}}})')})")],
                       [("sub", ["c", "m", "n"], [("(.*);(.*);(.*)", "CPU ${1}% · 메모리 ${2}% · 연결 ${3}")])])
    rds_dims = {"DBInstanceIdentifier": RDS}
    warn_conn, danger_conn = round(RDS_MAX_CONNECTIONS * RDS_CONN_WARN), round(RDS_MAX_CONNECTIONS * RDS_CONN_DANGER)
    rds = sql_tile("RDS (공용)", f"{RDS}(모든 테넌트 공용) — 위험 = 연결 ≥ {danger_conn}(max_connections {RDS_MAX_CONNECTIONS} 의 "
                   f"{RDS_CONN_DANGER:.0%}), 주의 = CPU ≥ {RDS_CPU_WARN}%(Console) · 연결 ≥ {warn_conn}({RDS_CONN_WARN:.0%}). 쓰기 지연은 판정하지 "
                   "않고 숫자만. 1분 최대, CloudWatch 서울, 범위에 이 이벤트가 "
                   "있을 때만", [
                       cw("AWS/RDS", "CPUUtilization", rds_dims, "Average", "CPU", period="60", hide=True),
                       cw("AWS/RDS", "DatabaseConnections", rds_dims, "Maximum", "연결", period="60", hide=True),
                       cw("AWS/RDS", "WriteLatency", rds_dims, "Average", "쓰기 지연", period="60", hide=True)],
                   {"cpu": agg("MAX", 0), "conn": agg("MAX", 1), "wl": agg("MAX", 2)},
                   level_sql([f"conn >= {danger_conn}"], [f"cpu >= {RDS_CPU_WARN}", f"conn >= {warn_conn}"]),
                   "CONCAT('CPU ', CAST(ROUND(cpu) AS SIGNED), '% · 연결 ', CAST(conn AS SIGNED), ' · 쓰기 ', "
                   "FORMAT(wl * 1000, 1), 'ms')")
    slow = f"({startup_scaled()} >= {STARTUP_WARN})"  # 기동이 느린 확장 Pod
    scale_level = worst(progress=[f"{lst(HPA_DESIRED)} > {lst(API_READY)}"],
                        warn=[lasting(API_PENDING, "5m", 20), POD_AT_MAX, f"count({slow}) >= 1"],
                        danger=[f"sum(increase({KEDA_ERRORS}[$__range])) >= 1"])
    scale = gated_tile("확장", "진행 중(파랑) = 범위 끝 KEDA 목표 > Ready. 주의 = Pending 이 5분 넘게 이어짐(Console) · Pod 최대 · 확장 Pod 기동(생성 → "
                       f"Ready) {STARTUP_WARN}초 이상 — 준비(WF2-2) 때 HPA 최소 복제 수만큼 먼저 뜬 Pod 는 뺀다(생성 순서). 위험 = KEDA 스케일러 오류(10-29 이후 "
                       "이벤트만 수집). 부제 = 범위 끝 값, 기동 때문에 주의면 그 이유", scale_level,
                       [("l", scale_level), ("d", f"round({lst(HPA_DESIRED)})"), ("r", f"round({lst(API_READY)})"),
                        ("p", f"round({lst(API_PENDING)})"), ("s", f"count({slow}) or on() vector(0)"), ("m", f"round(max({startup_scaled()}))")],
                       [("sub", ["l", "d", "r", "p", "s", "m"], [
                           ("(.*);(.*);(.*);(.*);(.*);(.*)", "KEDA 목표 ${2} · Ready ${3} · Pending ${4}"),
                           ("(.*);(.*);(.*);0;(.*);(.*)", "KEDA 목표 ${2} · Ready ${3}"),  # Pending 은 있을 때만 — 칸 부제 한 줄
                           ("2;(.*);(.*);(.*);([1-9][0-9]*);(.*)", f"확장 Pod 기동 {STARTUP_WARN}초 넘음 ${{4}}개 · 최대 ${{5}}초")])])
    pending5 = ('(count((kube_pod_status_phase{phase="Pending"} == 1) and on(namespace,pod) (time() - kube_pod_created > 300)))'
                '[$__range:1m]')
    platform = status_tile("플랫폼", "클러스터 공용 — 위험 = 애드온(KEDA · Karpenter · LBC · ESO · ArgoCD · Prometheus) 중 Ready 가 아닌 것 · "
                           f"system 노드 Ready < 2, 주의 = 5분 넘은 Pending Pod(클러스터 전체). 이벤트와 상관없이 늘 보인다. 자세히는 Tetra / 플랫폼. {WORST}", 3, [
                               prom(text_labels(worst(warn=[f"max_over_time({pending5}) > 0"],
                                                      danger=[f"min_over_time(({ADDONS_OK})[$__range:1m]) < 6",
                                                              f"min_over_time(({SYSTEM_READY})[$__range:1m]) < 2"]),
                                                [("a", f"last_over_time(({ADDONS_OK})[$__range:1m])"),
                                                 ("s", f"last_over_time(({SYSTEM_READY})[$__range:1m])")],
                                                [("sub", ["a", "s"], [("(.*);(.*)", "애드온 ${1}/6 · system 노드 ${2}")])]),
                                    instant=True, table=True)])
    return [collect, edge, alb, app, redis, rds, scale, platform]


def watch():
    return row("① 요청 흐름 · 계층 상태", [
        line(14, live_flow()), line(3, *tiles())])


# ---------- ② 자원 한계 · Pod · 노드 ----------
POLY_NONE = -2  # 벌집 빈 상태 육각형('이벤트 없음' · '노드 없음') — 고른 줄과 같은 #1F2F52
POLY_STEPS = [(POLY_NONE, "#1F2F52"), (-1, "#2B3A55"), (0, "#1F60C4"), (0.6, "#3D8FE0"),
              (BUSY, "#F2B53C")]  # 없음 / 기동 · 새 / 60% 미만 / 60% 이상 / 80% 이상
APP_POOL_REQ = (f'sum((kube_pod_container_resource_requests{{resource="cpu"}} {RUNNING}) * on(node) group_left() '
                'kube_node_labels{label_tetra_io_pool="app"}) / sum(kube_node_status_allocatable{resource="cpu"} * on(node) '
                'group_left() kube_node_labels{label_tetra_io_pool="app"})')


def poly_map(starting):
    """벌집 값 매핑 — -1 = starting(기동 · 새), POLY_NONE = 값 글자 없이 이름만('이벤트 없음'), 값 없음 = '–'"""
    return [{"type": "value", "options": {"-1": {"text": starting, "index": 0}, str(POLY_NONE): {"text": " ", "index": 1}}},
            {"type": "special", "options": {"match": "null+nan", "result": {"text": "–", "index": 2}}}]


def poly_none(label, text, unless):
    """벌집 빈 상태 — 범위에 없으면(unless 식이 비면) 육각형 하나(값 POLY_NONE, 이름 text)"""
    return f'(label_replace(vector({POLY_NONE}), "{label}", "{text}", "", "") unless on() {unless})'


def saturation():
    nan = " or on() vector(NaN)"  # 값이 없어도 줄은 남긴다(줄마다 빈 글자)
    names = ["Ready Pod", "KEDA 목표", "CPU 스로틀", "Tomcat 바쁜 스레드", "DB 커넥션", "Redis CPU", "Redis 메모리",
             "RDS 연결 (공용)", "app 풀 CPU Requests"]
    targets = [prom(pk(API_READY) + nan, names[0], instant=True), prom(pk(HPA_DESIRED) + nan, names[1], instant=True),
               prom(pk(nan_free(THROTTLE)) + nan, names[2], instant=True),
               prom(pk(f"max(sum by (pod) (tomcat_threads_busy_threads{{{JOB}}}) / sum by (pod) "
                       f"(tomcat_threads_config_max_threads{{{JOB}}}))") + nan, names[3], instant=True),
               prom(pk(f"max(hikaricp_connections_active{{{JOB}}})") + nan, names[4], instant=True),
               prom(pk(REDIS_CPU) + nan, names[5], instant=True), prom(pk(REDIS_MEM) + nan, names[6], instant=True),
               cw("AWS/RDS", "DatabaseConnections", {"DBInstanceIdentifier": RDS}, "Maximum", names[7], period="60"),
               prom(pk(APP_POOL_REQ) + nan, names[8], instant=True)]
    keda_q, keda_t = of_max(lst(HPA_MAX), ref_at(len(targets)), "/^(Ready Pod|KEDA 목표)$/", match="byRegexp")
    targets.append(keda_q)
    hikari_q, hikari_t = of_max(f"max(hikaricp_connections_max{{{JOB}}}) or vector(5)", ref_at(len(targets)), names[4])
    targets.append(hikari_q)
    at_max = {**steps(GREEN, (100, ORANGE)), "mode": "percentage"}  # 최대에 닿으면 주황(Console 주의 'Pod 최대')
    dash = ("mappings", [gray_empty("–")])
    lcd = bar_lcd("자원 한계", "범위 안 최대(Bar gauge Retro LCD). Ready Pod · KEDA 목표 = KEDA 최대 Pod 대비(값 / 최대, 닿으면 주황), CPU "
                  f"스로틀은 {THROTTLE_DANGER:.0%} 가 끝(PoC R3 포화), Tomcat = 바쁜 스레드 ÷ 최대(가장 높은 Pod), DB 커넥션 = Hikari 사용 중 ÷ Pod 당 풀(지표 값, "
                  f"없으면 5), Redis CPU = 1코어 대비(단일 스레드), RDS 연결 = max_connections {RDS_MAX_CONNECTIONS} 대비(공용 · CloudWatch 1분 "
                  f"최대), app 풀 CPU Requests = Running Pod 요청 ÷ 할당 가능(클러스터 전체 — {APP_POOL_REQ_DANGER:.0%} 넘으면 다음 Pod 는 새 노드를 기다린다). KEDA "
                  "줄은 이벤트(ScaledObject)가 있을 때만 — 밖에서는 '이벤트 없음'", 8, targets,
                  transformations=[keda_t, hikari_t, {"id": "joinByField", "options": {"byField": "Time", "mode": "outer"}},
                                   {"id": "organize", "options": {"excludeByName": {"Time": True},
                                                                  "indexByName": {n: i for i, n in enumerate(names)}}}],
                  calc="max", no_value=EMPTY, overrides=[
        by_name(names[0], ("thresholds", at_max), dash), by_name(names[1], ("thresholds", at_max), ("mappings", [gray_empty("이벤트 없음")])),
        by_name(names[2], ("max", THROTTLE_DANGER), ("thresholds", steps(GREEN, (0.35, YELLOW), (THROTTLE_DANGER, RED))), dash),
        by_name(names[3], dash),
        by_name(names[4], ("thresholds", {**steps(GREEN, (70, YELLOW), (85, RED)), "mode": "percentage"}), dash),
        by_name(names[5], ("thresholds", steps(GREEN, (0.7, YELLOW), (REDIS_CPU_DANGER, RED))), dash),
        by_name(names[6], ("thresholds", steps(GREEN, (REDIS_MEM_WARN, YELLOW), (0.95, RED))), dash),
        by_name(names[7], ("unit", f"suffix: / {RDS_MAX_CONNECTIONS}"), ("max", RDS_MAX_CONNECTIONS),
                ("thresholds", steps(GREEN, (round(RDS_MAX_CONNECTIONS * RDS_CONN_WARN), YELLOW),
                                     (round(RDS_MAX_CONNECTIONS * RDS_CONN_DANGER), RED)))),
        by_name(names[8], ("thresholds", APP_POOL_REQ_STEPS), ("mappings", [gray_empty("노드 없음")]))])
    pod_ready = f"({POD_READY})"
    pods_expr = short_pod(f"(({POD_CPU}) and on(pod) ({pod_ready} == 1)) or (({pod_ready} == 0) * 0 - 1)")
    pods_poly = polystat("Pod CPU ÷ requests", "이 이벤트 api Pod 마다 CPU 사용 ÷ requests. 값 = 범위 안 최대(지난 범위도 마지막 값이 "
                         "아니라 최대 — 관제 칸과 같다), Ready 가 아니면 '기동'. 색 = 60% 미만 · 60% 이상 · 80% 이상(노랑) · 기동 중. 하나만 튀면 "
                         "부하 분산 문제. 아래 = 노드 풀(label_tetra_io_pool)별 노드 CPU", 16,
                         [prom(f'{pods_expr} or on() {poly_none("p", "이벤트 없음", ALIVE)}', "{{p}}", interval="15s")], POLY_STEPS,
                         mappings=poly_map("기동"), radius=54, columns=7, text_px=(13, 18), chars=8)

    def pool(name, w, cols):
        used = f'max by (node) (label_replace({NODE_CPU}, "node", "$1", "nodename", "(.*)"))'  # 플랫폼 ② 노드 막대와 같은 식 — 라벨은 node 만(새 · 값이 한 계열)
        young = "((time() - max by (node) (kube_node_created)) < 600)"  # 생긴 지 10분 안 — 사라지는 노드가 마지막에 '새'로 남지 않게
        member = f'kube_node_labels{{label_tetra_io_pool="{name}"}}'
        expr = (f'label_replace((({used}) or on(node) ({young} * 0 - 1)) * on(node) group_left() {member}, '
                '"short", "$1", "node", "ip-[0-9]+-[0-9]+-([0-9]+-[0-9]+)[.].*")')  # IP 끝 두 자리(25-146). 새 노드 · 수집 전 = -1
        none = poly_none("short", "노드 없음", f"max_over_time((count({member}))[$__range:1m] @ end())")
        return polystat(f"{name} 풀 · 노드 CPU", f"{name} 풀 노드별 CPU 실사용 = 1 − idle(node-exporter, 5분 rate — 모든 코어 대비). 값 = "
                        "범위 끝 값(지난 범위면 그 노드의 마지막 값) — Tetra / 플랫폼 ② 노드 막대와 같은 식 · 같은 기준. 범위 최대로 보면 노드가 "
                        "뜰 때(부팅 · 이미지 받기) 몇 분 동안의 80~90% 가 잡혀 이벤트 부하와 달라 보인다. 이름 = 노드 IP 끝 두 자리. 생긴 지 "
                        "10분 안인데 아직 수집 전이면 '새'. 예약률(Requests ÷ 할당 가능)은 왼쪽 자원 한계의 app 풀 CPU Requests",
                        w, [prom(f"{expr} or on() {none}", "{{short}}", interval="15s")], POLY_STEPS, mappings=poly_map("새"),
                        operator="lastNotNull", radius=40, columns=cols, text_px=(12, 16), chars=7)

    return row("② 자원 한계 · Pod · 노드", [
        line(11, lcd, stack(16, (7, pods_poly), (4, [pool("app", 8, 7), pool("redis", 4, 3), pool("system", 4, 3)])))])


# ---------- ③ 확장 ----------
DIM = "#2B3A55"  # 0 · 없음 칸
TOP = 60  # 상태 띠 매핑의 최대 수(KEDA 최대 Pod · 노드) — 넘으면 숫자 그대로 회색


def scaling():
    headroom = timeseries("확장 여유", "KEDA 목표가 오르면 Ready Pod 가 따라오는지. Ready Pod 가 KEDA 최대(빨간 점선)에 붙어 있으면 더 "
                          "늘리고 싶은데 막힌 것. 요청량(req/s)은 오른쪽 축 — Pod 당 처리량 기준이 정해지면 '부하 vs 처리 가능량'으로 바꾼다", 12, [
                              prom(HPA_DESIRED, "KEDA 목표"), prom(API_READY, "Ready Pod"), prom(HPA_MAX, "KEDA 최대"),
                              prom(f"{rps()} or on() {present()}", "요청량")],
                          count=True, step=True, no_value=EMPTY, overrides=[
                              ref_line("KEDA 목표"), series("Ready Pod", GREEN, fill=20), ref_line("KEDA 최대", RED),
                              series("요청량", BLUE, fill=0, right=True, unit="reqps")])

    def codes(normal):
        return value_map(*[(v * 10 + m, str(v), RED if m else DIM if v == 0 else normal) for v in range(TOP + 1) for m in (0, 1)])

    at_max = f" >= bool {HPA_MAX}"
    tl = timeline("확장 타임라인", "KEDA 목표 · Ready Pod(KEDA 최대에 닿으면 빨강) · Pending Pod(대기 Pod 수) · app 노드(클러스터 전체, 이 "
                  "이벤트가 있을 때만). KEDA 목표가 오른 시각 → Ready Pod 가 따라온 시각 = Pod 추가 시간, Pending 이 생긴 시각 → 노드가 는 "
                  "시각 = 노드 추가 시간", 12, [
                      prom(f"{HPA_DESIRED} * 10 + ({HPA_DESIRED}{at_max})", "KEDA 목표"),
                      prom(f"({API_READY} * 10 + ({API_READY}{at_max})) or ({API_READY} * 10)", "Ready Pod"),
                      prom(f"{API_PENDING} or on() {present()}", "Pending Pod"), prom(in_event(APP_NODES), "app 노드")],
                  [], show_value="auto", no_value=EMPTY, overrides=[
                      by_name("KEDA 목표", ("mappings", codes("dark-blue"))), by_name("Ready Pod", ("mappings", codes(BLUE))),
                      by_name("Pending Pod", ("mappings", value_map(*[(v, f"{v} 대기" if v else "", ORANGE if v else TRANSPARENT)
                                                                   for v in range(TOP + 1)]))),
                      by_name("app 노드", ("mappings", value_map(*[(v, str(v), PURPLE if v else DIM) for v in range(TOP + 1)])))])
    over_range = present(over_range=True)
    events = strip("범위 안 재시작 합 · OOMKilled 컨테이너 · Readiness 실패(kubelet probe, 실패한 적 있는 api Pod 수) · "
                   "이미지 받기 실패(ErrImagePull · ImagePullBackOff 였던 Pod 수). 재시작 · Readiness 1 이상 주황, OOM · 이미지 빨강. "
                   "Readiness 실패는 기동 뒤 실패만(웜업 중 실패는 세지 않음)", 12, [
                       prom(f"round(sum(increase({RESTARTS_SEL}[$__range]))) or on() {over_range}", "재시작", instant=True),
                       prom(f"sum(max_over_time({OOM_SEL}[$__range])) or on() {over_range}", "OOMKilled", instant=True),
                       prom(f'count(sum by (pod) (increase(prober_probe_total{{{NS},{API_POD},probe_type="Readiness",result="failed"}}'
                            f'[$__range])) > 0) or on() {over_range}', "Readiness 실패", instant=True),
                       prom(f'count(max by (pod) (max_over_time(kube_pod_container_status_waiting_reason{{{NS},{APP_PODS},'
                            f'reason=~"ErrImagePull|ImagePullBackOff"}}[$__range]))) or on() {over_range}', "이미지 받기 실패", instant=True)],
                   empty=EMPTY, overrides=[by_name("재시작", ("thresholds", steps(GREEN, (1, ORANGE)))), by_name("OOMKilled", ("thresholds", ANY_RED)),
                                           by_name("Readiness 실패", ("thresholds", steps(GREEN, (1, ORANGE)))),
                                           by_name("이미지 받기 실패", ("thresholds", ANY_RED))])
    return row("③ 확장", [
        line(12, headroom, stack(12, (4, tl), (6, startup_dist("Pod 기동 시간 분포", 12)), (2, events)))])


# ---------- ④ 오류 · 지연 (접힘 — 펼칠 때만 CloudWatch 를 읽는다) ----------
def val(name, fn="MAX"):
    """SQL — 재료 {name} 의 __value__ 집계(0행이면 NULL). 식 끝에 .format(**refId) 로 이름이 refId 로 바뀐다"""
    return f"(SELECT {fn}(NULLIF(__value__, {NONE})) FROM {{{name}}})"


def z(x):
    return f"COALESCE({x}, 0)"


def mark(x, warn, danger):
    """SQL — 값 x 의 단계 표시(marked_cell: '!' 위험 · '~' 주의 · '=' 정상)"""
    return f"CASE WHEN {x} >= {danger} THEN '!' WHEN {x} >= {warn} THEN '~' ELSE '=' END"


def ms(x, d=0):
    return f"CONCAT(FORMAT({x} * 1000, {d}), 'ms')"


def ratio_mark(bad, total):
    """5xx 수 · 전체 수 → 단계 표시(Console 5xx 비율 1% · 2%)"""
    return (f"CASE WHEN {total} > 0 AND {bad} / {total} >= {ERR_DANGER} THEN '!' "
            f"WHEN {total} > 0 AND {bad} / {total} >= {ERR_WARN} THEN '~' ELSE '=' END")


def layer_rows():
    """계층별 줄 — (순서, 계층, 요청/s, p95, p99, 4xx, 5xx, 포화(0~1)) SQL 식. 값이 없으면 NULL → '–'"""
    gate_err = f"{z(val('g_exe', 'SUM'))} + {z(val('g_val', 'SUM'))}"
    t5, e5, treq = z(val("tg_5", "SUM")), z(val("elb_5", "SUM")), z(val("tg_req", "SUM"))
    a4, a5, aall = z(val("a_4", "SUM")), z(val("a_5", "SUM")), z(val("a_all", "SUM"))
    cf5, cfn = busy_max("{cf_5}", "{cf_req}"), cf_5xx_count("{cf_5}", "{cf_req}")  # 분당 요청 CW_MIN_REQ 이상인 분의 최대 · 범위 합 건수
    tp99 = busy_max("{tg_p99}", "{tg_req}")
    p95 = val("t_p95")
    return [
        (1, "'CloudFront (공용)'", f"FORMAT({val('cf_req')} / 60, 1)", "NULL", "NULL", f"CONCAT(FORMAT({val('cf_4')}, 1), '%')",
         f"CONCAT({mark(z(cf5), f'{ERR_WARN_PCT:g}', f'{ERR_DANGER_PCT:g}')}, {pct_or_dash(cf5)}, ' · ', CAST({cfn} AS SIGNED), '건')", "NULL"),
        (2, "'api-gate (공용)'",
         f"CONCAT(FORMAT({val('g_inv')} / 60, 1), ' · 컴퓨트 ', FORMAT({val('g_cu')}, 0), '%')", "NULL", "NULL", "NULL",
         f"CONCAT(CASE WHEN {gate_err} >= 1 THEN '~' ELSE '=' END, 'Function 오류 ', CAST({gate_err} AS SIGNED))", "NULL"),
        (3, "'ALB 대상 그룹'", f"FORMAT({val('tg_req')} / 60, 1)", "NULL",
         f"CONCAT({mark(z(tp99), P95_WARN, P95_DANGER)}, COALESCE({ms(tp99)}, '{TILE_EMPTY}'))", f"CAST({z(val('tg_4', 'SUM'))} AS SIGNED)",
         f"CONCAT(CASE WHEN {e5} >= 1 OR ({treq} > 0 AND {t5} / {treq} >= {ERR_DANGER}) THEN '!' WHEN {t5} >= 1 THEN '~' ELSE '=' END, "
         f"'ELB ', CAST({e5} AS SIGNED), ' · 대상 ', CAST({t5} AS SIGNED))", f"{val('s_ready')} / {val('s_max')}"),
        (50, "'앱 전체'", f"FORMAT({val('t_rps')}, 1)", f"CONCAT({mark(p95, P95_WARN, P95_DANGER)}, {ms(p95)})", ms(val("t_p99")),
         f"CAST({a4} AS SIGNED)", f"CONCAT({ratio_mark(a5, aall)}, CAST({a5} AS SIGNED))", val("t_tom")),
        (60, "'Redis'", f"CONCAT('명령 ', FORMAT({val('r_ops')}, 0))", f"CONCAT('평균 ', {ms(val('r_lat'), 2)})", "NULL", "NULL",
         f"CONCAT(CASE WHEN {z(val('r_err'))} > 0 THEN '!' ELSE '=' END, 'OOM · 거부 ', CAST(ROUND({z(val('r_err'))}) AS SIGNED))",
         val("r_cpu")),
        (70, "'RDS (공용)'", f"CONCAT('쓰기 IOPS ', FORMAT({val('d_wiops')}, 1))", f"CONCAT('평균 쓰기 ', {ms(val('d_wlat'), 1)})",
         "NULL", "NULL", "NULL", f"{val('d_conn')} / {RDS_MAX_CONNECTIONS}"),
    ]


LAYER_WIDTHS = {"계층": 200, "요청량 (req/s)": 140, "p95": 120, "p99": 90, "4xx": 70, "5xx": 140}  # px — 포화(글자 막대)는 남은 폭


def layer_table():
    api_sel = f'{EV},uri!~"{EXCL}"'

    def by_api(expr):
        return sql_input(api_name(expr), "api")

    def count(status):
        return f'sum by (uri) (increase(http_server_requests_seconds_count{{{EV},uri!~"{EXCL}",status=~"{status}"}}[$__range]))'

    def p(expr):
        return sql_input(expr)

    use1 = {"period": "60", "ds": CW_USE1, "hide": True}
    seoul = {"period": "60", "hide": True}
    rds_dims = {"DBInstanceIdentifier": RDS}
    inputs = {  # 이름 → 재료 쿼리(숨김) — SQL 안의 {이름} 이 refId 로 바뀐다
        "alive": prom(ALIVE, instant=True, table=True, hide=True),  # 없으면 0행 — COUNT(*) 만 읽는다
        "a_rps": by_api(pk(f"sum by (uri) (rate({REQ}[1m]))")),
        "a_p95": by_api(quantile(0.95, api_sel, "$__range", by="uri")), "a_p99": by_api(quantile(0.99, api_sel, "$__range", by="uri")),
        "a_4": by_api(count("4..")), "a_5": by_api(count("5..")), "a_all": by_api(count(".*")),
        "t_rps": p(pk(rps())), "t_p95": p(quantile(0.95, api_sel, "$__range")), "t_p99": p(quantile(0.99, api_sel, "$__range")),
        "t_tom": p(pk(f"max(sum by (pod) (tomcat_threads_busy_threads{{{JOB}}}) / sum by (pod) "
                      f"(tomcat_threads_config_max_threads{{{JOB}}}))")),
        "r_ops": p(pk(f"sum(rate(redis_commands_processed_total{{{EV}}}[1m]))")),
        "r_lat": p(pk(nan_free(f"sum(rate(redis_commands_duration_seconds_total{{{EV}}}[1m])) / "
                               f"sum(rate(redis_commands_total{{{EV}}}[1m]))"))),
        "r_err": p(f"sum(increase(redis_rejected_connections_total{{{EV}}}[$__range])) + "
                   f'(sum(increase(redis_errors_total{{{EV},err=~"OOM.*"}}[$__range])) or on() vector(0))'),  # OOM 시리즈는 생길 때만
        "r_cpu": p(pk(REDIS_CPU)), "s_ready": p(pk(API_READY)), "s_max": p(lst(HPA_MAX)),
        "cf_req": cw("AWS/CloudFront", "Requests", CF, "Sum", "요청", **use1),
        "cf_4": cw("AWS/CloudFront", "4xxErrorRate", CF, "Average", "4xx", **use1),
        "cf_5": cw("AWS/CloudFront", "5xxErrorRate", CF, "Average", "5xx", **use1),
        "g_inv": cw("AWS/CloudFront", "FunctionInvocations", API_GATE, "Sum", "실행", **use1),
        "g_exe": cw("AWS/CloudFront", "FunctionExecutionErrors", API_GATE, "Sum", "실행 오류", **use1),
        "g_val": cw("AWS/CloudFront", "FunctionValidationErrors", API_GATE, "Sum", "검증 오류", **use1),
        "g_cu": cw("AWS/CloudFront", "FunctionComputeUtilization", API_GATE, "Maximum", "컴퓨트", **use1),
        "tg_req": cw_expr(f"SUM({tg_search('RequestCount', 'Sum')})", "요청", **seoul),
        "tg_p99": cw_expr(f"MAX({tg_search('TargetResponseTime', 'p99')})", "p99", **seoul),
        "tg_4": cw_expr(f"SUM({tg_search('HTTPCode_Target_4XX_Count', 'Sum')})", "대상 4xx", **seoul),
        "tg_5": cw_expr(f"SUM({tg_search('HTTPCode_Target_5XX_Count', 'Sum')})", "대상 5xx", **seoul),
        "elb_5": cw("AWS/ApplicationELB", "HTTPCode_ELB_5XX_Count", TG, "Sum", "ELB 5xx", **seoul),
        "d_wiops": cw("AWS/RDS", "WriteIOPS", rds_dims, "Average", "쓰기 IOPS", **seoul),
        "d_wlat": cw("AWS/RDS", "WriteLatency", rds_dims, "Average", "쓰기 지연", **seoul),
        "d_conn": cw("AWS/RDS", "DatabaseConnections", rds_dims, "Maximum", "연결", **seoul),
    }
    targets = list(inputs.values())
    ref = dict(zip(inputs, sql_refs(*targets)))
    cols = ("ord", "name", "req", "p95", "p99", "c4", "c5", "sat")
    fixed = " UNION ALL ".join(
        "SELECT " + ", ".join(f"{e} AS {c}" if c in ("ord", "sat") else f"CAST({e} AS CHAR) AS {c}" for c, e in zip(cols, r))
        for r in layer_rows())
    apis = ("SELECT 10 AS ord, CAST(CONCAT('앱 · ', a.api) AS CHAR) AS name, CAST(FORMAT(a.__value__, 1) AS CHAR) AS req, "
            f"CAST(CONCAT({mark('b.__value__', P95_WARN, P95_DANGER)}, {ms('b.__value__')}) AS CHAR) AS p95, "
            f"CAST({ms('c.__value__')} AS CHAR) AS p99, CAST(CAST(COALESCE(d.__value__, 0) AS SIGNED) AS CHAR) AS c4, "
            f"CAST(CONCAT({ratio_mark('COALESCE(e.__value__, 0)', 'COALESCE(f.__value__, 0)')}, CAST(COALESCE(e.__value__, 0) AS SIGNED)) "
            "AS CHAR) AS c5, NULL AS sat FROM {a_rps} a LEFT JOIN {a_p95} b ON b.api = a.api LEFT JOIN {a_p99} c ON c.api = a.api "
            "LEFT JOIN {a_4} d ON d.api = a.api LEFT JOIN {a_5} e ON e.api = a.api LEFT JOIN {a_all} f ON f.api = a.api "
            f"WHERE a.__value__ <> {NONE}")
    cells = "CAST(ROUND(LEAST(sat, 1) * 10) AS SIGNED)"  # 글자 막대 10칸 중 찬 칸(SQL 식은 GREATEST 를 허용하지 않는다 — sat ≥ 0)
    bar = (f"CASE WHEN sat IS NULL THEN '–' ELSE CONCAT({mark('sat', 0.7, 0.85)}, REPEAT('▮', {cells}), REPEAT('▯', 10 - {cells}), "
           "' ', FORMAT(sat * 100, 1), '%') END")  # USAGE 와 같은 기준(주의 70% · 위험 85%)
    q = ("SELECT name, COALESCE(req, '–') AS req, COALESCE(p95, '–') AS p95, COALESCE(p99, '–') AS p99, COALESCE(c4, '–') AS c4, "
         f"COALESCE(c5, '–') AS c5, {bar} AS sat FROM ({fixed} UNION ALL {apis}) t WHERE (SELECT COUNT(*) FROM {{alive}}) > 0 "
         "ORDER BY ord, name").format(**ref)
    return table("계층별 오류 · 지연", "줄마다 범위 안 값 — 요청량 = 1분 최대(req/s, CloudWatch 는 1분 합 ÷ 60, Redis 는 명령/s, RDS 는 쓰기 IOPS), p95 · p99 = 범위 전체 "
                 "히스토그램(앱 · Console 과 같은 버킷 증가) 또는 1분 최대(ALB p99), 4xx · 5xx = 범위 합(CloudFront 는 1분 최대 비율 — 5xx 는 "
                 "옆에 범위 합 건수). CloudFront 5xx · ALB p99 는 분당 요청 "
                 f"{CW_MIN_REQ}건 미만인 분을 뺀다 — 입장 전 health 요청에 api-gate 가 준 503 한두 건이 50% 로 잡혀서(그런 분만 있으면 '–'). ELB 5xx = "
                 "ALB 가 직접 만든 것(대상 없음 · 시간 초과, ALB 전체), 대상 5xx = 앱이 낸 것. 칸 색 = 위험 · 주의 · 정상(p95 500ms · 2초, "
                 "5xx 비율 1% · 2%). Redis · RDS 는 백분위수가 없어 평균 지연(판정 없음), api-gate 는 Function 이 만든 응답 수 지표가 없어 "
                 "요청량 칸 = Function 실행/s · 컴퓨트, 5xx 칸 = Function 오류. 포화 = Ready Pod ÷ KEDA 최대(ALB) · Tomcat 바쁜 스레드(앱 전체) · CPU(Redis, 1코어) · 연결 ÷ "
                 f"{RDS_MAX_CONNECTIONS}(RDS)", 16, targets + [sql(q)],
                 rename={"name": "계층", "req": "요청량 (req/s)", "p95": "p95", "p99": "p99", "c4": "4xx", "c5": "5xx", "sat": "포화"},
                 order=["계층", "요청량 (req/s)", "p95", "p99", "4xx", "5xx", "포화"], no_value=EMPTY,
                 overrides=[marked_cell("p95"), marked_cell("p99"), marked_cell("5xx"), marked_cell("포화", text=True),
                            *[by_name(n, ("custom.width", px)) for n, px in LAYER_WIDTHS.items()]])


def errors_latency():
    return row("④ 오류 · 지연", [
        line(13, layer_table(), claim_heatmap("발급 응답 시간 분포", 8, HEAT_BLUE))], collapsed=True)  # 표 11줄이 스크롤 없이


def history():
    return row("⑤ 요청량 · Ready Pod", [
        line(8, timeseries("요청량 · Ready Pod", "요청량(req/s, health · actuator 제외, 왼쪽 축)과 Ready Pod(오른쪽 축). 위 링크 '장애 구간'으로 "
                           "열면 이 줄만 봐도 경과가 나온다. 사건 표시(확장 · 노드 · 오류 시작 · 배포 주석)는 Loki(k8s 이벤트) 구축 뒤에", 24, [
                               prom(f'{rps("$__rate_interval")} or on() {present()}', "요청량"),
                               prom(API_READY, "Ready Pod")],
                           unit="reqps", no_value=EMPTY, overrides=[
                               series("요청량", BLUE, fill=30),
                               series("Ready Pod", GREEN, dashed=True, fill=0, right=True, unit="none", count=True)]))])


def build():
    return dashboard(
        UID, "Tetra / 이벤트 인프라", ABOUT, [watch(), saturation(), scaling(), errors_latency(), history()],
        links=[link(UID, "이벤트 전체", "var-tenant=${tenant}&var-event=${event}&from=${ev_from}&to=${ev_to}", keep_time=False,
                    tooltip="이 이벤트 데이터 구간(앞뒤 5분, 진행 중이면 지금까지)으로 — 이력"),
               link(UID, "장애 구간", "var-tenant=${tenant}&var-event=${event}&from=${inc_from}&to=${inc_to}", keep_time=False,
                    tooltip="앱 5xx ≥ 2% 또는 발급 p95 ≥ 2초인 첫 시각 ~ 마지막 시각(앞뒤 5분), 없으면 이벤트 전체"),
               link("tetra-event-graph", "Tetra / 이벤트 그래프 상세", "var-tenant=${tenant}&var-event=${event}"),
               link("tetra-incident", "Tetra / 이벤트 장애 대응", "var-tenant=${tenant}&var-event=${event}")],
        tags=["tetra", "event"], time_from=TIME_FROM, refresh="10s", variables=INFRA_VARIABLES,
        quick_ranges=[("최근 30분", "now-30m"), ("최근 1시간", "now-1h"), ("최근 3시간", "now-3h")])
