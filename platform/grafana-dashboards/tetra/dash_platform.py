# Tetra / 플랫폼 — 플랫폼이 이벤트를 받을 준비가 돼 있나 (인프라 운영팀, 하루 단위). 서비스 숫자(재고 · 발급 결과)는 넣지 않는다
# 쿼리는 Console(tetra-mvp-operations-console-api PromQueries · TrafficQueries)과 같게. 노드 풀 = label_tetra_io_pool(system · app · redis)
# 변수 없음 — 데이터 소스 uid 고정(prometheus · cloudwatch-seoul). cAdvisor · kube-state-metrics 에는 event_id 가 없다
# 배치는 시안 FinalPlatform — 화면에 보이는 문장(칸 보조 문구 · Ready / 전체 등)은 PromQL 글자 라벨(text_labels)로 만든다
from event_common import ISSUANCE_ALB
from grafana import (ANY_RED, ANY_YELLOW, AT_LEAST_ONE, BLUE, EMPTY_TEXT, GRAY, GREEN, ORANGE, OVER_100, POOL_SHOWN, PROM, PURPLE, RED,
                     TRANSPARENT, USAGE_PCT, YELLOW, alert_list, bar_lcd, by_name, combined_map, cw, cw_expr, cw_zero_line, dashboard, data_link,
                     divide, grid, kst_hhmm, lcd_placeholder, line, link, prom, regex_map, ref_line, row, series, series_matrix, stack, stat,
                     steps, strip, table, text_labels, tile, timeline, timeseries, value_map)

UID = "tetra-platform"
ABOUT = "플랫폼이 이벤트를 받을 준비가 돼 있나 — 애드온 · 모니터링 자체 · 노드 · GitOps · 자동화 · DB. 이벤트와 무관하게 하루 단위로 본다"

# ---------- 대상 ----------
ACCOUNT, REGION = "261806339876", "ap-northeast-2"
STATE_MACHINES = [  # (이름, 표시) — Console OPS-05 와 같은 5개
    ("tetra-dev-event-register", "WF1-2 등록 · 배포"),
    ("tetra-dev-hosting-start", "WF2-1 호스팅 시작"),
    ("tetra-dev-event-open", "WF2-2 이벤트 오픈"),
    ("tetra-dev-event-end", "WF4 종료"),
    ("tetra-dev-tenant-provision", "WF5 테넌트 환경 준비"),
]
DLQS = [  # infra-aws 35-web monitoring_dlq_names 와 같은 목록 (큐는 ops-workflows 가 만든다)
    ("tetra-dev-approve-result-dlq", "approve-result"),
    ("tetra-dev-event-lifecycle-result-dlq", "event-lifecycle-result"),
    ("tetra-dev-tenant-result-dlq", "tenant-result"),
    ("tetra-dev-scheduler-dlq", "scheduler"),
    ("tetra-dev-wf-events-dlq", "wf-events"),
]
RDS = "tetra-dev-mysql"
WEB = [  # (이름, ALB arn_suffix, 대상 그룹 arn_suffix) — infra-aws 35-web
    ("Portal", "app/tetra-dev-portal/ade59fd6aa758729", "targetgroup/tetra-dev-portal/1e63fe4022e2c62e"),
    ("Console", "app/tetra-dev-console/e370dd74b1489b42", "targetgroup/tetra-dev-console/bcb99a071512da3c"),
]


def arn(sm):
    return f"arn:aws:states:{REGION}:{ACCOUNT}:stateMachine:{sm}"


FAILED = 'MetricName="ExecutionsFailed" OR MetricName="ExecutionsTimedOut" OR MetricName="ExecutionsAborted"'


def failed_search(*sms, period=3600):
    """상태 머신들의 실패 · 시간 초과 · 중단 합 (지표 = 상태 머신 수 × 3)"""
    names = " OR ".join(f'StateMachineArn="{arn(s)}"' for s in sms)
    return f"SUM(SEARCH('{{AWS/States,StateMachineArn}} ({FAILED}) ({names})', 'Sum', {period}))"


def dlq_search(metric, period):
    """DLQ 5개의 지표 하나 (Maximum)"""
    names = " OR ".join(f'QueueName="{q}"' for q, _ in DLQS)
    return f"SEARCH('{{AWS/SQS,QueueName}} MetricName=\"{metric}\" ({names})', 'Maximum', {period})"


DLQ_VISIBLE = f"SUM({dlq_search('ApproximateNumberOfMessagesVisible', 3600)})"

# ---------- PromQL 조각 ----------
RUNNING = 'and on(namespace,pod) (kube_pod_status_phase{phase="Running"} == 1)'  # Requests · Limits 는 Running Pod 만
POOL = "* on(node) group_left(label_tetra_io_pool) kube_node_labels"
ZERO_POOLS = ' or label_replace(vector(0), "label_tetra_io_pool", "app", "", "") or label_replace(vector(0), "label_tetra_io_pool", "redis", "", "")'
PLATFORM_NS = "keda|kube-system|external-secrets|argocd|monitoring"  # 애드온이 사는 네임스페이스
ADDON_DEPLOY = ("keda-operator|keda-operator-metrics-apiserver|karpenter|aws-load-balancer-controller|external-secrets|"
                "external-secrets-webhook|argocd-server|argocd-repo-server|kube-prometheus-stack-grafana")
