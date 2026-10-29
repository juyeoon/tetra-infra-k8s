# Tetra / 플랫폼 — 플랫폼이 이벤트를 받을 준비가 돼 있나 (인프라 운영팀, 하루 단위). 서비스 숫자(재고 · 발급 결과)는 넣지 않는다
# 쿼리는 Console(tetra-mvp-operations-console-api PromQueries · TrafficQueries)과 같게. 노드 풀 = label_tetra_io_pool(system · app · redis)
# 변수 없음 — 데이터 소스 uid 고정(prometheus · cloudwatch-seoul). cAdvisor · kube-state-metrics 에는 event_id 가 없다
from grafana import (ANY_RED, ANY_YELLOW, AT_LEAST_ONE, BLUE, GRAY, GREEN, NEUTRAL, OVER_100, PROM, RED, USAGE, USAGE_PCT,
                     YELLOW, alert_list, bar_lcd, by_name, cw, cw_expr, dashboard, data_link, line, link, prom, regex_map,
                     row, stat, steps, table, timeline, timeseries, value_map)

UID = "tetra-platform"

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
ECS_CLUSTER = "tetra-dev"


def arn(sm):
    return f"arn:aws:states:{REGION}:{ACCOUNT}:stateMachine:{sm}"


FAILED = 'MetricName="ExecutionsFailed" OR MetricName="ExecutionsTimedOut" OR MetricName="ExecutionsAborted"'


def failed_search(*sms):
    """상태 머신들의 실패 · 시간 초과 · 중단 합 (지표 = 상태 머신 수 × 3)"""
    names = " OR ".join(f'StateMachineArn="{arn(s)}"' for s in sms)
    return f"SUM(SEARCH('{{AWS/States,StateMachineArn}} ({FAILED}) ({names})', 'Sum', 3600))"


DLQ_VISIBLE = "SUM(SEARCH('{AWS/SQS,QueueName} MetricName=\"ApproximateNumberOfMessagesVisible\" (%s)', 'Maximum', 3600))" % (
    " OR ".join(f'QueueName="{q}"' for q, _ in DLQS))

# ---------- PromQL 조각 ----------
RUNNING = 'and on(namespace,pod) (kube_pod_status_phase{phase="Running"} == 1)'  # Requests · Limits 는 Running Pod 만
POOL = "* on(node) group_left(label_tetra_io_pool) kube_node_labels"
ZERO_POOLS = ' or label_replace(vector(0), "label_tetra_io_pool", "app", "", "") or label_replace(vector(0), "label_tetra_io_pool", "redis", "", "")'
PLATFORM_NS = "keda|kube-system|external-secrets|argocd|monitoring"  # 애드온이 사는 네임스페이스
ADDON_DEPLOY = ("keda-operator|keda-operator-metrics-apiserver|karpenter|aws-load-balancer-controller|external-secrets|"
                "external-secrets-webhook|argocd-server|argocd-repo-server|kube-prometheus-stack-grafana")
ADDON_STS = "argocd-application-controller|prometheus-kube-prometheus-stack-prometheus"
POD_MEMBER = '"member", "$1", "pod", "(.+?)(-[a-z0-9]{8,10}-[a-z0-9]{5}|-[0-9]+)"'  # Pod 이름 → Deployment · StatefulSet 이름


def ratio(metric, resource):
    """Running Pod 의 requests · limits 합 ÷ 할당 가능 (클러스터)"""
    return (f'sum(kube_pod_container_resource_{metric}{{resource="{resource}"}} {RUNNING}) '
            f'/ sum(kube_node_status_allocatable{{resource="{resource}"}})')


def pool_ratio(resource):
    return (f'sum by (label_tetra_io_pool) ((kube_pod_container_resource_requests{{resource="{resource}"}} {RUNNING}) {POOL}) '
            f'/ sum by (label_tetra_io_pool) (kube_node_status_allocatable{{resource="{resource}"}} {POOL})')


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

