# Tetra / 이벤트 그래프 상세 — 이벤트 하나의 지표를 넓게 훑어본다 (인프라 운영팀). 서비스 숫자(재고 · 발급 결과)는 Console OPS-05
# 쿼리는 Console(TrafficQueries)과 같게 — 공통 조각은 event_common. 변수 테넌트 → 이벤트 → API(고정 목록), 데이터 소스 uid 고정
# 단위: Prometheus 는 초당(req/s 등), CloudWatch 는 1분 합(/분). 단계 세로선 · 주석 줄은 두지 않는다(이벤트 시각 지표가 없다)
# 빈 상태: 시간 범위에 이벤트 데이터가 없으면(처음 열 때) 모든 패널이 EMPTY 한 가지 회색 글자, 요약 칸은 회색 '–'
#   — 고정 기준(500ms · 1,500 등)은 계열이 아니라 임계선(축은 자동, 기준값은 제목 · 범례), 클러스터 전체 지표는 in_event 로 이벤트 범위에만
# 범례: Pod 별 계열은 숨기고 툴팁에만(grafana.timeseries) — 제목에 'Pod별'
# 배치는 시안 FinalDetail — 요약 칸 큰 값은 범위 최대, 이름 줄의 '최대 시각 · 지금 값'은 PromQL 글자 라벨(peak_label, 범위 끝 @ end())
from event_common import (ALIVE, API_PENDING, API_POD, API_READY, APP_NODES, APP_PODS, CLAIM, EMPTY, EV, EXCL, HPA,
                          HPA_DESIRED, ISSUANCE_ALB, JOB, NOT_COLLECTED, NS, REDIS_EXPORTER_UP, REDIS_POD, REDIS_UP, REQ,
                          VARIABLES, WAITING, admitted_per_sec, api_name, bucket_increase, cursor_per_sec, error_ratio,
                          event_list, in_event, pods, present, quantile, rps, short_pod, tg_search)
from grafana import (ANY_YELLOW, AT_LEAST_ONE, BLUE, CW_USE1, GRAY, GREEN, ORANGE, PURPLE, RED, REQUEST_FLOOR, YELLOW, bar_buckets,
                     by_name, cw, cw_expr, dashboard, drop_empty_series, heatmap, line, link, of_max, peak_label, prom, ref_line, row,
                     series, stack, stat_tile, steps, strip, text_labels, text_panel, tile_target, timeseries, toggle_name, value_map)

UID = "tetra-event-graph"
ABOUT = ("그래프 상세 — 인프라 운영팀이 이벤트 하나의 지표를 넓게 훑어보는 화면. 서비스 숫자(재고 · 발급 결과)는 Console OPS-05. "
         "이벤트는 아래 목록의 줄을 누르거나 위 테넌트 · 이벤트에서 고른다(14일 안)")

# ---------- 대상 (CloudWatch) ----------
CF = {"DistributionId": "E4Z6V7C21VKLY", "Region": "Global"}  # 멀티테넌트 배포 하나(tetra-dev-mt) — 이벤트 차원이 없다
API_GATE = {"FunctionName": "tetra-dev-api-gate", "Region": "Global"}
WAF = "tetra-dev-edge"  # CloudFront 웹 ACL(us-east-1), 규칙은 모두 Count
RDS = "tetra-dev-mysql"
P95_WARN, P95_DANGER = 0.5, 2.0  # Console TrafficRules — 주의 500ms · 위험 2초
P95 = steps(GREEN, (P95_WARN, YELLOW), (P95_DANGER, RED))
KEDA_TARGET = 1500  # Pod 당 req/s — 이벤트 차트 targetRpsPerPod 기본값(차트 값이 바뀌면 같이 고친다)
TOMCAT_THREADS = 200  # Pod 당 최대 스레드 — Spring server.tomcat.threads.max 기본값(tomcat_threads_config_max_threads 가 바뀌면 같이)
PEAK = "큰 값 = 시간 범위 안 최대(색도 최대 기준). 이름 줄 = 최대에 처음 닿은 시각(한국) · 지금 = 범위 안 마지막 값"


