# infra-k8s

EKS `tetra-dev` 클러스터 안의 틀 — ArgoCD가 이 저장소를 읽어 클러스터를 맞춘다 (플랜 5-3절, 런북 7단계).
클러스터 자체(노드 · 애드온 · IAM · SG)는 `infra-aws/stacks/30-eks`(Terraform)이고, 이 저장소는 그 위에 올라가는 것만 다룬다.

```
infra-k8s/
├─ bootstrap/root-app.yaml        최상위 Application — 첫 설치 때 작업 PC가 kubectl apply 한 번
├─ platform/                      애드온마다 폴더: application.yaml(공개 차트 · 버전 고정 · sync wave) + values.yaml (+ manifests/)
│  ├─ argocd/                     wave 0 — 자기 관리(첫 helm 설치와 같은 차트 · values)
│  ├─ aws-load-balancer-controller/  wave 0
│  ├─ external-secrets/           wave 0 + manifests(wave 1): ClusterSecretStore · GitLab 읽기 자격 증명 · ECR 차트 자격 증명
│  ├─ karpenter/                  wave 0 + manifests(wave 1): EC2NodeClass · NodePool app · redis(이벤트마다 노드 1대)
│  ├─ keda/                       wave 0
│  ├─ kube-prometheus-stack/      wave 0 + manifests(wave -1): gp3 StorageClass · ExternalSecret(Grafana 관리자 · Alertmanager Slack 봇 토큰)
│  ├─ grafana-dashboards/         wave 1 — Grafana 대시보드 ConfigMap (아래 「Grafana 대시보드」)
│  ├─ alert-rules/                wave 1 — Tetra 경보 규칙 PrometheusRule (아래 「경보」)
│  ├─ loki/                       wave 1 — Pod 로그 · k8s 이벤트 30일 보관(Monolithic 1개) · S3 tetra-dev-loki-<계정>(infra-aws 20-platform) · Grafana 데이터 소스 loki
│  ├─ alloy/                      wave 2 — 로그 수집(Deployment 1개, API 서버로 읽음): 클러스터 전체 Pod 로그 · k8s 이벤트 → Loki
│  ├─ ingress-keeper/             wave 2 — keeper Ingress → 발급 ALB tetra-dev-issuance-alb
│  ├─ prometheus-nlb/             wave 2 — TargetGroupBinding → 36-monitoring NLB 대상 그룹
│  ├─ workflow-access/            Role argocd/tetra-workflow (워크플로우 refresh 용)
│  └─ tetra-apps/                 wave 2 — argocd/ 폴더(AppProject · ApplicationSet)를 올린다
├─ charts/  tenant/  event/       테넌트 · 이벤트 차트 → CI 가 ECR(OCI) 게시. 약속은 charts/README.md
├─ envs/dev/plans.yaml            플랜 표(S/M/L/XL → API Pod · 최대 Pod · Redis)
├─ envs/dev/versions.yaml         차트 버전 · issuance-api 이미지 태그
├─ argocd/  projects/  appsets/   AppProject tenants · events / ApplicationSet tenants · events (← ops-values)
├─ ci/platform-template.sh        platform 차트를 두 번 렌더링해 달라지는지 검사 (CI platform:template)
├─ ci/gen-dashboards.py           Grafana 대시보드 ConfigMap 생성 · 검사 (CI dashboards:check)
└─ .gitlab-ci.yml                 MR: helm lint · template / main: 차트 게시 / MR · main: platform 렌더링 · 대시보드 검사 · 경보 규칙 · Alertmanager 설정 검사
```

## 규칙

- 변경은 MR → main 병합 → ArgoCD가 60초 안에 sync. 클러스터에서 `kubectl edit`로 고치지 않는다(selfHeal이 되돌린다).
- 차트 버전은 고정한다(`targetRevision`). 올릴 때는 MR에 `helm template` 결과 차이를 적는다.
- 모든 시스템 구성 요소는 `nodeSelector: tetra.io/pool: system` — app 노드(Karpenter)와 redis 노드에는 올라가지 않는다.
- ServiceAccount 이름은 30-eks의 Pod Identity 연결과 같아야 한다: `kube-system/aws-load-balancer-controller` · `kube-system/karpenter` · `external-secrets/external-secrets` · `monitoring/grafana` · `monitoring/loki`(연결은 infra-aws 20-platform).
- 발급 ALB의 그룹 설정(이름 · scheme · SG · 속성 · 리스너)은 `ingress-keeper`만 적는다. 이벤트 Ingress는 `group.name: tetra-issuance` · `target-type: ip` · 헤더 `x-tetra-event-id` 규칙만(CloudFront `/api/*`는 Host를 넘기지 않는다).
- 비밀값은 Git에 넣지 않는다 — Secrets Manager → External Secrets.
- LBC 웹훅 인증서(Secret `kube-system/aws-load-balancer-tls` · 웹훅 설정 caBundle)는 ArgoCD가 비교하지도, 다시 쓰지도 않는다(`ignoreDifferences`). Secret을 다시 만들어야 하거나 차트 업그레이드로 웹훅 목록이 바뀌면 Secret과 MutatingWebhookConfiguration · ValidatingWebhookConfiguration `aws-load-balancer-webhook` 셋을 함께 지우고 sync한다 — 같은 렌더링에서 셋이 다시 만들어져야 짝이 맞는다. Secret만 지우면 새 인증서와 옛 caBundle이 어긋나 Ingress 생성 · 수정이 x509로 막힌다. LBC Pod 재시작은 필요 없다(인증서 파일을 10초마다 다시 읽는다).
- ArgoCD는 `helm template`으로 렌더링해 `lookup`이 늘 비어 있다. 차트가 렌더링마다 바뀌는 값(랜덤 비밀번호 · 인증서)을 만들면 값으로 고정하거나(`existingSecret` 등) 그 앱에 `ignoreDifferences` + `RespectIgnoreDifferences=true`를 둔다 — CI `platform:template`이 두 번 렌더링해 덮이지 않은 차이를 막는다.
- EKS 버전을 올릴 때 `.gitlab-ci.yml`의 `KUBE_VERSION`(platform:template 렌더링 버전)도 같이 바꾼다.
- platform:template은 `--api-versions monitoring.coreos.com/v1`을 넘겨 렌더링한다 — Karpenter · ArgoCD 차트는 이 API가 클러스터에 있을 때만 ServiceMonitor를 그린다(ArgoCD는 클러스터 API 목록으로 렌더링). 넘기지 않으면 ServiceMonitor가 검사에서 빠진다.

## Grafana 대시보드

Grafana 사이드카가 라벨 `grafana_dashboard: "1"`인 ConfigMap을 읽어 어노테이션 `grafana_folder`의 폴더에 올린다. Grafana DB는 emptyDir이고 `allowUiUpdates: false` — UI에서 고치거나 import한 것은 재시작 때 사라진다. 대시보드는 코드로만 관리한다.

