# infra-k8s

EKS `tetra-dev` 클러스터 안의 틀 — ArgoCD가 이 저장소를 읽어 클러스터를 맞춘다 (플랜 5-3절, 런북 7단계).
클러스터 자체(노드 · 애드온 · IAM · SG)는 `infra-aws/stacks/30-eks`(Terraform)이고, 이 저장소는 그 위에 올라가는 것만 다룬다.

```
infra-k8s/
├─ bootstrap/root-app.yaml        최상위 Application — 첫 설치 때 작업 PC가 kubectl apply 한 번
├─ platform/                      애드온마다 폴더: application.yaml(공개 차트 · 버전 고정 · sync wave) + values.yaml (+ manifests/)
│  ├─ argocd/                     wave 0 — 자기 관리(첫 helm 설치와 같은 차트 · values)
│  ├─ aws-load-balancer-controller/  wave 0
│  ├─ external-secrets/           wave 0 + manifests(wave 1): ClusterSecretStore · GitLab 읽기 자격 증명
│  ├─ karpenter/                  wave 0 + manifests(wave 1): EC2NodeClass · NodePool app · redis(이벤트마다 노드 1대)
│  ├─ keda/                       wave 0
│  ├─ kube-prometheus-stack/      wave 0 + manifests(wave -1): gp3 StorageClass
│  └─ ingress-keeper/             wave 2 — keeper Ingress → 발급 ALB tetra-dev-issuance-alb
├─ charts/  tenant/  event/        (7-B) 테넌트 · 이벤트 차트 → ECR(OCI) 게시
├─ envs/dev/versions.yaml         (7-B) 차트 버전 · issuance-api 이미지 태그
└─ argocd/  projects/  appsets/   (7-B) AppProject 2 · ApplicationSet 2
```

## 규칙

- 변경은 MR → main 병합 → ArgoCD가 60초 안에 sync. 클러스터에서 `kubectl edit`로 고치지 않는다(selfHeal이 되돌린다).
- 차트 버전은 고정한다(`targetRevision`). 올릴 때는 MR에 `helm template` 결과 차이를 적는다.
- 모든 시스템 구성 요소는 `nodeSelector: tetra.io/pool: system` — app 노드(Karpenter)와 redis 노드에는 올라가지 않는다.
- ServiceAccount 이름은 30-eks의 Pod Identity 연결과 같아야 한다: `kube-system/aws-load-balancer-controller` · `kube-system/karpenter` · `external-secrets/external-secrets` · `monitoring/grafana`.
- 발급 ALB의 그룹 설정(이름 · scheme · SG · 속성 · 리스너)은 `ingress-keeper`만 적는다. 이벤트 Ingress는 `group.name: tetra-issuance` · `target-type: ip` · 호스트 규칙만.
- 비밀값은 Git에 넣지 않는다 — Secrets Manager → External Secrets.

## 첫 설치 (bootstrap) — 런북 7-A

1. GitLab 그룹 Deploy Token(read_repository) → Secrets Manager `tetra/dev/argocd/gitlab-deploy-token`
2. 작업 PC: SSM 포트 포워딩(EKS API → 로컬 8443) → `helm install argocd argo-cd --version 10.10.1 -n argocd --create-namespace -f platform/argocd/values.yaml`
3. 임시 저장소 자격 증명 `gitlab-repo-creds-bootstrap` → `kubectl apply -f bootstrap/root-app.yaml`
4. External Secrets가 `gitlab-repo-creds`를 만들면 bootstrap Secret 삭제
