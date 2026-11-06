# Tetra / 이벤트 그래프 상세 — 이벤트 하나의 지표를 넓게 훑어본다 (인프라 운영팀). 서비스 숫자(재고 · 발급 결과)는 Console OPS-05
# 쿼리는 Console(TrafficQueries)과 같게 — 공통 조각은 event_common. 변수 테넌트 → 이벤트 → API(고정 목록), 데이터 소스 uid 고정
# 단위: Prometheus 는 초당(req/s 등), CloudWatch 는 1분 합(/분). 단계 세로선 · 주석 줄은 두지 않는다(이벤트 시각 지표가 없다)
# 빈 상태: 시간 범위에 이벤트 데이터가 없으면(처음 열 때) 모든 패널이 EMPTY 한 가지 회색 글자, 요약 칸은 회색 '–'
#   — 고정 기준(500ms · 1,500 등)은 계열이 아니라 임계선(축은 자동, 기준값은 제목 · 범례), 클러스터 전체 지표는 in_event 로 이벤트 범위에만
# 범례: Pod 별 계열은 숨기고 툴팁에만(grafana.timeseries) — 제목에 'Pod별'
# 배치는 시안 FinalDetail — 요약 칸 큰 값은 범위 최대, 이름 줄의 '최대 시각 · 지금 값'은 PromQL 글자 라벨(peak_label, 범위 끝 @ end())
from event_common import (ALIVE, API_GATE, API_PENDING, API_POD, API_READY, APP_NODES, CF, CLAIM, CLAIM_P95, EMPTY, EV, EXCL, HPA,
                          HPA_DESIRED, ISSUANCE_ALB, JOB, KEDA_ERRORS, NOT_COLLECTED, NS, OOM_SEL, P95, RDS, REDIS_EXPORTER_UP, REDIS_MEM,
                          REDIS_POD, REDIS_UP, REQ, RESTARTS_SEL, SESSIONS, THROTTLE, THROTTLE_RUN, TOMCAT_THREADS, VARIABLES, WAITING, admitted_per_sec,
                          api_name, claim_heatmap, cursor_per_sec, error_ratio, event_list, in_event, pods, present, quantile, redis_down_level, redis_errors,
                          req_peak, short_pod, startup_dist, tg_search)
from grafana import (ANY_YELLOW, AT_LEAST_ONE, BLUE, CW_USE1, GRAY, GREEN, ORANGE, PURPLE, RED, REQUEST_FLOOR, YELLOW, by_name, cw,
                     cw_expr, cw_zero_line, dashboard, drop_empty_series, gray_empty, line, link, of_max, peak_label, prom, ref_line, row, series, stack,
                     stat_tile, steps, strip, text_labels, text_panel, tile_target, timeseries, value_map)

UID = "tetra-event-graph"
ABOUT = ("그래프 상세 — 인프라 운영팀이 이벤트 하나의 지표를 넓게 훑어보는 화면. 서비스 숫자(재고 · 발급 결과)는 Console OPS-05. "
         "이벤트는 아래 목록의 줄을 누르거나 위 테넌트 · 이벤트에서 고른다(14일 안)")

# ---------- 대상 (CloudWatch) — CloudFront · api-gate · RDS 는 event_common ----------
WAF = "tetra-dev-edge"  # CloudFront 웹 ACL(us-east-1), 규칙은 모두 Count
KEDA_TARGET = 1500  # Pod 당 req/s — 이벤트 차트 targetRpsPerPod 기본값(차트 값이 바뀌면 같이 고친다)
KEDA_SESSIONS_TARGET = 1700  # Pod 당 번호표 전 접속자 — 이벤트 차트 sessionsPerPod 기본값(0.1.7, 차트 값이 바뀌면 같이 고친다)
PEAK = "큰 값 = 시간 범위 안 최대(색도 최대 기준). 이름 줄 = 최대에 처음 닿은 시각(한국) · 지금 = 범위 안 마지막 값"


# ---------- 줄 ----------
def summary():
    rps1 = f"{req_peak()} or on() {present()}"  # 앱이 떠 있으면 요청이 없어도 0
    claim_p95, throttle, sessions, redis_mem = CLAIM_P95, THROTTLE_RUN, SESSIONS, REDIS_MEM  # 스로틀 = 기동 중 Pod 뺀 것

    def tile(desc, expr, title, labeled, idle="", **kw):
        return stat_tile(f"{desc} {PEAK}", 3, [tile_target(expr, title, labeled, ALIVE if idle else None, idle)], **kw)

    rps_tile = tile("요청량 = 초당 요청(req/s, health · actuator 제외) — Pod 마다 마지막 수집 간격의 평균(1초 수집이면 초당, 15초 수집이면 "
                    "15초 평균), 처음 생긴 시리즈의 첫 값도 센다(트래픽 라이브와 같은 식). Console · KEDA 는 rate 1분이라 몰림 때 더 작다.", rps1,
                    "요청량", peak_label(rps1, "요청량", small=True), thresholds=steps(BLUE), decimals=None)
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
                          [tile_target(API_READY, "Ready Pod", peak_label(API_READY, "Ready Pod")), keda_max],
                          thresholds={**steps(GREEN, (100, YELLOW)), "mode": "percentage"}, minmax=(0, None),
                          transformations=[keda_unit])
    throttle_tile = tile("CPU 스로틀 = limit 때문에 멈춘 주기 비율, 가장 높은 Pod(1m). 50% 넘으면 빨강 — PoC R3 포화 기준. 기동 중 Pod(생성 3분 "
                         "안 처음 Ready 전 + Ready 뒤 1분 — JVM 시작 · 웜업이 1코어에 붙는다)는 뺀다(이벤트 인프라 · 장애 대응 판정과 같다). 기동 "
                         "스로틀까지 보려면 ⑤ Pod별 CPU 스로틀.", throttle,
                         "CPU 스로틀", peak_label(throttle, "CPU 스로틀", scale=100, suffix="%"), unit="percentunit",
                         thresholds=steps(GREEN, (0.5, RED)))
    nodes = in_event(APP_NODES)  # 클러스터 전체 수 — 값만 이벤트 범위로(범위에 이벤트가 없으면 회색 '–'), 이름 줄은 거르지 않은 수로
    nodes_tile = tile("app 풀 노드 수 — 클러스터 전체(다른 이벤트 Pod 도 같은 풀), 범위에 이 이벤트가 있을 때만. 노드가 뜨는 데 걸린 "
                      "시간은 ⑥ Pod 기동 분포의 '새 노드 대기'.", nodes, "app 노드", peak_label(APP_NODES, "app 노드", on=nodes),
                      thresholds=steps(PURPLE))
    sessions_tile = tile("접속 중 세션(tetra_event_sessions_active).", sessions, "접속 중", peak_label(sessions, "접속 중"),
                         thresholds=steps(BLUE))
    redis_tile = tile("Valkey used_memory ÷ maxmemory(noeviction — 차면 쓰기 오류, maxmemory 는 ⑦ 메모리 범례). 80% 이상 주의"
                      "(Console 과 같다). 이벤트는 있는데 exporter(redis-exporter)가 없으면(10-28 전 이벤트) 이름 줄에 '수집 없음'.", redis_mem,
                      "Valkey 메모리", peak_label(redis_mem, "Valkey 메모리", scale=100, suffix="%", step=0.1), idle=NOT_COLLECTED,
                      unit="percentunit", decimals=1, thresholds=steps(GREEN, (0.8, YELLOW)))
    return row("① 요약", [
        line(4, rps_tile, err_tile, p95_tile, pods_tile, throttle_tile, nodes_tile, sessions_tile, redis_tile)])