# ---------- 줄 ----------
def summary():
    rps1 = f"{rps()} or on() {present()}"  # 앱이 떠 있으면 요청이 없어도 0
    claim_p95 = quantile(0.95, f"{EV},{CLAIM}", "1m")
    throttle = (f'max(sum by (pod) (rate(container_cpu_cfs_throttled_periods_total{{{NS},{API_POD},container="api"}}[1m])) '
                f'/ sum by (pod) (rate(container_cpu_cfs_periods_total{{{NS},{API_POD},container="api"}}[1m])))')
    sessions = f"max(tetra_event_sessions_active{{{EV}}})"
    redis_mem = f"max(redis_memory_used_bytes{{{EV}}}) / max(redis_memory_max_bytes{{{EV}}})"

    def tile(desc, expr, title, labeled, idle="", **kw):
        return stat_tile(f"{desc} {PEAK}", 3, [tile_target(expr, title, labeled, ALIVE if idle else None, idle)], **kw)

    rps_tile = tile("초당 요청(health · actuator 제외, rate 1m — Console 과 같다).", rps1, "RPS",
                    peak_label(rps1, "RPS", small=True), thresholds=steps(BLUE), decimals=None)
    err_tile = tile("5xx ÷ 전체 요청(health · actuator 제외, 1m). 주의 1% · 위험 2%(Console OPS-05 와 같다). 앱은 있는데 요청이 "
                    "없으면 이름 줄에 '요청 없음'.", error_ratio(), "5xx 비율",
                    peak_label(error_ratio(), "5xx 비율", scale=100, suffix="%", step=0.1), idle="요청 없음",
                    unit="percentunit", decimals=1, thresholds=steps(GREEN, (0.01, YELLOW), (0.02, RED)))
    p95_tile = tile("발급(/coupons/claim) p95, 창 1m — 새로 생긴 버킷 시리즈도 센다(Console 과 같다). 주의 500ms · 위험 2초. "
                    "발급 요청이 없으면 이름 줄에 '요청 없음'.", claim_p95, "발급 p95",
                    peak_label(claim_p95, "발급 p95", scale=1000, suffix="ms"), idle="요청 없음", unit="s", thresholds=P95)
    mx = f"max(max_over_time(kube_horizontalpodautoscaler_spec_max_replicas{{{HPA}}}[$__range] @ end()))"
    keda_max, keda_unit = of_max(mx)
    pods_tile = stat_tile("api Ready Pod 수 — 큰 값 = 범위 안 최대 / KEDA 최대 Pod(HPA max). 최대와 같으면 주황(Console 주의 "
                          "'Pod 최대'). 이름 줄 = 최대에 처음 닿은 시각(한국) · 지금 = 범위 안 마지막 Ready", 3,
                          [tile_target(API_READY, "Pod Ready", peak_label(API_READY, "Pod Ready")), keda_max],
                          thresholds={**steps(GREEN, (100, ORANGE)), "mode": "percentage"}, minmax=(0, None),
                          transformations=[keda_unit])
    throttle_tile = tile("CPU 스로틀 = limit 때문에 멈춘 주기 비율, 가장 높은 Pod(1m). 50% 넘으면 빨강 — PoC R3 포화 기준.", throttle,
                         "CPU 스로틀", peak_label(throttle, "CPU 스로틀", scale=100, suffix="%"), unit="percentunit",
                         thresholds=steps(GREEN, (0.5, RED)))
    nodes = in_event(APP_NODES)  # 클러스터 전체 수 — 값만 이벤트 범위로(범위에 이벤트가 없으면 회색 '–'), 이름 줄은 거르지 않은 수로
    nodes_tile = tile("app 풀 노드 수 — 클러스터 전체(다른 이벤트 Pod 도 같은 풀), 범위에 이 이벤트가 있을 때만. 노드가 뜨는 데 걸린 "
                      "시간은 ⑥ Pod 기동 분포의 '새 노드 대기'.", nodes, "app 노드", peak_label(APP_NODES, "app 노드", on=nodes),
                      thresholds=steps(PURPLE))
    sessions_tile = tile("접속 중 세션(tetra_event_sessions_active).", sessions, "접속 중", peak_label(sessions, "접속 중"),
                         thresholds=steps(BLUE))
    redis_tile = tile("Redis used_memory ÷ maxmemory(noeviction — 차면 쓰기 오류, maxmemory 는 ⑦ 메모리 범례). 80% 이상 주의"
                      "(Console 과 같다). 이벤트는 있는데 redis-exporter 가 없으면(10-28 전 이벤트) 이름 줄에 '수집 없음'.", redis_mem,
                      "Redis 메모리", peak_label(redis_mem, "Redis 메모리", scale=100, suffix="%", step=0.1), idle=NOT_COLLECTED,
                      unit="percentunit", decimals=1, thresholds=steps(GREEN, (0.8, YELLOW)))
    return row("① 요약 — 선택한 범위의 최대 · 이름 줄은 최대에 처음 닿은 시각과 지금 값 · 색 기준은 OPS-05 와 같은 숫자", [
        line(4, rps_tile, err_tile, p95_tile, pods_tile, throttle_tile, nodes_tile, sessions_tile, redis_tile)])


def story():
    load = timeseries("부하 · 처리량 · 발급 p95", "처리량 = 초당 요청(health · actuator 제외, 왼쪽 축). 발급 p95 = 오른쪽 축, 점선 = 주의 500ms · "
                      "위험 2초. Pod 수는 ⑥ 확장 타임라인 — 처리량이 오르는데 p95 가 점선 아래면 '받아 내는 중'", 16, [
                          prom(f'{rps("$__rate_interval")} or on() {present()}', "처리량 (req/s)"),
                          prom(quantile(0.95, f"{EV},{CLAIM}", "$__rate_interval"), "발급 p95 (오른쪽 축 · 기준 500ms)")],
                      unit="reqps", no_value=EMPTY, overrides=[
                          series("처리량 (req/s)", BLUE, fill=30),
                          series("발급 p95 (오른쪽 축 · 기준 500ms)", ORANGE, fill=0, right=True, unit="s", thresholds=P95,
                                 threshold_lines=True)])
    edge = timeseries("앞단 에러 — ALB · CloudFront 가 만든 5xx", "ALB 5xx = 발급 ALB 가 직접 만든 5xx(대상이 없거나 응답 없음, 1분 합 — "
                      "없으면 선이 없다). CloudFront 5xx = 배포 전체 5xx 비율(오른쪽 축 %, 요청이 있던 분만). 둘 다 모든 테넌트 합 — 이벤트로 "
                      "나눌 차원이 없다. 튀면 앱에 닿기 전에 실패한 것(Pod Ready 에서 빠질 때 등). CloudWatch 1분", 8, [
                          cw("AWS/ApplicationELB", "HTTPCode_ELB_5XX_Count", {"LoadBalancer": ISSUANCE_ALB}, "Sum", "ALB 5xx/분",
                             period="60"),
                          cw("AWS/CloudFront", "5xxErrorRate", CF, "Average", "CloudFront 5xx %", period="60", ds=CW_USE1)],
                      decimals=0, minmax=(0, None), no_value=EMPTY, transformations=drop_empty_series(), overrides=[
                          by_name("ALB 5xx/분", ("color", {"mode": "fixed", "fixedColor": ORANGE}), ("custom.drawStyle", "bars"),
                                  ("custom.fillOpacity", 80)),
                          series("CloudFront 5xx %", RED, right=True, unit="percent", decimals=2, minmax=(0, None))])
    return row("② 대응 스토리 — 부하가 오르는 동안 처리량이 따라가고, p95 는 기준 아래, Pod 는 늘어나는가", [line(9, load, edge)])


