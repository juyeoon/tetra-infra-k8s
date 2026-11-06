# tenant · event 차트 — 두 차트와 바깥과의 약속

두 차트는 따로 설치되지만 아래 약속으로 묶여 있다. **약속을 바꾸는 MR은 두 차트를 같이 고치고 둘 다 `version`을 올린다.** 근거: 플랜 5-3절 ② · ③-1, `MVP_issuance_plan.md` 5 · 5-1절.

## 차트 사이

| 약속 | 값 |
|---|---|
| Namespace | `tenant-<tenantId>` — tenant 차트가 만들고 event 앱은 여기에 설치 |
| DB 비밀번호 Secret | `issuance-db`(key `password`) — tenant 차트의 ExternalSecret(`tetra/dev/db/app`). event 차트가 `VALUES_DB_PASSWORD`로 넣는다 |
| 네트워크 | tenant 차트가 Namespace 기본 차단, event 차트가 이벤트마다 필요한 것만 연다 |
| ALB 대상 준비 | tenant 차트 Namespace 라벨 `elbv2.k8s.aws/pod-readiness-gate-inject: enabled` |

## event 차트 ↔ 발급 API (issuance-api)

| 약속 | 값 |
|---|---|
| 객체 이름 | Deployment · Service `issuance-<eventId>`, ConfigMap `event-<eventId>`, Redis Service · StatefulSet `redis-<eventId>`, Redis 지표 Deployment `redis-exporter-<eventId>`, Job `stock-load-<eventId>-r<n>` · `aggregate-<eventId>-r<n>` — `issuance-<eventId>`는 ApplicationSet events의 `ignoreDifferences`(replicas는 KEDA 몫)가 이 이름으로 고르므로, 바꾸면 `argocd/appsets/events.yaml`도 같이 고친다(CI `charts:lint`가 MR에서 확인) |
| 라벨 | 모든 리소스 `tetra.io/event-id` · `tetra.io/tenant-id`, 구성 요소 `tetra.io/component` = `api` · `redis` · `redis-exporter` · `job` |
| 환경변수 (ConfigMap) | `TETRA_ENV=dev` · `VALUES_EVENT_ID` · `VALUES_TENANT_ID` · `VALUES_REDIS_HOST=redis-<eventId>` — 스키마 이름은 앱이 `t_<tenantId>`로 만든다 |
| 환경변수 (Secret · 기타) | `VALUES_DB_PASSWORD` · `JAVA_TOOL_OPTIONS=-XX:MaxRAMPercentage=65` · Job만 `TETRA_MODE` = `stock-load` / `aggregate` |
| 포트 | 8080 요청 · 8081 관리(헬스체크 · 지표) |
| 헬스 | liveness `:8081/actuator/health/liveness` · readiness `:8081/actuator/health/readiness`(ALB 헬스체크도) |
| 지표 · 확장 | `:8081/actuator/prometheus` 를 1초마다 수집(ServiceMonitor, 값 `api.metrics.interval` — 0.1.4 부터, 모든 플랜 같음), `http_server_requests_seconds_count`에 `event_id` 태그 → KEDA: 이벤트별 Pod 당 RPS 1,500. 15초로 되돌릴 때는 `envs/dev/plans.yaml` 에 `api: {metrics: {interval: 15s}}` 한 줄 — 차트 게시 없이 MR 하나(ApplicationSet events 가 main 의 plans.yaml 을 읽는다). 0.1.4 이상 차트만 읽고, 병합 시각은 versions MR 과 같은 주의(증설 ~ 동결 확인 사이 이벤트가 없을 때) |
| KEDA 트리거 (순서가 약속) | ScaledObject `triggers` 순서대로 HPA 지표 이름이 `s0-prometheus` · `s1-prometheus` 가 된다 — Grafana · 경보가 이 이름으로 나누므로 **순서를 바꾸지 않는다**. HPA 는 트리거마다 목표 Pod 를 구해 큰 값을 쓰고, 플랜 최소(`apiPods`)가 바닥 · 최대(`apiMaxPods`)가 천장이다. **s0 요청 수** = Pod 당 RPS 1,500(`api.scaling.targetRpsPerPod`, 위 줄). **s1 접속 수(0.1.7 부터)** = 아직 번호표를 받지 않은 접속자 `clamp_min(max(tetra_event_sessions_active{event_id} >= 0) - max(tetra_event_ticket_last{event_id} >= 0), 0)` ÷ Pod 당 1,700(`api.scaling.sessionsPerPod`) — 시작 전에는 접속 중과 같고 시작 2~5초 뒤 0 이 되어(번호표 끝이 접속 중을 넘는다) scaleDown 안정화 600초 뒤 플랜 최소로 돌아간다. 1,700 근거: 이벤트 20~28 Pod 당 1,650~1,790명 5xx 0 · 번호표 p99 0.69초 이하, 이벤트 30(L 10만 명, Pod 당 약 3,580명)도 5xx 0 · p99 0.69초. 플랜 최소가 깔고 있는 값(S 1,667 · M 1,875 · L 1,786)과 같아 플랜 인원만큼 오면 늘지 않고 넘칠 때만 는다(HPA 허용 오차 10% — Pod 당 1,870 초과). 반응은 시작 3분 전까지 온 접속만 시작 전에 Ready 가 된다(새 노드 · 웜업). 끌 때는 `envs/dev/plans.yaml` 에 `api: {scaling: {sessionsPerPod: ""}}` 한 줄(차트 게시 없이, 0.1.7 이상 차트만 읽음 — 병합 시각은 위 줄과 같은 주의) |
| Redis 지표 | Redis exporter 를 1초마다 수집(PodMonitor, 값 `redis.metrics.interval` — 0.1.6 부터, 모든 플랜 같음). 15초면 몰림 몇 초의 Redis 순간 CPU · 명령 수가 보이지 않는다(5만 · 10만 시험에서 단일 코어 한계를 보려고). 15초로 되돌릴 때는 api 와 같은 방식으로 `envs/dev/plans.yaml` 에 `redis: {metrics: {interval: 15s}}` 한 줄(같은 values 경로라고 보지만 시험하지 않음) |
| 자원 | API 1000m / 1536Mi(requests = limits), Redis 1 / 2Gi, Job 500m / 1Gi |
| 종료 | preStop 15초 · graceful 20초 · grace 45초 |