def story():
    load = timeseries("요청량 · 발급 p95 · 기준 500ms", "요청량 = 초당 요청(req/s, health · actuator 제외, 왼쪽 축 — 점 간격 안 1초마다의 최대, "
                      "Pod 마다 수집 간격 평균이라 15초 수집이면 15초 평균). 발급 p95 = 오른쪽 축, "
                      "점선 = 주의 500ms · 위험 2초. Pod 수는 ⑥ 확장 타임라인 — 요청량이 오르는데 p95 가 점선 아래면 '받아 내는 중'", 16, [
                          prom(f'{req_peak()} or on() {present()}', "요청량"),
                          prom(quantile(0.95, f"{EV},{CLAIM}", "$__rate_interval"), "발급 p95")],
                      unit="reqps", no_value=EMPTY, overrides=[
                          series("요청량", BLUE, fill=30),
                          series("발급 p95", ORANGE, fill=0, right=True, unit="s", thresholds=P95, threshold_lines=True)])
    edge = timeseries("앞단 5xx · ALB · CloudFront (공용)", "ALB 5xx = 발급 ALB 가 직접 만든 5xx(대상이 없거나 응답 없음, 1분 합). 이벤트 중 "
                      "없는 분은 회색 0 선 'ALB 5xx 없음'(CloudWatch 는 0 인 분에 점을 주지 않는다 — 범위 끝 3분은 아직 안 들어왔을 수 있어 긋지 "
                      "않는다). CloudFront 5xx 비율 = 배포 전체 5xx 비율(오른쪽 축 %, 요청이 있던 분만). 둘 다 모든 테넌트 합 — 이벤트로 "
                      "나눌 차원이 없다. 튀면 앱에 닿기 전에 실패한 것(Pod 가 Ready 에서 빠질 때 등). CloudWatch 1분", 8, cw_zero_line([
                          ("ALB 5xx/분", cw("AWS/ApplicationELB", "HTTPCode_ELB_5XX_Count", {"LoadBalancer": ISSUANCE_ALB}, "Sum",
                                            "ALB 5xx/분", period="60", hide=True)),
                          ("CloudFront 5xx 비율", cw("AWS/CloudFront", "5xxErrorRate", CF, "Average", "CloudFront 5xx 비율", period="60",
                                                   ds=CW_USE1, hide=True))], "ALB 5xx 없음", ["ALB 5xx/분"], present()),
                      count=True, no_value=EMPTY, transformations=drop_empty_series(), overrides=[  # 횟수 축 — 0 선만 있어도 0~1
                          by_name("ALB 5xx/분", ("color", {"mode": "fixed", "fixedColor": ORANGE}), ("custom.drawStyle", "bars"),
                                  ("custom.fillOpacity", 80)),
                          series("CloudFront 5xx 비율", RED, right=True, unit="percent", decimals=2, minmax=(0, None), span=True),
                          series("ALB 5xx 없음", GRAY, fill=0)])
    return row("② 요청량 · 발급 p95 · 앞단 5xx", [line(9, load, edge)])


API_COLORS = [("번호표 ticket", BLUE), ("발급 coupons/claim", YELLOW), ("커서 queue/cursor", GREEN), ("세션 session", RED),
              ("쿠폰 목록 coupons", GRAY)]  # 상태 뜻이 없는 계열 — 팔레트 5색을 API 마다 하나씩(2026-11-05 수정 1, 범례 순서 그대로)