API_COLORS = [("번호표 ticket", BLUE), ("발급 coupons/claim", ORANGE), ("커서 queue/cursor", "#73BFB8"), ("세션 session", PURPLE),
              ("쿠폰 목록 coupons", GREEN)]


def traffic():
    by_api = timeseries("API별 RPS", "uri 별 초당 요청(위 API 변수로 거른다). 커서는 CloudFront 1초 캐시를 지나 앱까지 온 요청만 보인다 — "
                        "엣지에서 막은 양은 ⑧ CloudFront 요청 수와 비교", 8, [
                            prom(api_name(f'sum by (uri) (rate(http_server_requests_seconds_count{{{EV},uri!~"{EXCL}",uri=~"$api"}}'
                                          f'[$__rate_interval]))'), "{{api}}")],
                        unit="reqps", no_value=EMPTY, overrides=[series(n, c) for n, c in API_COLORS])
    entry = timeseries("입장 — 실제 입장 속도 · 입장 허용(커서 전진)", "실제 입장 = min(서빙 커서, 번호표 끝)의 기울기(명/s, 번호표를 받고 "
                       "떠난 사람도 든다). 입장 허용 = 서빙 커서 기울기(번호/s) — 커서는 번호표 끝보다 앞설 수 있다. 대기 = 번호표 끝 − 커서"
                       "(0 하한, 오른쪽 축). 창 = max(1분, 간격) — Console 입장 그래프와 같은 식", 8, [
                           prom(admitted_per_sec("$__interval"), "실제 입장 (명/s)", interval="1m"),
                           prom(cursor_per_sec("$__interval"), "입장 허용 = 커서 전진 (번호/s)", interval="1m"),
                           prom(WAITING, "대기 (명, 오른쪽 축)", interval="1m")],
                       unit="suffix:/s", no_value=EMPTY, overrides=[
                           series("실제 입장 (명/s)", "#73BFB8", fill=30), series("입장 허용 = 커서 전진 (번호/s)", YELLOW, dashed=True, fill=0),
                           series("대기 (명, 오른쪽 축)", GRAY, fill=0, right=True, unit="none", count=True)])
    errs = f'http_server_requests_seconds_count{{{EV},uri!~"{EXCL}",status=~"4..|5.."}}'
    status = (f'label_replace(label_replace(label_replace(label_replace(last_over_time({errs}[$__range]), "grp", "$1", "status", '
              f'"(.*)"), "grp", "401·403 세션·토큰", "status", "401|403"), "grp", "409 시작 전·이미 발급", "status", "409"), '
              f'"grp", "5xx", "status", "5..")')
    none = (f'(label_replace({present()}, "grp", "4xx · 5xx 없음", "", "") '
            f'unless on() sum(last_over_time({errs}[$__range] @ end())))')  # 이벤트는 있는데 4xx · 5xx 가 한 건도 없으면 0 선
    codes = timeseries("상태 코드별 누적 (4xx · 5xx)", "이벤트 시작부터의 누적 건수(_count 그대로, 끝난 Pod 는 마지막 값) — 드문 409 · 5xx 도 "
                       "첫 건부터 보인다(rate 는 첫 건을 놓친다). 401·403 = 세션 · 토큰, 409 = 시작 전 · 이미 발급, 그 밖의 4xx 는 "
                       "코드 그대로. 한 건도 없으면 회색 0 선 '4xx · 5xx 없음'", 8, [prom(f"sum by (grp) ({status}) or {none}", "{{grp}}")],
                       count=True, no_value=EMPTY, step=True, overrides=[
                           series("401·403 세션·토큰", YELLOW), series("409 시작 전·이미 발급", ORANGE), series("5xx", RED),
                           series("4xx · 5xx 없음", GRAY, fill=0)])

    def total(cls):
        return (f'sum(last_over_time(http_server_requests_seconds_count{{{EV},uri!~"{EXCL}",status=~"{cls}.."}}[$__range])) '
                f"or on() {present(over_range=True)}")

    totals = strip("시간 범위 끝까지의 누적 합계 — 4xx · 5xx 하나라도 있으면 주황 · 빨강", 8, [
                       prom(total("4"), "합계 4xx", instant=True), prom(total("5"), "5xx", instant=True)],
                   empty=EMPTY, overrides=[by_name("합계 4xx", ("thresholds", steps(GREEN, (1, ORANGE)))),
                                           by_name("5xx", ("thresholds", steps(GREEN, (1, RED))))])
    return row(f'③ 트래픽 — uri!~"{EXCL}" · 필터에서 거절된 요청(uri=UNKNOWN)은 남긴다', [
        line(8, by_api, entry, stack(8, (6, codes), (2, totals)))])


