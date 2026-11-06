# Tetra 이벤트 대시보드 공통 — 변수 · 선택자 · PromQL 조각 · 발급 ALB 대상 그룹 SEARCH · 이벤트 목록 표 (dash_event_*.py 가 쓴다)
# 쿼리는 Console OPS-05(tetra-mvp-operations-console-api TrafficQueries)와 같게. 이벤트 = 변수 $tenant · $event (API 는 $api)
# 앱 · Redis 지표는 event_id 라벨(Micrometer 태그 · PodMonitor relabel). cAdvisor · kube-state-metrics 에는 없어서 Pod 이름
# (issuance-<id>-… · redis-<id>-…) 또는 kube_pod_labels{label_tetra_io_event_id} 로 거른다. 네임스페이스 = tenant-<tenant_id>
from grafana import (BLUE, GRAY, GREEN, HEAT_ORANGE, RANGE_STEP, RED, TEXT, TILE_EMPTY, YELLOW, bar_buckets, column_link,
                     custom_var, heatmap, hidden_column, markdown_cell, nan_free, number_cell, pill_cell, prom, query_var, rgba,
                     row_highlight, steps, table, text_labels, text_map)

# ---------- 이벤트 시작 · 끝 — 값 목록은 보존 기간(14일) 안, 시간 범위와 상관없이 ----------
SPAN = "[28d] offset -14d"  # 시간 범위 끝의 앞뒤 14일 — 지난 이벤트를 보고 있어도 그 뒤 이벤트까지 나온다
# 이벤트 링크는 절대 범위라 패널 상대 시간(time_from)이 먹지 않는다 — 표 · 변수 모두 이 창으로
APP = 'job=~"issuance-[0-9]+"'  # 발급 앱(Micrometer process_*: tenant_id · event_id 라벨)


def first_seen(sel=""):
    """이벤트별 시작(epoch 초) = api 앱(JVM)이 처음 뜬 시각 — Pod 생성과 몇 초 차이. sel = 덧붙일 라벨 조건(tenant_id="…")
    서브쿼리 없이 범위 벡터만(timestamp 서브쿼리 28일 × 1분은 한 번에 0.2초 — 표 글자가 여러 번 부른다)"""
    return f"min by (tenant_id, event_id) (min_over_time(process_start_time_seconds{{{APP}{',' + sel if sel else ''}}}{SPAN}))"


def last_seen(sel=""):
    """이벤트별 끝 = api 앱이 마지막으로 수집된 시각(Pod 마다 시작 + 마지막 uptime)"""
    m = f"{{{APP}{',' + sel if sel else ''}}}{SPAN}"
    return (f"max by (tenant_id, event_id) (last_over_time(process_start_time_seconds{m}) "
            f"+ last_over_time(process_uptime_seconds{m}))")


def event_text(sel=""):
    """이벤트별 시작 시각 + 라벨 text = '13 · 10-28 14:47'(한국 시각)"""
    f = first_seen(sel)
    parts = [(n, f"{fn}({f} + 32400)") for n, fn in (("mo", "month"), ("dd", "day_of_month"), ("hh", "hour"), ("mm", "minute"))]
    return text_labels(f, parts, [("text", ["event_id", "mo", "dd", "hh", "mm"],
                                   [("(.*);(.*);(.*);(.*);(.*)", "${1} · ${2}-${3} ${4}:${5}")])],
                       by="tenant_id, event_id", pad=("mo", "dd", "hh", "mm"))


APIS = [("전체", ".*"), ("번호표", ".*/ticket"), ("발급", ".*/coupons/claim"), ("커서", ".*/queue/cursor"),
        ("세션", ".*/session"), ("쿠폰 목록", ".*/coupons")]  # uri 정규식 — {eventId} 이스케이프가 필요 없게 앞을 .* 로

VARIABLES = [
    query_var("tenant", "테넌트", "query_result(sort_desc(max by (tenant_id) "
              f"(max_over_time(process_start_time_seconds{{{APP}}}{SPAN}))))", regex='/tenant_id="(?<value>[^"]+)"/',
              description="14일 안에 이벤트가 있던 테넌트 — 최근 이벤트가 있던 테넌트가 기본. 이름은 Prometheus 에 없어 id"),
    query_var("event", "이벤트", "query_result(sort_desc(" + event_text('tenant_id="$tenant"') + "))",
              regex='/event_id="(?<value>[^"]+)"|text="(?<text>[^"]+)"/g',
              description="이 테넌트의 14일 안 이벤트 — 번호 · 시작 시각(api 앱이 뜬 시각, 한국). 최근 이벤트가 기본"),
    custom_var("api", "API", APIS, description="③ API별 요청량 · ④ API별 p95 를 거른다"),
    query_var("tg", "발급 ALB 대상 그룹 토큰",
              'query_result(label_replace(label_replace(vector(1), "x", "$tenant", "", ""), "tg", "tenant$1", "x", "(..).*"))',
              regex='/tg="(?<value>[^"]+)"/', hide=True,
              description="대상 그룹 이름 k8s-<네임스페이스 8자>-… 의 네임스페이스 부분(tenant + 테넌트 id 앞 2자) — CloudWatch SEARCH 용"),
]

# ---------- 선택자 ----------
EXCL = "/actuator.*|/api/issuance/health"  # Console PromQueries.EXCLUDED_URI — 요청 수 · 5xx 에서 뺀다
EV = 'event_id="$event"'
NS = 'namespace="tenant-$tenant"'
JOB = 'job="issuance-$event"'  # 발급 앱 ServiceMonitor
API_POD = 'pod=~"issuance-$event-.*"'
REDIS_POD = 'pod=~"redis-$event-.*"'
APP_PODS = 'pod=~"(issuance|redis)-$event-.*"'
HPA = f'{NS},horizontalpodautoscaler="keda-hpa-issuance-$event"'  # KEDA 가 만든 HPA
CLAIM = 'uri=~".*/coupons/claim"'  # 발급
REQ = f'http_server_requests_seconds_count{{{EV},uri!~"{EXCL}"}}'


def pods(component):
    """이 이벤트의 api · redis Pod (kube_pod_labels, 값 1) — 'X * on(namespace,pod) group_left() pods("api")' 로 거른다"""
    return f'kube_pod_labels{{{NS},label_tetra_io_event_id="$event",label_tetra_io_component="{component}"}}'