def traffic():
    by_api = timeseries("API별 요청량", f'uri 별 초당 요청(req/s, 위 API 변수로 거른다 — 점 간격 안 1초마다의 최대, Pod 마다 수집 간격 평균 · '
                        f'처음 생긴 시리즈의 첫 값도 센다). uri!~"{EXCL}" — 필터에서 거절된 요청(uri=UNKNOWN)은 '
                        "남긴다. 커서는 CloudFront 1초 캐시를 지나 앱까지 온 요청만 보인다 — 엣지에서 막은 양은 ⑧ CloudFront 요청 수와 비교", 8, [
                            prom(api_name(req_peak("uri", 'uri=~"$api"')), "{{api}}")],
                        unit="reqps", no_value=EMPTY, overrides=[series(n, c) for n, c in API_COLORS])
    entry = timeseries("입장 속도 · 입장 허용 · 대기", "실제 입장 = min(서빙 커서, 번호표 끝)의 기울기(명/s, 번호표를 받고 떠난 사람도 "
                       "든다). 입장 허용 = 서빙 커서 전진 기울기(번호/s) — 커서는 번호표 끝보다 앞설 수 있다. 대기 = 번호표 끝 − 커서(명, 0 하한, "
                       "오른쪽 축). 창 = max(1분, 간격) — Console 입장 그래프와 같은 식", 8, [
                           prom(admitted_per_sec("$__interval"), "실제 입장", interval="1m"),
                           prom(cursor_per_sec("$__interval"), "입장 허용", interval="1m"),
                           prom(WAITING, "대기", interval="1m")],
                       unit="suffix:/s", no_value=EMPTY, overrides=[
                           series("실제 입장", "#73BFB8", fill=30), series("입장 허용", YELLOW, dashed=True, fill=0),
                           series("대기", GRAY, fill=0, right=True, unit="none", count=True)])
    errs = f'http_server_requests_seconds_count{{{EV},uri!~"{EXCL}",status=~"4..|5.."}}'
    status = (f'label_replace(label_replace(label_replace(label_replace(last_over_time({errs}[$__range]), "grp", "$1", "status", '
              f'"(.*)"), "grp", "401 · 403 세션 · 토큰", "status", "401|403"), "grp", "409 시작 전 · 이미 발급", "status", "409"), '
              f'"grp", "5xx", "status", "5..")')
    watched = f'http_server_requests_seconds_count{{{EV},uri!~"{EXCL}",status=~"409|5.."}}'
    none = (f'(label_replace({present()}, "grp", "5xx · 409 없음", "", "") '
            f'unless on() sum(last_over_time({watched}[$__range] @ end())))')  # 이벤트는 있는데 5xx · 409 가 한 건도 없으면 0 선
    codes = timeseries("상태 코드별 4xx · 5xx 누적", "이벤트 시작부터의 누적 건수(_count 그대로, 끝난 Pod 는 마지막 값) — 드문 409 · 5xx 도 "
                       "첫 건부터 보인다(rate 는 첫 건을 놓친다). 401·403 = 세션 · 토큰, 409 = 시작 전 · 이미 발급, 그 밖의 4xx 는 "
                       "코드 그대로. 5xx · 409 가 한 건도 없으면 회색 0 선 '5xx · 409 없음', 생기면 그 코드 색 선", 8,
                       [prom(f"sum by (grp) ({status}) or {none}", "{{grp}}")],
                       count=True, no_value=EMPTY, step=True, overrides=[
                           series("401 · 403 세션 · 토큰", YELLOW), series("409 시작 전 · 이미 발급", GRAY), series("5xx", RED),
                           series("5xx · 409 없음", GRAY, fill=0, dashed=True)])  # 409 = 정상 거절(중립) — '없음' 0 선은 같은 중립이라 점선

    def total(cls):
        return (f'sum(last_over_time(http_server_requests_seconds_count{{{EV},uri!~"{EXCL}",status=~"{cls}.."}}[$__range])) '
                f"or on() {present(over_range=True)}")

    totals = strip("시간 범위 끝까지의 누적 합계 — 4xx · 5xx 하나라도 있으면 주황 · 빨강", 8, [
                       prom(total("4"), "4xx 합계", instant=True), prom(total("5"), "5xx 합계", instant=True)],
                   empty=EMPTY, overrides=[by_name("4xx 합계", ("thresholds", steps(GREEN, (1, YELLOW)))),
                                           by_name("5xx 합계", ("thresholds", steps(GREEN, (1, RED))))])
    return row("③ 트래픽", [
        line(8, by_api, entry, stack(8, (6, codes), (2, totals)))])


def latency():
    sel = f'{EV},uri!~"{EXCL}",uri=~"$api"'
    by_api = timeseries("API별 p95 · p99 · 기준 500ms", "uri 별 p95(위 API 변수로 거른다)와 발급 p99. 점선 = 주의 500ms · 위험 2초(Console). 창 = "
                        "rate_interval, 구간에 새로 생긴 버킷 시리즈도 센다 — 첫 요청이 한 수집(15초) 안에 몰려도 빈칸이 되지 않게", 12, [
                            prom(api_name(quantile(0.95, sel, "$__rate_interval", by="uri")), "{{api}} p95"),
                            prom(quantile(0.99, f"{EV},{CLAIM}", "$__rate_interval"), "발급 p99")],
                        unit="s", thresholds=P95, threshold_lines=True, no_value=EMPTY,
                        overrides=[series(f"{n} p95", c) for n, c in API_COLORS] + [series("발급 p99", YELLOW, dashed=True)])  # p99 = 발급 색 점선
    heat = claim_heatmap("발급 응답 시간 분포", 12)
    return row("④ 지연", [line(9, by_api, heat)])


# ⑤ 간격 — 쿼리 최소 간격 15초(앱 수집 간격). 데이터 소스 timeInterval 30s 를 따르면 30초 점 · rate 2분 창이 되어 2~3초 몰림(이벤트 20
# 13:20:01 Tomcat 200)을 건너뛴다. 간격 15s 면 $__rate_interval = 1분, 게이지는 max_over_time(…[$__interval]) 로 점 사이 최대를 남긴다
APP_STEP = "15s"


