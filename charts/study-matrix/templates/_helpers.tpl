{{- define "study-matrix.fullname" -}}
{{- .Release.Name -}}
{{- end -}}

{{- define "study-matrix.labels" -}}
app.kubernetes.io/name: study-matrix
app.kubernetes.io/instance: {{ .Release.Name }}
app.kubernetes.io/managed-by: {{ .Release.Service }}
helm.sh/chart: {{ .Chart.Name }}-{{ .Chart.Version }}
{{- end -}}

{{- define "study-matrix.selectorLabels" -}}
app.kubernetes.io/name: study-matrix
app.kubernetes.io/instance: {{ .Release.Name }}
{{- end -}}

{{- define "study-matrix.serviceAccountName" -}}
{{- if .Values.serviceAccount.create -}}
{{- default (include "study-matrix.fullname" .) .Values.serviceAccount.name -}}
{{- else -}}
{{- default "default" .Values.serviceAccount.name -}}
{{- end -}}
{{- end -}}