def short_pod(expr):
    """라벨 pod 의 끝 조각(issuance-13-658d77c4f4-b8hfh → b8hfh)을 라벨 p 로 — 범례 {{p}}"""
    return f'label_replace({expr}, "p", "$1", "pod", ".*-([a-z0-9]+)")'


def api_name(expr):
    """라벨 uri → api = '번호표 ticket' 등(APIS 밖 uri 는 그대로 — UNKNOWN 등). 범례 {{api}}"""
    e = f'label_replace({expr}, "api", "$1", "uri", "(.*)")'
    for name, rx in APIS[1:]:
        e = f'label_replace({e}, "api", "{name} {rx[3:]}", "uri", "{rx}")'
    return e


ALIVE = f"max(max_over_time(up{{{JOB}}}[$__range] @ end()))"  # 범위 안에 이벤트 앱이 있었다(tile_target alive)


# ---------- 빈 상태 — 시간 범위에 이벤트 데이터가 없으면 모든 패널이 같은 작은 회색 글자 ----------
EMPTY = "이 구간에 이벤트 데이터 없음"  # 시계열 no_value · strip / bar_buckets empty
NOT_COLLECTED = "수집 없음"  # 이벤트는 있는데 지표가 없을 때만(redis-exporter 없던 이벤트 등) — 값이 있어야 가를 수 있어 stat 칸에서만


def in_event(expr):
    """클러스터 전체 지표(app 노드 · NodeClaim)나 이벤트가 끝나도 남는 지표(KEDA operator 의 스케일러 오류)를 이벤트가 있던 범위로만
    — 범위에 이벤트 앱이 없으면 비어 빈 상태 글자가 보인다"""
    return f"(({expr}) and on() {ALIVE})"


def present(over_range=False):
    """이벤트 앱이 수집되는 동안 0 — 'X or on() present()' 는 이벤트가 있을 때만 0 을 채운다(없으면 빈 상태 글자)
    over_range = 범위 안에 한 번이라도(instant 쿼리용)"""
    up = f"last_over_time(up{{{JOB}}}[$__range])" if over_range else f"up{{{JOB}}}"
    return f"0 * max({up})"


# ---------- 쿼리 조각 (Console TrafficQueries 와 같은 식) ----------
def rps(window="1m"):
    return f"sum(rate({REQ}[{window}]))"


def error_ratio(window="1m"):
    err = f'sum(rate(http_server_requests_seconds_count{{{EV},uri!~"{EXCL}",status=~"5.."}}[{window}]))'
    return f"(({err}) or on() 0 * {rps(window)}) / {rps(window)}"


def bucket_increase(selector, window):
    """구간 동안 늘어난 버킷 — 구간 시작에 없던 시리즈(그 uri 의 첫 요청 · 새 Pod)는 지금 값을 더한다(Console bucketIncrease)"""
    b = f"http_server_requests_seconds_bucket{{{selector}}}"
    born = f"({b} unless {b} offset {window})"
    return f"(increase({b}[{window}]) unless {born}) or {born}"


def quantile(q, selector, window, by=""):
    return f"histogram_quantile({q}, sum by (le{', ' + by if by else ''}) ({bucket_increase(selector, window)}))"


CURSOR = f"max(tetra_event_cursor{{{EV}}})"  # 서빙 커서(입장 허용 위치) — 모든 Pod 가 같은 값
TICKET = f"max(tetra_event_ticket_last{{{EV}}})"  # 번호표 끝
ADMITTED = f"({CURSOR} <= {TICKET}) or ({TICKET} < {CURSOR})"  # min(커서, 번호표 끝) — 입장이 허용된 번호표 수
WAITING = f"clamp_min({TICKET} - {CURSOR}, 0)"


def admitted_per_sec(window):
    return f"deriv(({ADMITTED})[{window}:15s])"


def cursor_per_sec(window):
    return f"max(deriv(tetra_event_cursor{{{EV}}}[{window}]))"


API_READY = f'sum(kube_pod_status_ready{{{NS},condition="true"}} * on(namespace,pod) group_left() {pods("api")})'
API_PENDING = f'sum(kube_pod_status_phase{{{NS},phase="Pending"}} * on(namespace,pod) group_left() {pods("api")})'
HPA_DESIRED = f"max(kube_horizontalpodautoscaler_status_desired_replicas{{{HPA}}})"
HPA_MAX = f"max(kube_horizontalpodautoscaler_spec_max_replicas{{{HPA}}})"
APP_NODES = '(count(kube_node_labels{label_tetra_io_pool="app"}) or vector(0))'  # 클러스터 전체 app 풀
# 화면이 그리는 이벤트 Pod 수 상한 — envs/dev/plans.yaml apiMaxPods 최대(L — 2026-11-06 10만 시험으로 32 → 64, chore/event-chart-0.1.7).
# 값마다 매핑 한 줄인 곳(이벤트 인프라 ③ 확장 타임라인)이 이 수까지 매핑한다. 플랜 최대를 올리면 같이 올린다
POD_MAX = 64
REDIS_UP = f"min(redis_up{{{EV}}})"
REDIS_EXPORTER_UP = f'min(up{{job=~".*redis.*",{EV}}})'
# 이벤트 정리 중 = issuance Deployment 삭제 표시가 있거나 0 으로 줄였다 — 끝날 때 exporter 가 먼저 끊기는 한 점(이벤트 14)을 Redis 끊김에서 뺀다
CLEANUP = (f'(kube_deployment_deletion_timestamp{{{NS},deployment="issuance-$event"}} '
           f'or kube_deployment_spec_replicas{{{NS},deployment="issuance-$event"}} == 0)')
REDIS_DOWN = f"((({REDIS_UP}) == 0) or on() (({REDIS_EXPORTER_UP}) == 0)) unless on() {CLEANUP}"  # Redis 끊김 — 끊긴 점만 남는다(값 0)
# 끊김이 이어진 시간(2026-11-06 — 이벤트 차트 0.1.6 부터 Redis exporter 1초 수집). 점 = 그 시각의 마지막 샘플(REDIS_DOWN), 수집 간격은 exporter up 의
# 분당 샘플 수로 가른다(REDIS_FAST — 1초 = 약 60, 15초 = 4, 앱 Pod TOMCAT_FAST 와 같은 방법). sec 초 이어짐 = 15초 수집은 15초 점 sec/15 개,
# 1초 수집은 그 점까지 15초 안 어느 1초에서든 1초 점 sec 개가 모두 끊김(화면 점은 15초 간격 — 20초 · 70초 끊김이 점 사이에서 끝나도 놓치지
# 않게, 앱 Pod BUSY_PT 와 같은 15초 창). 15초 수집 이벤트(~29)는 예전 식(15초 점 4개 = 1분, 마지막 점 = 지금) 그대로, 1초 수집은 끊긴 수집
# 한두 번으로는 걸리지 않는다(이벤트 30 의 시작 redis_up 0 2초 · 끝 exporter up 0 8초는 이벤트 정리 중(CLEANUP — 시작 전 spec 0 포함)이라 원래 빠진다)
REDIS_FAST = f'(max(count_over_time(up{{job=~".*redis.*",{EV}}}[1m])) > 8)'