def app_pods():
    def per_pod(metric_sel, by_metric_sel, legend="{{p}}"):
        return prom(short_pod(f"sum by (pod) ({metric_sel}) / sum by (pod) ({by_metric_sel})"), legend, interval=APP_STEP)

    cpu = timeseries("Pod별 CPU ÷ requests · 기준 100%", "api 컨테이너 CPU 사용 ÷ requests, Pod 별. requests = limits(1코어)라 100% 가 상한 — "
                     "점선. 스로틀(옆)과 같이 본다", 6, [
                         per_pod(f'rate(container_cpu_usage_seconds_total{{{NS},{API_POD},container="api"}}[$__rate_interval])',
                                 f'kube_pod_container_resource_requests{{{NS},{API_POD},container="api",resource="cpu"}}')],
                     unit="percentunit", thresholds=steps(GREEN, (1, RED)), threshold_lines=True, minmax=(0, None),
                     no_value=EMPTY)
    throttle = timeseries("Pod별 CPU 스로틀 · 기준 50%", "CPU limit 때문에 멈춘 주기 ÷ 전체 주기, Pod 별. PoC R3: 50% 넘으면 포화(점선), 100% 면 "
                          "readiness 도 못 받아 ALB 503. 기동(JVM 시작 · 웜업) 구간도 그대로 그린다 — ① 칸 · 판정은 기동 중 Pod 를 뺀다", 6, [
                              per_pod(f'rate(container_cpu_cfs_throttled_periods_total{{{NS},{API_POD},container="api"}}[$__rate_interval])',
                                      f'rate(container_cpu_cfs_periods_total{{{NS},{API_POD},container="api"}}[$__rate_interval])')],
                          unit="percentunit", thresholds=steps(GREEN, (0.5, RED)), threshold_lines=True, minmax=(0, None),
                          no_value=EMPTY)
    # 수정 12 — 주된 선 = Pod별 바쁜 스레드(점 간격 안 최대 — 1초 수집이면 1~2초 몰림까지), 옅은 선 = 풀 크기(현재 스레드, 가장 큰 Pod),
    # 점선 = 최대 설정(config_max). 판정(F2 · F3)도 바쁜 스레드 — 풀은 앱이 미리 채우면 늘 최대라 포화 신호가 아니다
    tomcat = timeseries(f"Pod별 Tomcat 바쁜 스레드 · 기준 최대 설정 {TOMCAT_THREADS}", "요청을 처리 중인 Tomcat 스레드, Pod 별(점 간격 안 최대 — 1초 "
                        "수집이면 1~2초 몰림까지). 옅은 선 = 풀 크기(현재 스레드 수, 가장 큰 Pod) — 풀 크기는 앱이 미리 채우면 늘 최대라 포화 신호가 "
                        f"아니다. 점선 = 최대 설정(config_max {TOMCAT_THREADS} — 바쁜 스레드가 닿으면 요청이 줄을 선다 → p99 상승, F2 · F3 판정 기준)", 6, [
                            prom(short_pod(f"sum by (pod) (max_over_time(tomcat_threads_busy_threads{{{JOB}}}[$__interval]))"), "{{p}}",
                                 interval=APP_STEP),
                            prom(f"max(max_over_time(tomcat_threads_current_threads{{{JOB}}}[$__interval]))", "풀 크기 (가장 큰 Pod)",
                                 interval=APP_STEP),
                            prom(f"max(tomcat_threads_config_max_threads{{{JOB}}})", "최대 설정", interval=APP_STEP)],
                        count=True, no_value=EMPTY,
                        overrides=[series("풀 크기 (가장 큰 Pod)", GRAY, fill=0), ref_line("최대 설정", RED)])
    hikari = timeseries("Pod별 DB 커넥션 대기", "Hikari 커넥션을 기다리는 스레드, Pod 별(Pod 당 풀 = hikaricp_connections_max, 지금 5). 0 보다 크게 "
                        "이어지면 풀 부족 — 발급 INSERT 경로. 타임아웃 = 기다리다 실패한 수(빨강)", 6, [
                            prom(short_pod(f"sum by (pod) (max_over_time(hikaricp_connections_pending{{{JOB}}}[$__interval]))"), "{{p}}",
                                 interval=APP_STEP),
                            prom(f"sum(increase(hikaricp_connections_timeout_total{{{JOB}}}[$__interval]))", "타임아웃", interval="1m")],
                        count=True, no_value=EMPTY, overrides=[series("타임아웃", RED)])
    memory = timeseries("메모리 · JVM 힙 · 기준 85%", "컨테이너 메모리(working set) ÷ limit 과 JVM 힙 사용 ÷ 최대, 가장 높은 Pod. 컨테이너가 limit 에 "
                        "닿으면 OOM 재시작, 힙이 차면 GC 가 길어진다. 점선 = 85%", 6, [
                            prom(f'max(sum by (pod) (max_over_time(container_memory_working_set_bytes{{{NS},{API_POD},container="api"}}[$__interval])) '
                                 f'/ sum by (pod) (kube_pod_container_resource_limits{{{NS},{API_POD},container="api",resource="memory"}}))',
                                 "컨테이너 ÷ limit", interval=APP_STEP),
                            prom(f'max(sum by (pod) (max_over_time(jvm_memory_used_bytes{{{JOB},area="heap"}}[$__interval])) / sum by (pod) '
                                 f'(jvm_memory_max_bytes{{{JOB},area="heap"}}))', "JVM 힙 ÷ 최대", interval=APP_STEP)],
                        unit="percentunit", thresholds=steps(GREEN, (0.85, RED)), threshold_lines=True, minmax=(0, None),
                        no_value=EMPTY, overrides=[series("컨테이너 ÷ limit", "#73BFB8"), series("JVM 힙 ÷ 최대", BLUE)])
    gc = timeseries("GC 시간 비율 · 기준 5%", "1초 중 GC 로 멈춘 비율, GC 종류별 가장 높은 Pod. 5% 를 넘으면(점선) 메모리 부족 신호. gc=Copy · "
                    "MarkSweepCompact = Serial GC(작은 JVM 기본, Copy = Young · MarkSweepCompact = Old) — 부하 시험 때 GC 종류를 검토", 6, [
                        prom(f"max by (gc) (rate(jvm_gc_pause_seconds_sum{{{JOB}}}[$__rate_interval]))", "{{gc}}", interval=APP_STEP)],
                    unit="percentunit", thresholds=steps(GREEN, (0.05, RED)), threshold_lines=True, minmax=(0, None),
                    no_value=EMPTY, overrides=[series("Copy", YELLOW, "Copy · Young"),
                                                                 series("MarkSweepCompact", RED, "MarkSweepCompact · Old")])
    active = timeseries("Pod별 처리 중 요청", "액티브 서비스 — 지금 처리 중인 요청 수(http_server_requests_active_seconds 의 _gcount), "
                        "Pod 별로 쌓는다. uri 가 모두 UNKNOWN 이라 URI 별로는 못 나눈다. 처리 가능 최대 = 스레드 × Pod(Pod 수에 따라 "
                        "바뀐다) — 처음엔 숨김, 범례를 누르면 점선. 쌓인 높이가 닿으면 새 요청은 Tomcat 앞에서 기다린다", 6, [
                            prom(short_pod(f"sum by (pod) (max_over_time(http_server_requests_active_seconds_gcount{{{JOB}}}[$__interval]))"),
                                 "{{p}}", interval=APP_STEP),
                            prom(f"sum(tomcat_threads_config_max_threads{{{JOB}}})", "처리 가능 최대", interval=APP_STEP)],
                        stack=True, count=True, no_value=EMPTY, toggles=["처리 가능 최대"])
    longest = timeseries("Pod별 가장 오래 처리 중인 요청 · 기준 1초", "지금 처리 중인 요청 중 가장 오래된 것의 경과 시간(_max), Pod 별. 선 색 = "
                         "1초 미만 정보 · 1~3초 주의 · 3초 이상 위험(구간이 길수록 진하게 — 8초 점선은 그보다 긴 구간)", 6, [
                             prom(short_pod(f"max by (pod) (max_over_time(http_server_requests_active_seconds_max{{{JOB}}}[$__interval]))"), "{{p}}",
                                  interval=APP_STEP)],
                         unit="s", thresholds=steps(BLUE, (1, YELLOW), (3, RED), (8, RED)), threshold_lines=True,
                         by_value=True, minmax=(0, None), soft_max=REQUEST_FLOOR, no_value=EMPTY)
    restarts_sel, oom_sel = RESTARTS_SEL, OOM_SEL
    restarts = timeseries("Pod 재시작 · OOMKilled", "api · Valkey 컨테이너 재시작(1분마다 늘어난 수)과 마지막 종료 이유가 OOMKilled 인 "
                          "컨테이너 수", 12, [
                              prom(f"round(sum(increase({restarts_sel}[$__interval]))) or on() {present()}", "재시작", interval="1m"),
                              prom(f"sum({oom_sel}) or on() {present()}", "OOMKilled", interval="1m")],
                          count=True, no_value=EMPTY, overrides=[series("재시작", RED), series("OOMKilled", ORANGE)])
    restart_strip = strip("시간 범위 안 재시작 합 · OOMKilled 컨테이너 수 — 1 이상이면 주황", 12, [
                              prom(f"round(sum(increase({restarts_sel}[$__range]))) or on() {present(over_range=True)}", "재시작",
                                   instant=True),
                              prom(f"sum(max_over_time({oom_sel}[$__range])) or on() {present(over_range=True)}", "OOMKilled",
                                   instant=True)],
                          thresholds=steps(GREEN, (1, YELLOW)), empty=EMPTY)
    scrape = timeseries("수집 상태", "앱 up = 발급 앱 수집 대상 수(up 합) — Ready Pod(점선)와 같아야 정상. Valkey exporter up · Valkey up(지표 redis_up) 은 "
                        "1 이어야 정상 — 끊기면 모든 패널이 비어 장애처럼 보인다(이벤트 12)", 12, [
                            prom(f"sum(up{{{JOB}}})", "앱 up", interval=APP_STEP), prom(API_READY, "Ready Pod", interval=APP_STEP),
                            prom(REDIS_EXPORTER_UP, "Valkey exporter up", interval=APP_STEP), prom(REDIS_UP, "Valkey up", interval=APP_STEP)],
                        decimals=0, minmax=(0, None), step=True, no_value=EMPTY, overrides=[
                            series("앱 up", GREEN, fill=10), ref_line("Ready Pod"),
                            series("Valkey exporter up", ORANGE, fill=0), series("Valkey up", RED, fill=0)])
    return row("⑤ 앱 Pod", [
        line(7, cpu, throttle, tomcat, hikari), line(8, memory, gc, active, longest),
        line(7, stack(12, (5, restarts), (2, restart_strip)), scrape)])