## event 차트 ↔ 운영 자동화 (이벤트 파일 `ops-values/events/dev/<eventId>.yaml`)

| 필드 | 차트가 하는 일 |
|---|---|
| `eventId` · `tenantId` · `slug` · `trafficPlan` | 이름 · 라벨 · 플랜 표 조회(`envs/dev/plans.yaml`) |
| `scaledUp` | true → API(KEDA min = 플랜 `apiPods`, max = `apiMaxPods`) · Redis(1) / false → Redis 0, API는 ScaledObject `paused-replicas: "0"`으로 0 (ArgoCD는 `replicas`를 쓰지 않는다 — KEDA와 다투지 않게) |
| `stockLoad` · `stockLoadRun` | 재고 적재 Job(이름에 실행 번호 — 다시 돌릴 때 번호를 올림) |
| `aggregate` · `aggregateRun` | 집계 Job |
| `frozen` | 차트는 쓰지 않음 — ApplicationSet이 자동 sync를 끈다 |

적용 순서(sync wave): ConfigMap · NetworkPolicy(0) → Redis · redis-exporter(1) → Job(2) → API · Service · Ingress · KEDA(3). 앞 wave가 Healthy(Redis · redis-exporter Ready, Job 완료)여야 다음으로 간다.

## event 차트 ↔ 발급 ALB · CloudFront

- Ingress는 IngressGroup `tetra-issuance`에 붙고 **그룹 설정(ALB 이름 · scheme · SG · 속성 · 리스너)은 적지 않는다** — `platform/ingress-keeper`만.
- 규칙은 호스트가 아니라 **헤더 `x-tetra-event-id` = eventId** (CloudFront `/api/*`는 Host를 ALB로 넘기지 않는다). 헤더는 CloudFront Function `api-gate`가 KVS의 eventId로 덮어써 붙인다(40-edge) — 사용자가 위조할 수 없다.

## 버전 · 게시

- `Chart.yaml`의 `version`을 올리면 main 병합 때 CI가 ECR `tetra/charts/<이름>:<version>`에 게시한다(ECR이 IMMUTABLE — 같은 버전은 다시 올라가지 않음).
- 게시 후 `envs/dev/versions.yaml`의 `tenantChart` · `eventChart`를 MR로 올리면 ArgoCD가 반영한다. **동결된(frozen) 이벤트에는 나가지 않는다.**