def redis_down_for(sec):
    """Valkey 끊김이 sec 초(15 의 배수) 이어졌으면 1, 아니면 비어 있다(라벨 없음)"""
    slow = f"(count_over_time(({REDIS_DOWN})[{sec}s:15s]) >= {sec // 15}) unless on() {REDIS_FAST}"
    fast = f"max_over_time((count_over_time(({REDIS_DOWN})[{sec}s:1s]) >= {sec})[15s:1s]) and on() {REDIS_FAST}"
    return f"((({slow}) or on() ({fast})) * 0 + 1)"


REDIS_DOWN_60S = redis_down_for(60)  # 위험 — 끊김 1분(15초 점 4개 · 1초 점 60개)
REDIS_DOWN_15S = redis_down_for(15)  # 주의(F3 수집 칸 · Console '확인 중') — 끊김 15초(15초 점 1개 = 지금 · 1초 점 15개)


def redis_down_level(rng):
    """범위 안 Valkey 끊김 단계(instant, 범위 끝) — 0 = 끊김 1분(위험) · 0.5 = 15초(주의) · 1 = 정상(redis_up 수집 있음), 수집이 없으면 비어 있다.
    범위의 15초 점마다 REDIS_DOWN_60S · REDIS_DOWN_15S(F2 카드 · 이력 · F3 와 같은 식) — 그래프 상세 ⑦ Valkey up 칸(2026-11-06, 예전 = redis_up 원본 최소)"""
    return (f"(max_over_time(({REDIS_DOWN_60S})[{rng}:15s]) * 0) or on() (max_over_time(({REDIS_DOWN_15S})[{rng}:15s]) * 0 + 0.5) "
            f"or on() (min(min_over_time(redis_up{{{EV}}}[{rng}])) * 0 + 1)")
# Console · 경보도 같은 식(테넌트 · 이벤트별 — by (tenant_id, event_id) · label_replace), 경보는 for: 2m — Console 은 15초 점 개수(redisDownPoints ≥ 4)와
# 지금 점(redisDown)이라 1초 수집 이벤트에서는 끊긴 수집 한 번에도 '확인 중'이 될 수 있다(저장소 밖 — 결과 파일 메모)

# ---------- 대상 · 기준 · 식 (F1 그래프 상세 · F2 이벤트 인프라가 같이 쓴다) ----------
CF = {"DistributionId": "E4Z6V7C21VKLY", "Region": "Global"}  # 멀티테넌트 배포 하나(tetra-dev-mt) — 이벤트 차원이 없다
API_GATE = {"FunctionName": "tetra-dev-api-gate", "Region": "Global"}
RDS = "tetra-dev-mysql"
RDS_MAX_CONNECTIONS = 630  # max_connections(db.m7g.large 공식값 — issuance-api values-dev 주석). CloudWatch 에 없어 상수
P95_WARN, P95_DANGER = 0.5, 2.0  # Console TrafficRules — 주의 500ms · 위험 2초
P95 = steps(GREEN, (P95_WARN, YELLOW), (P95_DANGER, RED))
ERR_WARN, ERR_DANGER = 0.01, 0.02  # Console TrafficRules — 5xx 비율 주의 1% · 위험 2%
ERR_WARN_PCT, ERR_DANGER_PCT = ERR_WARN * 100, ERR_DANGER * 100  # 같은 기준, % 단위(CloudFront 5xxErrorRate)
TOMCAT_THREADS = 200  # Pod 당 최대 스레드 — Spring server.tomcat.threads.max 기본값(tomcat_threads_config_max_threads 가 바뀌면 같이)
CLAIM_P95 = quantile(0.95, f"{EV},{CLAIM}", "1m")  # 발급 p95, 창 1m — 새로 생긴 버킷 시리즈도 센다(Console 과 같다)
THROTTLE = (f'max(sum by (pod) (rate(container_cpu_cfs_throttled_periods_total{{{NS},{API_POD},container="api"}}[1m])) '
            f'/ sum by (pod) (rate(container_cpu_cfs_periods_total{{{NS},{API_POD},container="api"}}[1m])))')  # 가장 높은 Pod
SESSIONS = f"max(tetra_event_sessions_active{{{EV}}})"
REDIS_MEM = f"max(redis_memory_used_bytes{{{EV}}}) / max(redis_memory_max_bytes{{{EV}}})"
RESTARTS_SEL = f"kube_pod_container_status_restarts_total{{{NS},{APP_PODS}}}"  # api · redis 컨테이너
OOM_SEL = f'kube_pod_container_status_last_terminated_reason{{{NS},{APP_PODS},reason="OOMKilled"}}'


# 계층 기준 — F2 계층 상태 칸 · 자원 한계와 F3 판정 칸이 같은 숫자
THROTTLE_DANGER = 0.5  # CPU 스로틀(가장 높은 Pod) — PoC R3 포화
REDIS_CPU_DANGER = 0.9  # Redis CPU — 단일 스레드 1코어
REDIS_MEM_WARN = 0.8  # Redis 메모리 — Console REDIS_MEMORY_WARN
RDS_CPU_WARN = 80  # RDS CPU % — Console RDS_CPU_WARN_PERCENT (정수 — SQL 글자에 그대로 들어간다)
RDS_CONN_WARN, RDS_CONN_DANGER = 0.7, 0.85  # RDS 연결 ÷ max_connections — F2 RDS 칸 주의 · 위험
KEDA_ERRORS = 'keda_scaler_detail_errors_total{exported_namespace="tenant-$tenant",scaledObject="issuance-$event"}'  # KEDA 가 지표를 못 읽은 횟수
APP_POOL_REQ_WARN, APP_POOL_REQ_DANGER = 0.7, 0.85  # app 풀 CPU Requests ÷ 할당 가능 — F2 자원 한계 주의 · 위험(F3 판정은 주의)
APP_POOL_REQ_STEPS = steps(GREEN, (APP_POOL_REQ_WARN, YELLOW), (APP_POOL_REQ_DANGER, RED))
NODE_SLOW = 180  # 초 — app 노드가 생긴 지 이만큼 지나도 Ready 가 아니면 늦다(Ready 까지 보통 21~46초, 이벤트 13 · 14)
TICKET_URI = 'uri=~".*/ticket"'  # 번호표 API (TICKET = 번호표 끝 게이지와 다른 이름)
TICKET_P95 = quantile(0.95, f"{EV},{TICKET_URI}", "1m")  # 번호표 p95 — 발급 p95 와 같은 식 · 같은 기준(앱 Pod 판정, 2026-11-04)