def scaling():
    timeline_ = timeseries("확장 타임라인", "KEDA 목표가 오른 시각 → Ready Pod 가 따라온 시각 = Pod 추가 시간. Pending 이 생긴 시각 → "
                           "app 노드가 는 시각 = 노드 추가 시간. app 노드는 클러스터 전체(범위에 이 이벤트가 있을 때만)", 8, [
                               prom(HPA_DESIRED, "KEDA 목표"), prom(API_READY, "Ready Pod"),
                               prom(f"{API_PENDING} or on() {present()}", "Pending Pod"),
                               prom(in_event(APP_NODES), "app 노드")],
                           decimals=0, minmax=(0, None), step=True, no_value=EMPTY, overrides=[
                               ref_line("KEDA 목표"), series("Ready Pod", GREEN, fill=0), series("Pending Pod", ORANGE, fill=0),
                               series("app 노드", PURPLE, fill=0)])
    # KEDA 트리거는 ScaledObject 순서대로 HPA 지표 s0-prometheus(요청 수) · s1-prometheus(접속 수, 이벤트 차트 0.1.7) — 단위가 달라 칸을 나눈다
    def trigger_value(metric):
        return f'max(kube_horizontalpodautoscaler_status_target_metric{{{HPA},metric_name="{metric}",metric_target_type="average"}})'

    def trigger_errors(metric):  # KEDA_ERRORS 를 이 트리거(라벨 metric)로 좁힌다
        return in_event(f'sum(increase({KEDA_ERRORS[:-1]},metric="{metric}"}}[$__interval]))')

    errors_note = "스케일러 오류 = 이 트리거 지표를 KEDA 가 못 읽은 횟수(오른쪽 축 — 못 읽은 트리거는 판단에서 빠진다)"
    trigger_req = timeseries(f"Pod당 KEDA 요청 수 · 기준 {KEDA_TARGET:,} req/s", "요청 수 트리거(s0) = KEDA 가 HPA 에 준 지표의 Pod 당 평균(초당 "
                             f"요청, health 제외, rate 1m — ScaledObject 쿼리). 점선 = 기준 Pod 당 {KEDA_TARGET:,}(이벤트 차트 기본값) — 1.1배를 "
                             f"넘으면 Pod 를 늘린다. {errors_note}", 5, [
                                 prom(trigger_value("s0-prometheus"), "요청 수 트리거"),
                                 prom(trigger_errors("s0-prometheus"), "스케일러 오류", interval="1m")],
                             unit="reqps", minmax=(0, None), no_value=EMPTY, overrides=[
                                 series("요청 수 트리거", BLUE, thresholds=steps(BLUE, (KEDA_TARGET, RED)), threshold_lines=True),
                                 series("스케일러 오류", ORANGE, right=True, fill=0, unit="none", count=True)])
    trigger_sessions = timeseries(f"Pod당 KEDA 접속 수 · 기준 {KEDA_SESSIONS_TARGET:,}", "접속 수 트리거(s1, 이벤트 차트 0.1.7 부터) = 아직 번호표를 "
                                  "받지 않은 접속자(접속 중 − 번호표 끝)의 Pod 당 평균 — 시작 전에는 접속 중 ÷ Pod, 시작 2~5초 뒤 0. 점선 = 기준 Pod 당 "
                                  f"{KEDA_SESSIONS_TARGET:,}(이벤트 차트 기본값) — 1.1배를 넘으면 시작 전에 Pod 를 늘린다(플랜 최소가 바닥, 시작 10분 뒤 "
                                  f"돌아온다). 0.1.7 전 이벤트는 이 트리거가 없어 비어 있다. {errors_note}", 5, [
                                      prom(trigger_value("s1-prometheus"), "접속 수 트리거"),
                                      prom(trigger_errors("s1-prometheus"), "스케일러 오류", interval="1m")],
                                  minmax=(0, None), no_value=EMPTY, overrides=[
                                      series("접속 수 트리거", BLUE, unit="none", count=True,
                                             thresholds=steps(BLUE, (KEDA_SESSIONS_TARGET, RED)), threshold_lines=True),
                                      series("스케일러 오류", ORANGE, right=True, fill=0, unit="none", count=True)])
    dist = startup_dist("Pod 기동 시간 분포", 6)
    waited = (f"((max by (pod) (last_over_time(kube_pod_status_scheduled_time{{{NS}}}[$__range])) - max by (pod) "
              f"(last_over_time(kube_pod_created{{{NS}}}[$__range]))) and on(pod) last_over_time({pods('api')}[$__range]))")
    node_strip = strip("새 노드 대기 = 생성 뒤 5초 넘게 노드 배정을 기다린 api Pod(Karpenter 가 노드를 띄우는 동안). NodeClaim = 범위 안 "
                       "app 풀에 Karpenter 가 만든 노드(클러스터 전체) — Karpenter 지표 수집(10-29) 전 이벤트는 칸이 없다", 6, [
                           prom(f"count({waited} > 5) or on() {present(over_range=True)}", "새 노드 대기", instant=True),
                           prom(in_event('round(sum(increase(karpenter_nodeclaims_created_total{nodepool="app"}[$__range])))'),
                                "NodeClaim 생성", instant=True)],
                       empty=EMPTY)
    return row("⑥ 확장", [
        line(8, timeline_, trigger_req, trigger_sessions, stack(6, (6, dist), (2, node_strip)))])


