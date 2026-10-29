#!/bin/sh
# platform:template — platform 애드온 차트가 렌더링마다 다른 값을 만드는지 검사한다 (MR · main, 저장소 루트에서 실행)
#   ArgoCD 는 helm template 으로 렌더링해 lookup 이 늘 비어 있다. 차트가 렌더링마다 랜덤 값(genCA · randAlphaNum …)을 만들면
#   main 커밋 · 매니페스트 캐시 만료(24시간)마다 그 값이 클러스터에 다시 써진다 (LBC 웹훅 인증서 · Grafana 비밀번호, 2026-10-27)
#   1) platform/*/application.yaml 의 Helm 소스마다 차트를 한 번 받아 ArgoCD 와 같은 설정으로 두 번 렌더링한다
#      releaseName · 대상 namespace · $values 의 valueFiles · --kube-version · --include-crds · --api-versions monitoring.coreos.com/v1
#      (ArgoCD 는 클러스터 API 목록을 넘긴다. Karpenter · ArgoCD 차트는 이 API 가 있을 때만 ServiceMonitor 를 그려 이것만 넘긴다
#       — 클러스터 목록 전체를 넘긴 렌더링과 같았다, 2026-10-29)
#   2) 다르면 그 앱의 ignoreDifferences(jsonPointers · jqPathExpressions)가 덮는 필드를 빼고 다시 비교한다
#      덮였어도 syncOptions 에 RespectIgnoreDifferences=true 가 없으면 실패 — 다른 변경으로 sync 할 때 새 값이 써진다
#   3) 이 스크립트가 읽지 못하는 설정(helm.values · valuesObject · parameters, managedFieldsManagers 등)과 받지 못한 차트도 실패
# 출력에는 리소스와 필드 경로만 — 렌더링된 값(인증서 · 비밀번호)은 찍지 않는다
# 필요: helm · yq v4(mikefarah) · busybox (이미지 alpine/helm), 환경변수 KUBE_VERSION (.gitlab-ci.yml)
set -eu
: "${KUBE_VERSION:?KUBE_VERSION 이 비었다 — .gitlab-ci.yml platform:template variables}"
W=$(mktemp -d)
TAB=$(printf '\t')
fail=0
bad() { echo "!! $*"; fail=1; }

# helm pull — 최대 3번, 간격 5초. 마지막 오류는 $W/pull.log
pull() {
  try=1
  until helm pull "$@" > "$W/pull.log" 2>&1; do
    [ "$try" -ge 3 ] && return 1
    try=$((try + 1)); sleep 5
  done
}

# 두 렌더링에서 다른 리소스 (kind_namespace_name, 한쪽에만 있는 것 포함)
changed() {
  diff -rq "$1/1" "$1/2" | sed -n -e "s|^Files $1/1/\(.*\)\.yml and .*|\1|p" -e "s|^Only in $1/[12]: \(.*\)\.yml\$|\1|p" | sort -u | tr '\n' ' '
}

# 다른 리소스마다 달라진 필드 경로 — 값은 base64 로 비교만 하고 찍지 않는다
fields() {
  for r in $(changed "$1"); do
    for k in 1 2; do
      if [ -f "$1/$k/$r.yml" ]; then
        yq '.. | select(tag != "!!map" and tag != "!!seq") | (path | join(".")) + " " + (tostring | @base64)' "$1/$k/$r.yml" | sort > "$1/$k.leaf"
      else
        : > "$1/$k.leaf"
      fi
    done
    diff "$1/1.leaf" "$1/2.leaf" | sed -n 's/^[-+]\([^-+][^ ]*\) .*/\1/p' | sort -u > "$1/paths"
    more=$(($(wc -l < "$1/paths") - 8))
    echo "     $r: $(head -8 "$1/paths" | tr '\n' ' ')$([ "$more" -gt 0 ] && echo "… 외 ${more}개" || true)"
  done
}