ADDON_STS = "argocd-application-controller|prometheus-kube-prometheus-stack-prometheus"
POD_MEMBER = '"member", "$1", "pod", "(.+?)(-[a-z0-9]{8,10}-[a-z0-9]{5}|-[0-9]+)"'  # Pod 이름 → Deployment · StatefulSet 이름
ADDONS = [  # (표 순서 · 이름, 구성 요소 정규식) — ③ 애드온 가용 표의 7줄
    ("KEDA", "keda-.*"), ("Karpenter", "karpenter"), ("AWS LB Controller", "aws-load-balancer-controller"),
    ("External Secrets", "external-secrets.*"), ("ArgoCD", "argocd-.*"),
    ("Prometheus", "prometheus-kube-prometheus-stack-prometheus"), ("Grafana", "kube-prometheus-stack-grafana"),
]


def ratio(metric, resource):
    """Running Pod 의 requests · limits 합 ÷ 할당 가능 (클러스터)"""
    return (f'sum(kube_pod_container_resource_{metric}{{resource="{resource}"}} {RUNNING}) '
            f'/ sum(kube_node_status_allocatable{{resource="{resource}"}})')


def pool_ratio(resource):
    return (f'sum by (label_tetra_io_pool) ((kube_pod_container_resource_requests{{resource="{resource}"}} {RUNNING}) {POOL}) '
            f'/ sum by (label_tetra_io_pool) (kube_node_status_allocatable{{resource="{resource}"}} {POOL})')


def pool_nodes(pool):
    return f'count by (label_tetra_io_pool) (kube_node_labels{{label_tetra_io_pool="{pool}"}})'


def new_pods(ns, window, seconds):
    """window 안에 새로 뜬 Pod. 값 = 생성 시각(초)
    DaemonSet(Karpenter 노드가 뜨고 질 때마다) · Job(sync 때마다 도는 훅 — kps admission-create 등)은 다시 뜬 게 아니라 뺀다"""
    return (f'(last_over_time(kube_pod_created{{namespace=~"{ns}"}}[{window}]) > time() - {seconds}) '
            f'unless on(namespace,pod) last_over_time(kube_pod_owner{{owner_kind=~"DaemonSet|Job"}}[{window}])')


def addon_ok(ns, deploy=None, sts=None):
    """애드온 하나: 모든 구성 요소가 Ready 면 1"""
    parts = []
    if deploy:
        s = f'namespace="{ns}",deployment=~"{deploy}"'
        parts.append(f"min(kube_deployment_status_replicas_available{{{s}}} >= bool kube_deployment_spec_replicas{{{s}}})")
    if sts:
        s = f'namespace="{ns}",statefulset=~"{sts}"'
        parts.append(f"min(kube_statefulset_status_replicas_ready{{{s}}} >= bool kube_statefulset_replicas{{{s}}})")
    return f'(min({" or ".join(parts)}) or vector(0))'


ADDONS_OK = " + ".join([
    addon_ok("keda", "keda-operator|keda-operator-metrics-apiserver"),
    addon_ok("kube-system", "karpenter"),
    addon_ok("kube-system", "aws-load-balancer-controller"),
    addon_ok("external-secrets", "external-secrets|external-secrets-webhook"),
    addon_ok("argocd", "argocd-server|argocd-repo-server", "argocd-application-controller"),
    addon_ok("monitoring", None, "prometheus-kube-prometheus-stack-prometheus"),
])


def member(deploy_metric, sts_metric):
    return (f'max by (namespace, member) (label_replace({deploy_metric}{{namespace=~"{PLATFORM_NS}",deployment=~"{ADDON_DEPLOY}"}}, '
            f'"member", "$1", "deployment", "(.*)") or label_replace({sts_metric}{{namespace=~"{PLATFORM_NS}",statefulset=~"{ADDON_STS}"}}, '
            f'"member", "$1", "statefulset", "(.*)"))')


MEMBER_READY = member("kube_deployment_status_replicas_available", "kube_statefulset_status_replicas_ready")
MEMBER_DESIRED = member("kube_deployment_spec_replicas", "kube_statefulset_replicas")
MEMBER_RESTARTS = (f'sum by (namespace, member) (label_replace(increase(kube_pod_container_status_restarts_total{{namespace=~"{PLATFORM_NS}"}}[24h]), '
                   f'{POD_MEMBER})) and on(namespace, member) {MEMBER_DESIRED}')
MEMBER_RECREATED = (f'(count by (namespace, member) (label_replace({new_pods(PLATFORM_NS, "24h", 86400)}, {POD_MEMBER})) '
                    f'or on(namespace, member) ({MEMBER_DESIRED} * 0)) and on(namespace, member) {MEMBER_DESIRED}')


def by_addon(expr):
    """구성 요소(member) → 애드온 라벨 addon = '<순서> <이름>'(표 정렬용, 화면에는 이름만) 으로 묶어 더한다"""
    for i, (name, rx) in enumerate(ADDONS, 1):
        expr = f'label_replace({expr}, "addon", "{i} {name}", "member", "{rx}")'
    return f"sum by (namespace, addon) ({expr})"