def latency():
    sel = f'{EV},uri!~"{EXCL}",uri=~"$api"'
    by_api = timeseries("API별 p95 · p99 · 기준 500ms", "uri 별 p95(위 API 변수로 거른다)와 발급 p99. 점선 = 주의 500ms · 위험 2초(Console). 창 = "
                        "rate_interval, 구간에 새로 생긴 버킷 시리즈도 센다 — 첫 요청이 한 수집(15초) 안에 몰려도 빈칸이 되지 않게", 12, [
                            prom(api_name(quantile(0.95, sel, "$__rate_interval", by="uri")), "{{api}} p95"),
                            prom(quantile(0.99, f"{EV},{CLAIM}", "$__rate_interval"), "발급 p99")],
                        unit="s", thresholds=P95, threshold_lines=True, no_value=EMPTY,
                        overrides=[series(f"{n} p95", c) for n, c in API_COLORS] + [series("발급 p99", RED)])
    heat = heatmap("발급 응답 시간 분포 (히트맵)", "발급(/coupons/claim) 요청이 1분마다 어느 응답 시간 칸에 들었나 — 색이 진할수록 많다. "
                   "칸 = 25 · 50 · 100 · 200 · 300 · 400 · 500 · 800ms · 1 · 2 · 5초 · 그 위(+Inf). 꼬리가 위(느린 쪽)로 번지는 시각을 찾는다. "
                   "요청이 없으면 Grafana 기본 글자(No data) — 히트맵은 빈 상태 글자를 바꿀 수 없다", 12, [
                       prom(f"sum by (le) ({bucket_increase(f'{EV},{CLAIM}', '$__interval')})", "{{le}}", interval="1m", heatmap=True)])
    return row("④ 지연 — 창은 rate_interval · 그 구간에 새로 생긴 버킷도 센다(Console 과 같다)", [line(9, by_api, heat)])