def redis():
    cpu = timeseries("Valkey CPU · 기준 90%", "Valkey 컨테이너 CPU 사용(1코어 = 100%). Valkey 는 이벤트마다 1개, 명령을 한 스레드로 처리해 1코어가 "
                     "상한 — Pod 를 늘려도 여기가 다음 한계. 90% 이상(점선)이 이어지면 포화", 6, [
                         prom(f'sum(rate(container_cpu_usage_seconds_total{{{NS},{REDIS_POD},container="redis"}}[$__rate_interval]))',
                              "Valkey CPU")],
                     unit="percentunit", thresholds=steps(GREEN, (0.9, RED)), threshold_lines=True, minmax=(0, None),
                     no_value=EMPTY, overrides=[series("Valkey CPU", RED, fill=20)])
    exporter = "exporter(redis-exporter, 10-28 부터 수집)가 없던 이벤트도 빈 상태 글자 — 수집 여부는 오른쪽 아래 Valkey up 칸"
    ops = timeseries("Valkey 명령 · 평균 지연", "처리한 명령/s(왼쪽)와 명령당 평균 처리 시간(오른쪽 축, duration ÷ count). exporter 는 "
                     f"백분위수가 없어 평균만. {exporter}", 6, [
                         prom(f"sum(rate(redis_commands_processed_total{{{EV}}}[$__rate_interval]))", "명령/s"),
                         prom(f"sum(rate(redis_commands_duration_seconds_total{{{EV}}}[$__rate_interval])) / "
                              f"sum(rate(redis_commands_total{{{EV}}}[$__rate_interval]))", "평균 지연")],
                     unit="ops", minmax=(0, None), no_value=EMPTY, overrides=[
                         series("명령/s", BLUE, fill=30), series("평균 지연", ORANGE, fill=0, right=True, unit="s")])
    used = REDIS_MEM
    mem = timeseries("Valkey 메모리 · 기준 80%", f"used_memory ÷ maxmemory(noeviction — 차면 쓰기 오류). 점선 = 80% 주의(Console). {exporter}", 6, [
                         prom(text_labels(used, [("mb", f"round(max(redis_memory_max_bytes{{{EV}}}) / 1048576)")],
                                          [("name", ["mb"], [("(.*)", "Valkey 메모리 · maxmemory ${1}MB")])], commas=("mb",)), "{{name}}")],
                     unit="percentunit", thresholds=steps(GREEN, (0.8, YELLOW)), threshold_lines=True, minmax=(0, None), no_value=EMPTY, overrides=[{"matcher": {"id": "byFrameRefID", "options": "A"}, "properties": [
                         {"id": "color", "value": {"mode": "fixed", "fixedColor": "#73BFB8"}}, {"id": "custom.fillOpacity", "value": 30}]}])
    errors = redis_errors("$__rate_interval")
    conns = timeseries("Valkey 연결 · 오류", "연결된 클라이언트 수와 OOM · 거부 오류/s(오른쪽 축) = 메모리 부족(OOM) 명령 + 거부된 연결. "
                       f"err=ERR 는 exporter 자체 명령 오류라 뺐다. {exporter}", 6, [
                           prom(f"max(redis_connected_clients{{{EV}}})", "연결"), prom(errors, "OOM · 거부")],
                       count=True, no_value=EMPTY, overrides=[
                           series("연결", PURPLE), series("OOM · 거부", RED, right=True, fill=0, count=True)])
    redis_restarts = f'kube_pod_container_status_restarts_total{{{NS},{REDIS_POD},container="redis"}}'
    # Valkey up 칸 = 범위 안 Valkey 끊김 단계(이벤트 인프라 · 장애 대응과 같은 규칙 — event_common.redis_down_level, 2026-11-06)
    valkey_map = [gray_empty(EMPTY)] + value_map((-1, NOT_COLLECTED, GRAY), (0, "끊김 1분+", RED), (0.5, "끊김 15초+", YELLOW))
    redis_strip = strip("범위 안 Valkey 재시작(1 이상 주황) · Valkey up = 범위 안 Valkey 끊김(Valkey up(지표 redis_up) · exporter up 0)이 1분 이어졌으면 "
                        "빨강 '끊김 1분+', 15초 이어졌으면 노랑 '끊김 15초+', 아니면 1(이벤트 인프라 계층 상태 카드 · 장애 대응 수집 칸과 같은 규칙 — "
                        "15초 수집 이벤트는 15초 점 4개 · 1개, 1초 수집은 1분 · 15초 이어진 끊김, 이벤트 정리 중(시작 전 발급 0 포함) 제외). "
                        "이벤트는 있는데 exporter(redis-exporter)가 없으면 Valkey up 칸이 '수집 없음'", 6, [
                            prom(f"round(sum(increase({redis_restarts}[$__range]))) or on() {present(over_range=True)}", "재시작",
                                 instant=True),
                            prom(f"({redis_down_level('$__range')}) or on() ({ALIVE} * 0 - 1)", "Valkey up", instant=True)],
                        thresholds=ANY_YELLOW, empty=EMPTY, mappings=value_map((-1, NOT_COLLECTED, GRAY)),
                        overrides=[by_name("Valkey up", ("thresholds", AT_LEAST_ONE), ("mappings", valkey_map))])
    return row("⑦ Valkey", [
        line(10, cpu, ops, mem, stack(6, (8, conns), (2, redis_strip)))])