SYSTEM_READY = ('(count(kube_node_labels{label_tetra_io_pool="system"} * on(node) group_left() '
                '(kube_node_status_condition{condition="Ready",status="true"} == 1)) or vector(0))')  # Ready system 노드 수
EVENTS_RUNNING = ('count(sum by (label_tetra_io_event_id) (kube_pod_labels{label_tetra_io_component="api"} '
                  '* on(namespace,pod) group_left() kube_pod_status_ready{condition="true"}) > 0) or vector(0)')
EVENTS_ENDED = ('count(count by (name) (last_over_time(argocd_app_info{project="events"}[24h])) '
                'unless on(name) count by (name) (argocd_app_info{project="events"})) or vector(0)')  # 24시간 안에 사라진 이벤트 앱
NODE_CPU = ('(1 - avg by (nodename) (rate(node_cpu_seconds_total{mode="idle"}[5m]) * on(instance) group_left(nodename) '
            'node_uname_info))')  # 노드별 CPU 실사용(node-exporter, 모든 코어 대비) — ② 노드 막대 · 이벤트 인프라 자원 지도
TSDB_BYTES = ("max(prometheus_tsdb_storage_blocks_bytes + prometheus_tsdb_wal_storage_size_bytes "
              "+ prometheus_tsdb_head_chunks_storage_size_bytes)")


# ---------- 줄 ----------
def summary():
    def pool(p):
        return f'(count(kube_node_labels{{label_tetra_io_pool="{p}"}}) or vector(0))'

    ready = SYSTEM_READY
    nodes = tile("system 노드 Ready", "system 노드 Ready / 전체 — Ready 2대 이상이어야 초록(노드 그룹 최소 2 · 최대 3). 아래는 app 노드 · "
                 "valkey 노드 수(풀 redis) — 이벤트 때만 Karpenter 가 띄운다(평소 0 이 정상, 둘 다 0 이면 '이벤트 없음')", 4,
                 prom(text_labels(ready, [("r", ready), ("t", pool("system")), ("a", pool("app")), ("d", pool("redis"))], [
                     ("big", ["r", "t"], [("(.*);(.*)", "${1} / ${2}")]),
                     ("sub", ["a", "d"], [("(.*);(.*)", "app 노드 ${1} · valkey 노드 ${2}"), ("0;0", "app 노드 0 · valkey 노드 0 · 이벤트 없음")])]),
                      instant=True, table=True),
                 value="big", sub_field="sub", thresholds=steps(RED, (2, GREEN)))
    addons = tile("애드온", "KEDA · Karpenter · AWS LB Controller · External Secrets · ArgoCD · Prometheus 중 구성 요소가 모두 "
                  "Ready 인 것의 수. 6 / 6 이 아니면 빨강 — ③ 애드온 가용 표에서 어느 것인지 본다", 4,
                  prom(ADDONS_OK, "정상", instant=True, table=True), sub="애드온 6개 · 자세히 ③",
                  thresholds=steps(RED, (6, GREEN)),
                  mappings=value_map((6, "6 / 6 정상", GREEN), *[(k, f"{k} / 6", RED) for k in range(6)]))
    events = tile("진행 중 이벤트", "진행 중 = api Ready Pod 가 있는 이벤트. 오늘 종료 = 24시간 안에 사라진 ArgoCD 이벤트 앱(종료 때 지워진다). "
                  "다음 이벤트 일정은 Console OPS-05 에서", 4,
                  prom(text_labels(EVENTS_RUNNING, [("n", EVENTS_ENDED)],
                                   [("sub", ["n"], [("(.*)", "오늘 종료 ${1}")])]), instant=True, table=True),
                  sub_field="sub", thresholds=steps(BLUE))
    failed = tile("자동화 실패 · 24h", "상태 머신 5개(WF1-2 · WF2-1 · WF2-2 · WF4 · WF5)의 실패 · 시간 초과 · 중단 합(지난 24시간, "
                  "CloudWatch 서울). 1 이상이면 빨강 — ⑥ 에서 어느 상태 머신인지 보고, 어디서 멈췄나는 Console OPS-05 실행 상세", 4,
                  cw_expr(failed_search(*[s for s, _ in STATE_MACHINES], period=86400), "실패", period="86400"),
                  sub="상태 머신 5개 · 자세히 ⑥", thresholds=ANY_RED, time_from="24h")
    dlq = tile("DLQ 메시지", "자동화 DLQ 5개에 쌓인 메시지 수(최근 값, CloudWatch 서울). 1 이상이면 빨강 — 처리 못 한 결과가 있다. "
               "어느 큐인지는 ⑥", 4, cw_expr(DLQ_VISIBLE, "DLQ"), sub="큐 5개", thresholds=ANY_RED, time_from="24h")
    restarts = 'round(sum(increase(kube_pod_container_status_restarts_total{namespace="monitoring"}[24h]))) or vector(0)'
    created = new_pods("monitoring", "24h", 86400)
    count = f"({restarts}) + (count({created}) or vector(0))"
    latest = (f'topk(1, label_replace(label_replace(label_replace({created}, {POD_MEMBER}), "who", "$1", "member", "(.*)"), '
              f'"who", "$1", "member", "(?:[a-z]+-)?kube-prometheus-stack-(.+)"))')  # 가장 최근에 뜬 Pod → grafana · prometheus …
    hhmm_nums, hhmm_text = kst_hhmm(latest, "sub", before=["who"])
    with_pod = text_labels(f"({count}) + on() group_left(who) (0 * {latest})", hhmm_nums, [hhmm_text])
    monitoring = tile("모니터링 재시작 · 24h", "monitoring 네임스페이스 컨테이너 재시작 수 + 새로 뜬 Pod 수(DaemonSet · Job 제외). 아래는 "
                      "가장 최근에 새로 뜬 구성 요소와 시각(한국 시각) — 컨테이너 재시작만 있으면 시각 없이 '컨테이너 재시작'. "
                      "대시보드 · 설정 변경 직후 재생성은 정상, 매일 찍히면 ③ 에서 본다", 4,
                      prom(f'{with_pod} or on() label_replace(({count}) > 0, "sub", "컨테이너 재시작", "", "") '
                           f'or on() label_replace({count}, "sub", "24시간 안에 없음", "", "")', instant=True, table=True),
                      sub_field="sub", thresholds=ANY_YELLOW)
    alerts = alert_list("지금 울리는 경보", "Prometheus 경보 규칙(kube-prometheus-stack)의 firing · pending. Watchdog · InfoInhibitor 는 "
                        "뺐다. KubeCPUQuotaOvercommit · KubeMemoryQuotaOvercommit 은 테넌트 ResourceQuota 합이 클러스터보다 커서 "
                        "늘 울린다", 12, PROM, '{alertname!~"Watchdog|InfoInhibitor"}')
    return row("① 요약", [line(6, grid(3, 3, nodes, addons, events, failed, dlq, monitoring), alerts)])  # 왼쪽 칸 3 × 2 · 오른쪽 경보


