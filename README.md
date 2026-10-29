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
│  ├─ kube-prometheus-stack/      wave 0 + manifests(wave -1): gp3 StorageClass
│  ├─ ingress-keeper/             wave 2 — keeper Ingress → 발급 ALB tetra-dev-issuance-alb
│  ├─ prometheus-nlb/             wave 2 — TargetGroupBinding → 36-monitoring NLB 대상 그룹
│  ├─ workflow-access/            Role argocd/tetra-workflow (워크플로우 refresh 용)
│  └─ tetra-apps/                 wave 2 — argocd/ 폴더(AppProject · ApplicationSet)를 올린다
├─ charts/  tenant/  event/       테넌트 · 이벤트 차트 → CI 가 ECR(OCI) 게시. 약속은 charts/README.md
├─ envs/dev/plans.yaml            플랜 표(S/M/L/XL → API Pod · 최대 Pod · Redis)
├─ envs/dev/versions.yaml         차트 버전 · issuance-api 이미지 태그
├─ argocd/  projects/  appsets/   AppProject tenants · events / ApplicationSet tenants · events (← ops-values)
├─ ci/platform-template.sh        platform 차트를 두 번 렌더링해 달라지는지 검사 (CI platform:template)
└─ .gitlab-ci.yml                 MR: helm lint · template / main: 차트 게시 / MR · main: platform 렌더링 검사
```

## 규칙

- 변경은 MR → main 병합 → ArgoCD가 60초 안에 sync. 클러스터에서 `kubectl edit`로 고치지 않는다(selfHeal이 되돌린다).
- 차트 버전은 고정한다(`targetRevision`). 올릴 때는 MR에 `helm template` 결과 차이를 적는다.
- 모든 시스템 구성 요소는 `nodeSelector: tetra.io/pool: system` — app 노드(Karpenter)와 redis 노드에는 올라가지 않는다.
- ServiceAccount 이름은 30-eks의 Pod Identity 연결과 같아야 한다: `kube-system/aws-load-balancer-controller` · `kube-system/karpenter` · `external-secrets/external-secrets` · `monitoring/grafana`.
- 발급 ALB의 그룹 설정(이름 · scheme · SG · 속성 · 리스너)은 `ingress-keeper`만 적는다. 이벤트 Ingress는 `group.name: tetra-issuance` · `target-type: ip` · 헤더 `x-tetra-event-id` 규칙만(CloudFront `/api/*`는 Host를 넘기지 않는다).
- 비밀값은 Git에 넣지 않는다 — Secrets Manager → External Secrets.
- LBC 웹훅 인증서(Secret `kube-system/aws-load-balancer-tls` · 웹훅 설정 caBundle)는 ArgoCD가 비교하지도, 다시 쓰지도 않는다(`ignoreDifferences`). Secret을 다시 만들어야 하거나 차트 업그레이드로 웹훅 목록이 바뀌면 Secret과 MutatingWebhookConfiguration · ValidatingWebhookConfiguration `aws-load-balancer-webhook` 셋을 함께 지우고 sync한다 — 같은 렌더링에서 셋이 다시 만들어져야 짝이 맞는다. Secret만 지우면 새 인증서와 옛 caBundle이 어긋나 Ingress 생성 · 수정이 x509로 막힌다. LBC Pod 재시작은 필요 없다(인증서 파일을 10초마다 다시 읽는다).
- ArgoCD는 `helm template`으로 렌더링해 `lookup`이 늘 비어 있다. 차트가 렌더링마다 바뀌는 값(랜덤 비밀번호 · 인증서)을 만들면 값으로 고정하거나(`existingSecret` 등) 그 앱에 `ignoreDifferences` + `RespectIgnoreDifferences=true`를 둔다 — CI `platform:template`이 두 번 렌더링해 덮이지 않은 차이를 막는다.
- EKS 버전을 올릴 때 `.gitlab-ci.yml`의 `KUBE_VERSION`(platform:template 렌더링 버전)도 같이 바꾼다.
- platform:template은 `--api-versions monitoring.coreos.com/v1`을 넘겨 렌더링한다 — Karpenter · ArgoCD 차트는 이 API가 클러스터에 있을 때만 ServiceMonitor를 그린다(ArgoCD는 클러스터 API 목록으로 렌더링). 넘기지 않으면 ServiceMonitor가 검사에서 빠진다.

## 첫 설치 (bootstrap) — 런북 7-A

1. GitLab 그룹 Deploy Token(read_repository) → Secrets Manager `tetra/dev/argocd/gitlab-deploy-token`
2. 작업 PC: SSM 포트 포워딩(EKS API → 로컬 8443) → `helm install argocd argo-cd --version 10.10.1 -n argocd --create-namespace -f platform/argocd/values.yaml`
3. 임시 저장소 자격 증명 `gitlab-repo-creds-bootstrap` → `kubectl apply -f bootstrap/root-app.yaml`
4. External Secrets가 `gitlab-repo-creds`를 만들면 bootstrap Secret 삭제