```
platform/grafana-dashboards/
├─ application.yaml   ArgoCD 앱 grafana-dashboards (wave 1) — manifests/ 만 올린다
├─ dashboards.yaml    목록: name · kind(ref 공개 / tetra 자체) · folder · source · url · version · license · sha256 · uid · vars · add_vars · datasources · refresh
├─ sources/           공개 대시보드 원본 JSON — 내려받은 그대로, 고치지 않는다
├─ tetra/             자체 대시보드 생성 스크립트(표준 라이브러리만)
│  ├─ build.py        dash_*.py → json/<name>.json, --check
│  ├─ grafana.py      공통 도우미: 데이터 소스 · 색 · 임계값 · 쿼리 · 패널 · 변수 · 줄 배치
│  ├─ event_common.py  이벤트 대시보드 공통 조각(F1 · F2 · F3): 변수 테넌트 → 이벤트 → API · 선택자 · 쿼리 · 이벤트 목록 표
│  ├─ dash_platform.py  Tetra / 플랫폼 (uid tetra-platform)
│  ├─ dash_event_graph.py  Tetra / 이벤트 그래프 상세 (uid tetra-event-graph)
│  ├─ dash_event_infra.py  Tetra / 이벤트 인프라 (uid tetra-event-infra) — 관제 · 포화 · 확장 · 오류 · 지연 · 이력
│  ├─ dash_incident.py  Tetra / 이벤트 장애 대응 (uid tetra-incident) — 증상 · 계층별 판정 칸 · 계층 그래프 줄
│  ├─ htmlgraphics/   HTML graphics 패널 파일(트래픽 라이브 live_flow.* · 자원 지도 resource_map.* · 계층 상태 카드 status_cards.* · 자원 한계 limits.* · 주의 · 위험 이력 history.* — .html · .css · .init.js · .render.js, event_range.js) — build.py 가 JSON 에 넣는다(CSS 앞에 상태색 변수)
│  └─ json/           생성된 대시보드 JSON — 손으로 고치지 않는다
└─ manifests/         생성 파일(ConfigMap grafana-dashboard-<kind>-<name>, 키 <kind>-<name>.json) — 손으로 고치지 않는다
```

- 공개 대시보드(`kind: ref`)는 버전을 고정하고 패널은 고치지 않는다. 바꿀 수 있는 것은 데이터 소스(`datasources` — 가져오기 입력 `${DS_*}` · 작성자 환경 uid → 우리 uid) · 변수(`vars` 필드 덮어쓰기 · `add_vars` 새 변수) · 메타 필드(id · uid · current) · 자동 새로고침(`refresh`)뿐 — `--check`가 원본과 비교해 그 밖이 바뀌면 실패한다. 데이터 소스가 우리 uid · 변수(`$…`) · Grafana 내장 밖이면(남은 `${DS_*}` · 작성자 uid) 실패하고, CloudWatch를 쓰는 대시보드는 자동 새로고침이 꺼져 있어야 한다(새로고침마다 요금).
  - 참고 폴더: `참고/Kubernetes` · `참고/오토스케일·GitOps`(KEDA · Karpenter · Argo CD) · `참고/JVM·Spring` · `참고/Redis` · `참고/AWS`(CloudWatch) · `참고/kube-prometheus-stack`. 원본 언어(영어) 그대로 둔다.
  - Argo CD는 application-controller 지표만 수집한다 — Tetra / 플랫폼이 쓰는 앱 상태 · sync(`argocd_app_*`)가 여기 있어서다. server · repo-server · applicationset 패널 21곳은 비어 있다(원본 그대로).
  - JVM · Spring · Redis는 `event` 변수(라벨 `event_id`, Tetra 대시보드와 같은 이름)로 이벤트를 고른다(`/d/<uid>?var-event=<이벤트 id>`) — instance(Pod) 목록을 그 이벤트로 좁히고, 패널 쿼리는 원본 그대로. 앱에 `application` 태그가 없어 `application` 변수는 숨긴 상수 `""`(라벨 없는 시계열과 맞는다).
  - AWS는 원본의 데이터 소스 변수 현재 값을 우리 uid로(CloudFront는 cloudwatch-use1), ALB 첫 화면은 발급 ALB. 와일드카드 · SEARCH 패널은 최근 2주에 있었던 리소스 지표를 모두 요청한다 — 노드 · 볼륨이 자주 바뀌는 EC2 · EBS는 한 번 열 때 수백 개(11-02 기준 EC2 243 · EBS 820)라 오래 띄워 두지 않는다.