def capacity():
    def usage(kind, resource, real):
        lcd = bar_lcd(f"클러스터 {kind}", f"실사용 = node-exporter(Console 과 같다). Requests = Running Pod 요청 합 ÷ 할당 가능 — "
                      f"85% 넘으면 다음 Pod 는 새 노드를 기다린다(Karpenter)", 8,
                      [prom(real, "실사용", instant=True), prom(ratio("requests", resource), "Requests", instant=True)],
                      name_placement="top")
        x = ratio("limits", resource)
        limits = strip(f"{kind} Limits = Running Pod 한도 합 ÷ 할당 가능. 100% 넘으면 빨강 · 오버커밋 — 모든 Pod 가 한도까지 쓰면 "
                       f"노드가 모자란다(넘는 것 자체는 흔하다)", 8,
                       [prom(f'label_replace({x} > 1, "note", " · 오버커밋", "", "") or {x} <= 1', "Limits{{note}}", instant=True)],
                       unit="percentunit", thresholds=OVER_100)
        return stack(8, (5, lcd), (2, limits))

    def pool_req(pool):
        """풀 하나의 CPU Requests 비율 + 라벨 nodes(노드 수). 노드가 없으면 0 · 노드 0 — 풀마다 쿼리를 나눠 순서를 고정한다"""
        has = text_labels(f'{pool_ratio("cpu")} and on(label_tetra_io_pool) {pool_nodes(pool)}', [("nodes", pool_nodes(pool))],
                          [], by="label_tetra_io_pool", keep=("nodes",))
        return prom(f'{has} or on() label_replace(label_replace(vector(0), "label_tetra_io_pool", "{pool}", "", ""), "nodes", "0", "", "")',
                    f"{POOL_SHOWN.get(pool, pool)} 풀 · 노드 {{{{nodes}}}}개", instant=True)

    pools = bar_lcd("풀별 CPU Requests", "노드 풀(label_tetra_io_pool)별 Running Pod CPU 요청 ÷ 그 풀의 할당 가능(이벤트 인프라 '자원 "
                    "한계'의 app 풀 CPU Requests 와 같은 식). app · valkey(풀 redis)는 이벤트 때만 노드가 있다(없으면 0 · 노드 0개). 메모리는 "
                    "참고/Kubernetes 노드 화면", 8,
                    [pool_req(p) for p in ("system", "app", "redis")], name_placement="top")

    def node_cpu(pool, w):
        expr = (f'label_replace({NODE_CPU} * on(nodename) group_left() '
                f'label_replace(kube_node_labels{{label_tetra_io_pool="{pool}"}}, "nodename", "$1", "node", "(.*)"), '
                '"short", "$1", "nodename", "ip-([0-9-]+)[.].*")')
        empty, empty_override = lcd_placeholder("short", "노드 없음")
        shown = POOL_SHOWN.get(pool, pool)
        return bar_lcd(f"{shown} 풀 · 노드 CPU", f"{shown} 풀 노드별 CPU 실사용 = 1 − idle(node-exporter, 5분 rate — 모든 코어 대비, Console "
                       "과 같다). 값 = 범위 끝. 이름 = 노드 IP, 노드가 없으면 '노드 없음'. 막대를 누르면 참고/Kubernetes 노드 화면", w, [prom(expr + empty, "{{short}}", instant=True)],
                       vertical=True, overrides=[empty_override], display_name="${__field.labels.short}",
                       links=[data_link("노드 보기 (Kubernetes / Views / Nodes)",
                                        "/d/k8s_views_nodes?var-node=${__field.labels.nodename}&${__url_time_range}")])

    return row("② 클러스터 용량", [
        line(7, usage("CPU", "cpu", '1 - avg(rate(node_cpu_seconds_total{mode="idle"}[5m]))'),
             usage("메모리", "memory", "1 - sum(node_memory_MemAvailable_bytes) / sum(node_memory_MemTotal_bytes)"), pools),
        line(6, node_cpu("app", 14), node_cpu("redis", 4), node_cpu("system", 6))])