def app_pods():
    def per_pod(metric_sel, by_metric_sel, legend="{{p}}"):
        return prom(short_pod(f"sum by (pod) ({metric_sel}) / sum by (pod) ({by_metric_sel})"), legend)

    cpu = timeseries("CPU ÷ requests (Pod별) · 기준 100%", "api 컨테이너 CPU 사용 ÷ requests, Pod 별. requests = limits(1코어)라 100% 가 상한 — "
                     "점선. 스로틀(옆)과 같이 본다", 6, [
                         per_pod(f'rate(container_cpu_usage_seconds_total{{{NS},{API_POD},container="api"}}[$__rate_interval])',
                                 f'kube_pod_container_resource_requests{{{NS},{API_POD},container="api",resource="cpu"}}')],
                     unit="percentunit", thresholds=steps(GREEN, (1, RED)), threshold_lines=True, minmax=(0, None),
                     no_value=EMPTY)
    throttle = timeseries("CPU 스로틀 (Pod별) · 기준 50%", "CPU limit 때문에 멈춘 주기 ÷ 전체 주기, Pod 별. PoC R3: 50% 넘으면 포화(점선), 100% 면 "
                          "readiness 도 못 받아 ALB 503", 6, [
                              per_pod(f'rate(container_cpu_cfs_throttled_periods_total{{{NS},{API_POD},container="api"}}[$__rate_interval])',
                                      f'rate(container_cpu_cfs_periods_total{{{NS},{API_POD},container="api"}}[$__rate_interval])')],
                          unit="percentunit", thresholds=steps(GREEN, (0.5, RED)), threshold_lines=True, minmax=(0, None),
                          no_value=EMPTY)
    tomcat = timeseries(f"Tomcat 바쁜 스레드 (Pod별) · 기준 {TOMCAT_THREADS}", "요청을 처리 중인 Tomcat 스레드, Pod 별. 점선 = Pod 당 "
                        f"최대 스레드 {TOMCAT_THREADS}(설정 기본값 — 닿으면 요청이 줄을 선다 → p99 상승)", 6, [
                            prom(short_pod(f"sum by (pod) (tomcat_threads_busy_threads{{{JOB}}})"), "{{p}}")],
                        count=True, thresholds=steps(GREEN, (TOMCAT_THREADS, RED)), threshold_lines=True, no_value=EMPTY)
    hikari = timeseries("DB 커넥션 대기 (Hikari, Pod별)", "커넥션을 기다리는 스레드, Pod 별(Pod 당 풀 = hikaricp_connections_max, 지금 5). 0 보다 크게 "
                        "이어지면 풀 부족 — 발급 INSERT 경로. 타임아웃 = 기다리다 실패한 수(빨강)", 6, [
                            prom(short_pod(f"sum by (pod) (hikaricp_connections_pending{{{JOB}}})"), "{{p}}"),
                            prom(f"sum(increase(hikaricp_connections_timeout_total{{{JOB}}}[$__interval]))", "타임아웃", interval="1m")],
                        count=True, no_value=EMPTY, overrides=[series("타임아웃", RED)])
    memory = timeseries("메모리 · JVM 힙 · 기준 85%", "컨테이너 메모리(working set) ÷ limit 과 JVM 힙 사용 ÷ 최대, 가장 높은 Pod. 컨테이너가 limit 에 "
                        "닿으면 OOM 재시작, 힙이 차면 GC 가 길어진다. 점선 = 85%", 6, [
                            prom(f'max(sum by (pod) (container_memory_working_set_bytes{{{NS},{API_POD},container="api"}}) / sum by (pod) '
                                 f'(kube_pod_container_resource_limits{{{NS},{API_POD},container="api",resource="memory"}}))',
                                 "컨테이너 ÷ limit"),
                            prom(f'max(sum by (pod) (jvm_memory_used_bytes{{{JOB},area="heap"}}) / sum by (pod) '
                                 f'(jvm_memory_max_bytes{{{JOB},area="heap"}}))', "JVM 힙 ÷ 최대")],
                        unit="percentunit", thresholds=steps(GREEN, (0.85, RED)), threshold_lines=True, minmax=(0, None),
                        no_value=EMPTY, overrides=[series("컨테이너 ÷ limit", "#73BFB8"), series("JVM 힙 ÷ 최대", BLUE)])
    gc = timeseries("GC 시간 비율 — GC 종류별 · 기준 5%", "1초 중 GC 로 멈춘 비율, 가장 높은 Pod. 5% 를 넘으면(점선) 메모리 부족 신호. gc=Copy · "
                    "MarkSweepCompact = Serial GC(작은 JVM 기본) — 부하 시험 때 GC 종류를 검토", 6, [
                        prom(f"max by (gc) (rate(jvm_gc_pause_seconds_sum{{{JOB}}}[$__rate_interval]))", "{{gc}}")],
                    unit="percentunit", thresholds=steps(GREEN, (0.05, RED)), threshold_lines=True, minmax=(0, None),
                    no_value=EMPTY, overrides=[series("Copy", YELLOW, "Copy (Young)"),
                                                                 series("MarkSweepCompact", RED, "MarkSweepCompact (Old)")])
    active = timeseries("액티브 서비스 — Pod별 처리 중 요청 (쌓기)", "지금 처리 중인 요청 수(http_server_requests_active_seconds 의 _gcount), "
                        "Pod 별로 쌓는다. uri 가 모두 UNKNOWN 이라 URI 별로는 못 나눈다. 처리 가능 최대 = 스레드 × Pod(Pod 수에 따라 "
                        "바뀐다) — 처음엔 숨김, 범례를 누르면 점선. 쌓인 높이가 닿으면 새 요청은 Tomcat 앞에서 기다린다", 6, [
                            prom(short_pod(f"sum by (pod) (http_server_requests_active_seconds_gcount{{{JOB}}})"), "{{p}}"),
                            prom(f"sum(tomcat_threads_config_max_threads{{{JOB}}})", toggle_name("처리 가능 최대"))],
                        stack=True, count=True, no_value=EMPTY, toggles=["처리 가능 최대"])
    longest = timeseries("가장 오래 처리 중인 요청 (Pod별) · 기준 1초", "지금 처리 중인 요청 중 가장 오래된 것의 경과 시간(_max), Pod 별. 선 색 = "
                         "1초 미만 파랑 · 1~3초 노랑 · 3~8초 주황 · 8초 이상 빨강(제니퍼 색 구간)", 6, [
                             prom(short_pod(f"max by (pod) (http_server_requests_active_seconds_max{{{JOB}}})"), "{{p}}")],
                         unit="s", thresholds=steps(BLUE, (1, YELLOW), (3, ORANGE), (8, RED)), threshold_lines=True,
                         by_value=True, minmax=(0, None), soft_max=REQUEST_FLOOR, no_value=EMPTY)
    restarts_sel = f"kube_pod_container_status_restarts_total{{{NS},{APP_PODS}}}"
    oom_sel = f'kube_pod_container_status_last_terminated_reason{{{NS},{APP_PODS},reason="OOMKilled"}}'
    restarts = timeseries("Pod 재시작 · OOMKilled", "api · redis 컨테이너 재시작(1분마다 늘어난 수)과 마지막 종료 이유가 OOMKilled 인 "
                          "컨테이너 수", 12, [
                              prom(f"round(sum(increase({restarts_sel}[$__interval]))) or on() {present()}", "재시작", interval="1m"),
                              prom(f"sum({oom_sel}) or on() {present()}", "OOMKilled", interval="1m")],
                          count=True, no_value=EMPTY, overrides=[series("재시작", RED), series("OOMKilled", ORANGE)])
    restart_strip = strip("시간 범위 안 재시작 합 · OOMKilled 컨테이너 수 — 1 이상이면 주황", 12, [
                              prom(f"round(sum(increase({restarts_sel}[$__range]))) or on() {present(over_range=True)}", "범위 안 재시작",
                                   instant=True),
                              prom(f"sum(max_over_time({oom_sel}[$__range])) or on() {present(over_range=True)}", "OOMKilled",
                                   instant=True)],
                          thresholds=steps(GREEN, (1, ORANGE)), empty=EMPTY)
    scrape = timeseries("수집 상태 — 발급 앱 · redis-exporter", "발급 앱 수집 대상 수(up 합)는 Ready Pod(점선)와 같아야 정상. redis-exporter "
                        "up · redis_up 은 1 이어야 정상 — 끊기면 모든 패널이 비어 장애처럼 보인다(이벤트 12)", 12, [
                            prom(f"sum(up{{{JOB}}})", "발급 앱 수집 대상 (up)"), prom(API_READY, "Ready Pod"),
                            prom(REDIS_EXPORTER_UP, "redis-exporter up"), prom(REDIS_UP, "redis_up")],
                        decimals=0, minmax=(0, None), step=True, no_value=EMPTY, overrides=[
                            series("발급 앱 수집 대상 (up)", GREEN, fill=10), ref_line("Ready Pod"),
                            series("redis-exporter up", ORANGE, fill=0), series("redis_up", RED, fill=0)])
    return row("⑤ 앱 Pod 용량 — Pod 1개가 어디서 먼저 막히나 — CPU · 스로틀 · 스레드 · DB 커넥션 · GC", [
        line(7, cpu, throttle, tomcat, hikari), line(8, memory, gc, active, longest),
        line(7, stack(12, (5, restarts), (2, restart_strip)), scrape)])