EVENTS_RUNNING = ('count(sum by (label_tetra_io_event_id) (kube_pod_labels{label_tetra_io_component="api"} '
                  '* on(namespace,pod) group_left() kube_pod_status_ready{condition="true"}) > 0) or vector(0)')
EVENT_APPS = 'count(count by (name) (argocd_app_info{project="events"})) or vector(0)'
TSDB_BYTES = ("max(prometheus_tsdb_storage_blocks_bytes + prometheus_tsdb_wal_storage_size_bytes "
              "+ prometheus_tsdb_head_chunks_storage_size_bytes)")


# ---------- 줄 ----------
def summary():
    nodes = stat("노드", "system 노드는 Ready 2대 이상이어야 한다(노드 그룹 최소 2 · 최대 3). app · redis 는 이벤트 때만 "
                 "Karpenter 가 띄운다 — 평소 0 이 정상", 4, [
                     prom('count(kube_node_labels{label_tetra_io_pool="system"} * on(node) group_left() '
                          '(kube_node_status_condition{condition="Ready",status="true"} == 1)) or vector(0)', "system Ready", instant=True),
                     prom('count(kube_node_labels{label_tetra_io_pool="system"}) or vector(0)', "system 전체", instant=True),
                     prom('count(kube_node_labels{label_tetra_io_pool="app"}) or vector(0)', "app", instant=True),
                     prom('count(kube_node_labels{label_tetra_io_pool="redis"}) or vector(0)', "redis", instant=True)],
                 overrides=[by_name("system Ready", ("thresholds", steps(RED, (2, GREEN))))])
    addons = stat("애드온 정상", "KEDA · Karpenter · AWS LB Controller · External Secrets · ArgoCD · Prometheus 중 구성 요소가 모두 "
                  "Ready 인 것의 수. 6 이 아니면 ③ 애드온 가용 표에서 어느 것인지 본다", 4,
                  [prom(ADDONS_OK, "정상", instant=True)], unit="suffix: / 6", thresholds=steps(RED, (6, GREEN)), name=False)
    events = stat("이벤트", "진행 중 = api Ready Pod 가 있는 이벤트. 예정 = ArgoCD 이벤트 앱(등록 때 생기고 종료 때 지워짐) − 진행 중. "
                  "오늘 종료 = WF4 종료 상태 머신 성공 수(24시간). 다음 이벤트 일정은 Console OPS-05 에서", 4, [
                      prom(EVENTS_RUNNING, "진행 중", instant=True),
                      prom(f"clamp_min(({EVENT_APPS}) - ({EVENTS_RUNNING}), 0)", "예정", instant=True),
                      cw("AWS/States", "ExecutionsSucceeded", {"StateMachineArn": arn("tetra-dev-event-end")}, "Sum", "오늘 종료")],
                  calc="sum", color_mode="none", time_from="24h")
    failed = stat("자동화 실패 24h", "상태 머신 5개(WF1-2 · WF2-1 · WF2-2 · WF4 · WF5)의 실패 · 시간 초과 · 중단 합. "
                  "1 이상이면 ⑥ 에서 어느 상태 머신인지 보고, 어디서 멈췄나는 Console OPS-05 실행 상세", 4,
                  [cw_expr(failed_search(*[s for s, _ in STATE_MACHINES]), "실패")], thresholds=ANY_RED, calc="sum",
                  name=False, time_from="24h")
    dlq = stat("DLQ 메시지", "자동화 DLQ 5개에 쌓인 메시지 수(최근 값). 1 이상이면 처리 못 한 결과가 있다 — ⑥ 에서 어느 큐인지 본다", 4,
               [cw_expr(DLQ_VISIBLE, "DLQ")], thresholds=ANY_RED, name=False, time_from="24h")
    restarts = stat("모니터링 재시작 24h", "monitoring 네임스페이스 컨테이너 재시작 수와 새로 뜬 Pod 수(DaemonSet · Job 제외). "
                    "대시보드 · 설정 변경 직후 재생성은 정상 — 무엇이 언제인지는 ③ 최근 재생성 Pod", 4, [
                        prom('round(sum(increase(kube_pod_container_status_restarts_total{namespace="monitoring"}[24h]))) or vector(0)',
                             "재시작", instant=True),
                        prom(f'count({new_pods("monitoring", "24h", 86400)}) or vector(0)', "재생성", instant=True)],
                    thresholds=ANY_YELLOW, time_from="24h")
    alerts = alert_list("지금 울리는 경보", "Prometheus 경보 규칙(kube-prometheus-stack)의 firing · pending. Watchdog · InfoInhibitor 는 "
                        "뺐다. KubeCPUQuotaOvercommit · KubeMemoryQuotaOvercommit 은 테넌트 ResourceQuota 합이 클러스터보다 커서 "
                        "늘 울린다", 24, PROM, '{alertname!~"Watchdog|InfoInhibitor"}')
    return row("① 요약", [line(4, nodes, addons, events, failed, dlq, restarts), line(6, alerts)])


