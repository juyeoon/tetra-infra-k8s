{{- define "tenant.namespace" -}}
tenant-{{ .Values.tenantId }}
{{- end -}}

{{- define "tenant.labels" -}}
tetra.io/tenant-id: {{ .Values.tenantId | quote }}
app.kubernetes.io/managed-by: argocd
app.kubernetes.io/part-of: tetra-tenant
{{- end -}}