def addons_self():
    ready, desired = by_addon(MEMBER_READY), by_addon(MEMBER_DESIRED)
    short = f"clamp_min({desired} - {ready}, 0)"
    restarts = f"round({by_addon(MEMBER_RESTARTS)}) or on(namespace, addon) ({desired} * 0)"
    rows = text_labels(short, [("r", ready), ("t", desired), ("s", short), ("rs", restarts), ("rc", by_addon(MEMBER_RECREATED))], [
        ("ready", ["r", "t", "s"], [("(.*);(.*);(.*)", "${1} / ${2} · 부족 ${3}"), ("(.*);(.*);0", "${1} / ${2}")]),
        ("rr", ["rs", "rc"], [("(.*);(.*)", "● 재시작 ${1} · 재생성 ${2}"), ("0;(.*)", "● 재생성 ${1}"),
                              ("(.*);0", "● 재시작 ${1}"), ("0;0", "● 0")])], by="namespace, addon")
    addon_table = table("애드온 가용", "애드온별 Ready / 전체(Deployment · StatefulSet 합). 모자라면 줄 전체 빨강. 재시작 · 재생성(24h, "
                        "DaemonSet · Job 제외)이 있으면 주황 — 무엇이 언제인지는 참고/Kubernetes Pods. 재생성을 여기서 본다(10-28 Grafana 가 "
                        "매일 다시 떠도 몰랐던 일)", 8,
                        [prom(rows, instant=True, table=True)],
                        rename={"addon": "애드온", "namespace": "네임스페이스", "ready": "Ready / 전체", "rr": "재시작 · 재생성"},
                        order=["애드온", "네임스페이스", "Ready / 전체", "재시작 · 재생성"], exclude=("Time", "Value"),
                        sort=[("애드온", False)], widths={"애드온": 130, "네임스페이스": 120, "Ready / 전체": 90},
                        overrides=[by_name("애드온", ("mappings", regex_map(("^[0-9]+ (.*)$", "$1")))),
                                   by_name("Ready / 전체", ("color", {"mode": "thresholds"}), ("thresholds", steps(TRANSPARENT)),
                                           ("mappings", regex_map(("부족", None, RED))),
                                           ("custom.cellOptions", {"type": "color-background", "mode": "basic", "applyToRow": True})),
                                   by_name("재시작 · 재생성", ("custom.cellOptions", {"type": "color-text"}),
                                           ("mappings", regex_map(("^● 0$", None, GREEN), ("^● .+", None, YELLOW))))])
    recreate_bars = timeseries("시간당 애드온 Pod 재생성", "애드온 네임스페이스 5개(keda · kube-system · external-secrets · argocd · "
                               "monitoring)에 새로 뜬 Pod 수 합(DaemonSet · Job 제외, kube_pod_created). 배포 · 설정 변경 때 잠깐 찍히면 "
                               "정상, 매일 · 계속 찍히면 재시작 반복", 8, [
                                   prom(f"count({new_pods(PLATFORM_NS, '$__interval', '$__interval_ms / 1000')})",
                                        "새로 뜬 Pod", interval="1h")],
                               bars=True, decimals=0, no_value="0", overrides=[series("새로 뜬 Pod", color=ORANGE)])
    pvc = ('max(kubelet_volume_stats_capacity_bytes{namespace="monitoring",'
           'persistentvolumeclaim=~"prometheus-kube-prometheus-stack-prometheus-db-.*"})')
    storage = timeseries("Prometheus 저장 · 수집", "TSDB(블록 + WAL + head) 크기. 점선 = PVC 용량 · 보존 한도(retentionSize 15GiB) — "
                         "한도를 넘으면 오래된 블록부터 지운다(보존 기간보다 먼저)", 8, [
                             prom(TSDB_BYTES, "TSDB 크기"), prom(pvc, "PVC 용량"),
                             prom("max(prometheus_tsdb_retention_limit_bytes)", "보존 한도")],
                         unit="bytes", minmax=(0, None), overrides=[
                             series("TSDB 크기", color=BLUE, fill=30), series("PVC 용량", color=GRAY, dashed=True, fill=0),
                             series("보존 한도", color=ORANGE, dashed=True, fill=0)])
    scrape = strip("수집 대상 DOWN = Prometheus 가 긁지 못한 대상 수(up == 0, 1 이상이면 빨강 — 이벤트 Pod 가 내려가는 동안 잠깐 찍힐 수 "
                   "있다). 보존 N일 = 보존 기간(retention) · 지금 = 가장 오래된 데이터부터 지금까지(일). 기간을 늘린 뒤에는 하루씩 늘어난다", 8, [
                       prom("count(up == 0) or vector(0)", "수집 대상 DOWN", instant=True),
                       prom(text_labels("(time() - min(prometheus_tsdb_lowest_timestamp_seconds)) / 86400",
                                        [("days", "max(prometheus_tsdb_retention_limit_seconds) / 86400")], [], keep=("days",)),
                            "보존 {{days}}일 · 지금", instant=True)],
                   unit="suffix:일", decimals=1,
                   overrides=[by_name("수집 대상 DOWN", ("unit", "none"), ("decimals", 0), ("thresholds", ANY_RED))])
    return row("③ 애드온 · 모니터링", [
        line(10, addon_table, recreate_bars, stack(8, (8, storage), (2, scrape)))])