def capacity():
    def usage(kind, resource, real):
        return bar_lcd(f"{kind} — 실사용 · Requests", f"실사용 = node-exporter(Console 과 같다). Requests = Running Pod 요청 합 ÷ "
                       f"할당 가능 — 85% 넘으면 다음 Pod 는 새 노드를 기다린다(Karpenter)", 8,
                       [prom(real, "실사용", instant=True), prom(ratio("requests", resource), "Requests", instant=True)])

    def limits(kind, resource):
        return stat(f"{kind} Limits", "Running Pod 한도 합 ÷ 할당 가능. 100% 넘으면 빨강 = 오버커밋 — 모든 Pod 가 한도까지 쓰면 "
                    "노드가 모자란다(넘는 것 자체는 흔하다)", 4, [prom(ratio("limits", resource), "Limits", instant=True)],
                    unit="percentunit", thresholds=OVER_100, name=False)

    pools = table("풀별 Requests", "노드 풀(label_tetra_io_pool)별 Running Pod 요청 ÷ 그 풀의 할당 가능. app · redis 는 이벤트 "
                  "때만 노드가 있다(없으면 비율 칸이 빈다)", 8, [
                      prom(f"count by (label_tetra_io_pool) (kube_node_labels){ZERO_POOLS}", instant=True, table=True),
                      prom(pool_ratio("cpu"), instant=True, table=True),
                      prom(pool_ratio("memory"), instant=True, table=True)],
                  rename={"label_tetra_io_pool": "풀", "Value #A": "노드", "Value #B": "CPU Requests", "Value #C": "메모리 Requests"},
                  order=["풀", "노드", "CPU Requests", "메모리 Requests"], sort=[("풀", False)],
                  overrides=[by_name(n, ("unit", "percentunit"), ("min", 0), ("max", 1), ("thresholds", USAGE),
                                     ("color", {"mode": "thresholds"}),
                                     ("custom.cellOptions", {"type": "gauge", "mode": "lcd", "valueDisplayMode": "text"}))
                             for n in ("CPU Requests", "메모리 Requests")])
    node_cpu = timeseries("노드별 CPU 실사용", "노드별 CPU(node-exporter, Console 과 같다). 범례는 풀 · 노드. 선을 누르면 "
                          "참고/Kubernetes 노드 화면", 16, [
                              prom('(1 - avg by (nodename) (rate(node_cpu_seconds_total{mode="idle"}[5m]) * on(instance) '
                                   'group_left(nodename) node_uname_info)) * on(nodename) group_left(label_tetra_io_pool) '
                                   'label_replace(kube_node_labels, "nodename", "$1", "node", "(.*)")',
                                   "{{label_tetra_io_pool}} · {{nodename}}")],
                          unit="percentunit", minmax=(0, 1), thresholds=USAGE, threshold_lines=True,
                          links=[data_link("노드 보기 (Kubernetes / Views / Nodes)",
                                           "/d/k8s_views_nodes?var-node=${__field.labels.nodename}&${__url_time_range}")])
    return row("② 클러스터 용량 — 노드가 왜 늘었나", [
        line(6, usage("CPU", "cpu", '1 - avg(rate(node_cpu_seconds_total{mode="idle"}[5m]))'), limits("CPU", "cpu"),
             usage("메모리", "memory", "1 - sum(node_memory_MemAvailable_bytes) / sum(node_memory_MemTotal_bytes)"),
             limits("메모리", "memory")),
        line(8, pools, node_cpu)])