# ignoreDifferences 를 읽어 "조건<TAB>지울 경로" 줄로 쓴다. 읽지 못하는 형식이면 실패
ignores() { # <application.yaml> <출력 파일>
  : > "$2"
  m=$(yq '.spec.ignoreDifferences // [] | length' "$1")
  for j in $(seq 0 $((m - 1))); do
    e=".spec.ignoreDifferences[$j]"
    for key in $(yq "$e | keys | .[]" "$1"); do
      case "$key" in
        group|kind|name|namespace|jsonPointers|jqPathExpressions) ;;
        *) bad "$1 ignoreDifferences[$j].$key — 이 job 이 읽지 못하는 형식 (ci/platform-template.sh 를 같이 고친다)" ;;
      esac
    done
    if [ "$(yq "$e | has(\"kind\")" "$1")" != true ]; then
      bad "$1 ignoreDifferences[$j]: kind 가 없다 — 이 job 은 kind 로 리소스를 고른다"; continue
    fi
    c="(.apiVersion | sub(\"/?[^/]*\$\"; \"\")) == \"$(yq "$e.group // \"\"" "$1")\" and .kind == \"$(yq "$e.kind" "$1")\""
    [ "$(yq "$e | has(\"name\")" "$1")" = true ] && c="$c and .metadata.name == \"$(yq "$e.name" "$1")\""
    [ "$(yq "$e | has(\"namespace\")" "$1")" = true ] && c="$c and .metadata.namespace == \"$(yq "$e.namespace" "$1")\""
    for ptr in $(yq "($e.jsonPointers // [])[]" "$1"); do
      case "$ptr" in
        [!/]*|*~*|/|*//*|*/) bad "$1 ignoreDifferences[$j] jsonPointer $ptr — ~0 · ~1 · 빈 단계는 이 job 이 읽지 못한다"; continue ;;
      esac
      if echo "$ptr" | grep -qE '/[0-9]+(/|$)'; then
        bad "$1 ignoreDifferences[$j] jsonPointer $ptr — 배열 번호는 이 job 이 읽지 못한다 (jqPathExpressions 로)"; continue
      fi
      echo "$c$TAB.$(echo "$ptr" | sed 's|/\([^/]*\)|["\1"]|g')" >> "$2"
    done
    yq "($e.jqPathExpressions // [])[]" "$1" > "$W/jq"
    while IFS= read -r p; do
      if yq -n "del($p)" > /dev/null 2>&1; then
        echo "$c$TAB$p" >> "$2"
      else
        bad "$1 ignoreDifferences[$j] jqPathExpression '$p' — yq 가 읽지 못한다"
      fi
    done < "$W/jq"
  done
}

helm version --short
yq --version
for app in platform/*/application.yaml; do
  name=$(yq '.metadata.name' "$app")
  ns=$(yq '.spec.destination.namespace' "$app")
  n=$(yq '[(.spec.sources // [.spec.source])[] | select(has("chart"))] | length' "$app")
  [ "$n" = 0 ] && continue # Git 디렉터리 소스 — 렌더링할 것이 없다
  ignores "$app" "$W/$name.ign"
  respect=$(yq '[.spec.syncPolicy.syncOptions[]? | select(. == "RespectIgnoreDifferences=true")] | length' "$app")
  for i in $(seq 0 $((n - 1))); do
    src="[(.spec.sources // [.spec.source])[] | select(has(\"chart\"))][$i]"
    repo=$(yq "$src.repoURL" "$app"); chart=$(yq "$src.chart" "$app"); ver=$(yq "$src.targetRevision" "$app")
    rel=$(yq "$src.helm.releaseName // \"$name\"" "$app")
    ok=1
    for key in $(yq "$src.helm // {} | keys | .[]" "$app"); do
      case "$key" in
        releaseName|valueFiles) ;;
        *) bad "$name: helm.$key — 이 job 이 렌더링에 넣지 못하는 설정 (ci/platform-template.sh 를 같이 고친다)"; ok=0 ;;
      esac
    done
    vf=""
    for f in $(yq "$src.helm.valueFiles // [] | .[]" "$app"); do
      case "$f" in
        \$values/*) vf="$vf -f ${f#\$values/}" ;;
        *) bad "$name: valueFiles $f — \$values/ 로 시작하지 않는 파일은 이 job 이 찾지 못한다"; ok=0 ;;
      esac
    done
    [ "$ok" = 1 ] || continue
    case "$repo" in
      oci://*) ref="$repo/$chart" ;;
      http://*|https://*) ref="--repo $repo $chart" ;;
      *) ref="oci://$repo/$chart" ;; # 스킴 없는 repoURL = OCI (platform/argocd/values.yaml repositories)
    esac
    d="$W/$name.$i"; mkdir -p "$d/pkg" "$d/1" "$d/2"
    if ! pull $ref --version "$ver" -d "$d/pkg"; then
      bad "$name: 차트를 받지 못했다 — $chart@$ver ($repo), 5초 간격 3번 시도"; sed 's/^/     /' "$W/pull.log" | tail -3; continue
    fi
    for r in 1 2; do
      if ! helm template "$rel" "$d"/pkg/*.tgz --namespace "$ns" --kube-version "$KUBE_VERSION" --api-versions monitoring.coreos.com/v1 --include-crds $vf > "$d/$r.yaml" 2> "$d/err"; then
        bad "$name: helm template 실패 — $chart@$ver"; sed 's/^/     /' "$d/err" | tail -5; continue 2
      fi
    done
    if cmp -s "$d/1.yaml" "$d/2.yaml"; then
      echo "== $name ($chart@$ver): 같음"; continue
    fi
    for r in 1 2; do
      (cd "$d/$r" && yq -s '.kind + "_" + (.metadata.namespace // "") + "_" + .metadata.name' "../$r.yaml")
    done
    raw=$(changed "$d")
    while IFS="$TAB" read -r c p; do
      for f in "$d"/1/*.yml "$d"/2/*.yml; do yq -i "del(select($c) | $p)" "$f"; done
    done < "$W/$name.ign"
    left=$(changed "$d")
    if [ -n "$left" ]; then
      bad "$name ($chart@$ver): 렌더링마다 다른데 ignoreDifferences 로 덮이지 않음"
      fields "$d"
      echo "   ArgoCD 는 lookup 이 비어 main 커밋 · 24시간마다 이 값이 바뀐다 — 차트 값으로 고정하거나(existingSecret 등),"
      echo "   클러스터 값을 그대로 둘 것이면 $app 에 ignoreDifferences + syncOptions RespectIgnoreDifferences=true"
    elif [ "$respect" = 0 ]; then
      bad "$name ($chart@$ver): 렌더링마다 다른 곳이 ignoreDifferences 로 덮였지만 syncOptions 에 RespectIgnoreDifferences=true 가 없다"
      echo "     $raw"
      echo "   없으면 비교만 건너뛰고, 다른 변경으로 sync 할 때 새 값이 써진다 — $app syncOptions 에 넣는다"
    else
      echo "== $name ($chart@$ver): 렌더링마다 다르지만 모두 ignoreDifferences 로 덮임 (RespectIgnoreDifferences): $raw"
    fi
  done
done

if [ "$fail" = 1 ]; then
  echo "platform:template 실패 — 위 !! 줄"
  exit 1
fi
echo "platform:template OK"