def nodes_karpenter():
    pools = timeseries("풀별 노드 수", "app 노드는 이벤트 때 Karpenter 가 늘리고 끝나면 정리한다. valkey 노드(풀 redis)는 이벤트마다 1대(Karpenter). "
                       "system 노드는 2대(최대 3, 노드 그룹 고정)", 12, [prom(f"count by (label_tetra_io_pool) (kube_node_labels){ZERO_POOLS}",
                                               "{{label_tetra_io_pool}}")],
                       decimals=0, step=True, overrides=[
                           series("system", BLUE, "system 노드"), series("app", GREEN, "app 노드"),
                           series("redis", RED, "valkey 노드")])
    claims = timeseries("시간당 NodeClaim 생성 · 종료 · 정리", "Karpenter 가 노드를 만들고(생성) 지우고(종료), 비거나 덜 쓰인 노드를 "
                        "줄인 것(정리 = disrupted). 이벤트 중 정리가 찍히면 이상", 12, [
                            prom(f"round(sum(increase(karpenter_nodeclaims_{m}_total[$__interval])))", t, interval="1h")
                            for m, t in (("created", "생성"), ("terminated", "종료"), ("disrupted", "정리"))],
                        bars=True, stack=True, decimals=0, no_value="0",
                        overrides=[series("생성", PURPLE), series("종료", GRAY), series("정리", ORANGE)])
    return row("④ 노드 · Karpenter", [line(8, pools, claims)])


SYNC = (("Synced", 1), ("OutOfSync", 2), ("Unknown", 3))
HEALTH = (("Healthy", 1), ("Progressing", 2), ("Suspended", 3), ("Degraded", 4), ("Missing", 5), ("Unknown", 6))


def sync_health_color(s, h):
    if h in ("Degraded", "Missing"):
        return RED
    if "Unknown" in (s, h):
        return GRAY
    if s == "OutOfSync" or h == "Progressing":
        return YELLOW
    return BLUE if h == "Suspended" else GREEN


def gitops():
    def worst_first(label, states):
        return " or ".join(f'max by (name) (argocd_app_info{{{label}=~"{s}"}}) * 0 + {v}' for s, v in states)

    states = timeline("앱별 Sync · Health", "앱마다 Sync · Health 를 한 띠로. 주황 = OutOfSync(커밋 직후 잠깐이면 정상, 오래 가면 sync 가 "
                      "막힌 것 — 오른쪽 실패 막대) · Progressing(배포 중). 빨강 = Degraded · Missing, 파랑 = Suspended, 회색 = Unknown. "
                      "지워진 앱은 띠가 끊긴다", 16,
                      [prom(f"({worst_first('sync_status', (('Unknown', 3), ('OutOfSync', 2), ('Synced', 1)))}) * 10 + "
                            f"({worst_first('health_status', (('Degraded', 4), ('Missing', 5), ('Unknown', 6), ('Progressing', 2), ('Suspended', 3), ('Healthy', 1)))})",
                            "{{name}}")],
                      combined_map(SYNC, HEALTH, sync_health_color), show_value="auto")
    syncs = timeseries("시간당 sync 성공 · 실패", "argocd_app_sync_total(job argocd-application-controller-metrics). 파랑 = 성공, "
                       "빨강 = 실패(Failed · Error)", 8, [
                           prom('round(sum(increase(argocd_app_sync_total{phase="Succeeded"}[$__interval])))', "sync 성공", interval="1h"),
                           prom('round(sum(increase(argocd_app_sync_total{phase=~"Failed|Error"}[$__interval]))) or vector(0)',
                                "sync 실패", interval="1h")],
                       bars=True, stack=True, decimals=0, no_value="0",
                       overrides=[series("sync 성공", BLUE), series("sync 실패", RED)])
    return row("⑤ GitOps", [line(8, states, syncs)])


