# Tetra 대시보드 공통 도우미 — 데이터 소스 · 색 · 임계값 · 쿼리 · 패널 · 줄 배치 · 대시보드 (dash_*.py 가 쓴다)
# 표준 라이브러리만, 시각 · 난수 없음 — 같은 입력이면 같은 JSON. 패널 id · refId · gridPos 는 dashboard() 가 차례로 매긴다
# 패널 함수는 dict 를 돌려준다(w = 폭, 24칸 기준). 줄은 line(높이, 패널…), 줄 묶음은 row(제목, [줄…], collapsed)

# ---------- 데이터 소스 (kube-prometheus-stack values.yaml 에서 uid 를 고정했다) ----------
PROM = {"type": "prometheus", "uid": "prometheus"}
AM = {"type": "alertmanager", "uid": "alertmanager"}
CW_SEOUL = {"type": "cloudwatch", "uid": "cloudwatch-seoul"}
CW_USE1 = {"type": "cloudwatch", "uid": "cloudwatch-use1"}
MIXED = {"type": "datasource", "uid": "-- Mixed --"}  # 한 패널에 데이터 소스가 둘 이상일 때 (패널 자리에만)
DATASOURCE_UIDS = ("prometheus", "alertmanager", "cloudwatch-seoul", "cloudwatch-use1")
DATASOURCE_NAMES = {"prometheus": "Prometheus"}  # Alert list 는 데이터 소스를 이름으로 저장한다
CORE_PANELS = ("row", "stat", "bargauge", "table", "timeseries", "state-timeline", "alertlist", "text", "barchart")

# ---------- 색 · 임계값 — 정상 초록 · 주의 노랑 · 위험 빨강 ----------
GREEN, YELLOW, RED, BLUE, GRAY, TEXT = "green", "yellow", "red", "blue", "#8e8e8e", "text"


def steps(base, *pairs):
    """steps(GREEN, (0.7, YELLOW), (0.85, RED)) — 값 이상이면 그 색"""
    return {"mode": "absolute", "steps": [{"color": base, "value": None}] + [{"color": c, "value": v} for v, c in pairs]}


USAGE = steps(GREEN, (0.7, YELLOW), (0.85, RED))  # 비율(0~1): 실사용 · Requests · 저장 — 주의 70% · 위험 85%
USAGE_PCT = steps(GREEN, (70, YELLOW), (85, RED))  # 같은 기준, 0~100 단위(CloudWatch CPUUtilization)
ANY_RED = steps(GREEN, (1, RED))  # 1 이상이면 위험 (DLQ · 실패)
ANY_YELLOW = steps(GREEN, (1, YELLOW))  # 1 이상이면 주의 (재시작 · 재생성)
AT_LEAST_ONE = steps(RED, (1, GREEN))  # 1 미만(없음)이면 위험 (정상 대상 · 연결 수)
NEUTRAL = steps(TEXT)  # 색으로 판단하지 않는 숫자
OVER_100 = steps(TEXT, (1, RED))  # 100% 넘으면 위험 (Limits 오버커밋)


def value_map(*items):
    """value_map((1, "Synced", GREEN), …) — 숫자 → 글자 · 색"""
    return [{"type": "value", "options": {str(v): {"text": t, "color": c, "index": i} for i, (v, t, c) in enumerate(items)}}]


def regex_map(*items):
    """regex_map(("^keda-operator$", "KEDA · operator"), …) — 글자 → 글자"""
    return [{"type": "regex", "options": {"pattern": p, "result": {"text": t, "index": i}}} for i, (p, t) in enumerate(items)]


def by_name(name, *props):
    """필드 이름(범례 · 열 이름)으로 덮어쓰기 — props 는 (id, value)"""
    return {"matcher": {"id": "byName", "options": name}, "properties": [{"id": k, "value": v} for k, v in props]}


# ---------- 쿼리 ----------
def prom(expr, legend="", instant=False, table=False, interval=None):
    t = {"datasource": PROM, "editorMode": "code", "expr": expr, "legendFormat": legend,
         "instant": instant, "range": not instant, "format": "table" if table else "time_series"}
    if interval:
        t["interval"] = interval  # 최소 간격 = 막대 하나의 폭 ($__interval)
    return t


def cw(namespace, metric, dims, stat, label, period="3600"):
    """CloudWatch 지표 하나 (서울). label 은 범례 · 값 이름"""
    return {"datasource": CW_SEOUL, "queryMode": "Metrics", "region": "default", "id": "", "namespace": namespace,
            "metricName": metric, "dimensions": dims, "statistic": stat, "period": period, "matchExact": True,
            "expression": "", "label": label, "metricQueryType": 0, "metricEditorMode": 0, "sqlExpression": ""}