def edge_aws():
    cf = timeseries("CloudFront 요청 (공용)", "배포(tetra-dev-mt)가 받은 요청 수(1분 합) — 모든 테넌트 합(배포 하나를 같이 쓰고 이벤트 차원이 없다). "
                    "캐시 적중률은 CloudFront 추가 지표가 꺼져 있어 없다. CloudWatch us-east-1", 8, [
                        cw("AWS/CloudFront", "Requests", CF, "Sum", "요청/분", period="60", ds=CW_USE1)],
                    decimals=0, minmax=(0, None), no_value=EMPTY, transformations=drop_empty_series(),
                    overrides=[series("요청/분", BLUE, fill=30)])
    use1 = {"period": "60", "ds": CW_USE1, "hide": True}
    gate = timeseries("api-gate Function · WAF Count (공용)", "api-gate(CloudFront Function) 실행 수 — 게이트(입장 닫힘 503 · 종료 404)와 시간 "
                      "응답(/api/issuance/time)이 여기서 처리된다. Function 오류는 이벤트 중 없는 분에 회색 0 선 'Function 오류 없음'(CloudWatch 는 "
                      "0 인 분에 점을 주지 않는다 — 범위 끝 3분 제외). WAF Count(Count 모드 규칙에 걸린 요청, 규칙 합 — 막지 않고 센다)는 없으면 "
                      "선이 없다. 모든 테넌트 합. CloudWatch us-east-1, 1분 합", 8, cw_zero_line([
                          ("Function 실행/분", cw("AWS/CloudFront", "FunctionInvocations", API_GATE, "Sum", "Function 실행/분", **use1)),
                          ("Function 오류/분", cw("AWS/CloudFront", "FunctionExecutionErrors", API_GATE, "Sum", "Function 오류/분", **use1)),
                          ("WAF Count 매칭/분", cw_expr(f"SUM(SEARCH('{{AWS/WAFV2,Rule,WebACL}} MetricName=\"CountedRequests\" WebACL=\"{WAF}\" "
                                                       "NOT Rule=\"ALL\"', 'Sum', 60))", "WAF Count 매칭/분", **use1))],
                          "Function 오류 없음", ["Function 오류/분"], present()),
                      count=True, no_value=EMPTY, transformations=drop_empty_series(), overrides=[
                          series("Function 실행/분", "#73BFB8", fill=30, span=True), series("Function 오류/분", RED),
                          series("WAF Count 매칭/분", ORANGE, span=True), series("Function 오류 없음", GRAY, fill=0)])
    alb = timeseries("ALB 대상 그룹 p99 · 5xx · 정상 대상", "이 테넌트 발급 대상 그룹(대상 그룹 이름에 이벤트 id 가 없어 테넌트 "
                     "토큰 + 시간 범위로 고른다 — 같은 테넌트 이벤트가 겹치면 섞임). 대상 p99(왼쪽) · 대상이 돌려준 5xx(1분 합) · 정상 대상 "
                     "수(오른쪽 축). 대상 5xx 는 이벤트 중 없는 분에 회색 0 선 '대상 5xx 없음'(범위 끝 3분 제외). 앱 p99(④)보다 크면 Tomcat 앞에서 "
                     "기다린 시간이 있다는 뜻. CloudWatch 서울", 8, cw_zero_line([
                         ("대상 p99", cw_expr(f"MAX({tg_search('TargetResponseTime', 'p99')})", "대상 p99", period="60", hide=True)),
                         ("대상 5xx/분", cw_expr(f"SUM({tg_search('HTTPCode_Target_5XX_Count', 'Sum')})", "대상 5xx/분", period="60", hide=True)),
                         ("정상 대상", cw_expr(f"SUM({tg_search('HealthyHostCount', 'Minimum')})", "정상 대상", period="60", hide=True))],
                         "대상 5xx 없음", ["대상 5xx/분"], present()),
                     unit="s", minmax=(0, None), no_value=EMPTY, transformations=drop_empty_series(), overrides=[
                         series("대상 p99", ORANGE, span=True), series("대상 5xx/분", RED, right=True, unit="none", decimals=0),
                         series("정상 대상", GREEN, right=True, unit="none", decimals=0, fill=0, span=True),
                         series("대상 5xx 없음", GRAY, right=True, unit="none", decimals=0, fill=0)])  # 대상 5xx/분과 같은 축(설정이 다르면 축이 하나 더 생긴다)
    rds = {"DBInstanceIdentifier": RDS}
    rds_graph = timeseries("RDS CPU · 연결 (공용) · 기준 80%", f"{RDS} CPU 사용률(왼쪽 축 %, 점선 = Console 주의 80%)과 연결 수(오른쪽 축) — 발급 "
                           "INSERT 가 몰리는 시각에 같이 본다. 공용 DB(모든 테넌트). CloudWatch 서울 1분", 8, [
                               cw("AWS/RDS", "CPUUtilization", rds, "Average", "CPU", period="60"),
                               cw("AWS/RDS", "DatabaseConnections", rds, "Maximum", "연결", period="60")],
                           no_value=EMPTY,
                           overrides=[series("CPU", GREEN, unit="percent", minmax=(0, None),  # 연결(보라)과 정보색이 가까워 — 계열 색 나눔
                                             thresholds=steps(GREEN, (80, YELLOW)), threshold_lines=True),
                                      series("연결", PURPLE, right=True, unit="none", decimals=0, minmax=(0, None))])
    alb_app = timeseries("ALB 요청 · 앱 요청", "ALB 가 넘긴 요청 vs 앱이 받은 요청(/분). ALB = 이 테넌트 발급 대상 그룹 RequestCount(1분 합, 같은 테넌트 이벤트가 "
                         "겹치면 섞임). 앱 = http_server_requests 1분 증가(health · actuator 제외 — ALB 상태 검사는 RequestCount 에 없다). "
                         "차이가 계속 벌어지면 ALB 와 Pod 사이에서 요청이 사라진 것(연결 거부 · 시간 초과)", 8, [
                             cw_expr(f"SUM({tg_search('RequestCount', 'Sum')})", "ALB 요청/분", period="60"),
                             prom(f"sum(increase({REQ}[1m]))", "앱 요청/분", interval="1m")],
                         decimals=0, minmax=(0, None), no_value=EMPTY, transformations=drop_empty_series(),
                         overrides=[series("ALB 요청/분", BLUE, fill=30), series("앱 요청/분", GREEN, fill=0)])
    links = text_panel("이 테넌트 · 이벤트를 다른 대시보드에서 — 지금 시간 범위를 그대로 넘긴다. Tetra / 플랫폼 = 애드온 · 자동화 · RDS, "
                       "Kubernetes / Pods = 이 테넌트 네임스페이스의 Pod", 8,
                       "- [Tetra / 플랫폼](/d/tetra-platform?${__url_time_range})\n"
                       "- [Kubernetes / Pods · 이 테넌트](/d/k8s_views_pods?var-namespace=tenant-${tenant}&${__url_time_range})",
                       title="다른 화면")
    return row("⑧ 엣지 · AWS", [
        line(8, cf, gate, alb), line(8, rds_graph, alb_app, links)], collapsed=True)


def build():
    return dashboard(
        UID, "Tetra / 이벤트 그래프 상세", ABOUT,
        [summary(), story(), traffic(), latency(), app_pods(), scaling(), redis(), edge_aws()],
        links=[link("tetra-platform", "Tetra / 플랫폼"),
               link("k8s_views_pods", "Kubernetes / Pods · 이 테넌트", "var-namespace=tenant-$tenant"),
               link("tetra-incident", "Tetra / 이벤트 장애 대응", "var-tenant=$tenant&var-event=$event")],
        tags=["tetra", "event"], time_from="now-1h", refresh="", variables=VARIABLES,
        head=[line(8, event_list(UID, 24))])