def scaling():
    timeline_ = timeseries("오토스케일 타임라인 — KEDA 목표 · Ready · Pending · app 노드", "KEDA 목표가 오른 시각 → Ready 가 따라온 시각 = "
                           "Pod 추가 시간. Pending 이 생긴 시각 → app 노드가 는 시각 = 노드 추가 시간. app 노드는 클러스터 전체(범위에 이 "
                           "이벤트가 있을 때만)", 12, [
                               prom(HPA_DESIRED, "KEDA 목표 Pod"), prom(API_READY, "Ready Pod"),
                               prom(f"{API_PENDING} or on() {present()}", "Pending Pod"),
                               prom(in_event(APP_NODES), "app 노드 (클러스터)")],
                           decimals=0, minmax=(0, None), step=True, no_value=EMPTY, overrides=[
                               ref_line("KEDA 목표 Pod"), series("Ready Pod", GREEN, fill=0), series("Pending Pod", ORANGE, fill=0),
                               series("app 노드 (클러스터)", PURPLE, fill=0)])
    trigger = timeseries(f"KEDA 트리거 값 (Pod당) · 기준 {KEDA_TARGET:,}", "트리거 값 = KEDA 가 HPA 에 준 지표의 Pod 당 평균(초당 요청, health 제외 — "
                         f"ScaledObject 쿼리). 점선 = 기준 Pod 당 {KEDA_TARGET:,}(이벤트 차트 기본값) — 넘으면 Pod 를 늘린다. 스케일러 "
                         "오류 = KEDA 가 지표를 못 읽은 횟수(오른쪽 축)", 6, [
                             prom(f'max(kube_horizontalpodautoscaler_status_target_metric{{{HPA},metric_target_type="average"}})',
                                  "트리거 값 (Pod당 req/s)"),
                             prom(in_event('sum(increase(keda_scaler_detail_errors_total{exported_namespace="tenant-$tenant",'
                                           'scaledObject="issuance-$event"}[$__interval]))'), "스케일러 오류", interval="1m")],
                         unit="reqps", minmax=(0, None), no_value=EMPTY, overrides=[
                             series("트리거 값 (Pod당 req/s)", BLUE, thresholds=steps(BLUE, (KEDA_TARGET, RED)), threshold_lines=True),
                             series("스케일러 오류", ORANGE, right=True, fill=0, unit="none", count=True)])
    started = (f"((max by (pod) (last_over_time(kube_pod_status_ready_time{{{NS}}}[$__range])) - max by (pod) "
               f"(last_over_time(kube_pod_created{{{NS}}}[$__range]))) and on(pod) last_over_time({pods('api')}[$__range]))")
    buckets = [("~30초", f"{started} < 30", GREEN), ("30~60초", f"({started} >= 30) < 60", GREEN),
               ("60~90초", f"({started} >= 60) < 90", YELLOW), ("90초~", f"{started} >= 90", RED)]
    dist = bar_buckets("Pod 기동 시간 분포 · NodeClaim", "시간 범위 안 api Pod 마다 생성 → Ready 까지 걸린 시간(kube_pod_status_ready_time − "
                       "kube_pod_created)을 구간별로 센다", 6,
                       [prom(f"count({e}) or on() {present(over_range=True)}", n, instant=True) for n, e, _ in buckets],
                       {n: c for n, _, c in buckets}, empty=EMPTY)
    waited = (f"((max by (pod) (last_over_time(kube_pod_status_scheduled_time{{{NS}}}[$__range])) - max by (pod) "
              f"(last_over_time(kube_pod_created{{{NS}}}[$__range]))) and on(pod) last_over_time({pods('api')}[$__range]))")
    node_strip = strip("새 노드 대기 = 생성 뒤 5초 넘게 노드 배정을 기다린 api Pod(Karpenter 가 노드를 띄우는 동안). NodeClaim = 범위 안 "
                       "app 풀에 Karpenter 가 만든 노드(클러스터 전체) — Karpenter 지표 수집(10-29) 전 이벤트는 칸이 없다", 6, [
                           prom(f"count({waited} > 5) or on() {present(over_range=True)}", "새 노드 대기", instant=True),
                           prom(in_event('round(sum(increase(karpenter_nodeclaims_created_total{nodepool="app"}[$__range])))'),
                                "NodeClaim", instant=True)],
                       empty=EMPTY)
    return row("⑥ 확장 — KEDA 가 Pod 를 늘리고, Karpenter 가 노드를 늘리는 시간", [
        line(8, timeline_, trigger, stack(6, (6, dist), (2, node_strip)))])


