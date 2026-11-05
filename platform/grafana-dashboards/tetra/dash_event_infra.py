# Tetra / 이벤트 인프라 — 이벤트 하나를 받치는 인프라가 버티는지(관제)와 언제 무엇이 바뀌었는지(이력)를 본다 (인프라 운영팀). 시안 FinalOps
# 서비스 숫자(재고 · 발급 결과 · 분당 발급 · 입장 거절 사유)는 넣지 않는다 — Console OPS-05. 요청량 · 접속 중은 부하를 설명하는 값이라 넣는다
# 시간: 관제 = 최근 30분 · 10초 갱신, 이력 = 위 링크 '이벤트 전체' · '장애 구간'(숨은 변수가 Prometheus 로 계산한 ms). 변수 테넌트 → 이벤트(F1 과 같다)
# 주소에 from · to 없이 열거나 이벤트를 바꾸면 트래픽 라이브 패널(htmlgraphics/event_range.js)이 범위를 '이벤트 전체'로 옮긴다
# CloudFront · api-gate · RDS 는 공용 구간 — 이벤트별 숫자가 없어 '공용 · 전체'. CloudWatch 칸은 SQL 서버 식으로 판정(이벤트 밖은 '–')
# 칸 값은 범위 끝 기준 최근 5분 안 가장 나쁜 값(CloudWatch 6분, 파랑은 지금) — 범위 전체는 ② '주의 · 위험 이력'. 기준은 Console TrafficRules ·
# F1 상수(event_common). 기동 중 Pod(생성 3분 안 처음 Ready 전)는 판정에서 뺀다. Loki 가 필요한 것(k8s 이벤트 로그 · 주석)은 Loki 뒤에
from dash_platform import ADDONS_OK, NODE_CPU, RUNNING, SYSTEM_READY
from event_common import (ALIVE, API_GATE, API_PENDING, API_POD, API_READY, APP_NODES, APP_PODS, APP_POOL_REQ_DANGER, APP_POOL_REQ_STEPS,
                          AT_MAX, BUSY_FULL, CF, CLAIM_P95, CLEANUP, CW_MIN_REQ, EMPTY, ERR_DANGER, ERR_DANGER_PCT, ERR_WARN, ERR_WARN_PCT,
                          EV, EXCL, HPA_DESIRED, HPA_MAX, ISSUANCE_ALB, JOB, KEDA_ERRORS, NS, OOM_SEL, P95_DANGER, P95_EITHER, P95_WARN,
                          POD_THROTTLE, POOL_FULL, POOL_HIT, RDS, RDS_CONN_DANGER, RDS_CONN_WARN, RDS_CPU_WARN, RDS_MAX_CONNECTIONS, REDIS_CPU_DANGER,
                          REDIS_DOWN_1M, REDIS_MEM, REDIS_MEM_WARN, REDIS_POD, REDIS_UP, REQ, RESTARTS_SEL, SAT_IMPACT, SAT_LONG_THROTTLE, SAT_POINTS,
                          SAT_LONG_TOMCAT, SCRAPE_GAP, SESSIONS, SPAN, STARTING, THROTTLE_DANGER, THROTTLE_RUN, TOMCAT_BUSY, TOMCAT_CUR,
                          TOMCAT_MAX, TOMCAT_THREADS, VARIABLES, api_name, busy_max, cf_5xx_count, claim_heatmap, error_ratio, first_seen,
                          in_event, last_seen, pct_or_dash, pods, present, quantile, redis_errors, req_peak, rps, short_pod, startup_dist,
                          startup_scaled, STARTING_RATE, STARTUP_WARN, tg_search)