def ticket_fail_ratio(window="1m"):
    """번호표 실패 = /ticket 5xx ÷ /ticket 요청. 409(시작 전 · 종료 · 이미 발급) · 401 · 403(세션 · 토큰)은 앱이 정한 정상 거절이라 넣지 않는다"""
    req = f"http_server_requests_seconds_count{{{EV},{TICKET_URI}}}"
    total = f"sum(rate({req}[{window}]))"
    err = f'sum(rate(http_server_requests_seconds_count{{{EV},{TICKET_URI},status=~"5.."}}[{window}]))'
    return f"(({err}) or on() 0 * {total}) / {total}"


# ---------- 기동 중 api Pod (F2 · F3 판정에서 뺀다, 2026-11-04) ----------
# 기동 중 = 생성 STARTUP_LIMIT 초 안이고 그동안 Ready 였던 적이 없다 — 사전 확장 · KEDA 확장 모두. 그만큼 지나도 Ready 가 아니면 원래 기준.
# rate · increase 1분 창을 쓰는 판정(CPU 스로틀 · Readiness 실패)은 처음 Ready 뒤 RATE_GRACE 초까지 더 뺀다 — 창에 기동분이 남아서
# (이벤트 20: nt4qp Ready 13:07:43 뒤 13:08:07 점에 스로틀 59%). Ready 는 kube-state-metrics(30초 수집)라 판정이 최대 30초 늦다
STARTUP_LIMIT = 180  # 초
RATE_GRACE = 60  # 초


def starting(grace=0):
    """기동 중 api Pod(라벨 namespace · pod) — 'X unless on(pod) starting()' 으로 뺀다, count(starting()) = 기동 중 Pod 수
    grace = 처음 Ready 뒤에도 Ready 가 grace 초 내내 이어지기 전이면 기동 중(생성 STARTUP_LIMIT + grace 초 안)"""
    age = f"(time() - kube_pod_created{{{NS}}})"
    ready = f'kube_pod_status_ready{{{NS},condition="true"}}'
    e = f"(({age} < {STARTUP_LIMIT}) unless on(namespace,pod) (max_over_time({ready}[{STARTUP_LIMIT}s]) == 1))"
    if grace:
        e = (f"({e} or on(namespace,pod) (({age} < {STARTUP_LIMIT + grace}) unless on(namespace,pod) "
             f"(min_over_time({ready}[{grace}s]) == 1)))")
    return f"({e} * on(namespace,pod) group_left() {pods('api')})"


STARTING = starting()
STARTING_RATE = starting(RATE_GRACE)

# ---------- 앱 포화 (A1 · A3) — 점 = 15초(앱 수집 간격). 순간 포화 = 주의, 30초 넘게(점 SAT_POINTS 개 연속) = 위험 ----------
SAT_POINTS = 3  # 15초 점 3개 연속 = 30초 — 1초 수집이어도 점은 15초(서브쿼리)라 뜻이 같다
POD_THROTTLE = (f'sum by (pod) (rate(container_cpu_cfs_throttled_periods_total{{{NS},{API_POD},container="api"}}[1m])) '
                f'/ sum by (pod) (rate(container_cpu_cfs_periods_total{{{NS},{API_POD},container="api"}}[1m]))')
THROTTLE_RUN = f"max(({POD_THROTTLE}) unless on(pod) {STARTING_RATE})"  # 기동 뺀 가장 높은 Pod 스로틀
TOMCAT_MAX = f"tomcat_threads_config_max_threads{{{JOB}}}"
TOMCAT_CUR = f"tomcat_threads_current_threads{{{JOB}}}"
TOMCAT_BUSY = f"tomcat_threads_busy_threads{{{JOB}}}"
# ---------- Tomcat 포화(2026-11-06 수정 12 — 바쁜 스레드 기준, F2 앱 Pod 칸 · 자원 지도 · 이력 · ④ 표 · F3 Tomcat 항목이 모두 이 식) ----------
# 순간 포화(주의) = 15초 점마다 그 점 창 안에 '바쁜 스레드 ≥ 최대 설정(config_max)'인 수집 점이 하나라도 있음(BUSY_HIT) 또는 풀이 최대 아래였다가
# 최대에 닿음(POOL_HIT — 풀이 늘었다 줄었다 하는 앱 · 15초 수집 옛 이벤트). 풀을 처음부터 최대로 채워 두는 앱(이벤트 24~ — 현재 스레드 = 200
# 내내)은 15초 전에도 최대라 POOL_HIT 가 걸리지 않아 바쁜 스레드로만 판단된다(첫 샘플 · 시리즈가 없던 점도 '아래였다'로 치지 않는다).
# 위험(지속) = 바쁜 스레드 ≥ 최대가 30초 넘게 — 1초 수집 Pod 는 원본 샘플로(30초 창 25개 이상 모두), 15초 수집은 지금처럼 15초 점 3개 연속.
# 수집 간격은 Pod 마다 분당 샘플 수로 가른다(TOMCAT_FAST — 1초 = 약 60, 15초 = 4). 처음에 풀 크기를 쓴 것은 15초 수집이 몇 초짜리 몰림을 놓쳐서였다
TOMCAT_FAST = f"(count_over_time({TOMCAT_BUSY}[1m]) > 8)"  # Pod 별 1초 수집
BUSY_PT = (f"((max_over_time({TOMCAT_BUSY}[15s]) and on(pod) {TOMCAT_FAST}) or ({TOMCAT_BUSY} unless on(pod) {TOMCAT_FAST}))")
# ↑ Pod 별 한 점의 바쁜 스레드 — 1초 수집이면 그 점까지 15초 안 원본 최대(1~2초 몰림도), 15초 수집이면 마지막 샘플(지금 그대로)
BUSY_HIT = f"((({BUSY_PT}) >= bool on(pod) {TOMCAT_MAX}) unless on(pod) {STARTING})"  # Pod 별 1 = 그 점 창에 바쁜 스레드 = 최대
# 풀이 최대에 '닿은 순간'(이번 점에 최대, 15초 전엔 최대 아래)인 Pod — 풀은 몰림이 수집 사이여도 남아 15초 점이 놓치지 않는다.
# 다만 몰림 2~3초 뒤에도 2분 45초 최대에 머문다(이벤트 20) — 그래서 지속 시간은 풀이 아니라 바쁜 스레드로 잰다
POOL_HIT_POD = (f"((({TOMCAT_CUR} >= on(pod) {TOMCAT_MAX}) and on(pod) ({TOMCAT_CUR} offset 15s < on(pod) {TOMCAT_MAX} offset 15s)) "
                f"unless on(pod) {STARTING})")