def redis():
    cpu = timeseries("Redis CPU (1코어 = 100%) · 기준 90%", "Redis 컨테이너 CPU 사용(코어). Redis 는 명령을 한 스레드로 처리해 1코어가 상한 — 0.9 "
                     "이상(점선)이 이어지면 포화", 6, [
                         prom(f'sum(rate(container_cpu_usage_seconds_total{{{NS},{REDIS_POD},container="redis"}}[$__rate_interval]))',
                              "Redis CPU")],
                     unit="percentunit", thresholds=steps(GREEN, (0.9, RED)), threshold_lines=True, minmax=(0, None),
                     no_value=EMPTY, overrides=[series("Redis CPU", RED, fill=20)])
    exporter = "redis-exporter 가 없던 이벤트(10-28 전)도 빈 상태 글자 — 수집 여부는 오른쪽 아래 redis_up 칸"
    ops = timeseries("초당 명령 수 · 평균 지연", "처리한 명령/s(왼쪽)와 명령당 평균 처리 시간(오른쪽 축, duration ÷ count). exporter 는 "
                     f"백분위수가 없어 평균만. {exporter}", 6, [
                         prom(f"sum(rate(redis_commands_processed_total{{{EV}}}[$__rate_interval]))", "명령/s"),
                         prom(f"sum(rate(redis_commands_duration_seconds_total{{{EV}}}[$__rate_interval])) / "
                              f"sum(rate(redis_commands_total{{{EV}}}[$__rate_interval]))", "평균 지연 (오른쪽 축)")],
                     unit="ops", minmax=(0, None), no_value=EMPTY, overrides=[
                         series("명령/s", BLUE, fill=30), series("평균 지연 (오른쪽 축)", ORANGE, fill=0, right=True, unit="s")])
    used = f"max(redis_memory_used_bytes{{{EV}}}) / max(redis_memory_max_bytes{{{EV}}})"
    mem = timeseries("메모리 (maxmemory 대비) · 기준 80%", f"used_memory ÷ maxmemory(noeviction — 차면 쓰기 오류). 점선 = 80% 주의(Console). {exporter}", 6, [
                         prom(text_labels(used, [("mb", f"round(max(redis_memory_max_bytes{{{EV}}}) / 1048576)")],
                                          [("name", ["mb"], [("(.*)", "사용 ÷ maxmemory ${1}MB")])], commas=("mb",)), "{{name}}")],
                     unit="percentunit", thresholds=steps(GREEN, (0.8, YELLOW)), threshold_lines=True, minmax=(0, None), no_value=EMPTY, overrides=[{"matcher": {"id": "byFrameRefID", "options": "A"}, "properties": [
                         {"id": "color", "value": {"mode": "fixed", "fixedColor": "#73BFB8"}}, {"id": "custom.fillOpacity", "value": 30}]}])
    errors = (f"sum(rate(redis_rejected_connections_total{{{EV}}}[$__rate_interval])) + "
              f'(sum(rate(redis_errors_total{{{EV},err=~"OOM.*"}}[$__rate_interval])) or on() 0 * {REDIS_UP})')
    conns = timeseries("연결 · 오류 (OOM · 거부)", "연결된 클라이언트 수와 오류/s(오른쪽 축) = 메모리 부족(OOM) 명령 + 거부된 연결. "
                       f"err=ERR 는 exporter 자체 명령 오류라 뺐다. {exporter}", 6, [
                           prom(f"max(redis_connected_clients{{{EV}}})", "연결"), prom(errors, "오류 (OOM · 거부, /s)")],
                       count=True, no_value=EMPTY, overrides=[
                           series("연결", PURPLE), series("오류 (OOM · 거부, /s)", RED, right=True, fill=0, count=True)])
    redis_restarts = f'kube_pod_container_status_restarts_total{{{NS},{REDIS_POD},container="redis"}}'
    redis_strip = strip("범위 안 Redis 재시작(1 이상 주황) · redis_up(범위 안 가장 낮은 값, 0 이면 빨강 — Console '위험'과 같은 상황). "
                        "이벤트는 있는데 redis-exporter 가 없으면 redis_up 칸이 '수집 없음'", 6, [
                            prom(f"round(sum(increase({redis_restarts}[$__range]))) or on() {present(over_range=True)}", "재시작",
                                 instant=True),
                            prom(f"min(min_over_time(redis_up{{{EV}}}[$__range])) or on() ({ALIVE} * 0 - 1)", "redis_up",
                                 instant=True)],
                        thresholds=ANY_YELLOW, empty=EMPTY, mappings=value_map((-1, NOT_COLLECTED, GRAY)),
                        overrides=[by_name("redis_up", ("thresholds", AT_LEAST_ONE))])
    return row("⑦ Redis — 이벤트마다 1개 · 단일 스레드라 Pod 를 늘려도 여기가 다음 한계 (redis-exporter, 10-28 부터 수집)", [
        line(10, cpu, ops, mem, stack(6, (8, conns), (2, redis_strip)))])