def cw_expr(expression, label, period="3600"):
    """CloudWatch 식 (SEARCH · SUM 등, 서울). 요금은 SEARCH 가 찾은 지표 수만큼"""
    return {"datasource": CW_SEOUL, "queryMode": "Metrics", "region": "default", "id": "", "namespace": "",
            "period": period, "matchExact": True, "expression": expression, "label": label,
            "metricQueryType": 0, "metricEditorMode": 1, "sqlExpression": ""}


# ---------- 패널 ----------
def _panel(kind, title, desc, w, targets=None, unit=None, thresholds=None, mappings=None, overrides=None,
           no_value=None, decimals=None, minmax=None, links=None, time_from=None, custom=None, options=None,
           transformations=None):
    p = {"type": kind, "title": title, "description": desc, "_w": w}
    if targets is not None:
        p["targets"] = targets
    d = {}
    if unit:
        d["unit"] = unit
    if decimals is not None:
        d["decimals"] = decimals
    if minmax:
        d["min"], d["max"] = minmax
    if no_value is not None:
        d["noValue"] = no_value
    if thresholds:
        d["color"] = {"mode": "thresholds"}
        d["thresholds"] = thresholds
    if mappings:
        d["mappings"] = mappings
    if links:
        d["links"] = links
    if custom:
        d["custom"] = custom
    p["fieldConfig"] = {"defaults": d, "overrides": overrides or []}
    if options is not None:
        p["options"] = options
    if transformations:
        p["transformations"] = transformations
    if time_from:
        p["timeFrom"] = time_from  # 대시보드 시간 범위와 상관없이 이 기간 (예: 24h)
    return p


def stat(title, desc, w, targets, unit=None, thresholds=NEUTRAL, calc="lastNotNull", no_value="0", name=True,
         orientation="auto", color_mode="value", decimals=0, overrides=None, time_from=None, mappings=None):
    """숫자. 값이 여럿이면 나란히(name=True 면 이름도). calc: lastNotNull · sum · mean"""
    return _panel("stat", title, desc, w, targets, unit, thresholds, mappings, overrides, no_value, decimals,
                  time_from=time_from, options={
                      "reduceOptions": {"values": False, "calcs": [calc], "fields": ""}, "orientation": orientation,
                      "textMode": "value_and_name" if name else "value", "colorMode": color_mode, "graphMode": "none",
                      "justifyMode": "auto", "wideLayout": True, "showPercentChange": False})


def bar_lcd(title, desc, w, targets, unit="percentunit", thresholds=USAGE, minmax=(0, 1), decimals=0):
    """막대 게이지 (Retro LCD) — 비율을 주의 · 위험 칸으로"""
    return _panel("bargauge", title, desc, w, targets, unit, thresholds, no_value="0", decimals=decimals, minmax=minmax,
                  options={"displayMode": "lcd", "orientation": "horizontal", "showUnfilled": True, "valueMode": "color",
                           "namePlacement": "auto", "sizing": "auto", "minVizHeight": 16, "minVizWidth": 8,
                           "maxVizHeight": 300, "reduceOptions": {"values": False, "calcs": ["lastNotNull"], "fields": ""}})


def table(title, desc, w, targets, rename, order, overrides=None, sort=None, exclude=("Time",), no_value=None):
    """Prometheus instant 표(format table) 여러 개를 라벨로 합친다. rename = {원래 열: 새 이름}, order = 새 이름 순서"""
    excl = {k: True for k in exclude}
    return _panel("table", title, desc, w, targets, overrides=overrides, no_value=no_value,
                  custom={"align": "auto", "cellOptions": {"type": "auto"}, "inspect": False},
                  options={"showHeader": True, "cellHeight": "sm", "sortBy": [{"displayName": k, "desc": v} for k, v in (sort or [])],
                           "footer": {"show": False, "reducer": ["sum"], "countRows": False, "fields": ""}},
                  transformations=[{"id": "merge", "options": {}},
                                   {"id": "organize", "options": {"excludeByName": excl, "renameByName": rename,
                                                                  "indexByName": {k: i for i, k in enumerate(order)}}}])


def timeseries(title, desc, w, targets, unit=None, bars=False, stack=False, thresholds=None, threshold_lines=False,
               minmax=None, links=None, overrides=None, decimals=None, no_value=None, step=False):
    custom = {"drawStyle": "bars" if bars else "line", "lineWidth": 1, "fillOpacity": 80 if bars else 10,
              "lineInterpolation": "stepAfter" if step else "linear", "showPoints": "never", "spanNulls": False,
              "stacking": {"mode": "normal" if stack else "none", "group": "A"},
              "thresholdsStyle": {"mode": "dashed" if threshold_lines else "off"}, "axisSoftMin": 0}
    return _panel("timeseries", title, desc, w, targets, unit, thresholds, overrides=overrides, no_value=no_value,
                  decimals=decimals, minmax=minmax, links=links, custom=custom,
                  options={"legend": {"showLegend": True, "displayMode": "list", "placement": "bottom", "calcs": []},
                           "tooltip": {"mode": "multi", "sort": "desc"}})