POOL_HIT = f"count({POOL_HIT_POD})"
POOL_FULL = f"count(({TOMCAT_CUR} >= on(pod) {TOMCAT_MAX}) unless on(pod) {STARTING})"  # 지금 풀이 최대인 Pod 수(이유 글자 '풀 최대 n/m Pod' 만)
BUSY_FULL = f"max({BUSY_HIT})"  # 1 = 바쁜 스레드가 최대인 Pod 가 있다(그 점 창)
TOMCAT_SAT_PODS = f"count((max by (pod) ({BUSY_HIT}) == 1) or on(pod) {POOL_HIT_POD})"  # Tomcat 순간 포화 Pod 수(F3 항목)
# 범위 끝 그 자리(마지막 15초 점 뒤 ~ 범위 끝)는 1초 수집 Pod 의 바쁜 스레드만 본다 — 15초 수집은 지금처럼 15초 점에서(이벤트 20 · 22 그대로)
BUSY_HIT_FAST = f"(({BUSY_HIT}) and on(pod) {TOMCAT_FAST})"
TOMCAT_NOW_PODS = f"count(max by (pod) ({BUSY_HIT_FAST}) == 1)"
BUSY_SLOW_FULL = f"max(({TOMCAT_BUSY} >= bool on(pod) {TOMCAT_MAX}) unless on(pod) ({STARTING} or {TOMCAT_FAST}))"  # 15초 수집 Pod 만
BUSY_LONG_FAST = (f"(((min_over_time({TOMCAT_BUSY}[30s]) >= on(pod) {TOMCAT_MAX}) and on(pod) (count_over_time({TOMCAT_BUSY}[30s]) >= 25)) "
                  f"unless on(pod) {STARTING})")  # 1초 수집 Pod 별 — 30초 창 원본 샘플 25개 이상이 모두 최대(그 점에서 30초 넘게 이어짐)
SAT_NOW = f"(({THROTTLE_RUN} >= {THROTTLE_DANGER}) or on() ({POOL_HIT} > 0) or on() ({BUSY_FULL} == 1))"  # 순간 포화 점


def lasting_points(flag, points=SAT_POINTS):
    """flag(1/0 값 하나)가 15초 점 points 개 연속 1 — 그 마지막 점에서 참"""
    w = f"[{15 * points}s:15s]"
    return f"((min_over_time(({flag}){w}) == 1) and on() (count_over_time(({flag}){w}) >= {points}))"


SAT_LONG_THROTTLE = lasting_points(f"{THROTTLE_RUN} >= bool {THROTTLE_DANGER}")
SAT_LONG_TOMCAT = f"(({lasting_points(BUSY_SLOW_FULL)}) or on() (count({BUSY_LONG_FAST}) > 0))"  # 15초 수집 = 점 3개 연속 · 1초 수집 = 원본 30초(수정 12)
P95_EITHER = (f'max(label_replace({CLAIM_P95}, "q", "claim", "", "") or label_replace({TICKET_P95}, "q", "ticket", "", ""))')
# 발급 · 번호표 p95 중 높은 쪽(A2) — 둘 다 라벨이 없어 'A or B' 면 B 가 지워진다, 라벨을 달리해 둘 다 남긴다
IMPACT = f"(({P95_EITHER} >= {P95_WARN}) or on() (({error_ratio()}) >= {ERR_WARN}))"  # 포화와 같이 있으면 위험 — 주의 기준
SAT_IMPACT = f"((max_over_time((max(({SAT_NOW}) * 0 + 1))[1m:15s]) == 1) and on() {IMPACT})"  # 1분 안 순간 포화 + 지금 영향

# ---------- 요청량 — 그 Pod 의 마지막 수집 간격 평균(1초 수집이면 초당, 15초 수집이면 15초 평균) ----------
# irate = 마지막 두 샘플 차 ÷ 실제 간격. or 뒤 = 지금 처음 생긴 시리즈(샘플 하나라 irate 가 없다 — 번호표 몰림 첫 수집)의 첫 값 ÷ 그 Pod 의
# 수집 간격(process_uptime_seconds 차). rate 1분은 이 첫 값을 버려 이벤트 20 번호표 1만 건이 0.3 req/s 로 보였다(번호표_순간RPS_조사_1104)
SCRAPE_GAP = f"max(idelta(process_uptime_seconds{{{EV}}}[1m]))"  # 앱 수집 간격(초) — 1 이면 '1초', 15 면 '15초 평균'


def req_now(by="pod", sel=""):
    """Pod · uri 별 초당 요청(위 설명). sel = 덧붙일 라벨 조건(uri=~"$api")"""
    c = f'http_server_requests_seconds_count{{{EV},uri!~"{EXCL}"{"," + sel if sel else ""}}}'
    return (f"sum by ({by}) (irate({c}[1m]) or ({c} unless {c} offset 1m) / on(pod) group_left() "
            f"idelta(process_uptime_seconds{{{EV}}}[1m]))")


def req_peak(by="", sel=""):
    """패널 점 간격($__interval) 안 1초마다의 최대 — 창 = 간격이라 1초 점이 빠짐없이 어느 한 점에 든다. by 없으면 이벤트 합"""
    x = req_now(by or "pod", sel)
    return f"max_over_time(({x if by else f'sum({x})'})[$__interval:1s])"


AT_MAX = f"({API_READY} >= bool {HPA_MAX})"  # 1 = Ready Pod 가 KEDA 최대에 닿음, 0 = 아래(둘 다 있을 때만)