def edge_aws():
    cf = timeseries("CloudFront 요청", "배포(tetra-dev-mt)가 받은 요청 수(1분 합) — 모든 테넌트 합(배포 하나를 같이 쓰고 이벤트 차원이 없다). "
                    "캐시 적중률은 CloudFront 추가 지표가 꺼져 있어 없다. CloudWatch us-east-1", 8, [
                        cw("AWS/CloudFront", "Requests", CF, "Sum", "요청/분", period="60", ds=CW_USE1)],
                    decimals=0, minmax=(0, None), no_value=EMPTY, transformations=drop_empty_series(),
                    overrides=[series("요청/분", BLUE, fill=30)])
    gate = timeseries("api-gate Function · WAF Count", "api-gate(CloudFront Function) 실행 수 — 게이트(입장 닫힘 503 · 종료 404)와 시간 "
                      "응답(/api/issuance/time)이 여기서 처리된다. Function 오류 · WAF Count(Count 모드 규칙에 걸린 요청, 규칙 합 — 막지 않고 "
                      "센다)는 없으면 선이 없다. 모든 테넌트 합. CloudWatch us-east-1, 1분 합", 8, [
                          cw("AWS/CloudFront", "FunctionInvocations", API_GATE, "Sum", "Function 실행/분", period="60", ds=CW_USE1),
                          cw("AWS/CloudFront", "FunctionExecutionErrors", API_GATE, "Sum", "Function 오류/분", period="60", ds=CW_USE1),
                          cw_expr(f"SUM(SEARCH('{{AWS/WAFV2,Rule,WebACL}} MetricName=\"CountedRequests\" WebACL=\"{WAF}\" "
                                  "NOT Rule=\"ALL\"', 'Sum', 60))", "WAF Count 매칭/분", period="60", ds=CW_USE1)],
                      decimals=0, minmax=(0, None), no_value=EMPTY, transformations=drop_empty_series(), overrides=[
                          series("Function 실행/분", "#73BFB8", fill=30), series("Function 오류/분", RED), series("WAF Count 매칭/분", ORANGE)])
    alb = timeseries("발급 ALB — 대상 응답 시간 p99 · 5xx · healthy", "이 테넌트 발급 대상 그룹(대상 그룹 이름에 이벤트 id 가 없어 테넌트 "
                     "토큰 + 시간 범위로 고른다 — 같은 테넌트 이벤트가 겹치면 섞임). 대상 p99(왼쪽) · 대상이 돌려준 5xx(1분 합) · 정상 대상 "
                     "수(오른쪽 축). 앱 p99(④)보다 크면 Tomcat 앞에서 기다린 시간이 있다는 뜻. CloudWatch 서울", 8, [
                         cw_expr(f"MAX({tg_search('TargetResponseTime', 'p99')})", "대상 p99", period="60"),
                         cw_expr(f"SUM({tg_search('HTTPCode_Target_5XX_Count', 'Sum')})", "대상 5xx/분", period="60"),
                         cw_expr(f"SUM({tg_search('HealthyHostCount', 'Minimum')})", "정상 대상", period="60")],
                     unit="s", minmax=(0, None), no_value=EMPTY, transformations=drop_empty_series(), overrides=[
                         series("대상 p99", ORANGE), series("대상 5xx/분", RED, right=True, unit="none", decimals=0),
                         series("정상 대상", GREEN, right=True, unit="none", decimals=0, fill=0)])
    rds = {"DBInstanceIdentifier": RDS}
    rds_graph = timeseries("RDS — CPU · 연결 수", f"{RDS} CPU 사용률(왼쪽 축 %, 점선 = Console 주의 80%)과 연결 수(오른쪽 축) — 발급 "
                           "INSERT 가 몰리는 시각에 같이 본다. 공용 DB(모든 테넌트). CloudWatch 서울 1분", 8, [
                               cw("AWS/RDS", "CPUUtilization", rds, "Average", "CPU (기준 80%)", period="60"),
                               cw("AWS/RDS", "DatabaseConnections", rds, "Maximum", "연결", period="60")],
                           no_value=EMPTY,
                           overrides=[series("CPU (기준 80%)", BLUE, unit="percent", minmax=(0, None),
                                             thresholds=steps(GREEN, (80, YELLOW)), threshold_lines=True),
                                      series("연결", PURPLE, right=True, unit="none", decimals=0, minmax=(0, None))])
    alb_app = timeseries("ALB 가 넘긴 요청 vs 앱이 받은 요청 (/분)", "ALB = 이 테넌트 발급 대상 그룹 RequestCount(1분 합, 같은 테넌트 이벤트가 "
                         "겹치면 섞임). 앱 = http_server_requests 1분 증가(health · actuator 제외 — ALB 상태 검사는 RequestCount 에 없다). "
                         "차이가 계속 벌어지면 ALB 와 Pod 사이에서 요청이 사라진 것(연결 거부 · 시간 초과)", 8, [
                             cw_expr(f"SUM({tg_search('RequestCount', 'Sum')})", "ALB 대상 그룹 요청/분", period="60"),
                             prom(f"sum(increase({REQ}[1m]))", "앱이 받은 요청/분", interval="1m")],
                         decimals=0, minmax=(0, None), no_value=EMPTY, transformations=drop_empty_series(),
                         overrides=[series("ALB 대상 그룹 요청/분", BLUE, fill=30), series("앱이 받은 요청/분", GREEN, fill=0)])
    links = text_panel("이 테넌트 · 이벤트를 다른 대시보드에서 — 지금 시간 범위를 그대로 넘긴다", 8,
                       "- [Tetra / 플랫폼](/d/tetra-platform?${__url_time_range}) — 애드온 · 자동화 · RDS\n"
                       "- [Kubernetes / Views / Pods](/d/k8s_views_pods?var-namespace=tenant-${tenant}&${__url_time_range}) — 이 테넌트 "
                       "네임스페이스의 Pod", title="이 대시보드에서 다른 화면으로")
    return row("⑧ 엣지 · AWS — CloudWatch 1분(/분) · CloudFront · Function · WAF 는 us-east-1, ALB · RDS 는 서울 — 펼칠 때만 조회", [
        line(8, cf, gate, alb), line(8, rds_graph, alb_app, links)], collapsed=True)


def build():
    return dashboard(
        UID, "Tetra / 이벤트 그래프 상세", ABOUT,
        [summary(), story(), traffic(), latency(), app_pods(), scaling(), redis(), edge_aws()],
        links=[link("tetra-platform", "Tetra / 플랫폼"),
               link("k8s_views_pods", "Kubernetes / Pods (이 테넌트)", "var-namespace=tenant-$tenant")],
        tags=["tetra", "event"], time_from="now-1h", refresh="", variables=VARIABLES,
        head=[line(2, text_panel("이 대시보드가 답하는 질문 — 줄 제목 뒤는 그 줄을 읽는 법, 패널마다 (i) 에 한 줄 해석", 24, ABOUT + ".")),
              line(8, event_list(UID, 24))])