from grafana import (ANY_RED, BLUE, CW_USE1, EMPTY_TEXT, GRAY, GREEN, HEAT_BLUE, LEVELS, ORANGE, PURPLE, RED, TILE_EMPTY, TRANSPARENT, USAGE,
                     YELLOW, bar_lcd, by_name, cw, cw_expr, dashboard, gray_empty, html_graphics, line, link, marked_cell, nan_free, of_max,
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


# ---------- 상태 칸 · 자원 한계 = 범위 끝 기준 최근 5분 안 최악(2026-11-04) — 실시간이면 지금까지 5분, 지난 범위면 범위 끝 5분 ----------
# 파랑(기동 중 · 진행 중)은 지금 시점만. 범위 전체에서 언제 무엇이 있었나는 '주의 · 위험 이력' 패널
WIN = 300  # 초
REC = f"[{WIN}s:15s]"
CW_WIN = 360  # 초 — CloudWatch 칸 창. 1분 지표가 1~3분 늦게 들어와 6분(F3 RECENT 와 같다)
ALIVE_REC = f"max(max_over_time(up{{{JOB}}}[{WIN}s]))"  # 최근 5분 안에 이벤트 앱 수집이 있었다
QUIET = "최근 5분 데이터 없음 · 아래 이력"  # 범위에는 이벤트가 있는데 범위 끝 5분에는 없다(끝난 이벤트의 '이벤트 전체' 등)
# — 범위 전체는 ② '주의 · 위험 이력'(칸 · 자원 지도 바로 아래 줄)


def rk(x):
    """최근 5분 최대(instant)"""
    return f"max_over_time(({x}){REC})"


def rmin(x):
    """최근 5분 최소(instant)"""
    return f"min_over_time(({x}){REC})"


def rl(x):
    """최근 5분 안 마지막 값(instant) — 지금"""
    return f"last_over_time(({x}){REC})"


def ever(cond):
    """조건(걸러 남으면 참)이 최근 5분 안 15초 점 하나라도 참"""
    return f"(max_over_time((max(({cond}) * 0 + 1)){REC}) == 1)"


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

# '주의 · 위험 이력' 창(2026-11-05 수정 2) — 고른 범위가 아니라 '이벤트 시작 ~ 범위 끝'. 이벤트 시작 = 트래픽 라이브 숨은 쿼리 Q(EV_RANGE[0])와
# 같은 값(데이터 구간 시작 − 5분). 범위에 이 이벤트 앱이 있고 범위 시작이 이벤트 시작보다 뒤일 때만 넓히고, 아니면 범위 그대로
HIST_SPAN = (f'max(label_replace((max(time() - ({first_seen(SEL)} - 300)) and on() {ALIVE}), "k", "e", "", "") '
             f'or label_replace(vector($__range_s), "k", "r", "", ""))')  # 창(초) = max(범위 길이, 범위 끝 − 이벤트 시작)
HIST_STEP = f"clamp_min(ceil(({HIST_SPAN}) / 15000) * 15, 15)"  # 점 간격(초) — 1,000점 안. 창 4시간 남짓까지 15초(앱 수집 간격)
HIST_LIVE = f"vector((scalar({NEWEST}) - time()) < bool {LIVE_FOR})"  # 1 = 범위 끝이 지금(상대 범위 'now')
# 변수 값 = 'W초:간격초'(Prometheus 계층 instant 서브쿼리 [$hist_w] — 범위 끝에서 창만큼), 글자 = 'W초'(지금 모드) 또는 '-'(지난 범위).
# 글자는 이력 패널 timeFrom — 상대 범위(지금 모드)면 CloudWatch 계층도 같은 창으로 넓힌다. Grafana 는 절대 범위에서 패널 timeFrom 을 쓰지 않고,
# '-'(잘못된 값)는 패널 범위를 그대로 둔다 — 그래서 지난 범위의 CloudWatch 계층은 고른 범위만(이력 패널이 그 앞을 회색으로 표시)
HIST_VAR = text_labels("vector(1)", [("d", f"round({HIST_SPAN})"), ("s", HIST_STEP), ("n", HIST_LIVE)],
                       [("w", ["d", "s"], [("(.*);(.*)", "${1}s:${2}s")]),
                        ("r", ["d", "n"], [("(.*);(.*)", "-"), ("(.*);1", "${1}s")])], keep=("w", "r"))
HIST_W = query_var("hist_w", "이력 창", f"query_result({HIST_VAR})", regex='/r="(?<text>[^"]*)".*w="(?<value>[^"]*)"/',
                   hide=True, refresh=2, description="주의 · 위험 이력 창 — 이벤트 시작 ~ 범위 끝(범위에 이벤트가 있고 범위 시작이 그보다 "
                   "뒤일 때), 아니면 범위. 값 = 'W초:간격초', 글자 = 지금 모드 패널 timeFrom")  # 이 대시보드에만(INFRA_VARIABLES 는 장애 대응도 쓴다)


# ---------- ① 요청 흐름 · 계층 상태 (관제) ----------
LIVE_KEYS = ["sessions", "rps", "p95", "err", "ready", "hpa_max", "hpa_desired", "pod_rps", "pod_ready", "pod_cpu", "redis_cpu",
             "redis_ops", "scrape", "rds_pod", "rds_ev", "cf_req", "gate", "rds_conn",
             "rds_cpu"]  # 트래픽 라이브 쿼리 순서 = codeData.keys(refId → 이름)
LIVE_STEP = "5s"  # 요청량 · Pod 막대 · RDS 점 간격 — 창 = 간격(1초 점 최대), 지금 모드는 JS 가 마지막 두 점(10초) 최대
LIVE_RECENT = ["rps", "pod_rps", "rds_pod"]
REDIS_CPU = f'sum(rate(container_cpu_usage_seconds_total{{{NS},{REDIS_POD},container="redis"}}[1m]))'  # 코어(1 = 단일 스레드 상한)
POD_READY = f'sum by (pod) (kube_pod_status_ready{{{NS},condition="true"}} * on(namespace,pod) group_left() {pods("api")})'
POD_CPU = (f'sum by (pod) (rate(container_cpu_usage_seconds_total{{{NS},{API_POD},container="api"}}[1m])) / sum by (pod) '
           f'(kube_pod_container_resource_requests{{{NS},{API_POD},container="api",resource="cpu"}})')
BUSY = 0.8  # Pod 테두리 노랑 · 자원 지도 Pod 주의 — CPU ÷ requests 80% 이상(시안 범례)


def live_flow():
    targets = [
        prom(SESSIONS, "접속 중", interval="15s"), prom(req_peak(), "요청량", interval=LIVE_STEP),
        prom(P95_EITHER, "p95", interval="15s"),  # 발급 · 번호표 중 높은 쪽(앱 Pod 판정과 같다)
        prom(error_ratio(), "5xx 비율", interval="15s"), prom(API_READY, "Ready Pod", interval="15s"),
        prom(HPA_MAX, "KEDA 최대", interval="15s"), prom(HPA_DESIRED, "KEDA 목표", interval="15s"),
        prom(short_pod(req_peak("pod")), "{{p}}", interval=LIVE_STEP),
        prom(short_pod(POD_READY), "{{p}}", interval="15s"),
        prom(short_pod(f"({POD_CPU}) unless on(pod) {STARTING_RATE}"), "{{p}}", interval="15s"),  # 테두리 노랑 — 기동(처음 Ready + 1분) 뺀다
        prom(REDIS_CPU, "Redis CPU", interval="15s"), prom(f"sum(rate(redis_commands_processed_total{{{EV}}}[1m]))", "Redis 명령/s", interval="15s"),
        prom(SCRAPE_GAP, "수집 간격", interval="15s"),
        prom(short_pod(f"max_over_time((sum by (pod) (irate(hikaricp_connections_acquire_seconds_count{{{JOB}}}[1m])))[$__interval:1s])"),
             "{{p}}", interval=LIVE_STEP),  # Pod → RDS 점 = Pod별 DB 커넥션 대여/s(발급 INSERT · 기동 때 읽기). 기동 때 1 로 생긴 시리즈라 첫 값 처리는 없다
        prom(f"sum(hikaricp_connections{{{JOB}}})", "이 이벤트 연결", interval="15s"),  # Pod 마다 풀 5개를 늘 열어 둔다(최소 유휴 = 최대)
        cw("AWS/CloudFront", "Requests", CF, "Sum", "CloudFront 요청/분", period="60", ds=CW_USE1),
        cw("AWS/CloudFront", "FunctionInvocations", API_GATE, "Sum", "Function 실행/분", period="60", ds=CW_USE1),
        cw("AWS/RDS", "DatabaseConnections", {"DBInstanceIdentifier": RDS}, "Maximum", "RDS 연결", period="60"),
        cw("AWS/RDS", "CPUUtilization", {"DBInstanceIdentifier": RDS}, "Average", "RDS CPU", period="60")]
    keys = dict(zip(sql_refs(*targets), LIVE_KEYS))
    targets += [prom(e, instant=True) for e in EV_RANGE]  # 그림은 쓰지 않는다(keys 밖) — 기본 범위 스크립트만
    from_ref, to_ref = sql_refs(*targets)[-2:]
    code = {"keys": keys, "empty": EMPTY, "p95_warn": P95_WARN, "p95_danger": P95_DANGER,
            "err_warn": ERR_WARN, "err_danger": ERR_DANGER, "busy": BUSY, "rds_max": RDS_MAX_CONNECTIONS, "max_pods": 12,
            "recent": LIVE_RECENT, "recent_ms": 10000,
            "range": {"from": TIME_FROM, "to": "now", "from_ref": from_ref, "to_ref": to_ref}}
    return html_graphics("트래픽 라이브 · 이벤트 $event", "요청이 흐르는 길: 사용자(접속 중) → CloudFront · api-gate(공용 구간 — 이벤트별 지표가 "
                         "없어 모든 테넌트 합, CloudWatch 1분 합 ÷ 60) → 대상 그룹(이 이벤트 Pod 합 요청량 · 5xx 비율, 앱 지표) → Pod(Ready 수만큼, "
                         "막대 = Pod별 요청량, 테두리 초록 정상 · 노랑 CPU ≥ 80% · 점선 기동 중) → Redis(CPU · 명령/s) · RDS(공용 — 연결 · CPU, 이 이벤트 "
                         "Hikari 연결 수, 보라 점 = Pod별 DB 커넥션 대여/s). 요청량 = Pod 마다 마지막 수집 간격의 평균(1초 수집이면 초당, 15초 수집이면 "
                         "15초 평균 — 대상 그룹 아래 줄), 처음 생긴 시리즈의 첫 값도 센다(rate 1분은 몰림 첫 수집을 놓친다). 범위 끝이 지금이면 움직이는 "
                         "점과 지금 값(요청량 · 막대 · RDS 점은 최근 10초 최대), 지난 범위면 멈춘 그림과 범위 최대(괄호 = 그 시각, 한국). 상태 = "
                         "위험(5xx ≥ 2% · p95 ≥ 2초) · 주의(5xx ≥ 1% · p95 ≥ 500ms · Pod 최대) · 확장 중(KEDA 목표 > Ready) · 정상 — p95 = 발급 · 번호표 중 "
                         "높은 쪽, Pod 테두리 CPU 는 기동(처음 Ready + 1분)을 뺀다. 주소에 시간 범위 "
                         "없이 열거나 이벤트를 바꾸면 이 패널이 시간 범위를 그 이벤트 '이벤트 전체'로 옮긴다(주소의 범위 · 직접 바꾼 범위는 그대로). "
                         "패널 플러그인 HTML graphics — JS 는 이 저장소 tetra/htmlgraphics/", 14, targets,
                         {"html": "htmlgraphics/live_flow.html", "css": "htmlgraphics/live_flow.css",
                          "onInit": "htmlgraphics/live_flow.init.js",
                          "onRender": ["htmlgraphics/event_range.js", "htmlgraphics/live_flow.render.js"]}, code)


WORST = ("칸 단계 = 범위 끝 기준 최근 5분 안 가장 나쁜 값(CloudWatch 칸은 1분 지표가 늦게 들어와 6분, 범위 끝까지 끝난 분만 — 범위 끝이 분 "
         "중간이면 그 분은 뺀다) — 파랑(기동 중 · 진행 중)은 지금. "
         "범위 전체에서 언제 무엇이 있었나는 '주의 · 위험 이력'")


def gated_tile(title, desc, level, nums, texts):
    """Prometheus 칸 — 단계(worst) · 부제(text_labels, 값이 없으면 '–'). 범위에 이벤트 앱이 없으면 단계 NaN('–') · 부제 = 빈 상태 글자,
    범위에는 있는데 끝 5분에 없으면 '–' · QUIET"""
    names = [n for n, _ in nums]
    labeled = text_labels(f"({level}) and on() {ALIVE_REC}", [(n, or_dash(e)) for n, e in nums], texts, dash=names)
    quiet = f'(label_replace(vector(NaN), "sub", "{QUIET}", "", "") and on() {ALIVE})'
    return status_tile(title, f"{desc}. {WORST}", 3, [prom(f'{labeled} or on() {quiet} or on() '
                                                           f'label_replace(vector(NaN), "sub", "{EMPTY}", "", "")', instant=True, table=True)])


def sql_tile(title, desc, inputs, cols, value, sub):
    """CloudWatch 칸 — inputs(숨긴 재료 쿼리) + 범위 끝 시각 · ALIVE · ALIVE_REC 를 SQL 식이 읽는다. cols = {열: SQL 식(재료 refId 는 {0} {1} …
    자리, 범위 끝 시각 재료는 {end})}, value · sub = 단계 · 부제 식(cols 이름을 쓴다). 범위에 이벤트 앱이 없으면 단계 NULL('–') · 부제 = 빈 상태
    글자, 범위 끝 5분에 없으면 '–' · QUIET"""
    targets = inputs + [sql_input("vector(time())"), prom(ALIVE, instant=True, table=True, hide=True),
                        prom(ALIVE_REC, instant=True, table=True, hide=True)]
    refs = sql_refs(*targets)
    end = refs[-3]
    v = ", ".join(f"{e.format(*refs, end=end)} AS {c}" for c, e in cols.items())
    q = (f"WITH v AS (SELECT (SELECT COUNT(*) FROM {refs[-2]}) AS alive, (SELECT COUNT(*) FROM {refs[-1]}) AS alive_rec, {v}) "
         f"SELECT CASE WHEN alive = 0 OR alive_rec = 0 THEN NULL ELSE {value} END AS Value, "
         f"CASE WHEN alive = 0 THEN '{EMPTY}' WHEN alive_rec = 0 THEN '{QUIET}' ELSE {sub} END AS sub FROM v")
    return status_tile(title, f"{desc}. {WORST}", 3, targets + [sql(q)])


CW_PERIOD = 60  # 초 — CloudWatch 1분 지표. 점 시각 = 그 분 시작, 값 = 그 분 전체(13:20 점 = 13:20:00 ~ 13:21:00)


def cw_done(t, end):
    """SQL 조건 — CloudWatch 점 t 의 분이 범위 끝(end)까지 끝났다. 범위 끝이 분 중간(13:20:10)이면 그 분(13:20) 점은 범위 끝 뒤 요청까지 담아 쓰지 않는다
    (2026-11-05 수정 3 — 칸 · 자원 한계 · 이력이 같다. 지금 모드는 그 분 값이 1~3분 늦게 와서 원래 없다)"""
    return f"UNIX_TIMESTAMP({t}) + {CW_PERIOD} <= {end}"


CW_RECENT = (f"UNIX_TIMESTAMP(time) > (SELECT MAX(__value__) FROM {{end}}) - {CW_WIN} AND "
             f"{cw_done('time', '(SELECT MAX(__value__) FROM {end})')}")  # CloudWatch 재료의 최근 6분, 끝난 분만(sql_tile cols 식)
CW_RECENT_CV = CW_RECENT.replace("UNIX_TIMESTAMP(time)", "UNIX_TIMESTAMP(cv.time)")  # busy_max · cf_5xx_count 의 where(별칭 cv)


def agg(fn, i, default="0", recent=True):
    """재료 {i} 의 __value__ 집계(MAX · SUM …), 0행이면 default — sql_tile 의 cols 식. recent = CloudWatch 재료의 최근 6분만(Prometheus
    instant 재료는 recent=False — 이미 최근 5분 식)"""
    where = f" WHERE {CW_RECENT}" if recent else ""
    return f"COALESCE((SELECT {fn}(NULLIF(__value__, {NONE})) FROM {{{i}}}{where}), {default})"


def level_sql(danger, warn, starting=None):
    """SQL 단계 식 — danger · warn = 조건 목록(OR), starting = 기동 중(0.5) 조건(지금)"""
    blue = f"WHEN {starting} THEN 0.5 " if starting else ""
    return f"CASE WHEN {' OR '.join(danger)} THEN 3 WHEN {' OR '.join(warn)} THEN 2 {blue}ELSE 0 END"


API_MEM = (f'max(sum by (pod) (container_memory_working_set_bytes{{{NS},{API_POD},container="api"}}) / sum by (pod) '
           f'(kube_pod_container_resource_limits{{{NS},{API_POD},container="api",resource="memory"}}))')
TG = {"LoadBalancer": ISSUANCE_ALB}


def lasting(x, window, points, over=REC):
    """x 가 window 내내(15초 점 points 개 모두) 0 보다 컸던 적이 over(기본 최근 5분) 안에 있다 — 서브쿼리 min 은 빈 점을 건너뛰어 개수도 본다
    (이벤트 끝에 Pod 가 내려가는 15~30초 동안 Ready 인데 수집이 끊긴 것 · Pod 가 뜰 때 첫 수집 전 같은 잠깐의 차이는 거른다)"""
    w = f"[{window}:15s]"
    return f"max_over_time(((min_over_time(({x}){w}) > 0) and (count_over_time(({x}){w}) >= {points})){over}) > 0"


def lasting_point(x, window, points):
    """lasting 의 한 점 — 그 점에서 x 가 window 내내 0 보다 컸다(이력 패널 · 점 단계)"""
    w = f"[{window}:15s]"
    return f"((min_over_time(({x}){w}) > 0) and on() (count_over_time(({x}){w}) >= {points}))"


REDIS_DOWN_LASTED = f"max_over_time((({REDIS_DOWN_1M}) >= 4){REC}) > 0"  # 최근 5분 안에 Redis 끊김이 1분 이어진 적이 있다(이벤트 정리 중 제외)


ERR_NOW = nan_free(error_ratio())  # 앱 5xx ÷ 요청(1분 창), 요청이 없으면 비어 있다
API_NOT_READY = f'((kube_pod_status_ready{{{NS},condition="true"}} == 0) * on(namespace,pod) group_left() {pods("api")})'
READY_OK = f"(({API_READY}) + (count({STARTING}) or vector(0)))"  # Ready + 기동 중 — 기동 중 Pod 는 빠진 것으로 치지 않는다
READY0_BAD = (f"((({API_READY}) == 0) and on() (count({API_NOT_READY} unless on(pod) {STARTING}) > 0)) unless on() {CLEANUP}")
# Ready 0 인데 기동 중이 아닌 Pod 가 있다(이벤트 정리 중 제외) — 예전 '앱이 떠 있는데 Ready 0' 에서 기동 중을 뺐다
STARTING_ALONE = f"(count({STARTING}) and on() (({API_READY}) == 0))"  # Ready 0 이고 기동 중 Pod 수(ALB 칸 파랑)
OOM_NOW = (f'sum(increase(kube_pod_container_status_restarts_total{{{NS},{API_POD}}}[1m]) * on(namespace,pod,container) group_left() '
           f'(kube_pod_container_status_last_terminated_reason{{{NS},{API_POD},reason="OOMKilled"}} == 1)) >= 1')  # 1분 안 OOM 재시작
API_RESTARTS = f"kube_pod_container_status_restarts_total{{{NS},{API_POD}}}"
REDIS_RESTARTS = f'kube_pod_container_status_restarts_total{{{NS},{REDIS_POD},container="redis"}}'
UNSCRAPED = (f'count(((kube_pod_status_ready{{{NS},condition="true"}} == 1) * on(namespace,pod) group_left() {pods("api")}) '
             f"unless on(pod) (up{{{JOB}}} == 1))")  # Ready 인데 수집이 안 되는 api Pod


# ---------- 계층별 점 단계 — (코드 = 단계 × 100 + 순서, 이름, 한 점의 조건). 같은 단계에서는 코드가 큰 쪽이 이유가 된다 ----------
# 순서는 1~24(단계 = round(코드 ÷ 100, 0.5) 한 번에 — 50 기동 중 = 0.5. 식을 두 번 넣으면 칸 쿼리가 두 배로 길어진다)
# 칸 = 최근 5분 안 점 단계의 최악(파랑 50 기동 중 · 100 진행 중은 지금 점만), 이력 패널 = 점 단계 그대로(15초 점)
def raw_first(cur, cond_cmp):
    """원본 샘플 시각 — cur 가 cond_cmp(같은 Pod 의 비교식)를 만족한 가장 이른 샘플(최근 5분). 순간 포화 시각(13:20:01)"""
    return f"min_over_time((min(timestamp({cur}) and on(pod) ({cond_cmp})))[{WIN}s:15s])"


def first_point(cond):
    """조건이 처음 참이었던 15초 점 시각(최근 5분)"""
    return f"min_over_time((timestamp(max(({cond}) * 0 + 1))){REC})"


POOL_AT_MAX = f"(({TOMCAT_CUR} >= on(pod) {TOMCAT_MAX}) unless on(pod) {STARTING})"
PODS_SEEN = f"count(max by (pod) (max_over_time(up{{{JOB}}}[{WIN}s])))"  # 최근 5분 안 api Pod 수
SAT_PCT = f"round({rk(THROTTLE_RUN)} * 100)"
P95_MS = f"round({rk(nan_free(P95_EITHER))} * 1000)"
ERR_PCT = f"round({rk(ERR_NOW)} * 100, 0.1)"
HMS = "${4}:${5}:${6}"  # 이유 글자 틀 안 시각(r;v;w;hh;mm;ss;… 의 4 · 5 · 6번째)
HM = "${4}:${5}"
# (코드, 이름, 점 조건, 칸 값 v, 칸 값 w, 칸 시각, 칸 부제 틀) — v · w · 시각은 칸(최근 5분)에서만 쓴다
APP_REASONS = [
    (201, "재시작", f"round(sum(increase({API_RESTARTS}[1m]))) >= 1", f"round(sum(increase({API_RESTARTS}[{WIN}s])))", None, None,
     f"재시작 ${{2}} · {HM}"),
    (202, "Hikari 대기", f"max(hikaricp_connections_pending{{{JOB}}}) > 0", rk(f"max(hikaricp_connections_pending{{{JOB}}})"), None, None,
     f"Hikari 대기 ${{2}} · {HM}"),
    (203, "Pod 최대", f"({AT_MAX}) == 1", rl(API_READY), rl(HPA_MAX), None, f"Pod 최대 ${{2}}/${{3}} · {HM}"),
    (204, "5xx ≥ 1%", f"{ERR_NOW} >= {ERR_WARN}", ERR_PCT, None, None, f"5xx ${{2}}% · {HM}"),
    (205, "p95 ≥ 500ms", f"({P95_EITHER}) >= {P95_WARN}", P95_MS, None, None, f"p95 ${{2}}ms · {HM}"),
    (206, "순간 포화 · CPU 스로틀", f"({THROTTLE_RUN}) >= {THROTTLE_DANGER}", SAT_PCT, None, None, f"순간 포화 {HMS} · 스로틀 ${{2}}%"),
    (207, "순간 포화 · Tomcat 바쁜 스레드 최대", f"({BUSY_FULL}) == 1", rk(f"max({TOMCAT_BUSY})"), None,
     raw_first(TOMCAT_BUSY, f"{TOMCAT_BUSY} >= on(pod) {TOMCAT_MAX}"), f"순간 포화 {HMS} · 바쁜 스레드 ${{2}}"),
    (208, "순간 포화 · Tomcat 풀 최대", f"({POOL_HIT}) > 0", f"count(max by (pod) (max_over_time({POOL_AT_MAX}{REC})))", PODS_SEEN,
     raw_first(TOMCAT_CUR, f"{TOMCAT_CUR} >= on(pod) {TOMCAT_MAX}"), f"순간 포화 {HMS} · 풀 최대 ${{2}}/${{3}}"),
    (301, "메모리 ≥ 85%", f"({API_MEM}) >= 0.85", f"round({rk(API_MEM)} * 100)", None, None, f"메모리 ${{2}}% · {HM}"),
    (302, "OOMKilled", OOM_NOW, f"round(sum(increase({API_RESTARTS}[{WIN}s])))", None, None, f"OOMKilled · {HM}"),
    (303, "Hikari 타임아웃", f"sum(increase(hikaricp_connections_timeout_total{{{JOB}}}[1m])) >= 1",
     f"round(sum(increase(hikaricp_connections_timeout_total{{{JOB}}}[{WIN}s])))", None, None, f"Hikari 타임아웃 ${{2}} · {HM}"),
    (304, "5xx ≥ 2%", f"{ERR_NOW} >= {ERR_DANGER}", ERR_PCT, None, None, f"5xx ${{2}}% · {HM}"),
    (305, "p95 ≥ 2초", f"({P95_EITHER}) >= {P95_DANGER}", P95_MS, None, None, f"p95 ${{2}}ms · {HM}"),
    (306, "포화 + 영향(p95 ≥ 500ms · 5xx ≥ 1%)", SAT_IMPACT, P95_MS, ERR_PCT, None, f"포화 + p95 ${{2}}ms · 5xx ${{3}}% · {HM}"),
    (307, "30초 넘은 포화 · CPU 스로틀", SAT_LONG_THROTTLE, SAT_PCT, None, None, f"30초+ 포화 {HMS} · 스로틀 ${{2}}%"),
    (308, "30초 넘은 포화 · Tomcat", SAT_LONG_TOMCAT, rk(f"max({TOMCAT_BUSY})"), None,
     raw_first(TOMCAT_BUSY, f"{TOMCAT_BUSY} >= on(pod) {TOMCAT_MAX}"), f"30초+ 포화 {HMS} · 바쁜 스레드 ${{2}}"),
]
APP_STARTING = (50, "기동 중", f"count({STARTING}) > 0")
APP_SAT_POINTS = [(c, n, cond) for c, n, cond, *_ in APP_REASONS if c in (206, 207, 208, 306, 307, 308)]  # 포화만(④ 표 포화 열)
COLLECT_POINTS = [(201, "Ready 인데 수집 안 됨 1분", lasting_point(UNSCRAPED, "1m", 4)),
                  (301, "Redis 끊김 1분", f"({REDIS_DOWN_1M}) >= 4")]
REDIS_POINTS = [(201, "메모리 ≥ 80%", f"({REDIS_MEM}) >= {REDIS_MEM_WARN}"),
                (202, "재시작", f"round(sum(increase({REDIS_RESTARTS}[1m]))) >= 1"),
                (301, "Redis 끊김 1분", f"({REDIS_DOWN_1M}) >= 4"), (302, "OOM · 거부된 연결", f"({redis_errors('1m')}) > 0"),
                (303, f"CPU ≥ {REDIS_CPU_DANGER:.0%}", f"({REDIS_CPU}) >= {REDIS_CPU_DANGER}")]
SCALE_POINTS = [(100, "확장 중", f"({HPA_DESIRED}) > ({API_READY})"), (201, "Pending 5분", lasting_point(API_PENDING, "5m", 20)),
                (202, "Pod 최대", f"({AT_MAX}) == 1"), (301, "KEDA 스케일러 오류", f"sum(increase({KEDA_ERRORS}[1m])) >= 1")]
PENDING5 = ('count((kube_pod_status_phase{phase="Pending"} == 1) and on(namespace,pod) (time() - kube_pod_created > 300))')
PLATFORM_POINTS = [(201, "5분 넘은 Pending Pod", f"({PENDING5}) > 0"), (301, "애드온 Ready 아님", f"({ADDONS_OK}) < 6"),
                   (302, "system 노드 Ready < 2", f"({SYSTEM_READY}) < 2")]
ALB_POINTS = [(50, "기동 중", STARTING_ALONE), (301, "Ready 0(기동 중 아님)", READY0_BAD)]


def point_code(points):
    """점 단계 코드 하나(라벨 없음) — 참인 조건 중 가장 큰 코드, 없으면 0"""
    parts = ["vector(0)"] + [f'(label_replace(vector({c}), "c", "{c}", "", "") and on() ({cond}))' for c, _, cond in points]
    return f"max({' or '.join(parts)})"


def alive_only(code):
    """이벤트 앱이 수집되는 점만(이벤트 밖은 띠를 그리지 않는다)"""
    return f"({code}) and on() count(up{{{JOB}}})"


def level_of(code):
    """코드 → 단계(LEVELS 값) — 50 기동 중 = 0.5, 100 진행 중 = 1, 2xx 주의 = 2, 3xx 위험 = 3. 순서가 1~24 라 0.5 단위 반올림 한 번"""
    return f"round(({code}) / 100, 0.5)"


def app_tile():
    """앱 Pod 칸 — 최근 5분 안 점 단계의 최악과 그 이유(부제: 이유 · 값 · 원본 샘플 또는 점 시각). 이유가 없으면 Ready · p95 · 5xx"""
    reasons = []
    for code, _, cond, v, w, at, tpl in APP_REASONS:
        t = at or first_point(cond)
        nums = [("v", or_dash(v)), ("w", or_dash(w or "vector(-1)")), ("hh", f"hour({t} + 32400)"), ("mm", f"minute({t} + 32400)")]
        if HMS in tpl:  # 초까지는 포화 이유만(원본 샘플 시각) — 시각 식이 이유 조건을 한 번 더 담아 쿼리가 길어진다
            nums.append(("ss", f"floor({t} + 32400) % 60"))
        reasons.append(text_labels(f'(label_replace(vector({code}), "r", "{code}", "", "") and on() {ever(cond)})', nums, [],
                                   keep=("v", "w", "hh", "mm", "ss"), pad=("hh", "mm", "ss"), dash=("v", "w")))
    blue = text_labels(f'(label_replace(vector(50), "r", "50", "", "") and on() ({APP_STARTING[2]}))',
                       [("v", f"count({STARTING})")], [], keep=("v",))
    none = 'label_replace(vector(0), "r", "0", "", "")'
    top = f"topk(1, {' or '.join(reasons + [blue, none])})"
    base = [("rr", f"round({rmin(READY_OK)})"), ("mx", f"round({rl(HPA_MAX)})"), ("p", P95_MS), ("e", ERR_PCT)]
    srcs = ["r", "v", "w", "hh", "mm", "ss", "rr", "mx", "p", "e"]
    rules = [("(.*);(.*);(.*);(.*);(.*);(.*);(.*);(.*);(.*);(.*)", "${7}/${8} · p95 ${9}ms · 5xx ${10}%"),
             ("(.*);(.*);(.*);(.*);(.*);(.*);(.*);(.*);–;(.*)", "${7}/${8} · p95 – · 5xx ${9}%"),
             ("(.*);(.*);(.*);(.*);(.*);(.*);(.*);(.*);(.*);–", "${7}/${8} · p95 ${9}ms · 5xx –"),
             ("(.*);(.*);(.*);(.*);(.*);(.*);(.*);(.*);–;–", "${7}/${8} · 요청 없음"),
             ("(50);(.*);(.*);(.*);(.*);(.*);(.*);(.*);(.*);(.*)", "기동 중 ${2} · Ready ${7}/${8}")]
    for code, *_, tpl in APP_REASONS:
        rules.append((f"({code});(.*);(.*);(.*);(.*);(.*);(.*);(.*);(.*);(.*)", tpl))
    labeled = text_labels(f"({level_of(top)}) and on() {ALIVE_REC}", [(n, or_dash(e)) for n, e in base],
                          [("sub", srcs, rules)], dash=[n for n, _ in base])
    quiet = f'(label_replace(vector(NaN), "sub", "{QUIET}", "", "") and on() {ALIVE})'
    desc = ("위험 = 30초 넘은 포화(CPU 스로틀 ≥ 50% 또는 Tomcat 바쁜 스레드가 최대인 15초 점 3개 연속) · 포화와 영향(p95 ≥ 500ms · 5xx ≥ 1%)이 "
            f"1분 안에 같이 · 5xx ≥ 2% · p95 ≥ 2초(발급 · 번호표 중 높은 쪽) · Hikari 타임아웃 · OOMKilled · 메모리 ≥ 85%. 주의 = 순간 포화(스로틀 ≥ "
            f"{THROTTLE_DANGER:.0%} · Tomcat 스레드 풀이 최대에 닿음(config_max, 풀은 몰림 뒤에도 남아 15초 수집이 놓치지 않는다) · 바쁜 스레드 = 최대) · "
            "5xx ≥ 1% · p95 ≥ 500ms · Pod 최대(Ready = KEDA 최대) · 재시작 · Hikari 대기. 기동 중 Pod(생성 3분 안 처음 Ready 전, 스로틀은 Ready 뒤 "
            "1분까지)는 판정에서 빼고 지금 기동 중이면 파랑 '기동 중'. 부제 = 칸을 정한 이유 · 값 · 시각(순간 포화는 원본 샘플 시각, 한국), 이유가 "
            "없으면 Ready(+기동 중) 최소 / KEDA 최대 · p95 · 5xx 최대")
    return status_tile("앱 Pod", f"{desc}. {WORST}", 3, [prom(f'{labeled} or on() {quiet} or on() '
                                                             f'label_replace(vector(NaN), "sub", "{EMPTY}", "", "")', instant=True, table=True)])


def tiles():
    up_sum = f"sum(up{{{JOB}}})"
    collect = gated_tile("수집", "Ready api Pod 가 1분 넘게 수집되지 않으면(up) 주의, redis_up · redis-exporter up 이 0 인 채 1분 이어지면 위험"
                         "(Console 'Redis 연결 끊김' — 이벤트 정리 중(issuance Deployment 삭제 표시 · 0 으로 줄임)은 빼서 종료 잡음은 울리지 않는다) — "
                         "끊기면 모든 패널이 비어 장애처럼 보인다. 부제 = 지금 앱 up / Ready · redis_up 최근 5분 최소(정리 중 제외)",
                         worst(warn=[lasting(UNSCRAPED, "1m", 4)], danger=[REDIS_DOWN_LASTED]),
                         [("u", f"round({rl(up_sum)})"), ("r", f"round({rl(API_READY)})"), ("x", rmin(f"({REDIS_UP}) unless on() {CLEANUP}"))],
                         [("sub", ["u", "r", "x"], [("(.*);(.*);(.*)", "앱 up ${1}/${2} · redis_up ${3}")])])
    cf = {"DistributionId": CF["DistributionId"], "Region": "Global"}
    edge = sql_tile("엣지 (공용)", f"CloudFront(배포 하나 · 모든 테넌트 합) 5xx 비율 1분 최대 — 주의 1% · 위험 2%(Console 5xx 기준). 분당 요청 "
                    f"{CW_MIN_REQ}건 미만인 분은 판정 · 최대에서 뺀다 — 입장 전 health 요청에 api-gate 가 준 503 한두 건이 50% 로 잡혀서(그런 분만 "
                    "있으면 '–'). 건수 = 6분 안 5xx 합(모든 분). api-gate Function 오류(실행 · 검증) · KVS 읽기 오류 1 이상 주의, 스로틀 1 이상 "
                    "위험. 컴퓨트(실행 시간 ÷ 한도, 평소에도 34~78%)는 판정하지 않고 숫자만 — 5xx 가 1% 이상 · 100건 이상이거나 오류가 "
                    "있으면 부제에서 뺀다(한 줄에 들게 — 컴퓨트는 ④ api-gate 줄). CloudWatch us-east-1 1분, 범위에 이 이벤트가 있을 때만", [
                        cw("AWS/CloudFront", "5xxErrorRate", cf, "Average", "5xx", period="60", ds=CW_USE1, hide=True),
                        cw("AWS/CloudFront", "FunctionComputeUtilization", API_GATE, "Maximum", "컴퓨트", period="60", ds=CW_USE1, hide=True),
                        cw("AWS/CloudFront", "FunctionExecutionErrors", API_GATE, "Sum", "실행 오류", period="60", ds=CW_USE1, hide=True),
                        cw("AWS/CloudFront", "FunctionValidationErrors", API_GATE, "Sum", "검증 오류", period="60", ds=CW_USE1, hide=True),
                        cw("AWS/CloudFront", "FunctionThrottles", API_GATE, "Sum", "스로틀", period="60", ds=CW_USE1, hide=True),
                        cw("AWS/CloudFront", "KvsReadErrors", API_GATE, "Sum", "KVS 오류", period="60", ds=CW_USE1, hide=True),
                        cw("AWS/CloudFront", "Requests", cf, "Sum", "요청", period="60", ds=CW_USE1, hide=True)],
                    {"e5": busy_max("{0}", "{6}", where=CW_RECENT_CV), "n5": cf_5xx_count("{0}", "{6}", CW_RECENT_CV), "cu": agg("MAX", 1),
                     "fe": f"{agg('SUM', 2)} + {agg('SUM', 3)}", "th": agg("SUM", 4), "kv": agg("SUM", 5)},
                    level_sql([f"COALESCE(e5, 0) >= {ERR_DANGER_PCT:g}", "th >= 1"], [f"COALESCE(e5, 0) >= {ERR_WARN_PCT:g}", "fe >= 1", "kv >= 1"]),
                    f"CONCAT('5xx ', {pct_or_dash('e5')}, ' · ', CAST(n5 AS SIGNED), '건', "
                    "CASE WHEN fe + kv > 0 THEN CONCAT(' · 오류 ', CAST(fe + kv AS SIGNED)) "
                    f"WHEN n5 >= 100 OR COALESCE(e5, 0) >= {ERR_WARN_PCT:g} THEN '' "
                    "ELSE CONCAT(' · 컴퓨트 ', CAST(ROUND(cu) AS SIGNED), '%') END)")  # 컴퓨트(숫자만)는 5xx · 오류가 조용할 때만 — 칸 부제 한 줄
    alb = sql_tile("ALB 대상 그룹", "이 테넌트 발급 대상 그룹(이름에 이벤트 id 가 없어 테넌트 토큰 + 시간 범위 — 같은 테넌트 이벤트가 겹치면 섞임). "
                   "위험 = ALB 가 직접 만든 5xx(ELB 5xx — ALB 전체, 대상 없음 · 응답 없음) 1 이상 · 대상 5xx ÷ 요청 ≥ 2% · p99 ≥ 2초 · Ready 0 인데 "
                   "기동 중이 아닌 Pod 가 있음. 주의 = 대상 5xx 1분 1 이상 · p99 ≥ 500ms. p99 = 대상 그룹 요청이 분당 "
                   f"{CW_MIN_REQ}건 이상인 분의 1분 최대(적은 분은 느린 한 건이 곧 p99 라 뺀다, 그런 분만 있으면 '–'). 지금 Ready 0 이고 기동 중 "
                   "Pod(생성 3분 안 처음 Ready 전)만 있으면 파랑 '기동 중'. Ready = Prometheus(readiness gate 로 ALB 정상 대상과 같다). 부제(한 줄) = "
                   "Ready(+기동 중) 최소 / KEDA 최대 · 5xx 6분 합(ELB + 대상) · p99", [
                       cw("AWS/ApplicationELB", "HTTPCode_ELB_5XX_Count", TG, "Sum", "ELB 5xx", period="60", hide=True),
                       cw_expr(f"SUM({tg_search('HTTPCode_Target_5XX_Count', 'Sum')})", "대상 5xx", period="60", hide=True),
                       cw_expr(f"SUM({tg_search('RequestCount', 'Sum')})", "요청", period="60", hide=True),
                       cw_expr(f"MAX({tg_search('TargetResponseTime', 'p99')})", "p99", period="60", hide=True),
                       sql_input(rmin(READY_OK)), sql_input(rl(HPA_MAX)), sql_input(f"{ever(READY0_BAD)} * 1"), sql_input(STARTING_ALONE)],
                   {"elb": agg("SUM", 0), "t5m": agg("MAX", 1), "t5": agg("SUM", 1), "req": agg("SUM", 2),
                    "p99": busy_max("{3}", "{2}", where=CW_RECENT_CV),
                    "ready": agg("MAX", 4, "NULL", recent=False), "mx": agg("MAX", 5, "NULL", recent=False),
                    "bad": agg("MAX", 6, recent=False), "st": agg("MAX", 7, recent=False)},
                   level_sql(["elb >= 1", f"(req > 0 AND t5 / req >= {ERR_DANGER:g})", f"COALESCE(p99, 0) >= {P95_DANGER}", "bad >= 1"],
                             ["t5m >= 1", f"COALESCE(p99, 0) >= {P95_WARN}"], starting="st > 0"),
                   "CASE WHEN st > 0 THEN CONCAT('기동 중 ', CAST(st AS SIGNED), ' · Ready ', COALESCE(CAST(ready AS SIGNED), '–'), '/', "
                   "COALESCE(CAST(mx AS SIGNED), '–')) ELSE "
                   "CONCAT(COALESCE(CAST(ready AS SIGNED), '–'), '/', COALESCE(CAST(mx AS SIGNED), '–'), ' · 5xx ', "
                   "CAST(elb + t5 AS SIGNED), ' · p99 ', COALESCE(CONCAT(CAST(ROUND(p99 * 1000) AS SIGNED), 'ms'), '–')) END")
    app = app_tile()
    redis = gated_tile("Redis", "위험 = redis_up · redis-exporter up 0 이 1분 이어짐(수집 칸과 같다 — 이벤트 정리 중 제외) · OOM · 거부된 연결 · "
                       f"CPU ≥ {REDIS_CPU_DANGER:.0%}(단일 스레드 1코어). 주의 = 메모리 ≥ {REDIS_MEM_WARN:.0%}(Console) · 재시작. 부제 = 최근 5분 최대(연결은 지금)",
                       worst(warn=[f"{rk(REDIS_MEM)} >= {REDIS_MEM_WARN}", f"round(sum(increase({REDIS_RESTARTS}[{WIN}s]))) >= 1"],
                             danger=[REDIS_DOWN_LASTED, f"{rk(redis_errors('1m'))} > 0", f"{rk(REDIS_CPU)} >= {REDIS_CPU_DANGER}"]),
                       [("c", f"round({rk(REDIS_CPU)} * 100)"), ("m", f"round({rk(REDIS_MEM)} * 100)"),
                        ("n", f"round({rl(f'max(redis_connected_clients{{{EV}}})')})")],
                       [("sub", ["c", "m", "n"], [("(.*);(.*);(.*)", "CPU ${1}% · 메모리 ${2}% · 연결 ${3}")])])
    rds_dims = {"DBInstanceIdentifier": RDS}
    warn_conn, danger_conn = round(RDS_MAX_CONNECTIONS * RDS_CONN_WARN), round(RDS_MAX_CONNECTIONS * RDS_CONN_DANGER)
    rds = sql_tile("RDS (공용)", f"{RDS}(모든 테넌트 공용) — 위험 = 연결 ≥ {danger_conn}(max_connections {RDS_MAX_CONNECTIONS} 의 "
                   f"{RDS_CONN_DANGER:.0%}), 주의 = CPU ≥ {RDS_CPU_WARN}%(Console) · 연결 ≥ {warn_conn}({RDS_CONN_WARN:.0%}). 쓰기 지연은 판정하지 "
                   "않고 숫자만. 1분 최대, CloudWatch 서울, 범위에 이 이벤트가 있을 때만", [
                       cw("AWS/RDS", "CPUUtilization", rds_dims, "Average", "CPU", period="60", hide=True),
                       cw("AWS/RDS", "DatabaseConnections", rds_dims, "Maximum", "연결", period="60", hide=True),
                       cw("AWS/RDS", "WriteLatency", rds_dims, "Average", "쓰기 지연", period="60", hide=True)],
                   {"cpu": agg("MAX", 0), "conn": agg("MAX", 1), "wl": agg("MAX", 2)},
                   level_sql([f"conn >= {danger_conn}"], [f"cpu >= {RDS_CPU_WARN}", f"conn >= {warn_conn}"]),
                   "CONCAT('CPU ', CAST(ROUND(cpu) AS SIGNED), '% · 연결 ', CAST(conn AS SIGNED), ' · 쓰기 ', "
                   "FORMAT(wl * 1000, 1), 'ms')")
    ready_at = f"max by (pod) (last_over_time(kube_pod_status_ready_time{{{NS}}}[$__range]))"
    slow = f"(({startup_scaled()} >= {STARTUP_WARN}) and on(pod) ({ready_at} > time() - {WIN}))"  # 최근 5분 안에 Ready 가 된 느린 확장 Pod
    scale_level = worst(progress=[f"{rl(HPA_DESIRED)} > {rl(API_READY)}"],
                        warn=[lasting(API_PENDING, "5m", 20), f"{rk(AT_MAX)} == 1", f"count({slow}) >= 1"],
                        danger=[f"sum(increase({KEDA_ERRORS}[{WIN}s])) >= 1"])
    scale = gated_tile("확장", "진행 중(파랑) = 지금 KEDA 목표 > Ready. 주의 = Pending 이 5분 넘게 이어짐(Console) · Pod 최대 · 확장 Pod 기동(생성 → "
                       f"Ready) {STARTUP_WARN}초 이상 — 준비(WF2-2) 때 HPA 최소 복제 수만큼 먼저 뜬 Pod 는 뺀다(생성 순서). 위험 = KEDA 스케일러 오류(10-29 이후 "
                       "이벤트만 수집). 부제 = 지금 값, 기동 때문에 주의면 그 이유", scale_level,
                       [("l", scale_level), ("d", f"round({rl(HPA_DESIRED)})"), ("r", f"round({rl(API_READY)})"),
                        ("p", f"round({rl(API_PENDING)})"), ("s", f"count({slow}) or on() vector(0)"), ("m", f"round(max({startup_scaled()}))")],
                       [("sub", ["l", "d", "r", "p", "s", "m"], [
                           ("(.*);(.*);(.*);(.*);(.*);(.*)", "KEDA 목표 ${2} · Ready ${3} · Pending ${4}"),
                           ("(.*);(.*);(.*);0;(.*);(.*)", "KEDA 목표 ${2} · Ready ${3}"),  # Pending 은 있을 때만 — 칸 부제 한 줄
                           ("2;(.*);(.*);(.*);([1-9][0-9]*);(.*)", f"확장 Pod 기동 {STARTUP_WARN}초 넘음 ${{4}}개 · 최대 ${{5}}초")])])
    platform = status_tile("플랫폼", "클러스터 공용 — 위험 = 애드온(KEDA · Karpenter · LBC · ESO · ArgoCD · Prometheus) 중 Ready 가 아닌 것 · "
                           f"system 노드 Ready < 2, 주의 = 5분 넘은 Pending Pod(클러스터 전체). 이벤트와 상관없이 늘 보인다. 자세히는 Tetra / 플랫폼. {WORST}", 3, [
                               prom(text_labels(worst(warn=[f"max_over_time(({PENDING5})[{WIN}s:1m]) > 0"],
                                                      danger=[f"min_over_time(({ADDONS_OK})[{WIN}s:1m]) < 6",
                                                              f"min_over_time(({SYSTEM_READY})[{WIN}s:1m]) < 2"]),
                                                [("a", f"last_over_time(({ADDONS_OK})[{WIN}s:1m])"),
                                                 ("s", f"last_over_time(({SYSTEM_READY})[{WIN}s:1m])")],
                                                [("sub", ["a", "s"], [("(.*);(.*)", "애드온 ${1}/6 · system 노드 ${2}")])]),
                                    instant=True, table=True)])
    return [collect, edge, alb, app, redis, rds, scale, platform]


# ---------- 주의 · 위험 이력 (HTML graphics) — 범위 안 계층별 점 단계 띠 8줄 + 기록 목록 ----------
HISTORY_LAYERS = ["수집", "엣지 (공용)", "ALB 대상 그룹", "앱 Pod", "Redis", "RDS (공용)", "확장", "플랫폼"]


def history_panel():
    """Prometheus 계층은 점 단계 코드(15초), CloudWatch 계층(엣지 · ALB · RDS)은 1분 재료를 JS 가 칸과 같은 기준으로 판정한다
    (ALB 는 Prometheus 부분 — Ready 0 · 기동 중 — 과 합친다). 기준 숫자 · 이유 이름은 codeData 로 넘긴다(한 곳 = event_common · 이 파일)"""
    use1 = {"period": "60", "ds": CW_USE1}
    seoul = {"period": "60"}
    rds_dims = {"DBInstanceIdentifier": RDS}
    cf = {"DistributionId": CF["DistributionId"], "Region": "Global"}
    def win(expr, legend):  # Prometheus 계층 = 범위 끝에서 이력 창만큼의 instant 서브쿼리(이벤트 시작 ~ 범위 끝, 15초 점 — 변수 hist_w)
        return prom(f"({expr})[$hist_w]", legend, instant=True)

    inputs = {  # 이름 → 쿼리 (codeData.keys = refId → 이름)
        "c_collect": win(alive_only(point_code(COLLECT_POINTS)), "수집"),
        "c_app": win(alive_only(point_code([APP_STARTING] + [(c, n, cond) for c, n, cond, *_ in APP_REASONS])), "앱 Pod"),
        "c_redis": win(alive_only(point_code(REDIS_POINTS)), "Redis"),
        "c_scale": win(alive_only(point_code(SCALE_POINTS)), "확장"),
        "c_platform": win(point_code(PLATFORM_POINTS), "플랫폼"),  # 클러스터 공용 — 늘
        "c_alb": win(alive_only(point_code(ALB_POINTS)), "ALB"),
        "v_thr": win(THROTTLE_RUN, "스로틀"), "v_pool": win(POOL_FULL, "풀 최대 Pod"),
        "v_pods": win(f"count(up{{{JOB}}})", "Pod"), "v_busy": win(f"max({TOMCAT_BUSY})", "바쁜 스레드"),
        "v_p95": win(P95_EITHER, "p95"), "v_err": win(ERR_NOW, "5xx"),
        "alive": win(f"max(up{{{JOB}}})", "앱 up"),
        "ev_start": prom(EV_RANGE[0], instant=True),  # 이벤트 시작(ms) — 트래픽 라이브 Q 와 같은 식, 띠 · 목록의 왼쪽 끝
        "cf5": cw("AWS/CloudFront", "5xxErrorRate", cf, "Average", "CF 5xx", **use1),
        "cfreq": cw("AWS/CloudFront", "Requests", cf, "Sum", "CF 요청", **use1),
        "fexe": cw("AWS/CloudFront", "FunctionExecutionErrors", API_GATE, "Sum", "실행 오류", **use1),
        "fval": cw("AWS/CloudFront", "FunctionValidationErrors", API_GATE, "Sum", "검증 오류", **use1),
        "fthr": cw("AWS/CloudFront", "FunctionThrottles", API_GATE, "Sum", "스로틀", **use1),
        "kvs": cw("AWS/CloudFront", "KvsReadErrors", API_GATE, "Sum", "KVS 오류", **use1),
        "elb5": cw("AWS/ApplicationELB", "HTTPCode_ELB_5XX_Count", TG, "Sum", "ELB 5xx", **seoul),
        "t5": cw_expr(f"SUM({tg_search('HTTPCode_Target_5XX_Count', 'Sum')})", "대상 5xx", **seoul),
        "req": cw_expr(f"SUM({tg_search('RequestCount', 'Sum')})", "요청", **seoul),
        "p99": cw_expr(f"MAX({tg_search('TargetResponseTime', 'p99')})", "p99", **seoul),
        "rds_cpu": cw("AWS/RDS", "CPUUtilization", rds_dims, "Average", "RDS CPU", **seoul),
        "rds_conn": cw("AWS/RDS", "DatabaseConnections", rds_dims, "Maximum", "RDS 연결", **seoul),
    }
    targets = list(inputs.values())
    keys = dict(zip(sql_refs(*targets), inputs))
    reasons = {"collect": COLLECT_POINTS, "app": [APP_STARTING] + [(c, n, cond) for c, n, cond, *_ in APP_REASONS],
               "redis": REDIS_POINTS, "scale": SCALE_POINTS, "platform": PLATFORM_POINTS, "alb": ALB_POINTS}
    code = {"keys": keys, "empty": EMPTY, "layers": HISTORY_LAYERS,
            "reasons": {k: {str(c): n for c, n, _ in v} for k, v in reasons.items()},
            "levels": {str(v): [t, c] for v, t, c in LEVELS},
            "cw_min_req": CW_MIN_REQ, "err_warn_pct": ERR_WARN_PCT, "err_danger_pct": ERR_DANGER_PCT, "err_warn": ERR_WARN,
            "err_danger": ERR_DANGER, "p95_warn": P95_WARN, "p95_danger": P95_DANGER, "rds_cpu_warn": RDS_CPU_WARN,
            "rds_conn_warn": round(RDS_MAX_CONNECTIONS * RDS_CONN_WARN), "rds_conn_danger": round(RDS_MAX_CONNECTIONS * RDS_CONN_DANGER),
            "throttle": THROTTLE_DANGER, "cw_lag": 180, "cw_period": CW_PERIOD, "rows": 6}  # cw_period — 끝나지 않은 분은 뺀다(cw_done)
    p = html_graphics("주의 · 위험 이력", "이벤트 시작 ~ 범위 끝의 계층마다 단계 띠(정상 초록 · 기동 중 · 진행 중 파랑 · 주의 노랑 · 위험 빨강, 위 계층 "
                      "상태 칸과 같은 기준)와 기록 목록(주의 · 위험 구간 — 시작 시각 · 계층 · 등급 · 이유 · 길이, 최근이 위). 고른 범위가 이벤트 중간부터여도 "
                      "그 앞 기록이 남고(띠의 범위 시작 앞은 옅게), 범위 끝을 옮기면 기록이 쌓인다. 이벤트 시작 = 위 링크 '이벤트 전체'의 시작(데이터 구간 "
                      "시작 − 5분), 범위에 이벤트가 없으면 고른 범위. Prometheus 계층(수집 · 앱 Pod · Redis · 확장 · 플랫폼 · ALB 의 Ready)은 15초 점, "
                      f"CloudWatch 계층(엣지 · ALB · RDS)은 1분(범위 끝까지 끝난 분만) — 분당 요청 {CW_MIN_REQ}건 미만인 분은 비율 · p99 판정에서 빼고, 지금 모드에서 끝 3분은 "
                      "아직 안 들어왔을 수 있어 회색. CloudWatch 계층은 지금 모드(상대 범위)만 이벤트 시작부터 읽고, 지난 범위(절대 범위 — Grafana 가 패널 "
                      "시간 덮어쓰기를 하지 않는다)는 고른 범위만 — 그 앞은 회색, 기록은 위 링크 '이벤트 전체'로. 이유 값 = 그 구간 최대(앱 Pod 순간 포화는 칸 "
                      "부제에 원본 샘플 시각). 길이 = 이어진 점 수 × 간격. 패널 플러그인 HTML graphics — JS 는 이 저장소 tetra/htmlgraphics/", 16, targets,
                      {"html": "htmlgraphics/history.html", "css": "htmlgraphics/history.css",
                       "onInit": "htmlgraphics/history.init.js", "onRender": "htmlgraphics/history.render.js"}, code)
    p["timeFrom"] = "${hist_w:text}"  # 지금 모드 = 'W초'(CloudWatch 계층도 이벤트 시작부터), 지난 범위 = '-'(잘못된 값 → 패널 범위 그대로)
    p["hideTimeOverride"] = True
    return p


# ---------- 자원 지도 (HTML graphics) — 이 이벤트 발급 Pod · app · redis · system 풀 노드(공용)를 육각형 하나씩, 한 덩어리 ----------
# 2026-11-05 ② 의 벌집 4개(polystat — Pod CPU · 풀별 노드 CPU)를 바꿨다. 식은 그 벌집 그대로(Pod CPU ÷ requests · 노드 실사용 · 생긴 지 10분)이고,
# 값만 범위 최대(Pod) · 끝 값(노드)에서 칸과 같은 E 규칙 — 범위 끝 기준 최근 5분 안 최악, 파랑(기동 중 Pod · 새 노드)은 지금 — 으로 바꿨다
POD_CPU_DANGER = 0.95  # Pod CPU ÷ requests 위험(2026-11-05 제안) — requests = limits(1코어, Guaranteed)라 100% 가 끝. 1분 평균 95% = 1분 내내
# 한도에 붙어 있다(CFS 스로틀이 늘 난다 — 앱 Pod 칸의 '30초 넘은 포화'와 같은 뜻). 주의는 라이브 Pod 테두리와 같은 BUSY 80%
NODE_WARN, NODE_DANGER = (s["value"] for s in USAGE["steps"][1:])  # 노드 실사용 주의 70% · 위험 85%(플랫폼 ② 노드 막대와 같다)
NODE_YOUNG = 600  # 초 — 생긴 지 10분 안 = 새 노드(파랑). 부팅 · 이미지 받기 CPU(80~90%, 이벤트 13)는 판정에서 뺀다
MAP_POOLS = ["app", "redis", "system"]  # 가운데 Pod 다음 차례(같은 풀끼리 붙는다)
NODE_MEMBER = ('max by (node, label_tetra_io_pool) (kube_node_labels{label_tetra_io_pool=~"' + "|".join(MAP_POOLS) + '"})')
NODE_USED = f'max by (node) (label_replace({NODE_CPU}, "node", "$1", "nodename", "(.*)"))'  # 플랫폼 ② 노드 막대와 같은 식 — 라벨 node 만
NODE_YOUNG_AT = f"((time() - max by (node) (kube_node_created)) < {NODE_YOUNG})"  # 서브쿼리 안이면 그 점 시각 기준
NODE_CREATED = f"(max by (node) (kube_node_created) * on(node) group_left(label_tetra_io_pool) {NODE_MEMBER})"  # 값 = 생긴 시각(초)
POD_READY_OK = f"(({POD_CPU}) and on(pod) ({POD_READY} == 1)) unless on(pod) {STARTING_RATE}"  # 예전 Pod 벌집 식 — 기동(처음 Ready + 1분) 뺀다
POD_SEEN = f'max by (pod) (kube_pod_created{{{NS}}} * on(namespace,pod) group_left() {pods("api")})'  # 값 = 생성 시각(초) — 놓는 차례
# Pod 별 순간 포화(2026-11-05 수정 1) — 앱 Pod 칸 점 조건(A1 · A3 · D)을 Pod 마다: THROTTLE_RUN · BUSY_FULL · POOL_HIT 의 max · count 를 by (pod) 로.
# 순간 포화 = 주의(206 · 207 · 208), 같은 Pod 가 15초 점 SAT_POINTS 개 연속 = 위험(307 · 308 — 칸은 Pod 를 가리지 않고 잰다).
# 영향(p95 · 5xx)은 Pod 별 값이 아니라 칸에만. Pod 상태 = CPU 기준과 이것 중 나쁜 쪽. 코드 · 이름은 APP_REASONS 와 같다
P_THR = f"max by (pod) (({POD_THROTTLE}) unless on(pod) {STARTING_RATE})"  # Pod 별 CPU 스로틀(기동 + 1분 뺀다)
P_BUSY = f"max by (pod) (({TOMCAT_BUSY} >= bool on(pod) {TOMCAT_MAX}) unless on(pod) {STARTING})"  # 1 = 바쁜 스레드 = 최대
P_POOL = (f"max by (pod) ((({TOMCAT_CUR} >= on(pod) {TOMCAT_MAX}) unless on(pod) ({TOMCAT_CUR} offset 15s >= on(pod) {TOMCAT_MAX} offset 15s)) "
          f"unless on(pod) {STARTING})")  # 풀이 최대에 닿은 순간(15초 전엔 아님)


def p_lasting(flag):
    """Pod 별 flag(1/0)가 15초 점 SAT_POINTS 개 연속 1 — event_common.lasting_points 의 Pod 별(on() 없이 pod 로 맞춘다)"""
    w = f"[{15 * SAT_POINTS}s:15s]"
    return f"((min_over_time(({flag}){w}) == 1) and (count_over_time(({flag}){w}) >= {SAT_POINTS}))"


P_SAT = [(206, f"{P_THR} >= {THROTTLE_DANGER}"), (207, f"{P_BUSY} == 1"), (208, P_POOL),
         (307, p_lasting(f"{P_THR} >= bool {THROTTLE_DANGER}")), (308, p_lasting(P_BUSY))]
P_SAT_CODE = "max by (pod) (" + " or ".join(f'label_replace(({e}) * 0 + {c}, "c", "{c}", "", "")' for c, e in P_SAT) + ")"  # 점마다 가장 큰 코드
P_SAT_AT = {"208": "pool", "207": "busy", "308": "busy", "206": "thr_t", "307": "thr_t"}  # 이유 시각 · 값을 읽을 pod_why 의 r


def p_raw_first(cur):
    """Pod 별 — cur 가 최대(config_max)인 가장 이른 원본 샘플 시각(최근 5분) — 칸의 raw_first 를 Pod 마다"""
    return f"min by (pod) (min_over_time((timestamp({cur}) and on(pod) ({cur} >= on(pod) {TOMCAT_MAX}))[{WIN}s:15s]))"


P_THR_AT = f"min_over_time((timestamp({P_THR} >= {THROTTLE_DANGER})){REC})"  # 스로틀이 처음 50% 를 넘은 15초 점(칸 206 과 같다)
P_WHY = " or ".join(f'label_replace({e}, "r", "{r}", "", "")' for r, e in [
    ("pool", p_raw_first(TOMCAT_CUR)), ("busy", p_raw_first(TOMCAT_BUSY)), ("thr_t", P_THR_AT),
    ("thr", f"{rk(P_THR)} and on(pod) {P_THR_AT}")])  # 이유 시각(초) · 스로틀 최대(넘은 Pod 만)
RESOURCE_MAP_QUERIES = {  # 이름 → instant 쿼리(범위 끝에서 한 번). 최근 5분 = REC([300s:15s]) — 칸과 같은 창
    "alive": ALIVE,  # 범위 안에 이벤트 앱이 있었다(없으면 빈 상태 글자)
    "alive_rec": ALIVE_REC,  # 최근 5분 안에 있었다(없으면 Pod 자리에 QUIET)
    "pod_seen": short_pod(rk(POD_SEEN)),  # 최근 5분 안에 있던 api Pod
    "pod_cpu": short_pod(f"max by (pod) ({rk(POD_READY_OK)})"),  # Pod CPU ÷ requests 최근 5분 최대
    "pod_ready": short_pod(f"{POD_READY} or on(pod) ({POD_SEEN} * 0 - 1)"),  # 지금 Ready 1 · 아님 0 · Ready 조건 없음 -1(노드를 기다리는
    # Pending — kube_pod_status_ready 가 아직 없다, 이벤트 20 13:07:30 Pod 5개) — 줄이 없으면 지금은 없는 Pod
    "pod_starting": short_pod(f"max by (pod) ({STARTING})"),  # 지금 기동 중(생성 3분 안 처음 Ready 전 — 칸과 같은 D)
    "pod_sat": short_pod(f"max by (pod) ({rk(P_SAT_CODE)})"),  # Pod 별 포화 코드 최근 5분 최대(206 ~ 208 주의 · 307 · 308 위험)
    "pod_why": short_pod(P_WHY),  # 포화 이유 시각 · 스로틀 값(라벨 r)
    "node_seen": f"max by (node, label_tetra_io_pool) ({rk(NODE_CREATED)})",  # 최근 5분 안에 있던 풀 노드(값 = 생긴 시각)
    "node_now": NODE_CREATED,  # 지금 있는 풀 노드 — 생긴 지 10분 안이면 새(파랑, JS 가 범위 끝과 비교)
    "node_cpu": f"max by (node) ({rk(f'({NODE_USED} unless on(node) {NODE_YOUNG_AT}) and on(node) {NODE_MEMBER}')})",  # 새 노드 구간 뺀 최근 5분 최대
}


def resource_map():
    targets = [prom(e, instant=True) for e in RESOURCE_MAP_QUERIES.values()]
    code = {"keys": dict(zip(sql_refs(*targets), RESOURCE_MAP_QUERIES)), "empty": EMPTY, "quiet": QUIET, "pools": MAP_POOLS,
            "pod_warn": BUSY, "pod_danger": POD_CPU_DANGER, "node_warn": NODE_WARN, "node_danger": NODE_DANGER, "young": NODE_YOUNG,
            "levels": {"0": "정상", "1": "기동 중 · 새", "2": "주의", "3": "위험"},  # 색은 resource_map.css(rm-s* · rm-c*)
            "sat": {str(c): n for c, n, *_ in APP_REASONS if str(c) in P_SAT_AT}, "sat_at": P_SAT_AT,  # 포화 이유 이름 = 앱 Pod 칸
            "max_r": 44}
    return html_graphics("자원 지도", "이 이벤트 발급 Pod 와 app · redis · system 풀 노드(공용 — 클러스터의 모든 이벤트가 같이 쓴다)를 육각형 하나씩, "
                         "가운데부터 바깥으로 Pod(실선 경계) → app → redis → system(점선 경계) 차례로 쌓는다. 색 = 범위 끝 기준 최근 5분 안 가장 나쁜 "
                         f"값(위 계층 상태 칸과 같은 규칙): Pod = CPU 사용 ÷ requests(1분 rate, requests = limits 1코어 — 주의 ≥ {BUSY:.0%}, 라이브 Pod "
                         f"테두리와 같다 · 위험 ≥ {POD_CPU_DANGER:.0%})와 Pod 별 순간 포화(앱 Pod 칸과 같은 점 조건 — CPU 스로틀 ≥ {THROTTLE_DANGER:.0%} · "
                         "Tomcat 스레드 풀이 최대에 닿음 · 바쁜 스레드 = 최대는 주의, 같은 Pod 가 30초(15초 점 3개) 이어지면 위험, 영향 p95 · 5xx 는 칸에만) 중 "
                         "나쁜 쪽 — 툴팁에 이유와 시각(풀 · 바쁜 스레드는 원본 샘플 시각), 노드 = CPU 실사용(node-exporter 5분 rate, 플랫폼 ② 노드 막대와 같은 식) 주의 ≥ "
                         f"{NODE_WARN:.0%} · 위험 ≥ {NODE_DANGER:.0%}, 그 밖은 정상(회색). 파랑 = 지금 기동 중인 Pod(생성 3분 안 처음 Ready 전) · 생긴 지 "
                         f"{NODE_YOUNG // 60}분 안 노드 — 기동(처음 Ready + 1분) · 새 노드 구간의 CPU 는 판정에서 뺀다. 최근 5분 안에 사라진 Pod · 노드는 "
                         "흐리게. 육각형 글자 = 풀 · 짧은 이름(Pod 이름 끝 조각, 노드 IP 끝 두 자리 — 안 들어가면 풀만), 마우스를 올리면 이름 · 풀 · CPU · "
                         "Ready / 기동 중(Pod) · 생긴 시각(노드). 왼쪽 아래 = 상태별 개수 · 풀 표시. 개수가 늘면 육각형이 작아진다(L 플랜 Pod 32 + 노드까지 "
                         "한 패널). 패널 플러그인 HTML graphics — JS 는 이 저장소 tetra/htmlgraphics/", 10, targets,
                         {"html": "htmlgraphics/resource_map.html", "css": "htmlgraphics/resource_map.css",
                          "onInit": "htmlgraphics/resource_map.init.js", "onRender": "htmlgraphics/resource_map.render.js"}, code)


def watch():
    return row("① 요청 흐름 · 자원 지도 · 계층 상태", [
        line(10, live_flow(), resource_map()), line(2, *tiles())])


# ---------- ② 자원 한계 · 주의 · 위험 이력 ----------
APP_POOL_REQ = (f'sum((kube_pod_container_resource_requests{{resource="cpu"}} {RUNNING}) * on(node) group_left() '
                'kube_node_labels{label_tetra_io_pool="app"}) / sum(kube_node_status_allocatable{resource="cpu"} * on(node) '
                'group_left() kube_node_labels{label_tetra_io_pool="app"})')


def with_at(x):
    """최근 5분 최대 + 라벨 at = ' · HH:MM:SS'(최대에 처음 닿은 15초 점, 한국 시각) — 자원 한계 줄 이름 뒤에 붙인다(최대가 0 이면 시각 없이)
    순위(log2 를 0.1% 단위로 반올림)와 시각을 숫자 하나로 묶어 max_over_time 한 번에(grafana.peak_label 과 같은 방법)"""
    x = nan_free(x)
    m = f"max_over_time(({x}){REC})"
    rank = f"(round(log2(({x}) > 0) * 1000) + 100000) * 1e10 + (2e9 - timestamp(({x}) > 0))"
    at = f"(2e9 - max_over_time(({rank}){REC}) % 1e10)"
    lab = text_labels(m, [("hh", f"hour({at} + 32400)"), ("mm", f"minute({at} + 32400)"), ("ss", f"floor({at} + 32400) % 60")],
                      [("at", ["hh", "mm", "ss"], [("(.*);(.*);(.*)", " · ${1}:${2}:${3}")])], keep=("at",), pad=("hh", "mm", "ss"))
    return f"({lab}) or on() {m}"


LCU_WIN = 900  # 초 — ALB LCU 줄 창. PeakLCUs 는 예약 중 37~60% 분만 들어오고 3~4분 늦어 15분(2026-11-04 조사)
LCU = "ALB LCU Peak ÷ 예약 (공용)"


def saturation():
    nan = " or on() vector(NaN)"  # 값이 없어도 줄은 남긴다(줄마다 빈 글자)
    names = ["Ready Pod", "KEDA 목표", "CPU 스로틀", "Tomcat 스레드 풀", "DB 커넥션", "Redis CPU", "Redis 메모리",
             "RDS 연결 (공용)", LCU, "app 풀 CPU Requests"]
    tomcat_pool = f"max(({TOMCAT_CUR} / on(pod) {TOMCAT_MAX}) unless on(pod) {STARTING})"  # 풀 ÷ 최대 — 100% = 최대에 닿음(몰림 뒤에도 남는다)
    # KEDA 최대(분모) = 범위 안 마지막 값 — 이벤트 정리 때 ScaledObject(HPA)가 Pod 보다 먼저 지워져 끝 5분에 Ready 만 남으면(이벤트 22 '이벤트 전체'
    # 21:07:00 HPA 끝 · 21:07:15 Ready 6) 5분 창 값이 없어 분모가 빠졌다(Ready 6 → 600%, 2026-11-05 수정). 최대는 설정값이라 지난 값이 그대로 맞다.
    # 범위 안에 KEDA 가 아예 없으면 두 줄 모두 비운다(Ready '–' · KEDA 목표 '이벤트 없음'), KEDA 목표만 끝 5분에 없으면 '–'
    kmax = f"last_over_time(({HPA_MAX})[$__range:15s])"
    keda_now = f"(vector(-1) and on() {kmax})"  # KEDA 는 범위에 있었는데 끝 5분에 없다 → '–'
    targets = [prom(f"({with_at(API_READY)}) and on() {kmax}" + nan, names[0], instant=True),
               prom(f"{with_at(HPA_DESIRED)} or on() {keda_now}" + nan, names[1], instant=True),
               prom(with_at(THROTTLE_RUN) + nan, names[2], instant=True), prom(with_at(tomcat_pool) + nan, names[3], instant=True),
               prom(with_at(f"max(hikaricp_connections_active{{{JOB}}})") + nan, names[4], instant=True),
               prom(with_at(REDIS_CPU) + nan, names[5], instant=True), prom(with_at(REDIS_MEM) + nan, names[6], instant=True)]
    rds_dims = {"DBInstanceIdentifier": RDS}
    lb = {"LoadBalancer": ISSUANCE_ALB}
    cw_in = [cw("AWS/RDS", "DatabaseConnections", rds_dims, "Maximum", "RDS 연결", period="60", hide=True),
             cw("AWS/ApplicationELB", "ReservedLCUs", lb, "Maximum", "예약 LCU ÷ 60", period="60", hide=True),
             cw("AWS/ApplicationELB", "PeakLCUs", lb, "Maximum", "Peak LCU", period="60", hide=True),
             sql_input("vector(time())")]
    base = len(targets)
    refs = sql_refs(*(targets + cw_in))
    conn, res, peak, end = refs[base:base + 4]
    end_t = f"(SELECT MAX(__value__) FROM {end})"
    rds_sql = (f"SELECT MAX(__value__) AS `{names[7]}` FROM {conn} "
               f"WHERE UNIX_TIMESTAMP(time) > {end_t} - {CW_WIN} AND {cw_done('time', end_t)}")  # 최근 6분 끝난 분 최대(CloudWatch 칸과 같다)
    # 예약 = 범위 안 마지막 ReservedLCUs × 60(분당 값 = 예약 ÷ 60, 15분 묶음으로 9~25분 늦다). 점이 없거나 마지막 값이 0 이면 예약 없음(NULL).
    # Peak = 최근 15분 PeakLCUs 최대(분 값 그대로 LCU) — 예약은 있는데 Peak 가 없으면 -1('–'). 둘 다 범위 끝까지 끝난 분만(cw_done)
    r_last = f"(SELECT __value__ FROM {res} WHERE {cw_done('time', end_t)} ORDER BY time DESC LIMIT 1)"
    p_max = f"(SELECT MAX(__value__) FROM {peak} WHERE UNIX_TIMESTAMP(time) > {end_t} - {LCU_WIN} AND {cw_done('time', end_t)})"
    lcu_sql = (f"SELECT CASE WHEN COALESCE({r_last}, 0) <= 0 THEN NULL WHEN {p_max} IS NULL THEN -1 "
               f"ELSE {p_max} / ({r_last} * 60) END AS `{LCU}`")
    targets += cw_in + [sql(rds_sql), sql(lcu_sql), prom(with_at(APP_POOL_REQ) + nan, names[9], instant=True)]
    # 줄의 최대 · 단위 꼬리(예: Ready Pod 6 / 12) — 이 패널은 SQL 식이 있어 Prometheus 표 쿼리가 라벨 계열로 오므로(열이 아니다) configFromData 가
    # 읽을 표를 SQL 로 만든다(열 max · unit)
    def of_max_sql(expr, field, match="byName"):
        src = sql_input(expr)
        targets.append(src)
        ref = ref_at(len(targets) - 1)
        targets.append(sql(f"SELECT v AS max, CONCAT('suffix: / ', CAST(v AS SIGNED)) AS unit FROM (SELECT __value__ AS v FROM {ref} "
                           f"WHERE __value__ <> {NONE} ORDER BY v DESC LIMIT 1) t"))  # 값이 없으면 0행(MAX 의 NULL 한 줄은 서버 오류)
        return {"id": "configFromData", "options": {"configRefId": ref_at(len(targets) - 1), "applyTo": {"id": match, "options": field},
                                                    "mappings": [{"fieldName": "max", "handlerKey": "max", "reducerId": "lastNotNull"},
                                                                 {"fieldName": "unit", "handlerKey": "unit", "reducerId": "lastNotNull"}]}}

    keda_t = of_max_sql(kmax, "/^(Ready Pod|KEDA 목표)$/", match="byRegexp")
    hikari_t = of_max_sql(f"max(hikaricp_connections_max{{{JOB}}}) or vector(5)", names[4])
    at_max = {**steps(GREEN, (100, ORANGE)), "mode": "percentage"}  # 최대에 닿으면 주황(Console 주의 'Pod 최대')
    dash = ("mappings", [gray_empty("–")])

    def shown(name):  # 줄 이름 뒤에 최대 시각(라벨 at, 최대가 0 이면 없음)
        return ("displayName", f"{name}${{__field.labels.at}}")

    lcd = bar_lcd("자원 한계", "범위 끝 기준 최근 5분 안 최대(Bar gauge Retro LCD) · 이름 뒤 = 그 최대에 처음 닿은 시각(15초 점, 한국). Ready Pod · KEDA "
                  f"목표 = KEDA 최대 Pod 대비(값 / 최대, 닿으면 주황), CPU 스로틀은 {THROTTLE_DANGER:.0%} 가 끝(PoC R3 포화, 기동 중 Pod 는 Ready 뒤 1분까지 "
                  "뺀다), Tomcat 스레드 풀 = 풀 ÷ 최대 스레드(가장 높은 Pod — 100% = 최대에 닿음, 풀은 몰림 뒤에도 1~3분 남는다), DB 커넥션 = Hikari "
                  f"사용 중 ÷ Pod 당 풀(지표 값, 없으면 5), Redis CPU = 1코어 대비(단일 스레드), RDS 연결 = max_connections {RDS_MAX_CONNECTIONS} 대비(공용 · "
                  "CloudWatch 1분, 최근 6분 끝난 분 최대), ALB LCU = 최근 15분 PeakLCUs 최대 ÷ 예약 LCU(ReservedLCUs × 60 — 발급 ALB 공용, 예약이 없으면 '예약 "
                  f"없음', 예약 값은 15분 묶음으로 늦게 들어온다), app 풀 CPU Requests = Running Pod 요청 ÷ 할당 가능(클러스터 전체 — {APP_POOL_REQ_DANGER:.0%} "
                  "넘으면 다음 Pod 는 새 노드를 기다린다). CloudWatch 줄은 시각을 붙이지 않는다. KEDA 줄은 이벤트(ScaledObject)가 있을 때만 — 밖에서는 "
                  "'–' · '이벤트 없음'. KEDA 최대(분모)는 범위 안 마지막 값 — 이벤트 정리 때 ScaledObject 가 Pod 보다 먼저 지워져 끝 5분에 Ready 만 "
                  "남아도 'Ready n / 최대'(KEDA 목표는 끝 5분에 없으면 '–')", 8, targets,
                  transformations=[keda_t, hikari_t, {"id": "concatenate", "options": {"frameNameMode": "drop"}},  # 줄마다 값 하나 — 한 프레임으로
                                   {"id": "filterFieldsByName", "options": {"exclude": {"pattern": "/^Time/"}}},
                                   {"id": "organize", "options": {"indexByName": {n: i for i, n in enumerate(names)}}}],
                  calc="max", no_value=EMPTY, overrides=[
        by_name(names[0], ("thresholds", at_max), dash, shown(names[0])),
        by_name(names[1], ("thresholds", at_max), ("mappings", [
            {"type": "value", "options": {"-1": {"text": "–", "color": EMPTY_TEXT, "index": 0}}},
            {"type": "special", "options": {"match": "null+nan", "result": {"text": "이벤트 없음", "color": EMPTY_TEXT, "index": 1}}}]), shown(names[1])),
        by_name(names[2], ("max", THROTTLE_DANGER), ("thresholds", steps(GREEN, (0.35, YELLOW), (THROTTLE_DANGER, RED))), dash, shown(names[2])),
        by_name(names[3], ("thresholds", steps(GREEN, (1, YELLOW))), dash, shown(names[3])),  # 최대 도달 = 주의(순간 포화 — 지속은 앱 Pod 칸)
        by_name(names[4], ("thresholds", {**steps(GREEN, (70, YELLOW), (85, RED)), "mode": "percentage"}), dash, shown(names[4])),
        by_name(names[5], ("thresholds", steps(GREEN, (0.7, YELLOW), (REDIS_CPU_DANGER, RED))), dash, shown(names[5])),
        by_name(names[6], ("thresholds", steps(GREEN, (REDIS_MEM_WARN, YELLOW), (0.95, RED))), dash, shown(names[6])),
        by_name(names[7], ("displayName", names[7]), ("unit", f"suffix: / {RDS_MAX_CONNECTIONS}"), ("max", RDS_MAX_CONNECTIONS),
                ("thresholds", steps(GREEN, (round(RDS_MAX_CONNECTIONS * RDS_CONN_WARN), YELLOW),
                                     (round(RDS_MAX_CONNECTIONS * RDS_CONN_DANGER), RED)))),
        by_name(names[8], ("displayName", names[8]), ("thresholds", USAGE), ("mappings", [
            {"type": "value", "options": {"-1": {"text": "–", "color": EMPTY_TEXT, "index": 0}}},
            {"type": "special", "options": {"match": "null+nan", "result": {"text": "예약 없음", "color": EMPTY_TEXT, "index": 1}}}])),
        by_name(names[9], ("thresholds", APP_POOL_REQ_STEPS), ("mappings", [gray_empty("노드 없음")]), shown(names[9]))])
    # Pod · 노드별 CPU 는 ① 자원 지도(예전 이 줄의 벌집 4개), 범위 전체 판정은 오른쪽 이력(띠 왼쪽 · 기록 목록 오른쪽)
    return row("② 자원 한계 · 주의 · 위험 이력", [line(7, lcd, history_panel())])


# ---------- ③ 확장 ----------
DIM = "#2B3A55"  # 0 · 없음 칸
TOP = 60  # 상태 띠 매핑의 최대 수 — app 노드(클러스터 전체). 넘으면 숫자 그대로 회색
TOP_POD = 40  # Pod 줄(KEDA 목표 · Ready · 기동 중 · Pending)의 최대 수 — L 플랜 KEDA 최대 32 위(줄마다 값 하나씩 매핑이라 크게 두면 패널이 커진다)


def scaling():
    headroom = timeseries("확장 여유", "KEDA 목표가 오르면 Ready Pod 가 따라오는지. Ready Pod 가 KEDA 최대(빨간 점선)에 붙어 있으면 더 "
                          "늘리고 싶은데 막힌 것. 요청량(req/s)은 오른쪽 축 — 수집 간격 평균(15초 수집이면 15초 평균, 트래픽 라이브와 같은 식 · KEDA 의 rate "
                          "1분보다 몰림이 크게 보인다). Pod 당 처리량 기준이 정해지면 '부하 vs 처리 가능량'으로 바꾼다", 12, [
                              prom(HPA_DESIRED, "KEDA 목표"), prom(API_READY, "Ready Pod"), prom(HPA_MAX, "KEDA 최대"),
                              prom(f"{req_peak()} or on() {present()}", "요청량")],
                          count=True, step=True, no_value=EMPTY, overrides=[
                              ref_line("KEDA 목표"), series("Ready Pod", GREEN, fill=20), ref_line("KEDA 최대", RED),
                              series("요청량", BLUE, fill=0, right=True, unit="reqps")])

    # 띠 값 = 수 × 10 + 표시(1). 매핑은 값마다 한 줄 — Grafana 정규식 매핑은 글자 값에만 맞아 숫자 띠에는 쓸 수 없다(2026-11-04 확인)
    def codes(normal):  # KEDA 최대에 닿으면(끝자리 1) 노랑 — Pod 최대 = 주의(위 확장 칸과 같다)
        return value_map(*[(v * 10 + m, str(v), YELLOW if m else DIM if v == 0 else normal) for v in range(TOP_POD + 1) for m in (0, 1)])

    at_max = f" >= bool {HPA_MAX}"
    # Pending 줄 = 기동 중이 아닌(생성 3분 넘은) 대기 Pod × 10 + Pending 이 5분 내내 이어짐(1 — Console 주의, 노랑)
    pending_other = (f'count(((kube_pod_status_phase{{{NS},phase="Pending"}} == 1) * on(namespace,pod) group_left() {pods("api")}) '
                     f"unless on(pod) {STARTING})")
    pending_long = f"(count({lasting_point(API_PENDING, '5m', 20)}) or vector(0))"
    tl = timeline("확장 타임라인", "KEDA 목표 · Ready Pod(KEDA 최대에 닿으면 노랑 — Pod 최대 = 주의) · 기동 중 Pod(생성 3분 안 처음 Ready 전, 파랑 — "
                  "사전 확장 · KEDA 확장 모두) · Pending Pod(기동 중이 아닌 대기 Pod — 회색, Pending 이 5분 넘게 이어지면 노랑) · app 노드(클러스터 "
                  "전체, 이 이벤트가 있을 때만). KEDA 목표가 오른 시각 → Ready Pod 가 따라온 시각 = Pod 추가 시간, 기동 중이 생긴 시각 → 노드가 는 "
                  "시각 = 노드 추가 시간. 위 확장 칸과 같은 기준(띠는 지난 구간 색이 남는다)", 12, [
                      prom(f"{HPA_DESIRED} * 10 + ({HPA_DESIRED}{at_max})", "KEDA 목표"),
                      prom(f"({API_READY} * 10 + ({API_READY}{at_max})) or ({API_READY} * 10)", "Ready Pod"),
                      prom(f"count({STARTING}) or on() {present()}", "기동 중 Pod"),
                      prom(f"(({pending_other}) * 10 + on() {pending_long}) or on() {present()}", "Pending Pod"),
                      prom(in_event(APP_NODES), "app 노드")],
                  [], show_value="auto", no_value=EMPTY, overrides=[
                      by_name("KEDA 목표", ("mappings", codes("dark-blue"))), by_name("Ready Pod", ("mappings", codes(BLUE))),
                      by_name("기동 중 Pod", ("mappings", value_map(*[(v, f"{v} 기동" if v else "", BLUE if v else TRANSPARENT)
                                                                   for v in range(TOP_POD + 1)]))),
                      by_name("Pending Pod", ("mappings", value_map(*[(v * 10 + m, (f"{v} 대기" + (" 5분+" if m else "")) if v else "",
                                                                      (YELLOW if m else GRAY) if v else TRANSPARENT)
                                                                     for v in range(TOP_POD + 1) for m in (0, 1)]))),
                      by_name("app 노드", ("mappings", value_map(*[(v, str(v), PURPLE if v else DIM) for v in range(TOP + 1)])))])
    over_range = present(over_range=True)
    events = strip("범위 안 재시작 합 · OOMKilled 컨테이너 · Readiness 실패(kubelet probe, 실패한 적 있는 api Pod 수) · "
                   "이미지 받기 실패(ErrImagePull · ImagePullBackOff 였던 Pod 수). 재시작 · Readiness 1 이상 주황, OOM · 이미지 빨강. "
                   "Readiness 실패는 기동 중(생성 3분 안 처음 Ready 전 + Ready 뒤 1분 — 웜업 중에는 readiness 가 DOWN 이라 늘 몇 번 실패한다) Pod 를 "
                   "뺀다(장애 대응 판정과 같다)", 12, [
                       prom(f"round(sum(increase({RESTARTS_SEL}[$__range]))) or on() {over_range}", "재시작", instant=True),
                       prom(f"sum(max_over_time({OOM_SEL}[$__range])) or on() {over_range}", "OOMKilled", instant=True),
                       prom(f'count(max by (pod) (max_over_time(((sum by (pod) (increase(prober_probe_total{{{NS},{API_POD},'
                            f'probe_type="Readiness",result="failed"}}[1m])) > 0) unless on(pod) {STARTING_RATE}){R}))) or on() {over_range}',
                            "Readiness 실패", instant=True),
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
    """계층별 줄 — (순서, 계층, 요청/s, p95, p99, 4xx, 5xx, 포화(0~1), 포화 표시('!' · '~' · '=', NULL 이면 70% · 85%)) SQL 식.
    값이 없으면 NULL → '–'. 포화 표시는 위 칸과 같은 규칙 — ALB = KEDA 최대에 닿으면 주의, 앱 = 앱 포화 점 단계(순간 주의 · 30초 / 영향 위험,
    기동 중 Pod 제외), Redis = CPU 90% 위험, RDS = 연결 70% · 85%"""
    gate_err = f"{z(val('g_exe', 'SUM'))} + {z(val('g_val', 'SUM'))}"
    t5, e5, treq = z(val("tg_5", "SUM")), z(val("elb_5", "SUM")), z(val("tg_req", "SUM"))
    a4, a5, aall = z(val("a_4", "SUM")), z(val("a_5", "SUM")), z(val("a_all", "SUM"))
    cf5, cfn = busy_max("{cf_5}", "{cf_req}"), cf_5xx_count("{cf_5}", "{cf_req}")  # 분당 요청 CW_MIN_REQ 이상인 분의 최대 · 범위 합 건수
    tp99 = busy_max("{tg_p99}", "{tg_req}")
    p95 = val("t_p95")
    return [
        (1, "'CloudFront (공용)'", f"FORMAT({val('cf_req')} / 60, 1)", "NULL", "NULL", f"CONCAT(FORMAT({val('cf_4')}, 1), '%')",
         f"CONCAT({mark(z(cf5), f'{ERR_WARN_PCT:g}', f'{ERR_DANGER_PCT:g}')}, {pct_or_dash(cf5)}, ' · ', CAST({cfn} AS SIGNED), '건')", "NULL", "NULL"),
        (2, "'api-gate (공용)'",
         f"CONCAT(FORMAT({val('g_inv')} / 60, 1), ' · 컴퓨트 ', FORMAT({val('g_cu')}, 0), '%')", "NULL", "NULL", "NULL",
         f"CONCAT(CASE WHEN {gate_err} >= 1 THEN '~' ELSE '=' END, 'Function 오류 ', CAST({gate_err} AS SIGNED))", "NULL", "NULL"),
        (3, "'ALB 대상 그룹'", f"FORMAT({val('tg_req')} / 60, 1)", "NULL",
         f"CONCAT({mark(z(tp99), P95_WARN, P95_DANGER)}, COALESCE({ms(tp99)}, '{TILE_EMPTY}'))", f"CAST({z(val('tg_4', 'SUM'))} AS SIGNED)",
         f"CONCAT(CASE WHEN {e5} >= 1 OR ({treq} > 0 AND {t5} / {treq} >= {ERR_DANGER}) THEN '!' WHEN {t5} >= 1 THEN '~' ELSE '=' END, "
         f"'ELB ', CAST({e5} AS SIGNED), ' · 대상 ', CAST({t5} AS SIGNED))", f"{val('s_ready')} / {val('s_max')}",
         f"CASE WHEN {val('s_ready')} >= {val('s_max')} THEN '~' ELSE '=' END"),
        (50, "'앱 전체'", f"FORMAT({val('t_rps')}, 1)", f"CONCAT({mark(p95, P95_WARN, P95_DANGER)}, {ms(p95)})", ms(val("t_p99")),
         f"CAST({a4} AS SIGNED)", f"CONCAT({ratio_mark(a5, aall)}, CAST({a5} AS SIGNED))", val("t_tom"),
         f"CASE WHEN {z(val('t_sat'))} >= 300 THEN '!' WHEN {z(val('t_sat'))} >= 200 THEN '~' ELSE '=' END"),
        (60, "'Redis'", f"CONCAT('명령 ', FORMAT({val('r_ops')}, 0))", f"CONCAT('평균 ', {ms(val('r_lat'), 2)})", "NULL", "NULL",
         f"CONCAT(CASE WHEN {z(val('r_err'))} > 0 THEN '!' ELSE '=' END, 'OOM · 거부 ', CAST(ROUND({z(val('r_err'))}) AS SIGNED))",
         val("r_cpu"), mark(val("r_cpu"), 0.7, REDIS_CPU_DANGER)),
        (70, "'RDS (공용)'", f"CONCAT('쓰기 IOPS ', FORMAT({val('d_wiops')}, 1))", f"CONCAT('평균 쓰기 ', {ms(val('d_wlat'), 1)})",
         "NULL", "NULL", "NULL", f"{val('d_conn')} / {RDS_MAX_CONNECTIONS}",
         mark(f"{val('d_conn')} / {RDS_MAX_CONNECTIONS}", RDS_CONN_WARN, RDS_CONN_DANGER)),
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
        "t_tom": p(pk(f"max(({TOMCAT_CUR} / on(pod) {TOMCAT_MAX}) unless on(pod) {STARTING})")),  # 스레드 풀 ÷ 최대(100% = 최대 도달)
        "t_sat": p(f"max_over_time(({point_code(APP_SAT_POINTS)}){R})"),  # 범위 안 앱 포화 점 단계 최악(2xx 순간 · 3xx 30초 · 영향)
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
    cols = ("ord", "name", "req", "p95", "p99", "c4", "c5", "sat", "satm")
    fixed = " UNION ALL ".join(
        "SELECT " + ", ".join(f"{e} AS {c}" if c in ("ord", "sat") else f"CAST({e} AS CHAR) AS {c}" for c, e in zip(cols, r))
        for r in layer_rows())
    apis = ("SELECT 10 AS ord, CAST(CONCAT('앱 · ', a.api) AS CHAR) AS name, CAST(FORMAT(a.__value__, 1) AS CHAR) AS req, "
            f"CAST(CONCAT({mark('b.__value__', P95_WARN, P95_DANGER)}, {ms('b.__value__')}) AS CHAR) AS p95, "
            f"CAST({ms('c.__value__')} AS CHAR) AS p99, CAST(CAST(COALESCE(d.__value__, 0) AS SIGNED) AS CHAR) AS c4, "
            f"CAST(CONCAT({ratio_mark('COALESCE(e.__value__, 0)', 'COALESCE(f.__value__, 0)')}, CAST(COALESCE(e.__value__, 0) AS SIGNED)) "
            "AS CHAR) AS c5, NULL AS sat, NULL AS satm FROM {a_rps} a LEFT JOIN {a_p95} b ON b.api = a.api LEFT JOIN {a_p99} c ON c.api = a.api "
            "LEFT JOIN {a_4} d ON d.api = a.api LEFT JOIN {a_5} e ON e.api = a.api LEFT JOIN {a_all} f ON f.api = a.api "
            f"WHERE a.__value__ <> {NONE}")
    cells = "CAST(ROUND(LEAST(sat, 1) * 10) AS SIGNED)"  # 글자 막대 10칸 중 찬 칸(SQL 식은 GREATEST 를 허용하지 않는다 — sat ≥ 0)
    bar = (f"CASE WHEN sat IS NULL THEN '–' ELSE CONCAT(COALESCE(satm, {mark('sat', 0.7, 0.85)}), REPEAT('▮', {cells}), "
           f"REPEAT('▯', 10 - {cells}), ' ', FORMAT(sat * 100, 1), '%') END")  # 표시는 줄마다(layer_rows), 없으면 USAGE 기준(70% · 85%)
    q = ("SELECT name, COALESCE(req, '–') AS req, COALESCE(p95, '–') AS p95, COALESCE(p99, '–') AS p99, COALESCE(c4, '–') AS c4, "
         f"COALESCE(c5, '–') AS c5, {bar} AS sat FROM ({fixed} UNION ALL {apis}) t WHERE (SELECT COUNT(*) FROM {{alive}}) > 0 "
         "ORDER BY ord, name").format(**ref)
    return table("계층별 오류 · 지연", "줄마다 범위 안 값 — 요청량 = 1분 최대(req/s, CloudWatch 는 1분 합 ÷ 60, Redis 는 명령/s, RDS 는 쓰기 IOPS), p95 · p99 = 범위 전체 "
                 "히스토그램(앱 · Console 과 같은 버킷 증가) 또는 1분 최대(ALB p99), 4xx · 5xx = 범위 합(CloudFront 는 1분 최대 비율 — 5xx 는 "
                 "옆에 범위 합 건수). CloudFront 5xx · ALB p99 는 분당 요청 "
                 f"{CW_MIN_REQ}건 미만인 분을 뺀다 — 입장 전 health 요청에 api-gate 가 준 503 한두 건이 50% 로 잡혀서(그런 분만 있으면 '–'). ELB 5xx = "
                 "ALB 가 직접 만든 것(대상 없음 · 시간 초과, ALB 전체), 대상 5xx = 앱이 낸 것. 칸 색 = 위험 · 주의 · 정상(p95 500ms · 2초, "
                 "5xx 비율 1% · 2%). Redis · RDS 는 백분위수가 없어 평균 지연(판정 없음), api-gate 는 Function 이 만든 응답 수 지표가 없어 "
                 "요청량 칸 = Function 실행/s · 컴퓨트, 5xx 칸 = Function 오류. 포화 = Ready Pod ÷ KEDA 최대(ALB — 닿으면 주의) · Tomcat 스레드 풀 ÷ 최대(앱 전체 — "
                 "100% = 최대에 닿음, 색 = 앱 포화 규칙: 순간 포화 주의 · 30초 이어짐이나 영향과 같이면 위험, 기동 중 Pod 제외) · CPU(Redis, 1코어 — 90% "
                 f"위험) · 연결 ÷ {RDS_MAX_CONNECTIONS}(RDS). 이 표는 범위 전체(합 · 범위 히스토그램과 같은 줄이라) — 위 계층 상태 칸은 최근 5분", 16, targets + [sql(q)],
                 rename={"name": "계층", "req": "요청량 (req/s)", "p95": "p95", "p99": "p99", "c4": "4xx", "c5": "5xx", "sat": "포화"},
                 order=["계층", "요청량 (req/s)", "p95", "p99", "4xx", "5xx", "포화"], no_value=EMPTY,
                 overrides=[marked_cell("p95"), marked_cell("p99"), marked_cell("5xx"), marked_cell("포화", text=True),
                            *[by_name(n, ("custom.width", px)) for n, px in LAYER_WIDTHS.items()]])


def errors_latency():
    return row("④ 오류 · 지연", [
        line(13, layer_table(), claim_heatmap("발급 응답 시간 분포", 8, HEAT_BLUE))], collapsed=True)  # 표 11줄이 스크롤 없이


def history():
    return row("⑤ 요청량 · Ready Pod", [
        line(8, timeseries("요청량 · Ready Pod", "요청량(req/s, health · actuator 제외, 왼쪽 축 — 점 간격 안 1초마다의 최대, Pod 마다 "
                           "수집 간격 평균이라 15초 수집이면 15초 평균)과 Ready Pod(오른쪽 축). 위 링크 '장애 구간'으로 "
                           "열면 이 줄만 봐도 경과가 나온다. 사건 표시(확장 · 노드 · 오류 시작 · 배포 주석)는 Loki(k8s 이벤트) 구축 뒤에", 24, [
                               prom(f'{req_peak()} or on() {present()}', "요청량"),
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
        tags=["tetra", "event"], time_from=TIME_FROM, refresh="10s", variables=INFRA_VARIABLES + [HIST_W],
        quick_ranges=[("최근 30분", "now-30m"), ("최근 1시간", "now-1h"), ("최근 3시간", "now-3h")])