def addons_self():
    restarts = (f'sum by (namespace, member) (label_replace(increase(kube_pod_container_status_restarts_total{{namespace=~"{PLATFORM_NS}"}}[24h]), '
                f'{POD_MEMBER})) and on(namespace, member) {MEMBER_DESIRED}')
    recreated = (f'(count by (namespace, member) (label_replace({new_pods(PLATFORM_NS, "24h", 86400)}, {POD_MEMBER})) '
                 f'or on(namespace, member) ({MEMBER_DESIRED} * 0)) and on(namespace, member) {MEMBER_DESIRED}')
    addon_table = table("애드온 가용", "구성 요소별 Ready / 전체(Deployment · StatefulSet). 부족 1 이상 = 빨강. 재시작 · 재생성(24h, "
                        "DaemonSet · Job 제외)이 잦으면 노랑", 14, [
                            prom(MEMBER_READY, instant=True, table=True),
                            prom(MEMBER_DESIRED, instant=True, table=True),
                            prom(f"{MEMBER_DESIRED} - {MEMBER_READY}", instant=True, table=True),
                            prom(f"round({restarts})", instant=True, table=True),
                            prom(recreated, instant=True, table=True)],
                        rename={"member": "구성 요소", "namespace": "네임스페이스", "Value #A": "Ready", "Value #B": "전체",
                                "Value #C": "부족", "Value #D": "재시작 24h", "Value #E": "재생성 24h"},
                        order=["구성 요소", "네임스페이스", "Ready", "전체", "부족", "재시작 24h", "재생성 24h"],
                        sort=[("구성 요소", False)],
                        overrides=[by_name("구성 요소", ("mappings", regex_map(
                            ("^keda-operator$", "KEDA · operator"), ("^keda-operator-metrics-apiserver$", "KEDA · metrics-apiserver"),
                            ("^karpenter$", "Karpenter"), ("^aws-load-balancer-controller$", "AWS LB Controller"),
                            ("^external-secrets$", "External Secrets"), ("^external-secrets-webhook$", "External Secrets · webhook"),
                            ("^argocd-server$", "ArgoCD · server"), ("^argocd-repo-server$", "ArgoCD · repo-server"),
                            ("^argocd-application-controller$", "ArgoCD · application-controller"),
                            ("^prometheus-kube-prometheus-stack-prometheus$", "Prometheus"),
                            ("^kube-prometheus-stack-grafana$", "Grafana")))),
                                   by_name("부족", ("thresholds", ANY_RED), ("color", {"mode": "thresholds"}),
                                           ("custom.cellOptions", {"type": "color-background", "mode": "basic"})),
                                   *[by_name(n, ("thresholds", ANY_YELLOW), ("color", {"mode": "thresholds"}),
                                             ("custom.cellOptions", {"type": "color-text"})) for n in ("재시작 24h", "재생성 24h")]])
    recreate_bars = timeseries("Pod 재생성 (시간당)", "플랫폼 네임스페이스(keda · kube-system · external-secrets · argocd · monitoring)에 "
                               "새로 뜬 Pod 수(DaemonSet · Job 제외, kube_pod_created). 배포 · 설정 변경 때 잠깐 찍히면 정상, 계속 찍히면 "
                               "재시작 반복", 10, [
                                   prom(f"count by (namespace) ({new_pods(PLATFORM_NS, '$__interval', '$__interval_ms / 1000')})",
                                        "{{namespace}}", interval="1h")],
                               bars=True, stack=True, decimals=0, no_value="0")
    storage = bar_lcd("Prometheus 저장", "TSDB(블록 + WAL + head) ÷ 보존 한도(retentionSize 15GiB). 넘으면 오래된 블록부터 지운다 — "
                      "85% 넘으면 보존 기간보다 먼저 지워지는지 본다", 6,
                      [prom(f"{TSDB_BYTES} / max(prometheus_tsdb_retention_limit_bytes)", "15GiB 대비", instant=True)])
    retention = stat("보존된 데이터", "가장 오래된 데이터부터 지금까지(일) · 보존 기간(14일). 보존 기간을 늘린 뒤에는 하루씩 늘어난다", 4, [
                         prom("(time() - min(prometheus_tsdb_lowest_timestamp_seconds)) / 86400", "보존됨", instant=True),
                         prom("max(prometheus_tsdb_retention_limit_seconds) / 86400", "기간", instant=True)],
                     unit="d", decimals=1)
    down = stat("수집 대상 DOWN", "Prometheus 가 긁지 못한 대상 수(up == 0). 이벤트 Pod 가 내려가는 동안 잠깐 찍힐 수 있다", 3,
                [prom("count(up == 0) or vector(0)", "DOWN", instant=True)], thresholds=ANY_RED, name=False)
    recent = table("최근 재생성 Pod", "24시간 안에 새로 뜬 플랫폼 Pod(DaemonSet · Job 제외)와 생성 시각 — 무엇이 언제 다시 떴나", 11,
                   [prom(f'max by (namespace, pod) ({new_pods(PLATFORM_NS, "24h", 86400)}) * 1000', instant=True, table=True)],
                   rename={"namespace": "네임스페이스", "pod": "Pod", "Value": "생성 시각"}, order=["생성 시각", "네임스페이스", "Pod"],
                   sort=[("생성 시각", True)], overrides=[by_name("생성 시각", ("unit", "dateTimeAsLocal"))])
    return row("③ 애드온 · 모니터링 자체", [line(8, addon_table, recreate_bars), line(7, storage, retention, down, recent)])