def at_max_minutes(r):
    """범위 끝(마지막 점)까지 Ready Pod 가 KEDA 최대에 이어서 붙어 있던 분 — 마지막 점이 최대가 아니면 0. r = '[$__range:15s]'
    마지막으로 최대 아래였던 시각부터 잰다(범위 안에 아래였던 적이 없으면 범위 첫 점부터)"""
    last = f"last_over_time({AT_MAX}{r})"
    t_last = f"max_over_time((timestamp({AT_MAX})){r})"
    t_below = f"(max_over_time((timestamp({AT_MAX} == 0)){r}) or on() (min_over_time((timestamp({AT_MAX})){r}) - 15))"
    return f"((({t_last}) - ({t_below})) / 60 * ({last}))"


APP_NODE = 'kube_node_labels{label_tetra_io_pool="app"}'


def creating_nodes(older_than=0):
    """생긴 지 10분 안인데 Ready 가 아닌 app 노드 수(클러스터 전체) — older_than 초 넘게 그런 노드만 셀 수도 있다. 없으면 0"""
    age = "(time() - kube_node_created)"
    young = f"({age} < 600)" + (f" and on(node) ({age} > {older_than})" if older_than else "")
    return (f'(count((kube_node_status_condition{{condition="Ready",status="true"}} == 0) * on(node) group_left() {APP_NODE} '
            f"and on(node) {young}) or on() vector(0))")


def redis_errors(window):
    """Redis 오류/s = 메모리 부족(OOM) 명령 + 거부된 연결. err=ERR 는 exporter 자체 명령 오류라 뺀다. OOM 시리즈는 생길 때만 있다"""
    return (f"sum(rate(redis_rejected_connections_total{{{EV}}}[{window}])) + "
            f'(sum(rate(redis_errors_total{{{EV},err=~"OOM.*"}}[{window}])) or on() 0 * {REDIS_UP})')


STARTUP_WARN = 90  # 초 — 확장 Pod 기동(생성 → Ready) 주의(F2 확장 칸 · 기동 시간 분포 색, 테스트 15 뒤 다시 본다)


def startup_dist(title, w):
    """Pod 기동 시간 분포 (Bar chart) — 시간 범위 안 api Pod 마다 생성 → Ready(kube_pod_status_ready_time − kube_pod_created)를 구간별로
    90초 미만 초록 · 90초~ 노랑(STARTUP_WARN — F2 확장 칸 주의와 같은 숫자, 2026-11-04 빨강 → 노랑)"""
    started = (f"((max by (pod) (last_over_time(kube_pod_status_ready_time{{{NS}}}[$__range])) - max by (pod) "
               f"(last_over_time(kube_pod_created{{{NS}}}[$__range]))) and on(pod) last_over_time({pods('api')}[$__range]))")
    buckets = [("~30초", f"{started} < 30", GREEN), ("30~60초", f"({started} >= 30) < 60", GREEN),
               ("60~90초", f"({started} >= 60) < {STARTUP_WARN}", GREEN), ("90초~", f"{started} >= {STARTUP_WARN}", YELLOW)]
    return bar_buckets(title, "시간 범위 안 api Pod 마다 생성 → Ready 까지 걸린 시간(kube_pod_status_ready_time − "
                       f"kube_pod_created)을 구간별로 센다. 색 = {STARTUP_WARN}초 이상 노랑(이벤트 인프라 확장 칸 주의와 같은 숫자 — 칸은 준비 때 먼저 뜬 "
                       "Pod 를 빼고 확장 Pod 만 판정하므로, 준비 Pod 가 느리면 칸은 정상이어도 여기는 노랑)", w,
                       [prom(f"count({e}) or on() {present(over_range=True)}", n, instant=True) for n, e, _ in buckets],
                       {n: c for n, _, c in buckets}, empty=EMPTY)


def startup_scaled():
    """범위 안 확장 api Pod 마다 기동(생성 → Ready) 시간(초) — 확장 칸 판정 · 부제
    확장 Pod = 생성 순서로 앞의 HPA 최소 복제 수만큼(준비 WF2-2 때 먼저 뜬 Pod)을 뺀 나머지. 'KEDA 목표 > 최소일 때 생긴 Pod'는
    kube-state-metrics 가 목표를 늦게 적어(이벤트 13: Pod 생성 14:47:01, 목표 6 은 14:47:46) 시각 여유를 둬야 해서 쓰지 않는다
    준비 Pod 는 같은 초에 한꺼번에 생겨 순서가 갈리지 않고, 죽어서 다시 뜬 Pod 는 확장 Pod 로 센다(이벤트 중에 뜬 Pod)"""
    api = f"last_over_time({pods('api')}[$__range])"
    created = f"(max by (pod) (last_over_time(kube_pod_created{{{NS}}}[$__range])) and on(pod) {api})"
    ready = f"max by (pod) (last_over_time(kube_pod_status_ready_time{{{NS}}}[$__range]))"
    min_pods = f"scalar(max(last_over_time(kube_horizontalpodautoscaler_spec_min_replicas{{{HPA}}}[$__range])) or on() vector(0))"
    return f"(({ready} - {created}) unless on(pod) bottomk({min_pods}, {created}))"


def range_max_label(expr, title, tail="", scale=1, suffix="", step=1, small=False, extra=()):
    """요약 칸 이름 줄(지금 값이 큰 값인 칸) — 라벨 name = '<title> · 최대 <범위 최대><suffix> · <tail>'. 범위 최대는 범위 끝(@ end())에
    한 번 계산 — 범위 쿼리의 모든 점에 같은 라벨. extra = [(이름, 식)] — tail 안 ${이름} 자리에 넣을 정수(천 단위 쉼표)
    scale · step · small = peak_label 과 같다(초 → ms 1000, 비율 → % 100, 반올림 단위, 10 미만 소수 둘째 자리)"""
    x = nan_free(expr)
    m = f"(max_over_time({x}{RANGE_STEP}) * {scale})" if scale != 1 else f"max_over_time({x}{RANGE_STEP})"
    if small:
        shown = f"((round({m}) and on() ({m} >= 10)) or on() round({m}, 0.01))"
    else:
        shown = f"round({m}, {step})" if step != 1 else f"round({m})"
    names = [n for n, _ in extra]
    tpl = f"{title} · 최대 ${{1}}{suffix}" + (f" · {tail}" if tail else "")
    for i, n in enumerate(names):
        tpl = tpl.replace(f"${{{n}}}", f"${{{i + 2}}}")
    return text_labels(x, [("pk", shown), *extra], [("name", ["pk", *names], [(";".join(["(.*)"] * (1 + len(names))), tpl)])],
                       commas=("pk", *names))