def automation():
    def per_sm(s):
        d = {"StateMachineArn": arn(s)}
        return ([cw("AWS/States", "ExecutionsSucceeded", d, "Sum", "성공", period="86400")]
                + [cw("AWS/States", m, d, "Sum", "실패 · 시간 초과", period="86400")
                   for m in ("ExecutionsFailed", "ExecutionsTimedOut", "ExecutionsAborted")]
                + [cw("AWS/States", "ExecutionTime", d, "Average", "평균 실행 시간", period="86400")])

    sm_table = table("상태 머신별 실행 · 24h", "지난 24시간 상태 머신별 성공 · 실패(실패 + 시간 초과 + 중단) · 평균 실행 시간(CloudWatch 서울, "
                     "하루 한 칸). 실패 1 이상이면 빨강 — 어디서 멈췄나는 Console OPS-05 실행 상세. WF2-2 는 오픈 시각을 기다리는 "
                     "동안도 실행 시간에 든다", 12, [q for s, _ in STATE_MACHINES for q in per_sm(s)],
                     rename={"StateMachineArn\\Series": "상태 머신", "평균 실행 시간 (초)": "평균 실행 시간"},
                     order=["상태 머신", "성공", "실패 · 시간 초과", "평균 실행 시간"], exclude=("평균 실행 시간",),
                     before=series_matrix("StateMachineArn", "Series") + [divide("평균 실행 시간", 1000, "평균 실행 시간 (초)")],
                     time_from="24h", overrides=[
                         by_name("상태 머신", ("mappings", regex_map(*[(f".*:{s}$", t) for s, t in STATE_MACHINES]))),
                         by_name("성공", ("decimals", 0), ("noValue", "0")),
                         by_name("실패 · 시간 초과", ("decimals", 0), ("noValue", "0"), ("unit", "prefix:● "),
                                 ("color", {"mode": "thresholds"}), ("thresholds", ANY_RED),
                                 ("custom.cellOptions", {"type": "color-text"})),
                         by_name("평균 실행 시간", ("unit", "dthms"), ("noValue", "-"),
                                 ("mappings", value_map((0, "-", GRAY))))])
    week = strip("상태 머신 5개의 실패 · 시간 초과 · 중단 합(지난 7일). 1 이상이면 빨강", 12,
                 [cw_expr(failed_search(*[s for s, _ in STATE_MACHINES]), "실패 · 시간 초과 · 중단 · 7일")],
                 thresholds=ANY_RED, calc="sum", time_from="7d")
    dlq = timeseries("SQS DLQ 메시지 · 처리 지연", "DLQ 5개에 쌓인 메시지 수 합(초록)과 가장 오래 쌓인 메시지의 나이(분, 주황) — "
                     "5분마다 최대값. 1 이상이면 결과 메시지를 처리하지 못했다(큐는 ops-workflows). CloudWatch 서울", 12, [
                         cw_expr(f"SUM({dlq_search('ApproximateNumberOfMessagesVisible', 300)})", "DLQ 메시지", period="300"),
                         cw_expr(f"MAX({dlq_search('ApproximateAgeOfOldestMessage', 300)}) / 60", "가장 오래된 메시지 나이 (분)",
                                 period="300")],
                     decimals=0, minmax=(0, None), no_value="0",
                     overrides=[series("DLQ 메시지", GREEN), series("가장 오래된 메시지 나이 (분)", ORANGE)])
    return row("⑥ 자동화", [
        line(10, stack(12, (8, sm_table), (2, week)), dlq)], collapsed=True)


def rds_web():
    rds = {"DBInstanceIdentifier": RDS}
    graph = timeseries("RDS CPU · 연결", f"{RDS} CPU 사용률(왼쪽 축 %, 점선 = 주의 70% · 위험 85%)과 연결 수(오른쪽 축), 5분 단위. "
                       "CloudWatch 서울", 12, [
                           cw("AWS/RDS", "CPUUtilization", rds, "Average", "CPU", period="300"),
                           cw("AWS/RDS", "DatabaseConnections", rds, "Maximum", "연결", period="300")],
                       overrides=[series("CPU", PURPLE, unit="percent", minmax=(0, 100), thresholds=USAGE_PCT, threshold_lines=True),
                                  series("연결", GREEN, right=True, unit="none", decimals=0, minmax=(0, None))])  # CPU(보라)와 정보색이 가까워 — 계열 색 나눔
    rds_strip = strip("남은 저장 공간 = FreeStorageSpace(할당 50GB, 자동 확장 최대 200GB). 연결 = 지금 연결 수 — 0 이면 빨강(RDS 가 "
                      "멈췄거나 지표가 끊긴 것, RDS 상태 지표는 CloudWatch 에 없다)", 12, [
                          cw("AWS/RDS", "FreeStorageSpace", rds, "Minimum", "남은 저장 공간", period="300"),
                          cw("AWS/RDS", "DatabaseConnections", rds, "Maximum", "연결", period="300")],
                      unit="bytes", decimals=1,
                      overrides=[by_name("연결", ("unit", "none"), ("decimals", 0), ("thresholds", AT_LEAST_ONE))])
    lbs = " OR ".join(f'LoadBalancer="{lb}"' for _, lb, _ in WEB)
    tgs = " OR ".join(f'TargetGroup="{tg}"' for _, _, tg in WEB)
    web = timeseries("Portal · Console 5xx · 정상 대상", "5xx = ALB 가 만든 5xx(ELB, 대상이 없거나 응답 없음) + 대상(ECS)이 돌려준 5xx "
                     "합(5분마다). 없는 칸은 회색 0 선 '5xx 없음'(CloudWatch 는 0 인 칸에 점을 주지 않고, 2주 안에 5xx 지표가 하나도 없어도 오류 "
                     "없이 0 선 — 범위 끝은 아직 안 들어왔을 수 있어 칸이 끝나고 2분 지난 칸까지만). 정상 대상 = ALB 정상 대상 수(HealthyHostCount) "
                     "중 Portal · Console 의 적은 쪽 — 0 이면 화면이 열리지 않는다", 12, cw_zero_line([
                         ("5xx", cw_expr("SUM(SEARCH('{AWS/ApplicationELB,LoadBalancer} (MetricName=\"HTTPCode_ELB_5XX_Count\" OR "
                                         f"MetricName=\"HTTPCode_Target_5XX_Count\") ({lbs})', 'Sum', 300))", "5xx", period="300", hide=True)),
                         ("정상 대상", cw_expr(f"MIN(SEARCH('{{AWS/ApplicationELB,LoadBalancer,TargetGroup}} MetricName=\"HealthyHostCount\" "
                                            f"({tgs})', 'Minimum', 300))", "정상 대상", period="300", hide=True))],
                         "5xx 없음", ["5xx"], "vector(1)", bucket=300),
                     count=True, overrides=[series("5xx", RED), series("정상 대상", GREEN, span=True), series("5xx 없음", GRAY, fill=0)])
    # no_value 를 숫자로 두지 않는다 — 시계열은 그 값을 빈 칸(NULL)에 채워, 아직 안 들어온 마지막 칸의 정상 대상이 0 으로 그려진다
    return row("⑦ RDS · 발급 ALB LCU · Portal · Console", [
        line(9, stack(12, (7, graph), (2, rds_strip)), web), line(6, *lcu())], collapsed=True)