def nodes_karpenter():
    pools = timeseries("풀별 노드 수", "app 은 이벤트 때 Karpenter 가 늘리고 끝나면 정리한다. redis 는 이벤트마다 1대. system 은 2대(최대 3)",
                       12, [prom(f"count by (label_tetra_io_pool) (kube_node_labels){ZERO_POOLS}", "{{label_tetra_io_pool}}")],
                       decimals=0, step=True)
    claims = timeseries("NodeClaim 생성 · 종료 · 정리 (시간당)", "Karpenter 가 노드를 만들고(생성) 지우고(종료), 비거나 덜 쓰인 노드를 "
                        "줄인 것(정리 = disrupted). 이벤트 중 정리(disrupted)가 찍히면 이상", 12, [
                            prom(f"round(sum(increase(karpenter_nodeclaims_{m}_total[$__interval])))", t, interval="1h")
                            for m, t in (("created", "생성"), ("terminated", "종료"), ("disrupted", "정리"))],
                        bars=True, stack=True, decimals=0, no_value="0",
                        overrides=[by_name("정리", ("color", {"mode": "fixed", "fixedColor": YELLOW}))])
    return row("④ 노드 · Karpenter", [line(8, pools, claims)])


def gitops():
    def worst_first(label, states):
        return " or ".join(f'max by (name) (argocd_app_info{{{label}=~"{s}"}}) * 0 + {v}' for s, v in states)

    sync = timeline("Sync 상태 (앱별)", "노랑 = OutOfSync, 커밋 직후 잠깐이면 정상. 오래 가면 sync 가 막힌 것(⑤ 오른쪽 실패 막대). "
                    "회색 = Unknown", 9,
                    [prom(worst_first("sync_status", (("Unknown", 3), ("OutOfSync", 2), ("Synced", 1))), "{{name}}")],
                    value_map((1, "Synced", GREEN), (2, "OutOfSync", YELLOW), (3, "Unknown", GRAY)))
    health = timeline("Health 상태 (앱별)", "빨강 = Degraded · Missing(리소스가 망가졌거나 없다). 노랑 = Progressing(배포 중), "
                      "파랑 = Suspended, 회색 = Unknown", 9,
                      [prom(worst_first("health_status", (("Degraded", 4), ("Missing", 5), ("Unknown", 6), ("Progressing", 2),
                                                          ("Suspended", 3), ("Healthy", 1))), "{{name}}")],
                      value_map((1, "Healthy", GREEN), (2, "Progressing", YELLOW), (3, "Suspended", BLUE),
                                (4, "Degraded", RED), (5, "Missing", RED), (6, "Unknown", GRAY)))
    syncs = timeseries("Sync 횟수 · 실패 (시간당)", "argocd_app_sync_total(job argocd-application-controller-metrics) 결과별. "
                       "빨강 = 실패(Failed · Error)", 6,
                       [prom("round(sum by (phase) (increase(argocd_app_sync_total[$__interval])))", "{{phase}}", interval="1h")],
                       bars=True, stack=True, decimals=0, no_value="0",
                       overrides=[by_name(n, ("color", {"mode": "fixed", "fixedColor": c}))
                                  for n, c in (("Succeeded", GREEN), ("Failed", RED), ("Error", RED), ("Running", YELLOW))])
    return row("⑤ GitOps(ArgoCD)", [line(10, sync, health, syncs)])