def claim_heatmap(title, w, scheme=HEAT_ORANGE):
    """발급 응답 시간 히트맵 — 1분마다 /coupons/claim 요청이 든 응답 시간 칸(Console 과 같은 버킷 증가)"""
    return heatmap(title, "발급(/coupons/claim) 요청이 1분마다 어느 응답 시간 칸에 들었나 — 색이 진할수록 많다. "
                   "칸 = 25 · 50 · 100 · 200 · 300 · 400 · 500 · 800ms · 1 · 2 · 5초 · 그 위(+Inf). 꼬리가 위(느린 쪽)로 번지는 시각을 찾는다. "
                   "요청이 없으면 Grafana 기본 글자(No data) — 히트맵은 빈 상태 글자를 바꿀 수 없다", w, [
                       prom(f"sum by (le) ({bucket_increase(f'{EV},{CLAIM}', '$__interval')})", "{{le}}", interval="1m", heatmap=True)],
                   scheme=scheme)

# ---------- 발급 ALB 대상 그룹 (CloudWatch 서울) ----------
ISSUANCE_ALB = "app/tetra-dev-issuance-alb/4533c28a8dac4993"  # infra-aws 발급 ALB(이벤트 Ingress 가 group 으로 같이 쓴다)


def tg_search(metric, stat, period=60):
    """이 테넌트의 발급 대상 그룹들 — 이름(k8s-tenantcf-issuance-<hash>)에 이벤트 id 가 없어 테넌트 토큰($tg)으로 찾고 시간 범위로 가른다.
    같은 테넌트 이벤트가 겹치면 섞인다. 요금은 찾은 지표 수(2주 안 이 테넌트 대상 그룹 수)만큼"""
    return (f"SEARCH('{{AWS/ApplicationELB,LoadBalancer,TargetGroup}} MetricName=\"{metric}\" "
            f"LoadBalancer=\"{ISSUANCE_ALB}\" $tg', '{stat}', {period})")


# ---------- CloudWatch 1분 비율 · p99 판정 (F2 엣지 · ALB 대상 그룹 칸 · 계층별 표, F3 ALB · 앞단 판정 칸) ----------
# 분당 요청이 CW_MIN_REQ 건 미만인 분은 판정 · 범위 최대에서 뺀다 — 입장 전 health 요청에 api-gate 가 준 503 한두 건이 1분 비율 50% 로
# 잡혀 엣지가 위험이 됐다(이벤트 4 · 5 · 6 · 7 · 11 · 19, 2026-11-04 조사). 120 이면 1건 0.83%(주의 아래) · 2건 1.67%(위험 아래)라
# 한두 건으로는 위험이 뜰 수 없고, 몰림 분(수천 건)의 오류는 그대로 본다. Prometheus 칸(앱 5xx · 발급 p95)은 Console 과 같게 하한 없음
CW_MIN_REQ = 120


def busy_max(value, req, expr="cv.__value__", where=""):
    """SQL — 요청이 CW_MIN_REQ 이상인 분의 expr 최대. value · req = CloudWatch 1분 재료 표 자리('{0}' · '{cf5}' — 같은 시각끼리 잇는다,
    식 안 별칭 cv · cr — SQL 칸의 WITH cols 와 겹치지 않게), where = 덧붙일 조건(F3 최근 6분). 그런 분이 없으면 NULL — 값 '–', 판정은 넘지 않음(COALESCE 0)"""
    return (f"(SELECT MAX({expr}) FROM {value} cv JOIN {req} cr ON cr.time = cv.time WHERE cr.__value__ >= {CW_MIN_REQ}"
            f"{' AND ' + where if where else ''})")


def cf_5xx_count(rate, req, where=""):
    """SQL — CloudFront 5xx 건수 = 5xxErrorRate(%) × Requests ÷ 100 의 합(요청이 적은 분도 센다 — CloudWatch 는 요청마다 0 · 100 표본이라
    정수). rate · req · where 는 busy_max 와 같다. 없으면 0"""
    return (f"COALESCE((SELECT ROUND(SUM(cv.__value__ * cr.__value__ / 100)) FROM {rate} cv JOIN {req} cr ON cr.time = cv.time"
            f"{' WHERE ' + where if where else ''}), 0)")


def pct_or_dash(x):
    """SQL — 비율(%) 글자 '0.0%', NULL(판정할 분 없음)이면 '–'"""
    return f"COALESCE(CONCAT(FORMAT({x}, 1), '%'), '{TILE_EMPTY}')"


# ---------- 이벤트 목록 표 ----------
EVENTS = f"group by (tenant_id, event_id) (last_over_time(process_start_time_seconds{{{APP}}}{SPAN}))"  # 14일 안 이벤트, 값 1
LIVE = "2m"  # 마지막 데이터가 이 안이면 진행 중
WEEKDAYS = [(str(i), d) for i, d in enumerate("일월화수목금토")]  # day_of_week 0 = 일요일
BOLD = "<b style='font-weight: 700'>{}</b>"  # Markdown 칸 굵게 — Grafana 는 **…** (strong)을 중간 굵기(500)로 그려 거의 안 보인다
PICKED = rgba(BLUE, 0.18)  # 지금 고른 이벤트($event) 줄 배경 — 정보색 18%
READY_MAX = ('max by (event_id) (label_replace(max_over_time(kube_deployment_status_replicas_ready{deployment=~"issuance-[0-9]+"}'
             + SPAN + '), "event_id", "$1", "deployment", "issuance-([0-9]+)"))')  # 이벤트별 최대 Ready api Pod(Deployment)
KEDA_MAX = ('max by (event_id) (label_replace(max_over_time(kube_horizontalpodautoscaler_spec_max_replicas'
            '{horizontalpodautoscaler=~"keda-hpa-issuance-[0-9]+"}' + SPAN + '), "event_id", "$1", "horizontalpodautoscaler", '
            '"keda-hpa-issuance-([0-9]+)"))')
POD_RATIO = f"({READY_MAX} / {KEDA_MAX} + {KEDA_MAX} * 1e-9)"  # Ready ÷ KEDA 최대 — 1e-9 × 최대로 6/12 와 2/4 를 가른다(글자 매핑 열쇠)
RPS_MAX = (f'max by (event_id) (max_over_time((sum by (event_id) (rate(http_server_requests_seconds_count{{uri!~"{EXCL}"}}[1m])))'
           '[28d:15s] offset -14d))')  # 1분 평균(rate 1m, 15초 간격)의 14일 최대 — 1분 간격이면 1분 안 급증을 놓친다(12: 6.5 vs 28.9). 새 식(req_now)은 28일 × 1초라 무겁다
