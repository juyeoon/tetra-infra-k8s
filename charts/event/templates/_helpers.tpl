{{- define "event.id" -}}{{ .Values.eventId | toString }}{{- end -}}
{{- define "event.api" -}}issuance-{{ include "event.id" . }}{{- end -}}
{{- define "event.redis" -}}redis-{{ include "event.id" . }}{{- end -}}
{{- define "event.redisExporter" -}}redis-exporter-{{ include "event.id" . }}{{- end -}}
{{- define "event.config" -}}event-{{ include "event.id" . }}{{- end -}}

{{/* 모든 리소스 공통 라벨 — Service selector · NetworkPolicy · 조회가 이 라벨로 이벤트를 구분한다 (차트 약속) */}}
{{- define "event.labels" -}}
tetra.io/event-id: {{ include "event.id" . | quote }}
tetra.io/tenant-id: {{ .Values.tenantId | quote }}
app.kubernetes.io/managed-by: argocd
app.kubernetes.io/part-of: tetra-event
{{- end -}}

{{/* 플랜 표에서 이 이벤트의 행 */}}
{{- define "event.plan" -}}
{{- $p := index .Values.plans .Values.trafficPlan -}}
{{- if not $p -}}{{- fail (printf "plans 표에 trafficPlan %q 가 없다 (envs/dev/plans.yaml)" .Values.trafficPlan) -}}{{- end -}}
{{- toJson $p -}}
{{- end -}}

{{- define "event.apiPods" -}}
{{- $p := include "event.plan" . | fromJson -}}
{{- if .Values.scaledUp }}{{ $p.apiPods | int }}{{ else }}0{{ end -}}
{{- end -}}

{{/* KEDA 를 쓰는가 — scaledUp 이고 플랜에 올릴 Pod 가 있을 때만 (XL 처럼 0 이면 Deployment 를 0 으로 둔다) */}}
{{- define "event.useKeda" -}}
{{- $p := include "event.plan" . | fromJson -}}
{{- if and .Values.scaledUp (gt ($p.apiMaxPods | int) 0) }}true{{ end -}}
{{- end -}}

{{/* 발급 API 를 올릴 app 노드 크기 — 플랜 표의 apiNodeSize (없으면 크기를 고르지 않는다) */}}
{{- define "event.apiNodeSize" -}}
{{- $p := include "event.plan" . | fromJson -}}
{{- $p.apiNodeSize | default "" -}}
{{- end -}}

{{- define "event.redisReplicas" -}}
{{- $p := include "event.plan" . | fromJson -}}
{{- if .Values.scaledUp }}{{ $p.redis | int }}{{ else }}0{{ end -}}
{{- end -}}

{{/* 이미지 — 태그가 비어도 Pod 를 띄우지 않는 단계(승인, scaledUp=false)는 그려지게 하고, 실제로 실행할 때만 실패시킨다 */}}
{{- define "event.image" -}}
{{- if .Values.image.tag -}}
{{ .Values.image.repository }}:{{ .Values.image.tag }}
{{- else if or .Values.scaledUp .Values.stockLoad .Values.aggregate -}}
{{- fail "image.tag 가 비었다 (envs/dev/versions.yaml issuanceApiImageTag) — 발급 API 이미지가 ECR 에 올라간 뒤 채운다" -}}
{{- else -}}
{{ .Values.image.repository }}:unset
{{- end -}}
{{- end -}}

{{/* 발급 API · Job 이 같이 쓰는 환경변수 */}}
{{- define "event.appEnv" -}}
- name: VALUES_DB_PASSWORD
  valueFrom:
    secretKeyRef:
      name: issuance-db # tenant 차트가 만든다
      key: password
- name: JAVA_TOOL_OPTIONS
  value: {{ .Values.api.javaToolOptions | quote }}
{{- end -}}