def timeline(title, desc, w, targets, mappings):
    """상태 띠 — 값(숫자)을 mappings 로 글자 · 색"""
    return _panel("state-timeline", title, desc, w, targets, thresholds=steps(GRAY), mappings=mappings,
                  custom={"lineWidth": 0, "fillOpacity": 80},
                  options={"mergeValues": True, "showValue": "never", "alignValue": "left", "rowHeight": 0.85,
                           "legend": {"showLegend": False, "displayMode": "list", "placement": "bottom"},
                           "tooltip": {"mode": "single", "sort": "none"}})


def alert_list(title, desc, w, datasource, label_filter=""):
    """지금 울리는 경보 — 데이터 소스가 관리하는 규칙(Prometheus)의 firing · pending"""
    return _panel("alertlist", title, desc, w, options={
        "viewMode": "list", "groupMode": "default", "groupBy": [], "maxItems": 20, "sortOrder": 3,  # 3 = 중요도 순
        "dashboardAlerts": False, "alertName": "", "alertInstanceLabelFilter": label_filter,
        "datasource": DATASOURCE_NAMES[datasource["uid"]], "showInactiveAlerts": False,
        "stateFilter": {"firing": True, "pending": True, "recovering": True, "noData": False, "normal": False, "error": True}})


def link(uid, title):
    """대시보드 위 링크 — 지금 시간 범위를 그대로 넘긴다"""
    return {"title": title, "type": "link", "url": f"/d/{uid}", "icon": "dashboard", "tooltip": "", "targetBlank": False,
            "asDropdown": False, "includeVars": False, "keepTime": True, "tags": []}


def data_link(title, url):
    """값을 누르면 가는 링크 (패널 fieldConfig.links)"""
    return {"title": title, "url": url, "targetBlank": False}


# ---------- 배치 ----------
def line(h, *panels):
    """한 줄 — 왼쪽부터 폭(w)을 채운다. 합은 24 이하"""
    total = sum(p["_w"] for p in panels)
    if total > 24:
        raise ValueError(f"한 줄 폭 합 {total} > 24: {[p['title'] for p in panels]}")
    return (h, panels)


def row(title, lines, collapsed=False):
    return {"title": title, "lines": lines, "collapsed": collapsed}


def dashboard(uid, title, description, rows, links, tags, time_from="now-24h", refresh="1m"):
    """줄 묶음 → Grafana 대시보드 JSON (스키마 42). 패널 id · refId · gridPos · 패널 데이터 소스를 매긴다"""
    panels, pid, y = [], 0, 0
    for r in rows:
        pid += 1
        rp = {"type": "row", "title": r["title"], "id": pid, "collapsed": r["collapsed"],
              "gridPos": {"h": 1, "w": 24, "x": 0, "y": y}, "panels": []}
        panels.append(rp)
        y += 1
        top = y
        for h, line_panels in r["lines"]:
            x = 0
            for p in line_panels:
                pid += 1
                w = p.pop("_w")
                q = {"type": p.pop("type"), "id": pid, "title": p.pop("title"), "description": p.pop("description"),
                     "gridPos": {"h": h, "w": w, "x": x, "y": y}}
                targets = p.pop("targets", None)
                if targets is not None:
                    uids = {t["datasource"]["uid"] for t in targets}
                    q["datasource"] = dict(targets[0]["datasource"]) if len(uids) == 1 else dict(MIXED)
                    for i, t in enumerate(targets):
                        t["refId"] = chr(ord("A") + i)
                    q["targets"] = targets
                q.update(p)
                (rp["panels"] if r["collapsed"] else panels).append(q)
                x += w
            y += h
        if r["collapsed"]:
            y = top  # 접힌 줄의 패널은 펼칠 때 자리를 잡는다 — 다음 줄은 바로 아래
    return {"uid": uid, "title": title, "description": description, "tags": list(tags), "timezone": "browser",
            "editable": False, "graphTooltip": 1, "time": {"from": time_from, "to": "now"}, "timepicker": {},
            "refresh": refresh, "schemaVersion": 42, "fiscalYearStartMonth": 0, "liveNow": False, "weekStart": "",
            "annotations": {"list": []}, "templating": {"list": []}, "links": list(links), "panels": panels}