def automation():
    def per_sm(title, desc, metric, stat_, calc, thresholds, unit=None, no_value="0", time_from="24h"):
        return stat(title, desc, 6, [cw("AWS/States", metric, {"StateMachineArn": arn(s)}, stat_, t) for s, t in STATE_MACHINES],
                    unit=unit, thresholds=thresholds, calc=calc, orientation="horizontal", no_value=no_value, time_from=time_from)

    def failed_sm(title, time_from):
        return stat(title, "실패 · 시간 초과 · 중단 합. 1 이상이면 빨강 — 어디서 멈췄나는 Console OPS-05 실행 상세", 6,
                    [cw_expr(failed_search(s), t) for s, t in STATE_MACHINES], thresholds=ANY_RED, calc="sum",
                    orientation="horizontal", time_from=time_from)

    def per_dlq(title, desc, metric, unit=None):
        return stat(title, desc, 12, [cw("AWS/SQS", metric, {"QueueName": q}, "Maximum", t) for q, t in DLQS],
                    unit=unit, thresholds=ANY_RED, orientation="horizontal", time_from="24h")

    return row("⑥ 자동화(Step Functions · SQS)", [
        line(8, per_sm("성공 24h", "상태 머신별 성공한 실행 수(지난 24시간)", "ExecutionsSucceeded", "Sum", "sum", NEUTRAL),
             failed_sm("실패 · 시간 초과 · 중단 24h", "24h"), failed_sm("실패 · 시간 초과 · 중단 7일", "7d"),
             per_sm("평균 실행 시간 24h", "실행 한 번에 걸린 시간의 평균(시간 단위 평균의 평균). WF2-2 는 오픈 시각을 기다리는 동안도 "
                    "포함한다", "ExecutionTime", "Average", "mean", NEUTRAL, unit="ms", no_value="실행 없음")),
        line(6, per_dlq("DLQ 메시지 수", "큐별 쌓인 메시지(최근 값). 1 이상이면 빨강 — 결과 메시지를 처리하지 못했다",
                        "ApproximateNumberOfMessagesVisible"),
             per_dlq("DLQ 가장 오래된 메시지 나이", "가장 오래 쌓여 있는 메시지가 들어온 지 얼마나 됐나. 메시지가 없으면 0",
                     "ApproximateAgeOfOldestMessage", unit="s"))],
        collapsed=True)


