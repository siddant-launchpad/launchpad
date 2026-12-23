{{- define "labels" -}}
app: {{ .Release.Name }}
part-of: launchpad-service
{{- end }}

{{- /* Every container: no root, no extra rights, read-only disk */ -}}
{{- define "locked" -}}
allowPrivilegeEscalation: false
readOnlyRootFilesystem: true
capabilities: { drop: [ALL] }
{{- end }}