# ---------- 발급 ALB LCU 예약 (2026-11-04) — 분당 ReservedLCUs × 60 = 예약 LCU, PeakLCUs 는 분 값 그대로 LCU ----------
# ReservedLCUs 는 예약이 있을 때만 점이 있고(예약이 걸친 15분 묶음 안 빈 분은 0) 15분 묶음으로 9~25분 늦게 들어온다. PeakLCUs 는 예약 중
# 37~60% 분만 들어온다(빠진 분은 0 이 아니라 점 없음). LoadBalancer 를 정확히 줘야 지표 1개(안 주면 ALB 3개 — 요금 3배)
RESERVED_LCU = (f"SEARCH('{{AWS/ApplicationELB,LoadBalancer}} MetricName=\"ReservedLCUs\" LoadBalancer=\"{ISSUANCE_ALB}\"', "
                "'Maximum', 60) * 60")


def lcu():
    lb = {"LoadBalancer": ISSUANCE_ALB}
    none = {"type": "special", "options": {"match": "null+nan", "result": {"text": "예약 없음", "color": EMPTY_TEXT, "index": 0}}}
    zero = {"type": "value", "options": {"0": {"text": "예약 없음", "color": EMPTY_TEXT, "index": 1}}}
    now = stat("예약 LCU · 발급 ALB", "발급 ALB(tetra-dev-issuance-alb, 모든 이벤트 공용)에 지금 걸린 LCU 예약 = 마지막 ReservedLCUs(분당 값) × 60. "
               "예약이 없으면(점 없음 · 0) '예약 없음'. 예약을 바꾸면 provisioned 다음 정각 분부터 바뀌지만, 이 지표는 15분 묶음으로 9~25분 늦게 "
               "들어와 그동안은 앞 값이다(지난 2시간 안 마지막 값). 예약 상태(pending · provisioned)는 CloudWatch 에 없어 AWS 콘솔 · "
               "describe-capacity-reservation 으로 본다", 6, [cw_expr(RESERVED_LCU, "예약 LCU", period="60")],
               unit="none", calc="lastNotNull", no_value="예약 없음", mappings=[none, zero], time_from="2h")
    graph = timeseries("발급 ALB LCU · 예약 vs Peak", "예약 LCU(ReservedLCUs × 60, 점선 계단)와 PeakLCUs(그 분에 쓴 최대 LCU, 분 값 그대로 — 5분 "
                       "이상 간격이면 Maximum). Peak 가 예약에 닿으면 그 위는 예약 없이 늘려야 해서 늦을 수 있다. 예약은 15분 묶음으로 9~25분 늦어 "
                       "오른쪽 끝이 비어 보일 수 있고, Peak 는 예약 중 분의 절반쯤만 들어와 점이 끊긴다. CloudWatch 서울 1분", 18, [
                           cw_expr(RESERVED_LCU, "예약 LCU", period="60"),
                           cw("AWS/ApplicationELB", "PeakLCUs", lb, "Maximum", "Peak LCU", period="60")],
                       unit="none", minmax=(0, None), overrides=[ref_line("예약 LCU", ORANGE), series("Peak LCU", BLUE, fill=20)])
    return [graph, now]


def build():
    return dashboard(
        UID, "Tetra / 플랫폼", ABOUT,
        [summary(), capacity(), addons_self(), nodes_karpenter(), gitops(), automation(), rds_web()],
        links=[link("k8s_views_global", "Kubernetes / Global"), link("k8s_views_ns", "Kubernetes / Namespaces"),
               link("k8s_views_nodes", "Kubernetes / Nodes"), link("k8s_views_pods", "Kubernetes / Pods"),
               link("asdasd8rvmMxdVk", "KEDA"), link("ta8I9Q67Z", "Karpenter Capacity"),
               link("fdusq1f2alerke", "Karpenter Performance")],
        tags=["tetra", "platform"])