- 자체 대시보드(`kind: tetra`)는 `tetra/dash_*.py`로만 고친다 → `tetra/build.py`가 `tetra/json/`을 만들고, 그 JSON이 목록의 `source`(url · version · license · sha256은 없어도 된다). 폴더는 `Tetra`.
  - uid는 dash_*.py와 목록이 같아야 한다(gen-dashboards가 덮어쓰지 않고 비교만 한다). 데이터 소스 uid를 고정한다(prometheus · alertmanager · cloudwatch-seoul · cloudwatch-use1 · loki) — 데이터 소스 변수는 두지 않는다. loki 는 Grafana 에만 있고 대시보드 허용 목록(`grafana.DATASOURCE_UIDS`)에는 로그 패널을 만들 때 넣는다. 변수는 `query_var` · `custom_var`로(값 목록은 쿼리 순서 그대로).
  - 패널은 grafana.py 도우미로 만든다(기본 패널 + 허용한 패널 플러그인 `grafana.PLUGIN_PANELS` — HTML graphics 2.2.3 · polystat 2.1.16(설치만 — Tetra 대시보드에서 쓰는 곳 없음), 버전은 kube-prometheus-stack values.yaml `preinstall`과 같게. 패널마다 설명, 제목은 투명 패널(요약 칸 `tile`(Canvas) · `stat_tile` · `text_panel`)과 덧붙이는 한 줄 `strip`(카드 배경)만 비운다). 배치는 `line(높이, 패널…)` — 한 줄 폭 합 24 이하, 한 칸에 위아래로 쌓을 때 `stack(폭, (높이, 패널 또는 [패널…])…)`, 칸 여러 개를 cols 개씩 접을 때 `grid(cols, 높이, 패널…)`(예: 왼쪽 칸 3 × 2 + 오른쪽 경보), 줄 묶음은 `row(제목, [줄…], collapsed)`.
  - 글자: 대시보드에 설명 글 패널을 두지 않는다 — 설명은 패널 (i). 줄 제목은 무엇을 보여주는지만(`① 요약`), 패널 제목은 명사형으로 짧게 ` · `로 잇고 기준값(`· 기준 500ms`) · 공용 표시(`(공용)`)만 남긴다. 같은 것은 세 대시보드에서 같은 이름(요청량 · Ready Pod · KEDA 목표 · KEDA 최대 · Pending Pod · app 노드 · 접속 중). 이벤트 인메모리 저장소의 화면 이름은 Valkey(이벤트 차트 이미지 valkey 7.2) — 지표 · 라벨 · job · 풀 라벨 값(redis_up · tetra.io/pool=redis · redis-exporter)은 그대로, (i) 에서 지표를 가리킬 때는 'Valkey up(지표 redis_up)'처럼, 노드 풀 화면 이름은 `grafana.POOL_SHOWN`(redis → valkey). 참고 폴더 Redis 대시보드는 원본 그대로, 칸 부제 · 표 칸은 `값 · 값`, 단위는 req/s · ms · % · 개. 지표 이름(p95 · Pod · Ready · 5xx 등)은 영어 그대로.
  - 화면에 보이는 문장(칸 보조 문구 · `2 / 2` 같은 글자)은 PromQL 글자 라벨로 만든다(`text_labels` · `kst_hhmm`) — 값은 그대로 두고 라벨만 붙인다.
  - 색: 상태색은 팔레트 C 한 벌 — `grafana.PALETTE`(정상 #2DB3A0 · 주의 #F0A04B · 위험 #E3607A · 기동 중 · 진행 중 · 정보 #8291F2 · 중립(판정 없음 · 데이터 없음) #61708A, 상수 이름은 GREEN · YELLOW · RED · BLUE · GRAY 그대로). HTML graphics 는 같은 값을 CSS 변수(`palette_css` — `--ok` · `--warn` · `--danger` · `--info` · `--neutral`, 투명도용 `--ok-rgb` 등)로 받는다(build.py 가 CSS 앞에 붙인다 — 파일에 상태색을 쓰지 않는다). 상태 뜻의 주황(이벤트 · 변화)도 주의색. 주황(`ORANGE`) · 보라 · `#73BFB8` 은 계열 색(그래프 선)으로만. 흰 글자 칸 배경(`TILE_SHADE` — Stat 배경 모드 · Canvas 칸 · 표 칸 배경)은 팔레트 위 흰 글자 대비가 3:1 미만인 정상 · 주의 · 정보는 예전 진한 색, 위험 · 중립은 팔레트 색. 빈 칸 바탕(panel-bg) · 빈 상태 글자(#bcccdd)는 그대로. 이벤트 인프라 HTML graphics 글자 단계는 `grafana.TYPE_SCALE`(큰 숫자 18 · 머리 16 · 이름 13 · 보조 12 · 가장 작은 11px — CSS 변수 `--t-*`, 하한 11px)
  - CloudWatch 패널은 새로고침마다 요금이 든다(지표 1,000개당 약 $0.01) — 자주 안 보는 줄은 접어 둔다(접힌 줄은 펼칠 때만 쿼리).
  - 데이터 소스가 다른 값을 한 칸 · 한 표로 합칠 때는 Grafana SQL 서버 식(`sql`, 데이터 소스 `__expr__`) — 재료 쿼리는 `hide=True`, SQL 안 표 이름은 refId(`sql_refs`). 재료가 0행이면 집계가 NULL 이라 `COALESCE`, CloudWatch SEARCH 는 `SUM(SEARCH(…))`로 감싸 결과가 없어도 표가 생기게 한다. 이벤트 인프라 계층 상태 카드(HTML graphics `status_cards.*` 하나 — 8칸의 쿼리 · SQL 식을 한 패널에 이어 붙이고 refId 만 이어서 매긴다, `sql_tile(offset=…)`)는 칸마다 마지막 쿼리의 단계(`worst` 또는 SQL) · 부제(sub)를 읽어 그리기만 한다 — 부제를 ' · ' 로 나눠 첫 조각(또는 `lead` 로 고른 조각)이 핵심 숫자, 판정 이유가 여럿인 칸은 부제 글자 틀이 이유를 첫 조각에 둔다. 한 패널의 SQL 식 안 표 이름(CTE · 별칭)은 refId 와 겹치지 않게 — 대소문자를 가리지 않아 `WITH v` 는 refId V 와 부딪친다(table not found).
    SQL 식이 든 패널은 Prometheus 표(table) 쿼리도 라벨 계열로 온다(열이 아니다) — `of_max` 처럼 열 이름을 읽는 `configFromData` 는 그 표를 SQL 로 만든다(자원 한계). SQL 결과는 Time 열이 없어도 되고(`concatenate` 로 한 프레임), 집계 하나만 고르는 식이 0행 재료에서 NULL 한 줄이 되면 서버 오류(500)라 `ORDER BY … LIMIT 1` 로 0행을 낸다.
  - HTML graphics JS 는 패널 데이터(`data.series`)만 쓴다 — 외부 스크립트 · 네트워크 · 글자 실행 · innerHTML 금지(build.py 금지어 검사 — 글자 안 'Function(' 도 걸린다), 글자는 `textContent`로만. 주소를 바꾸는 것은 `event_range.js`(변수 읽기 · `locationService.partial` 만) 하나. 플러그인이 필드 설정(useFieldConfig)을 받으므로 패널 덮어쓰기(임계값 · 매핑 · 최대 · 단위)를 그대로 두고 JS 가 `field.display(값)` 로 글자 · 색을 읽으면 Grafana 판정과 같다(자원 한계 — 예전 Bar gauge 의 덮어쓰기 그대로). 범위 끝은 SQL 식 안 `${__to:date:seconds}`(브라우저가 바꿔 넣는다 — `vector(time())` 재료 없이, /api/ds/query 로 직접 시험할 때는 손으로 바꿔 넣는다).
  - 이벤트 대시보드 규칙(도우미 기본값 — F2 · F3 도 같다):
    - 빈 상태: 시간 범위에 이벤트 데이터가 없으면 모든 패널이 같은 작은 회색 글자(`EMPTY`), 요약 칸은 회색 '–'(계층 상태 카드는 '판정 없음' · '–'). '수집 없음'은 이벤트는 있는데 수집이 안 된 경우만. CloudWatch 는 점이 없어도 빈 계열을 돌려줘 빈 축이 그려지므로 `drop_empty_series()` 변환을 붙인다. 히트맵은 빈 상태 글자를 바꿀 수 없다(Grafana 기본 No data — 13.2.3 히트맵은 표준 옵션 중 Links · Unit 만 두어 저장한 `noValue` 를 지운다).
      장애 대응(F3)만 다르다 — 범위에 고른 이벤트가 없으면 횟수 · 개수는 0(칸 · 0 선, 회색 — 초록 · 빨강이 아니다), 지연 · 비율은 비우고(칸 '<이름> · 요청 없음' · '–', 판정 칸 항목 '요청 없음 –'), 판정 칸 배지 '판정 없음', 가장 의심되는 곳 '이 구간에 이벤트 없음 · 위 '이벤트 전체'로 이동'. 공용(RDS · CloudFront)은 그대로. 이벤트가 있으면 이 식(`or on() (vector(0) unless on() ALIVE)`)이 비어 위 규칙 그대로.
    - 0 인데 '없음'이 되지 않게: 이벤트 중 횟수가 한 번도 없으면 0(그래프는 회색 '… 없음' 0 선, 칸은 0), 이벤트 밖은 빈 상태 글자. CloudWatch 는 0 인 분에 점을 주지 않아 `cw_zero_line`(SQL 식)이 이벤트 중 점이 없는 분에 0 선을 긋는다 — 범위 끝 3분은 아직 안 들어왔을 수 있어 긋지 않고, CloudWatch 재료는 숨긴다(SQL 식과 같이 보내면 보이는 계열이 long 형식으로 와 이름 · 덮어쓰기가 깨진다). 지표 수는 그대로. `FILL(SUM(SEARCH))`는 쓰지 않는다(SEARCH 가 못 찾으면 오류이거나 계열이 사라진다). 플랫폼 ⑦ 은 이벤트가 없어 범위 전체(5분 칸).
    - Valkey 끊김: Valkey up(지표 redis_up) · exporter up(redis-exporter)이 0 인 채 1분 이어지면 빨강(`event_common.REDIS_DOWN_60S`), 장애 대응 수집 칸은 15초 이어지면 노랑(`REDIS_DOWN_15S`). 그래프 상세 ⑦ Valkey up 칸도 같은 규칙으로 범위 안 단계(`redis_down_level` — '끊김 1분+' 빨강 · '끊김 15초+' 노랑 · 1, 2026-11-06 — 예전엔 redis_up 원본 최소라 시작 전 0 한 샘플(이벤트 20 · 24 · 30)에 빨강, exporter 만 끊긴 이벤트 26 은 초록이었다). 이어진 시간은 수집 간격별로 잰다(2026-11-06 — 이벤트 차트 0.1.6 부터 exporter 1초 수집, `REDIS_FAST` = exporter up 분당 샘플 > 8): 15초 수집 = 15초 점 4개 · 1개(지금까지 식 그대로), 1초 수집 = 1초 점 60개 · 15개 모두 끊김 — 끊긴 수집 한두 번으로는 색이 바뀌지 않는다(이벤트 30 의 시작 redis_up 0 2초 · 끝 exporter up 0 8초는 정리 중이라 원래 빠진다). 이벤트 정리 중(issuance Deployment 삭제 표시 · spec 0, `CLEANUP`)은 빼서 끝날 때 exporter 가 먼저 끊기는 한 점은 울리지 않는다. Console · 경보도 같은 식(경보는 for: 2m).
    - 요약 칸(`stat_tile`): 큰 값 = 범위 안 최대, 이름 줄 = '<이름> · 최대에 처음 닿은 시각 · 지금 <마지막 값>'(`peak_label`), 'N / 최대'는 `of_max`.
      장애 대응(F3)은 관제라서 큰 값 = 지금(범위 안 마지막 값, `calc="lastNotNull"`), 이름 줄 = '<이름> · 최대 <범위 최대> · 기준 <값>'(`range_max_label`). 기준이 여럿인 칸(실제 입장 · Ready Pod)의 색은 단계(`worst`)로 — `level_color`.
    - 계층 판정 칸(`verdict_cell`, Canvas): SQL 식 한 줄이 lv(기준을 넘은 항목 수 0 정상 · 1 의심 · 2 이상 원인) · v<i>(항목 값 글자) · m<i>(항목 색)를 낸다. 기준 숫자는 F2 계층 상태 칸 · Console 과 같게 `event_common` 상수로. Grafana 줄(row)은 데이터로 펼칠 수 없어 판정 칸은 줄 밖, 그래프만 계층마다 줄.
    - 이벤트 인프라(F2) 계층 상태 카드 · 자원 한계 = 범위 끝 기준 최근 5분 안 최악(CloudWatch 칸은 1분 지표가 늦게 들어와 6분, 범위 끝까지 끝난 분만(`grafana.cw_done`) — 범위 끝이 13:20:10 이면 13:20 점은 쓰지 않는다, 자원 한계 · 이력 · ④ 계층별 표 · 트래픽 라이브 입구 도착 · 입장 검사 · 장애 대응의 CloudWatch 칸 · 그래프도 같다), 기동 중 · 진행 중(정보색)은 지금 점만. 지난 일은 ② '주의 · 위험 이력'(요청량 곡선 + 계층을 합친 상태 구간 띠(위험 > 주의 > 기동 중) + 세로 상태 이력) — Prometheus 계층은 칸과 같은 점 조건(`point_code`, 코드 = 단계 × 100 + 순서), CloudWatch 계층은 1분 재료를 JS 가 같은 기준(codeData)으로 판정한다.
      이력 창 = 이벤트 시작('이벤트 전체' 시작) ~ 범위 끝 — 범위가 이벤트 중간부터여도 앞 기록이 남는다(그래프 창에 범위 시작 앞이 걸리면 옅게). 오른쪽 목록은 이 창 전체, 왼쪽 그래프(곡선 · 띠)는 30분 창(`HIST_GRAPH`) — 지금 모드 = 최근 30분, 지난 범위 = 요청량이 가장 큰 시각 앞 10분 ~ 뒤 20분(창 끝을 넘으면 안쪽으로, 전체가 30분보다 짧으면 전체, 요청이 없으면 범위 끝 앞 30분). 창 밖에 통째로 있는 띠는 그래프 양 끝에 '← 기동 중 1' · '주의 2 →', 머리에 그래프 창과 목록 범위를 같이 적는다. 창은 받은 점에서 JS 가 고른다(쿼리 그대로). ② = 자원 한계 w11 · 이력 w13, 높이 h11(2026-11-06 — ② 는 한 화면 밖이라 늘렸다) — 자원 한계는 한 열 10줄(줄 간격 약 31px, 이름 칸 = 가장 긴 이름 · 남는 폭은 막대), 맨 윗줄 '가장 가까운 한계', 이력의 곡선 · 목록도 같은 높이를 쓴다. Prometheus 계층은 숨은 변수 `hist_w`(시간 범위가 바뀔 때마다 · 자동 새로고침마다 다시 읽는다)의 창만큼 instant 서브쿼리, CloudWatch 계층은 지금 모드(상대 범위)만 패널 `timeFrom` 으로 넓힌다 — Grafana 는 절대 범위에서 패널 timeFrom 을 쓰지 않아 지난 범위의 CloudWatch 계층은 고른 범위만(그 앞은 목록 끝 안내). 자원 한계의 KEDA 최대(Ready Pod · KEDA 목표의 분모)는 범위 안 마지막 값(이벤트 정리 때 ScaledObject 가 Pod 보다 먼저 지워진다). Tomcat 스레드 풀 줄은 Pod 마다 — 최근 5분 안에 풀이 최대보다 아래였으면 풀 ÷ 최대, 5분 내내 최대(앱이 풀을 미리 채움, 이벤트 24~)면 바쁜 스레드 ÷ 최대, 줄 값은 그중 최대(어느 쪽인지 라벨 src — 맨 윗줄 이유).
      ① 자원 지도(한 덩어리 — 가운데 이 이벤트 Pod = 상태색 채움, 둘레 풀 노드(공용) = 어두운 바탕 · 상태색 테두리, 정상은 회색. 툴팁 · 마우스 강조로 Pod ↔ 도는 노드(kube_pod_info), 판정에는 안 쓴다)도 같은 규칙 — Pod = CPU ÷ requests 주의 80% · 위험 95% 와 Pod 별 순간 포화(앱 Pod 칸과 같은 점 조건, 같은 Pod 30초 = 위험) 중 나쁜 쪽, 노드 = 실사용 70% · 85%, 기동 중 · 새(정보색) = 지금 기동 중 Pod · 생긴 지 10분 안 노드(그 구간 CPU 는 판정에서 뺀다). 맨 윗줄 = 부제 옆 개수(Pod · 노드 · 주의 · 위험 · 데이터 없음), 범례는 오른쪽 위 '범례' 칩에 마우스 · 포커스(떠 있는 상자).
      데이터 없음(중립 — 채움 없음 · 회색 테두리): 판정이 정상인데 범위 끝 최근 5분 수집이 없는 칸은 정상으로 칠하지 않는다 — 자원 지도 Pod = 그 Pod 의 앱 수집(`up` — 계층 상태 카드 '5분 데이터 없음 · 아래 이력'(2026-11-06 — 1920 카드 폭에 맞게 '최근'을 뺐다)의 `ALIVE_REC` 를 Pod 마다, 쿼리 placement 의 k=up), 노드 = CPU 수집. 트래픽 라이브는 지금 모드에서 `ALIVE_REC` 가 없으면 이 이벤트 값(요청량 · p95 · Ready · 상태 · 접속 중 · 이 이벤트 서버 · Pod 줄)을 '–' · '마지막 HH:MM' · '판정 없음'으로, Valkey 상자는 Valkey 수집(redis_up 1 인 마지막 샘플 — 명령 수 · CPU 는 rate 1분이라 샘플이 끝나도 점이 25초쯤 더 이어진다)이 5분 넘게 없으면 '–' · 마지막 시각(공용 상자는 그대로). 판정 규칙은 그대로이고 주의 · 위험 · 기동 중은 가리지 않는다. 끝난 이벤트의 '이벤트 전체'는 범위 끝 = 마지막 데이터 + 5분이라 늘 이 경우다.
      트래픽 라이브 상자(Pod 아닌 상자 — 2026-11-06 수정 13) = 아이콘(위, 18px · 선 1.5px #9FB3D9 — 이 저장소 JS 안에서 직접 그린 선 그림, 외부 아이콘 · 로고 없음) · 제목 12 · 값 세 줄 가운데(값 = 숫자 15px 굵게 + 한 칸 + 단위 11px #9AABC2 — 2026-11-06 수정 14), 높이 약 66px, 폭 = 제목과 가장 긴 예상 값(숫자 '99,999' + 단위) 중 긴 쪽 + 좌우 10px(새로고침마다 자리가 흔들리지 않게). 설명 두 줄 · 긴 설명은 마우스 · 포커스 툴팁(Pod 툴팁과 같은 모양 — 설명 1 굵게 12px · 설명 2(5xx · 수집 간격 평균 · Valkey CPU · RDS CPU · 이 이벤트 연결 · 마지막 시각) · 긴 설명 11px #9AABC2) — 10px 글자는 쓰지 않는다. 값 줄에 앞말(실행 · 명령 · 연결)을 붙이지 않는다. 상자 사이 선 구간(앞 상자 사이 약 70px, 이 이벤트 서버 → Pod 150px — Pod 마다 갈라지는 곡선이 32개에서도 겹치지 않는 만큼, 2026-11-06 수정 15, Pod → 끝 상자 약 204px — Pod 묶음 상자일 때는 앞 세 구간 그대로, 남는 폭을 서버 → 상자 : 상자 → 끝 상자 = 150 : 204, 1920 에서 약 118 · 160px). 대기열 · 재고 저장소 · 발급 기록 DB 상자는 Pod 목록(묶음 상자면 그 상자) 위에서 1/3 · 2/3 높이에 상자 가운데(빨간 묶음은 위로, 보라 묶음은 아래로 따로 퍼지게 — 2026-11-06 수정 14 추가), Pod 가 적어도 두 상자 사이 빈 간격 60px 이상, 그림은 onRender 가 Pod 수에 맞춰 옮긴다. Pod 상자 = 값만(11px 굵게, 폭 ≈ 56px — '29,155' 까지), 단위는 목록 위 'Pod · req/s' 한 번, 이름 · 상태 · 노드는 마우스 · 포커스 툴팁 — 노드는 자원 지도 패널이 문서 이벤트로 알려 준 Pod → 노드(`tetra-infra:pods` · `:ask`, 지도 쿼리 placement — 이 패널 쿼리는 늘리지 않는다, 지도가 없으면 노드 줄 없음), 마우스를 올린 Pod 는 `tetra-infra:hover` 로 지도의 같은 Pod 육각형을 밝게(같은 화면 안 이벤트뿐, 밖으로 보내지 않는다). 상자 폭은 viewBox 단위(`X`, 1920 · w16 에서 1단위 ≈ 0.74px)라 패널 폭을 바꾸면 글자가 들어가는지 다시 잰다.
      한 화면(2026-11-06 — 이벤트 인프라): 1920×950 · 100% 에서 ①(트래픽 라이브 · 자원 지도) + 계층 상태 카드까지 스크롤 없이(카드 끝 약 865px), ②(자원 한계 · 이력)부터는 스크롤 아래. ① 높이(`WATCH_H` = h16)는 설계 최대 Pod 수(envs/dev/plans.yaml `apiMaxPods` 최대 — L 32)가 트래픽 라이브 한 열에 '+N' 없이 들어가는 높이로 정했다(수정 9). Pod 는 모두 그린다 — `POD_COL_MAX`(12 — plans S 의 apiMaxPods)개 이하면 한 열 · Pod 마다 선, 넘으면 묶음 상자(얇은 테두리 · 안쪽 6px) 안 두 열 · 행마다 선(2026-11-06 — 선이 Pod 수만큼 겹치던 것을 절반으로): 칸 = 한 열 Pod 상자와 같은 모양(값만 56px · 상태 테두리 · 아랫줄 막대), 열 사이 8px, 이름 순서로 왼쪽 열 위 → 아래 다음 오른쪽 열(홀수면 마지막 행은 하나), 목록 위 'Pod N개 · req/s', 평균 · 범위는 묶음 상자에 마우스, 선 = 행마다 들어옴 · Valkey · DB 하나씩(점 밀도 = 그 행 두 Pod 합). 줄 간격 = 남는 높이 ÷ Pod 수(묶음 상자면 행 수, `POD_ROW` 14 ~ 24px — Pod 6 → 24px, 묶음 상자 28 · 32 → 24px, 48 → 18px, 64 → 13.6px(칸 11.7px — L 플랜 최대 64, 2026-11-06), 목록 위 단위 자리를 위아래로 13px씩 뺀 높이). 설계 최대를 넘으면 행을 늘리고 간격을 줄인다('+N' 없음). 12개 이하가 좁은 패널에서 14px 로 한 열에 안 들어가면 두 열(선은 열마다 묶는다). 플랜 최대를 올리면 `WATCH_H` 를 다시 잰다. 자원 지도 육각형은 ① 이 커진 만큼 키우되 h10 때의 1.2배까지(`grow_px` · `grow_max`), 덩어리는 세로 가운데.
      앱 포화: 순간 포화(CPU 스로틀 ≥ 50% · Tomcat 바쁜 스레드 = 최대 설정(config_max)인 수집 점이 15초 점 창에 하나라도 — 1초 수집이면 원본 샘플 · 풀이 최대 아래였다가 최대에 닿은 순간) = 주의, 30초 넘게(스로틀 = 15초 점 3개, 바쁜 스레드 = 1초 수집은 원본 30초 · 15초 수집은 점 3개) 또는 1분 안 영향(p95 ≥ 500ms · 5xx ≥ 1%)과 같이 = 위험. 2026-11-06 수정 12 — 풀(현재 스레드 수)을 처음부터 최대로 채워 두는 앱(이벤트 24~ — 200 내내)은 풀만으로는 걸리지 않는다(15초 전에도 최대 · 첫 샘플은 '아래였다'로 치지 않는다). 수집 간격은 Pod 마다 분당 샘플 수로 가른다(`event_common.TOMCAT_FAST`), 식은 `BUSY_HIT` · `POOL_HIT_POD` · `BUSY_LONG_FAST` 한 곳 — F2 칸 · 자원 지도 · 이력 · ④ 표 · F3 'Tomcat 순간 포화'(최근 5분) 모두. 칸 · 지도 · F3 는 마지막 15초 점 뒤 ~ 범위 끝도 본다(1초 몰림이 범위 끝 바로 앞이어도). 풀은 몰림 뒤 1~3분 남아 지속 시간은 바쁜 스레드로 잰다. 기동 중 Pod(생성 3분 안 처음 Ready 전, `event_common.STARTING`)는 판정에서 빼고, rate · increase 1분 창 판정(스로틀 · Readiness 실패)은 처음 Ready + 1분까지 뺀다(`STARTING_RATE`). p95 는 발급 · 번호표 중 높은 쪽.
      요청량(트래픽 라이브 · 그래프 상세 ①②③ · 인프라 ③ ⑤)은 Pod 마다 마지막 수집 간격의 평균 + 처음 생긴 시리즈의 첫 값(`req_now` · `req_peak` — 점 간격 안 1초마다의 최대). 이벤트 목록 · Console · KEDA 는 rate 1분.
      범위 값을 보이는 표 · 띠도 색은 같은 기준: ④ 계층별 표 포화 열 = 값은 범위(줄의 다른 열과 같은 시점), 기호는 점 조건(앱 = 점 단계 범위 최대 — 순간 포화 주의 · 지속 · 영향 위험, ALB = Ready 가 KEDA 최대에 닿음 주의). ③ 확장 타임라인 = 값마다 매핑 한 줄(수 × 10 + KEDA 최대 표시)이라 Pod 줄은 `event_common.POD_MAX`(플랜 최대 Pod — L 64, 2026-11-06 40 → 64)까지 매핑하고 넘으면 '64+'(인코딩 값이 그대로 보이지 않게), KEDA 최대에 닿으면 주의색 · '기동 중 Pod' 줄(정보색) · Pending 이 5분 넘게 이어지면 주의색, 기동 시간 분포 = 90초부터 주의색(`STARTUP_WARN`, 확장 칸과 같다). 범위 최대를 보이는 칸(그래프 상세 ① 스로틀 · 라이브 Pod 테두리)과 인프라 자원 지도 Pod CPU(최근 5분 최대)도 `STARTING_RATE` 를 뺀다 — 기동 원값은 그래프 상세 ⑤ 그래프.
      값 매핑의 정규식(regex) 매핑은 글자 값에만 맞는다 — 숫자 값(상태 띠 등)은 값마다 매핑(`value_map`)이라 매핑 수만큼 JSON 이 커진다(줄마다 최대 수를 작게).
    - CloudWatch 1분 판정의 요청 하한(CloudFront 5xx 비율 · ALB 대상 그룹 p99 — F2 엣지 · ALB 대상 그룹 칸 · ④ 계층별 표 · 주의 · 위험 이력, F3 'ALB · 앞단' 판정 칸의 CloudFront 5xx): 분당 요청 120건(`event_common.CW_MIN_REQ`) 미만인 분은 판정 · 최대에서 뺀다 — 입장 전 health 요청에 api-gate 가 준 503 한두 건이 50% 로 잡혀서(120 이면 1건 0.83% · 2건 1.67%). 그런 분만 있으면 값 '–' · 판정은 넘지 않음(정상), 5xx 건수는 모든 분의 합(최대 `busy_max` · 건수 `cf_5xx_count`). Prometheus 칸(앱 5xx · 발급 · 번호표 p95)은 Console 과 같게 하한 없음.
    - 축: 자동. 기준 점선(threshold)까지 축을 늘리지 않는다(soft_max 가 기준 이상이면 생성 오류) — 기준값은 제목 · 범례 글자로. 횟수는 `count=True`(0부터 · 적어도 1 · 정수). 값이 모두 0이면 Grafana가 0~100을 그리므로 단위마다 작은 바닥값(`ZERO_FLOOR` — 0.01% · 1µs · 0.01/s, 요청 처리 시간 축은 `REQUEST_FLOOR` 1ms)까지만 — 단위가 없는 축은 바닥이 없으니 단위를 준다. 그림 높이 150px 이하면 y 눈금이 촘촘해진다 — 높이를 늘린다.
    - 범례: Pod 별 계열(범례 `{{p}}`)은 숨기고 툴팁에만, 제목에 'Pod별'. 값이 커서 다른 선을 바닥에 붙이는 기준선은 `toggles=[…]` — 처음엔 숨기고 범례를 누르면 그린다(누르면 보인다는 안내는 패널 설명에).
    - 기본 범위: 이벤트 인프라는 트래픽 라이브 패널의 `event_range.js` 가 주소에 from · to 없이 열었을 때(범위 = 대시보드 기본값 — Grafana 가 기본값을 주소에 적는다) · 이벤트 변수를 바꿨을 때만 시간 범위를 그 이벤트 '이벤트 전체'(위 링크와 같은 계산)로 옮긴다. 주소의 from · to · 직접 바꾼 범위는 그대로. '이벤트 전체'(링크 · 스크립트) = 데이터 구간 앞뒤 5분, 진행 중(마지막 데이터가 지금에서 2분 안 — 지금 = Prometheus 가장 새 샘플 시각 `prometheus_tsdb_head_max_time`, 숨은 변수는 범위 끝에서 계산돼 `time()` 은 지금이 아니다)이면 끝 = now. 그래프 상세 · 장애 대응은 맨 위에 빈 칸 없이 스크립트를 둘 패널이 없어 JSON 기본 범위 그대로(화면 밖 패널은 그려지지 않고, 높이 0 · 1 패널도 줄을 한 칸 민다).
    - 맨 위 이벤트 목록은 이벤트를 고르는 보조 표, `event_common.event_list`(그래프 상세에만 — 인프라 · 장애 대응에는 없다): 이벤트 · 상태(진행 중 · 끝남 배지) · 데이터 구간 · 최대 요청량(1분 평균 — rate 1m 의 14일 최대) · Ready Pod(최대 Ready / KEDA 최대, 닿으면 주의색 글자) — 숫자만, 열은 패널 폭을 똑같이 나눈다, 5줄 높이. 링크는 이벤트 칸에만, 지금 고른 이벤트 줄은 배경색. 시간 범위와 상관없이 앞뒤 14일(이벤트 링크는 절대 범위라 패널 상대 시간이 먹지 않는다). 데이터 구간 = 이벤트 시작 · 종료가 아니라 앱 지표가 있는 구간 — api 앱이 처음 뜬 · 마지막으로 수집된 시각(`first_seen` · `last_seen`, 서브쿼리 없이). 표 응답은 1초 안 — 열을 늘릴 때 다시 잰다.
  - `python3 platform/grafana-dashboards/tetra/build.py --check` — 다시 만든 결과 = 커밋 · 두 번 만들어도 같음 · 패널 id · gridPos(폭 24 · 겹침) · 데이터 소스 허용 목록 · 기본 패널 · 설명 · 제목(투명 패널 · strip 만 비움) · 패널 플러그인은 허용 목록 · 버전(values.yaml preinstall 과 같음) · HTML graphics 금지어 · Canvas 가 읽는 필드 이름이 쿼리(SQL AS 이름)에 있음 · `/d/<uid>` 링크가 목록에 있음 · uid · 변수의 데이터 소스가 허용 목록 안(데이터 소스 변수 없음) · 쿼리 · 링크의 `$변수`가 대시보드에 있음(`$__` 내장 제외)
  - 새 대시보드: `dash_<이름>.py`(build() 가 grafana.dashboard(...) 를 돌려준다) → build.py 의 DASHBOARDS 에 넣는다 → 목록에 `kind: tetra` 항목 → build.py → gen-dashboards.py. 모듈 이름을 `platform` 처럼 표준 라이브러리와 같게 짓지 않는다.
- 링크 · 경보는 대시보드 uid로 건다. 폴더 uid는 Grafana가 뜰 때마다 새로 만들어진다.
- 이벤트 그래프 상세로 바로 가는 링크(Console · 알림 등): `/d/tetra-event-graph?var-tenant=<tenant_id>&var-event=<event_id>&from=<epoch ms>&to=<epoch ms>` — 실시간으로 볼 때는 `&refresh=30s`를 붙인다(기본은 새로고침 꺼짐). 대시보드 안에서는 맨 위 이벤트 목록의 이벤트 번호를 누르면 그 이벤트 구간(앞뒤 5분)으로 간다.
- 장애 대응으로 바로 가는 링크(경보 등): `/d/tetra-incident?var-tenant=<tenant_id>&var-event=<event_id>&from=<epoch ms>&to=now` — 기본은 최근 15분 · 10초 갱신이고, 이벤트를 골라도 시간 범위는 따라가지 않는다(지난 이벤트는 위 링크 '이벤트 전체' · '장애 구간'). 경보 결과에 tenant_id · event_id 라벨이 남아야 링크를 만들 수 있다. from 은 경보 시작 − 15분 정도 — 범위가 길수록 `[$__range:15s]` 서브쿼리가 무거워진다.
- 폴더는 `/`로 두 단계까지(`참고/Kubernetes`) — 깊이 한도를 넘으면 Grafana가 그 회차의 대시보드 읽기를 통째로 멈춘다. kube-prometheus-stack 기본 대시보드의 폴더는 `platform/kube-prometheus-stack/values.yaml`의 `grafana.sidecar.dashboards.annotations`.
- 대시보드를 추가 · 삭제 · 폴더 이동해도 Grafana는 다시 뜨지 않는다(사이드카가 바로 반영). 비게 된 폴더는 Grafana가 다음에 뜰 때까지 남는다.
- 생성 · 검사(저장소 루트, Python 3 표준 라이브러리만) — Tetra 를 고쳤으면 `tetra/build.py` 먼저:
  - `python3 ci/gen-dashboards.py` — manifests/를 다시 만든다(목록에 없는 manifests/*.yaml은 지운다)
  - `python3 ci/gen-dashboards.py --check` — 원본 sha256 · 다시 만든 결과 = 커밋 · 원본 대비 패널 그대로 · ref 데이터 소스(우리 uid · 변수 · 내장만) · CloudWatch 자동 새로고침 꺼짐 · 크기(900KiB) · name · uid 중복 (CI `dashboards:check`)

공개 대시보드 추가:
1. 고정 버전 URL(GitHub 태그 파일 · grafana.com `/api/dashboards/<id>/revisions/<rev>/download`)에서 받아 `sources/<name>.json`에 그대로 둔다.
2. `dashboards.yaml`에 항목을 넣는다 — sha256은 `sha256sum sources/<name>.json`, uid는 원본 값(없거나 겹치면 새로). 가져오기 입력 `${DS_*}` · 작성자 uid는 `datasources`, 데이터 소스 변수 · 변수 값은 `vars`, 없는 변수는 `add_vars`(원본은 그대로).
3. `python3 ci/gen-dashboards.py` → `python3 ci/gen-dashboards.py --check` → sources/ · dashboards.yaml · manifests/를 같이 커밋한다.

## 경보

Prometheus 규칙 → Alertmanager → Slack 인프라 채널(위험 · 주의, 아래 「Slack 발송」). Tetra 규칙은 `platform/alert-rules/`, 그 밖은 kube-prometheus-stack 기본 규칙이다 — 늘 참이거나 Tetra 규칙과 겹치는 5개(Quota · Overcommit 4 · KubeHpaMaxedOut)는 `platform/kube-prometheus-stack/values.yaml` `defaultRules.disabled`. 보내지 않는 info 까지 모든 경보는 Grafana Tetra / 플랫폼의 경보 목록과 Prometheus `ALERTS`에서 보인다.

```
platform/alert-rules/
├─ application.yaml   ArgoCD 앱 alert-rules (wave 1) — manifests/ 만 올린다. 식이 틀리면 웹훅이 막아 이 앱 sync 만 실패
├─ manifests/         PrometheusRule(라벨 release: kube-prometheus-stack) tetra-event · tetra-platform — spec 을 마지막 최상위 키로
└─ tests/             promtool 단위 시험 — CI alerts:rules 만 읽는다
```

| 규칙 | 위험 | 주의 | 내용 |
| --- | --- | --- | --- |
| TetraEvent5xxRatio | ≥ 2% · 1분 | ≥ 1% · 2분 | 5xx ÷ 요청(health · actuator 제외) — 요청 1 rps 이상일 때만 |
| TetraEventP95 | ≥ 2초 · 2분 | ≥ 500ms · 2분 | 발급 · 번호표 p95 중 큰 값 |
| TetraEventPodsAtMax | | 3분 | Ready Pod = KEDA 최대 — 시작 전에 울리면 접속자가 최대 Pod 로 받을 수 있는 수보다 많다(접속 트리거, 이벤트 차트 0.1.7) |
| TetraEventApiPending | | 3분 | 발급 API Pod Pending |
| TetraEventRedisDown | 2분 | | redis_up · exporter up 0 — 이벤트 정리 중 제외(대시보드 Redis 끊김과 같은 식) |
| TetraEventRedisMemory | | ≥ 80% · 5분 | |
| TetraEventTomcatBusy · TetraEventHikariBusy | ≥ 90% · 2분 | ≥ 70% · 2분 | 가장 높은 Pod |
| TetraEventHikariPending | | > 0 · 1분 | DB 커넥션 대기 |
| TetraEventKedaScalerError | | 2분 | KEDA 가 트리거 지표를 못 읽음(5분 증가, 요청 수 · 접속 수 트리거 합) — 그 트리거 판단만 빠진다(줄이지 않고, 늘리기는 다른 트리거로) |
| TetraSystemNodesLow | < 2대 · 5분 | | system 노드 Ready |
| TetraPrometheusStorageNearLimit | | > 85% · 1시간 | 저장 ÷ retentionSize(넘으면 14일을 못 채운다) |
| TetraArgoAppUnhealthy | | 10분 | ArgoCD 앱 Degraded · Missing |
| TetraArgoAppOutOfSync | | 30분 | 자동 sync 켜진 앱만(동결 이벤트 앱 제외) |
| TetraArgoSyncFailed | | 바로(15분 유지) | sync Failed · Error |
| TetraArgoOperationStuck | | 45분 | sync · delete 작업이 끝나지 않음 |

- 이벤트 규칙의 결과 라벨은 namespace · tenant_id · event_id, 주석은 summary(한글, 값 포함) · dashboard(경로 · 변수만 — 기본 주소 · 시간 범위는 Alertmanager 가 붙인다). 링크: 이벤트 = `/d/tetra-incident?var-tenant=<tenant_id>&var-event=<event_id>`(위 「장애 대응으로 바로 가는 링크」), 플랫폼 · ArgoCD = `/d/tetra-platform`.
- 기준값을 바꿀 때는 네 곳을 같이 고친다: ① 이 규칙 ② Grafana `tetra/event_common.py` 상수(P95 · 5xx · Redis 메모리 …) → build.py ③ Console API `monitoring/TrafficRules.java` ④ Console web `pages/monitoring/trafficMonitoringView.ts`. Tomcat · Hikari 70/90% · 요청 1 rps 조건은 경보에만 있다(설계 8-1).
- 식 쓰는 법:
  - kube-state-metrics 지표는 조인 전에 `max by`로 접는다 — KSM Pod 가 바뀔 때 같은 시리즈가 5분 동안 두 벌 남아 `on(…)` 조인이 many-to-many 오류로 비고 PrometheusRuleFailures 가 난다.
  - 처음 생기는 카운터(ArgoCD sync 실패처럼 첫 값이 1)는 `increase`가 못 센다 → `(increase unless 새 시리즈) or 새 시리즈`(Console bucketIncrease 와 같은 방법).
  - `argocd_app_info`는 `max by`로 접는다 — `repo` 라벨(ECR 주소)에 계정 ID 가 있고, `operation` · `autosync_enabled`가 바뀌면 시리즈가 새로 생겨 `for`가 다시 센다.
- 시험
  - CI `alerts:rules`: 매니페스트의 `spec:` 아래를 `/tmp/rules/`로 꺼내 `promtool check rules` · `promtool test rules tests/*.yaml`. 규칙을 고치면 tests/ 에 경우를 더한다.
  - 로컬(저장소 루트, Docker): `docker run --rm -v "$PWD:/w" -w /w --entrypoint sh prom/prometheus:v3.15.0 -c '<.gitlab-ci.yml alerts:rules 스크립트>'`
  - 백테스트(Prometheus 포트 포워딩): `sum(count_over_time((<식>)[11d:30s])) / 2` = 보존 기간에 참이었던 분.
  - 머지 뒤: Prometheus `/api/v1/rules`에 그룹 tetra-event · tetra-platform · tetra-argocd, `prometheus_rule_evaluation_failures_total`이 늘지 않는지.

### Slack 발송

설정은 `platform/kube-prometheus-stack/values.yaml`의 `alertmanager`(`config` · 메시지 템플릿 `templateFiles` `tetra-slack.tmpl`), 토큰은 `manifests/alertmanager-slack.yaml`.

| 심각도 | 받는 곳 | 반복 |
| --- | --- | --- |
| critical | Slack 인프라 urgent `C0CDYFEJ3L5` | 1시간 |
| warning | Slack 인프라 warning `C0CDXHE2MDZ` | 4시간 |
| info · none · Watchdog · InfoInhibitor | 보내지 않음(`null`) | |

- 봇: Slack 앱 "Tetra 인프라 경보"(봇 tetra-infra-alert, `chat:write`만 — 두 채널의 멤버여야 한다). 같은 채널에 CloudWatch 경보(Amazon Q)도 온다. 서비스 채널은 Console 알림 전용이라 쓰지 않는다.
- 토큰: Secrets Manager `tetra/dev/alertmanager/slack` `{"token"}`(빈 금고 · ESO 권한은 infra-aws 30-eks) → ExternalSecret `alertmanager-slack`(1시간) → `/etc/alertmanager/secrets/alertmanager-slack/token`(`global.slack_app_token_file`). Alertmanager 가 보낼 때마다 파일을 읽어 토큰을 바꿔도 재시작이 없다 — ESO 갱신(1시간 또는 강제 동기화) + Secret 볼륨 갱신(약 1분) 뒤 다음 발송부터. 금고 값이 없으면 Secret 이 안 생겨 Alertmanager Pod 가 뜨지 못한다.
- 묶음: `alertname · namespace · tenant_id · event_id` — 이벤트 경보는 이벤트마다, 기본 규칙은 namespace 마다, ArgoCD 규칙은 이름 하나로(앱 여러 개면 `· N건`). 첫 발송은 30초 모아서, 묶음이 바뀌면 5분마다. 풀리면 같은 채널로 `[해제]`(5분 안).
- 가리기(inhibit): 같은 이름 · 대상(namespace · tenant_id · event_id)의 위험이 주의 · info 를, 주의가 info 를 가린다. 같은 이벤트의 위험 경보가 울리는 동안 그 이벤트의 주의 경보는 이름이 달라도 보내지 않는다(장애 대응 대시보드에서 다 보인다) — 위험이 풀리면 아직 울리는 주의가 다음 묶음 갱신(5분 안) 때 나간다.
- 메시지 — 첫 줄(message_text, 알림 미리보기) + attachment 하나:

  ```
  [Prometheus] [위험] TetraEventRedisDown · 이벤트 14 · 테넌트 cft8g9ff6myr   ← [주의] · [해제], 대상 = 이벤트 · 테넌트 또는 namespace, 여러 건이면 · N건
  ┃ Redis 연결 끊김 2분 넘음                                                 ← 제목 = summary(서로 다르면 이름 N건) — 누르면 첫 경보 링크
  ┃ • Redis 연결 끊김 2분 넘음 · 시작 11-02 21:01 KST · 대시보드             ← 경보마다 한 줄(해제는 · 해제 21:06). 기본 규칙은 node · pod · deployment · pvc 와 영어 설명
  ┃ 포트포워딩(pf-grafana)이 켜져 있어야 열립니다 · Alertmanager tetra-dev
  ```

  - 색: 위험 빨강 · 주의 노랑 · 해제 초록. 시각은 KST.
  - 링크 = `http://localhost:13000`(템플릿 `tetra.grafana` 한 줄 — 접속 방식이 바뀌면 여기만) + 규칙 주석 `dashboard` + 시간 범위: 울리는 중 `from=now-15m&to=now`, 해제는 시작 − 15분 ~ 해제 + 5분(epoch ms). `dashboard`가 없는 기본 규칙은 `runbook_url`. PC 에서 pf-grafana 를 켜야 열린다(휴대폰 Slack 에서는 안 열림).
  - summary · description 의 `& < >`는 이스케이프한다(멘션 · 링크가 끼어들지 않게). Prometheus · Alertmanager 주소(GeneratorURL · ExternalURL)와 계정 ID 는 넣지 않는다 — 라벨은 템플릿이 고른 것만.
  - username 은 비운다(`chat:write.customize` 없음 → 봇 이름 그대로). `update_message`(원래 메시지 고치기)는 쓰지 않는다 — 반복 · 해제가 새 메시지로 와야 채널 알림이 울린다.
- 바꿀 때: 설정 · 템플릿만 바꾸면 다시 읽기만 한다(재시작 없음). `alertmanagerSpec.secrets`를 바꾸면 Pod 가 다시 뜨고, 저장소가 emptyDir 라 사일런스 · 알림 기록이 사라져 울리는 경보가 한 번 다시 온다. 설정이 틀리면 operator 가 옛 설정을 그대로 두고 `kubectl -n monitoring get alertmanager`의 RECONCILED 가 False.
- 시험
  - CI `alertmanager:render` → `alertmanager:check`: 차트로 설정 Secret 을 렌더링해 `am/`에 풀고 `amtool check-config` · `amtool template render`(울리는 중 · 해제 샘플로 text · body · titlelink).
  - 로컬(Docker): `am/alertmanager.yaml`의 `global`에 `slack_app_url: http://<가짜 서버>/api/chat.postMessage`만 더해 `prom/alertmanager:v0.34.1`로 띄우고, 받은 요청을 찍는 가짜 서버로 경보를 넣는다(`/api/v2/alerts`, `endsAt`이 지나면 해제).
  - 클러스터(실제 채널로 간다): ① 가짜 경보 — Alertmanager 포트 포워딩(`svc/kube-prometheus-stack-alertmanager` 9093) → `curl -H 'Content-Type: application/json' --data-binary @test.json …/api/v2/alerts`. `test.json`은 UTF-8 파일(Git Bash 에서 `-d`로 한글을 넣으면 깨진다), `alertname: TetraSlackTest` · `severity: warning`/`critical` · `endsAt` = 지금 + 3분. ② 실제 규칙 — 시험용 PrometheusRule(라벨 `release: kube-prometheus-stack`, `expr: vector(1) and on() (time() < <지금+10분 epoch>)`, `for: 1m`)을 `kubectl apply` → 약 2분 뒤 발송 · 식이 비면 해제 → `kubectl delete`(ArgoCD 앱 밖이라 직접 지운다).
- 실패 볼 곳: `kubectl -n monitoring logs alertmanager-kube-prometheus-stack-alertmanager-0 -c alertmanager --since=10m | grep -iE "notify|slack"` — Slack 오류 코드(`invalid_auth` · `not_in_channel` · `channel_not_found`)가 그대로 찍힌다. 지표 `alertmanager_notifications_failed_total{integration="slack"}`. 기본 규칙 AlertmanagerFailedToSendAlerts 는 Slack 이 막히면 Slack 으로 못 가니 Grafana Tetra / 플랫폼 경보 목록에서 본다.

## 첫 설치 (bootstrap) — 런북 7-A

1. GitLab 그룹 Deploy Token(read_repository) → Secrets Manager `tetra/dev/argocd/gitlab-deploy-token`
2. 작업 PC: SSM 포트 포워딩(EKS API → 로컬 8443) → `helm install argocd argo-cd --version 10.10.1 -n argocd --create-namespace -f platform/argocd/values.yaml`
3. 임시 저장소 자격 증명 `gitlab-repo-creds-bootstrap` → `kubectl apply -f bootstrap/root-app.yaml`
4. External Secrets가 `gitlab-repo-creds`를 만들면 bootstrap Secret 삭제