# 발급 p95 최대 열은 뺐다 — Console 식(새 버킷 포함) 14일 × 1분이 1.8초(표 전체 1초 안을 넘는다). rate 식은 0.5초지만 첫 요청을
# 놓쳐(이벤트 13: 없음) ① 발급 p95 칸과 달라진다


def event_list(uid, w):
    """이벤트 고르기 보조 표 — 14일 안 이벤트(모든 테넌트, 최근이 위): 이벤트(번호 굵게 · 날짜 · 요일) · 상태(진행 중 · 끝남 배지) ·
    데이터 구간(시작 – 끝 · 길이) · 최대 요청량 · Ready Pod(최대 Ready / KEDA 최대, 닿으면 주황 글자), 숫자만. 열은 패널 폭을 똑같이
    나눈다. 지금 고른 이벤트 줄은 배경색. 이벤트 칸만 링크 — 같은 대시보드의 그 이벤트 구간(앞뒤 5분) + 변수로. 테넌트 ·
    from_ms · to_ms 열은 숨기고 링크에만 쓴다. 표 응답은 1초 안 — 시작 · 끝은 서브쿼리 없는 범위 벡터(first_seen · last_seen),
    가장 무거운 열은 최대 요청량"""
    f, l = first_seen(), last_seen()

    def kst(e):
        return f"({e} + 32400)"

    live = (f"group by (tenant_id, event_id) (last_over_time(process_uptime_seconds{{{APP}}}[{LIVE}])) "
            f"or on(tenant_id, event_id) {EVENTS} * 0")
    text = text_labels(EVENTS, [
        ("mo", f"month({kst(f)})"), ("dd", f"day_of_month({kst(f)})"), ("dw", f"day_of_week({kst(f)})"),
        ("h1", f"hour({kst(f)})"), ("m1", f"minute({kst(f)})"), ("h2", f"hour({kst(l)})"), ("m2", f"minute({kst(l)})"),
        ("dur", f"round(({l} - {f}) / 60)"), ("live", live),
        ("from_ms", f"round(({f} - 300) * 1000)"), ("to_ms", f"round(({l} + 300) * 1000)")], [
        ("wd", ["dw"], WEEKDAYS),
        ("ev", ["event_id", "mo", "dd", "wd"], [("(.*);(.*);(.*);(.*)", BOLD.format("${1}") + " · ${2}-${3} (${4})")]),
        ("span", ["h1", "m1", "h2", "m2", "dur"], [("(.*);(.*);(.*);(.*);(.*)", "${1}:${2} – ${3}:${4} · ${5}분")]),
        ("state", ["live"], [("1", "진행 중"), ("0", "끝남")])],
        by="tenant_id, event_id", keep=("from_ms", "to_ms"), pad=("mo", "dd", "h1", "m1", "h2", "m2"))
    picked = f'group by (event_id) (last_over_time(process_start_time_seconds{{{APP},event_id="$event"}}{SPAN}))'
    pods = text_labels(POD_RATIO, [("r", READY_MAX), ("k", KEDA_MAX)], [("t", ["r", "k"], [("(.*);(.*)", "${1} / ${2}")])],
                       by="event_id")
    url = (f"/d/{uid}?var-tenant=${{__data.fields.tenant_id}}&var-event=${{__data.fields.event_id}}"
           "&from=${__data.fields.from_ms}&to=${__data.fields.to_ms}")
    return table("이벤트 목록", "보존 기간(14일) 안 이벤트(모든 테넌트, 최근이 위). 데이터 구간 = "
                 "이벤트 시작 · 종료가 아니라 앱 지표가 있는 구간(api 앱이 처음 뜬 시각 – 마지막으로 수집된 시각 · 길이). 상태 = "
                 f"마지막 데이터가 {LIVE[:-1]}분 안이면 진행 중. 최대 요청량 = 1분 평균(rate 1m, 15초 간격)의 14일 최대(req/s) — ① 요청량 칸 · "
                 "트래픽 라이브는 수집 간격 평균(15초 수집이면 15초 평균)이라 몰림이 더 크게 보인다, Ready Pod = "
                 "최대 Ready / KEDA 최대 Pod(닿으면 주황). 지금 고른 이벤트 줄은 배경색. 이벤트 번호를 누르면 그 이벤트 구간(앞뒤 5분)과 테넌트 · "
                 "이벤트 변수로 다시 연다", w,
                 [prom(text, instant=True, table=True), prom(picked, instant=True, table=True),
                  prom(RPS_MAX, instant=True, table=True), prom(POD_RATIO, instant=True, table=True),
                  prom(pods, instant=True, table=True)],
                 rename={"ev": "이벤트", "state": "상태", "span": "데이터 구간", "Value #C": "최대 요청량 (1분 평균)", "Value #D": "Ready Pod"},
                 order=["이벤트", "상태", "데이터 구간", "최대 요청량 (1분 평균)", "Ready Pod"], exclude=("Value #A", "wd"),
                 cell_height="md", align="left",  # no_value 는 빈 칸마다 찍혀 두지 않는다(빈 칸은 '–')
                 before=[text_map("Value #D", "E", "Value #E", "t"),
                         {"id": "joinByField", "options": {"byField": "event_id", "mode": "outerTabular"}},
                         {"id": "filterFieldsByName", "options": {"exclude": {"pattern": "/^Time/"}}},  # /…/ 가 아니면 전체 일치
                         {"id": "convertFieldType", "options": {"fields": {}, "conversions": [
                             {"targetField": "from_ms", "destinationType": "number"}]}},
                         {"id": "sortBy", "options": {"fields": {}, "sort": [{"field": "from_ms", "desc": True}]}}],
                 overrides=[hidden_column(n) for n in ("tenant_id", "event_id", "from_ms", "to_ms")] + [
                     row_highlight("Value #B", PICKED), markdown_cell("이벤트"), column_link("이벤트", "이 이벤트 구간으로", url),
                     pill_cell("상태", {"진행 중": BLUE, "끝남": GRAY}), number_cell("최대 요청량 (1분 평균)", unit="reqps"),
                     number_cell("Ready Pod", thresholds=steps(TEXT, (0.9999, YELLOW)), empty=None)])