def rds_web():
    rds = {"DBInstanceIdentifier": RDS}
    cpu = timeseries("RDS CPU", f"{RDS} CPU 사용률(CloudWatch). 주의 70% · 위험 85%", 9,
                     [cw("AWS/RDS", "CPUUtilization", rds, "Average", "CPU", period="300")],
                     unit="percent", minmax=(0, 100), thresholds=USAGE_PCT, threshold_lines=True)
    conns = stat("RDS 연결 수", "지금 연결 수. 값 없음(0)이면 빨강 — RDS 가 멈췄거나 지표가 끊긴 것(RDS 상태 지표는 CloudWatch 에 없다)",
                 5, [cw("AWS/RDS", "DatabaseConnections", rds, "Maximum", "연결", period="300")],
                 thresholds=AT_LEAST_ONE, name=False)
    storage = stat("RDS 남은 저장 공간", "FreeStorageSpace(할당 50GB, 자동 확장 최대 200GB)", 5,
                   [cw("AWS/RDS", "FreeStorageSpace", rds, "Minimum", "남은 공간", period="300")], unit="bytes", decimals=1, name=False)
    healthy = stat("정상 대상 · 실행 중 태스크", "ALB 정상 대상 수(HealthyHostCount)와 ECS 실행 중 태스크 수(Container Insights). "
                   "0 이면 빨강 — 화면이 열리지 않는다", 5,
                   [cw("AWS/ApplicationELB", "HealthyHostCount", {"TargetGroup": tg, "LoadBalancer": lb}, "Minimum", f"{n} 대상", period="300")
                    for n, lb, tg in WEB]
                   + [cw("ECS/ContainerInsights", "RunningTaskCount", {"ClusterName": ECS_CLUSTER, "ServiceName": n.lower()},
                         "Minimum", f"{n} 태스크", period="300") for n, _, _ in WEB],
                   thresholds=AT_LEAST_ONE)
    errors = timeseries("Portal · Console 5xx", "ALB 가 만든 5xx(ELB) · 대상(ECS)이 돌려준 5xx 를 5분마다. 대상 5xx 는 앱 오류, "
                        "ELB 5xx 는 대상이 없거나 응답하지 않을 때", 24,
                        [cw("AWS/ApplicationELB", m, {"LoadBalancer": lb}, "Sum", f"{n} {t}", period="300")
                         for n, lb, _ in WEB for m, t in (("HTTPCode_ELB_5XX_Count", "ELB 5xx"), ("HTTPCode_Target_5XX_Count", "대상 5xx"))],
                        bars=True, stack=True, decimals=0, no_value="0")
    return row("⑦ RDS · Portal · Console", [line(7, cpu, conns, storage, healthy), line(7, errors)], collapsed=True)


def build():
    return dashboard(
        UID, "Tetra / 플랫폼", "플랫폼이 이벤트를 받을 준비가 돼 있나 — 이벤트와 무관하게 하루 단위로 본다",
        [summary(), capacity(), addons_self(), nodes_karpenter(), gitops(), automation(), rds_web()],
        links=[link("k8s_views_global", "Kubernetes / Global"), link("k8s_views_ns", "Kubernetes / Namespaces"),
               link("k8s_views_nodes", "Kubernetes / Nodes"), link("k8s_views_pods", "Kubernetes / Pods"),
               link("asdasd8rvmMxdVk", "KEDA"), link("ta8I9Q67Z", "Karpenter Capacity"),
               link("fdusq1f2alerke", "Karpenter Performance")],
        tags=["tetra", "platform"])
