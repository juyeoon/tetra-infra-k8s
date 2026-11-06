# Tetra 대시보드 공통 도우미 — 데이터 소스 · 색 · 임계값 · 쿼리 · 글자 라벨 · 패널 · 줄 배치 · 대시보드 (dash_*.py 가 쓴다)
# 표준 라이브러리만, 시각 · 난수 없음 — 같은 입력이면 같은 JSON. 패널 id · refId · gridPos 는 dashboard() 가 차례로 매긴다
# 패널 함수는 dict 를 돌려준다(w = 폭, 24칸 기준). 줄은 line(높이, 패널…), 한 칸에 위아래로 쌓을 때 stack(폭, (높이, 패널)…),
# 칸 여러 개를 cols 개씩 접을 때 grid(cols, 높이, 패널…), 줄 묶음은 row(제목, [줄…], collapsed). 제목 없는 패널은 투명(tile · stat_tile · text_panel)과
# strip(카드 배경 한 줄)만 — 마우스를 올리면 (i). 변수는 query_var · custom_var(데이터 소스는 uid 고정, 데이터 소스 변수는 두지 않는다)
import json

# ---------- 데이터 소스 (kube-prometheus-stack values.yaml 에서 uid 를 고정했다) ----------
PROM = {"type": "prometheus", "uid": "prometheus"}
AM = {"type": "alertmanager", "uid": "alertmanager"}
CW_SEOUL = {"type": "cloudwatch", "uid": "cloudwatch-seoul"}
CW_USE1 = {"type": "cloudwatch", "uid": "cloudwatch-use1"}
MIXED = {"type": "datasource", "uid": "-- Mixed --"}  # 한 패널에 데이터 소스가 둘 이상일 때 (패널 자리에만)
EXPR = {"type": "__expr__", "uid": "__expr__"}  # Grafana 서버 식(SQL) — 다른 쿼리 결과(refId 가 표 이름)를 합친다
DATASOURCE_UIDS = ("prometheus", "alertmanager", "cloudwatch-seoul", "cloudwatch-use1", "__expr__")
DATASOURCE_NAMES = {"prometheus": "Prometheus"}  # Alert list 는 데이터 소스를 이름으로 저장한다
CORE_PANELS = ("row", "stat", "bargauge", "table", "timeseries", "state-timeline", "alertlist", "text", "barchart", "canvas",
               "heatmap")
PLUGIN_PANELS = {"gapit-htmlgraphics-panel": "2.2.3", "grafana-polystat-panel": "2.1.16"}  # 패널 플러그인 → 버전
# kube-prometheus-stack values.yaml grafana.ini plugins.preinstall 과 같아야 한다(build.py 가 비교)

# ---------- 색 · 임계값 — 상태색은 팔레트 C(2026-11-05) 한 벌: 정상 · 주의 · 위험 · 기동 중/진행 중/정보 · 중립(판정 없음 · 데이터 없음) ----------
# Tetra 대시보드 4개가 모두 이 상수를 쓴다. HTML graphics 패널은 같은 값을 CSS 변수(palette_css — --ok · --warn …)로 받는다
GREEN, YELLOW, RED, BLUE, GRAY, TEXT = "#2DB3A0", "#F0A04B", "#E3607A", "#8291F2", "#61708A", "text"  # 이름은 예전 그대로(정상 · 주의 · 위험 · 정보 · 중립)
PALETTE = {"ok": GREEN, "warn": YELLOW, "danger": RED, "info": BLUE, "neutral": GRAY}
ORANGE, PURPLE, TRANSPARENT = "orange", "purple", "transparent"  # 주황 · 보라 = 계열 색(그래프 선 등) — 상태 뜻이면 YELLOW(주의)
POOL_SHOWN = {"redis": "valkey"}  # 노드 풀 화면 이름 — 라벨 값(tetra.io/pool=redis)은 그대로, 이벤트 인메모리 저장소는 Valkey(2026-11-05)
REF_GRAY = "#8e8e8e"  # 기준선(ref_line) 계열 색 — 상태 뜻이 아니라 팔레트 밖(예전 회색 그대로)
PALETTE_BG = {"ok": "#269686", "warn": "#C97011", "danger": RED, "info": "#6B7DF0", "neutral": GRAY}
# 흰 글자 칸 배경 전용 — 같은 색상의 진한 단계(2026-11-05 수정 1). Stat 배경 모드는 글자가 rgb(247,248,250) 고정이라 팔레트 색 그대로면
# 정상 2.45 · 주의 2.01 · 정보 2.71 로 3:1 미만 → 진한 단계 3.41 · 3.40 · 3.40. 위험 3.18 · 중립 4.71 은 팔레트 색 그대로
TILE_SHADE = {GREEN: PALETTE_BG["ok"], YELLOW: PALETTE_BG["warn"], ORANGE: PALETTE_BG["warn"], RED: PALETTE_BG["danger"],
              BLUE: PALETTE_BG["info"], PURPLE: "#5A4A8C", GRAY: PALETTE_BG["neutral"]}  # 흰 글자 칸 배경(Stat 배경 모드 · Canvas 칸 · 표 칸 배경)
# 보라는 시안 app 노드 칸 색(상태 뜻이 아니다) — Grafana dark-purple(#8F3BB8)은 시안보다 밝다
EMPTY_TEXT = "#bcccdd"  # 빈 상태 글자(stat · LCD) — sapphiredusk text.secondary, 시계열 · 히트맵의 빈 문구와 같은 색
EMPTY_BG = "panel-bg"  # 빈 요약 칸 배경 — Grafana 이름 색(테마 background.primary, sapphiredusk #12192e). 칸 글자는 Stat 이 흰색으로 고정한다


def _rgb(hex_color):
    return ", ".join(str(int(hex_color[i:i + 2], 16)) for i in (1, 3, 5))


def rgba(hex_color, alpha):
    """팔레트 색의 투명도 — rgba(BLUE, 0.18) → 'rgba(130, 145, 242, 0.18)'(고른 줄 배경 등)"""
    return f"rgba({_rgb(hex_color)}, {alpha:g})"


TYPE_SCALE = {"big": 18, "head": 16, "name": 13, "sub": 12, "small": 11}  # px — HTML graphics 글자 단계(2026-11-05 수정 2, 이벤트 인프라)
# big = 트래픽 라이브 상자 값 · 카드 핵심 숫자, head = 트래픽 라이브 머리 숫자, name = 상자 제목 · 카드 계층 · 자원 한계 줄 · 이력 계층,
# sub = 상자 설명 줄 · 카드 나머지 · 자원 지도 범례 · 이력 이유 · 가장 가까운 한계, small = 안내 · 부제 · 칩 · 시각 눈금 · Pod 상자(가장 작은 글자 = 하한)


def palette_css():
    """HTML graphics 패널 CSS 맨 앞에 붙이는 변수 한 벌 — 상태색 --ok · --warn · --danger · --info · --neutral(색)과 --ok-rgb 등(투명도용
    'r, g, b' — rgba(var(--ok-rgb), 0.12)), 글자 단계 --t-big · --t-head · --t-name · --t-sub · --t-small(TYPE_SCALE). 값은 위 상수 그대로"""
    v = " ".join(f"--{k}: {c}; --{k}-rgb: {_rgb(c)};" for k, c in PALETTE.items())
    t = " ".join(f"--t-{k}: {px}px;" for k, px in TYPE_SCALE.items())
    return f"/* 상태색 · 글자 단계 — grafana.py PALETTE(팔레트 C) · TYPE_SCALE 에서 만든다 */\n:host {{ {v} {t} }}\n"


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
    """regex_map(("^keda-operator$", "KEDA · operator"), ("부족", None, RED), …) — 글자 → 글자 · 색
    글자에 $1 (정규식 묶음)을 쓸 수 있다. 글자가 None 이면 원래 글자 그대로 색만"""
    out = []
    for i, (p, t, *c) in enumerate(items):
        result = {} if t is None else {"text": t}
        if c:
            result["color"] = c[0]
        result["index"] = i
        out.append({"type": "regex", "options": {"pattern": p, "result": result}})
    return out


def by_name(name, *props):
    """필드 이름(범례 · 열 이름)으로 덮어쓰기 — props 는 (id, value)"""
    return {"matcher": {"id": "byName", "options": name}, "properties": [{"id": k, "value": v} for k, v in props]}


ZERO_FLOOR = {"percentunit": 0.0001, "percent": 0.01, "s": 0.000001, "reqps": 0.01, "ops": 0.01, "suffix:/s": 0.01}
# 값이 모두 0 일 때 축 끝(soft_max 기본값) — uPlot 은 폭 0 범위를 0~100(%) · 0~100초로 그린다. 실제 값보다 훨씬 작게
# (0.01% · 1µs · 0.01/s — 바닥이 크면 작은 값(Redis 지연 35µs 등)이 바닥에 붙는다). 단위가 없는 축은 바닥이 없다 — 단위를 준다
# 요청 처리 시간처럼 µs 가 나올 일 없는 s 축은 soft_max=REQUEST_FLOOR(1ms) — 1µs 바닥이면 0 일 때 ns 눈금이 나온다
REQUEST_FLOOR = 0.001


def fixed_max(minmax):
    """축 끝을 고정했다(minmax 의 max) — 그때는 바닥(ZERO_FLOOR)이 필요 없다"""
    return bool(minmax) and minmax[1] is not None


def below_thresholds(soft_max, thresholds):
    """축 끝(soft_max)은 가장 낮은 기준값보다 아래만 — 기준선까지 늘리면 값이 작을 때 선이 바닥에 붙는다
    기준값은 패널 제목 · 범례 글자로 남기고, 점선은 값이 기준에 가까워지면 보인다"""
    if soft_max is None or not thresholds:
        return
    lowest = min(s["value"] for s in thresholds["steps"] if s.get("value") is not None)
    assert soft_max < lowest, f"soft_max {soft_max} 가 기준 {lowest} 이상 — 기준선까지 축을 늘리지 않는다"


def count_axis(decimals=None, minmax=None, soft_max=None):
    """횟수 축 — 정수 눈금(decimals 0 이면 Grafana 가 소수 눈금을 지운다) · 0 부터 · 적어도 1 까지.
    uPlot 은 값이 모두 0 이면(범위 폭 0) 축을 0~100 으로 그린다 — soft max 1 이면 0~1. (decimals, minmax, soft_max) 를 돌려준다"""
    return 0 if decimals is None else decimals, minmax or (0, None), 1 if soft_max is None else soft_max


def series(name, color=None, display=None, dashed=False, fill=None, right=False, unit=None, minmax=None,
           thresholds=None, threshold_lines=False, decimals=None, no_stack=False, soft_max=None, count=False, span=False):
    """시계열 한 줄(범례 이름 · 표 열)의 덮어쓰기 — 이름 바꾸기 · 색 고정 · 점선 · 채움 · 오른쪽 축 · 단위 · 임계선
    no_stack = 쌓기(stack) 패널에서 이 줄만 쌓지 않는다(기준선). soft_max = 축을 적어도 여기까지(횟수 축의 1 등 — 임계선과는 같이 쓰지 않는다)
    count = 이 줄의 축을 횟수 축으로(count_axis — 오른쪽 축의 오류 수 등). unit 을 바꾸면 그 축의 0 바닥도 ZERO_FLOOR 로.
    같은 축의 줄끼리 축 설정(unit · decimals · min · soft_max)이 다르면 Grafana 가 축을 하나 더 그린다.
    span = 빈 칸(NULL)을 건너 이어 그린다 — cw_zero_line 표에서 0 선이 없는 열(다른 열의 분에 NULL 이 생겨 외딴 점이 안 보인다)"""
    if count:
        decimals, minmax, soft_max = count_axis(decimals, minmax, soft_max)
    elif soft_max is None and unit and not fixed_max(minmax):
        soft_max = ZERO_FLOOR.get(unit)
    below_thresholds(soft_max, thresholds if threshold_lines else None)
    props = []
    if display:
        props.append(("displayName", display))
    if color:
        props.append(("color", {"mode": "fixed", "fixedColor": color}))
    if dashed:
        props.append(("custom.lineStyle", {"fill": "dash", "dash": [10, 10]}))
    if fill is not None:
        props.append(("custom.fillOpacity", fill))
    if right:
        props.append(("custom.axisPlacement", "right"))
    if unit:
        props.append(("unit", unit))
    if decimals is not None:
        props.append(("decimals", decimals))
    if minmax:
        props += [(k, v) for k, v in zip(("min", "max"), minmax) if v is not None]
    if thresholds:
        props.append(("thresholds", thresholds))
    if threshold_lines:
        props.append(("custom.thresholdsStyle", {"mode": "dashed"}))
    if no_stack:
        props.append(("custom.stacking", {"mode": "none", "group": "A"}))
    if soft_max is not None:
        props.append(("custom.axisSoftMax", soft_max))
    if span:
        props.append(("custom.spanNulls", True))
    return by_name(name, *props)


def ref_line(name, color=REF_GRAY, right=False):
    """기준선(이벤트 지표 값 그대로 — 처리 가능 최대 등) — 점선 · 채움 없음 · 쌓지 않음. 범례에 이름이 보인다
    고정 숫자 기준(500ms · 1,500 등)은 계열이 아니라 thresholds + threshold_lines — 축을 늘리지 않고(값이 가까워지면 점선이 보인다)
    데이터가 없으면 빈 상태 글자가 보이게. 기준값은 패널 제목 · 범례 글자로"""
    return series(name, color, dashed=True, fill=0, right=right, no_stack=True)


def _hidden_by_default(names):
    """Grafana 범례 숨김 규칙(hideSeriesFrom)을 미리 저장 — names 만 숨긴다(include). 범례를 그냥 누르면 Grafana 가 이 규칙을 지워
    모두 보인다(새로 고치면 다시 숨는다). 설정 덮어쓰기(custom.hideFrom)로 숨기면 범례를 눌러도 보이지 않는다"""
    return {"__systemRef": "hideSeriesFrom",
            "matcher": {"id": "byNames", "options": {"mode": "include", "names": names, "readOnly": True}},
            "properties": [{"id": "custom.hideFrom", "value": {"viz": True, "legend": False, "tooltip": True}}]}


# ---------- 쿼리 ----------
def _hidden(t, hide):
    if hide:
        t["hide"] = True  # 그림에서 빠진다 — SQL 식이 읽으면 그래도 실행된다
    return t


def prom(expr, legend="", instant=False, table=False, interval=None, heatmap=False, hide=False):
    """heatmap = 히스토그램 버킷(le)을 누적 → 칸별로 바꿔 받는다(heatmap 패널). hide = SQL 식의 재료로만"""
    t = {"datasource": PROM, "editorMode": "code", "expr": expr, "legendFormat": legend,
         "instant": instant, "range": not instant, "format": "heatmap" if heatmap else "table" if table else "time_series"}
    if interval:
        t["interval"] = interval  # 최소 간격 = 막대 하나의 폭 ($__interval)
    return _hidden(t, hide)


def cw(namespace, metric, dims, stat, label, period="3600", ds=CW_SEOUL, hide=False):
    """CloudWatch 지표 하나 (ds = CW_SEOUL · CW_USE1). label 은 범례 · 값 이름"""
    return _hidden({"datasource": ds, "queryMode": "Metrics", "region": "default", "id": "", "namespace": namespace,
                    "metricName": metric, "dimensions": dims, "statistic": stat, "period": period, "matchExact": True,
                    "expression": "", "label": label, "metricQueryType": 0, "metricEditorMode": 0, "sqlExpression": ""}, hide)


def cw_expr(expression, label, period="3600", ds=CW_SEOUL, hide=False):
    """CloudWatch 식 (SEARCH · SUM 등, ds = CW_SEOUL · CW_USE1). 요금은 SEARCH 가 찾은 지표 수만큼
    SEARCH 가 아무것도 못 찾으면 SUM(SEARCH) 는 빈 결과(0행 표), FILL(SUM(SEARCH), 0) 은 오류(InternalError)이거나 계열이 사라진다
    hide(SQL 식의 재료)면 statistic 을 넣는다 — 식에는 쓰이지 않지만 서버가 없으면 거절한다(브라우저 패널은 기본값을 채운다)"""
    t = {"datasource": ds, "queryMode": "Metrics", "region": "default", "id": "", "namespace": "",
         "period": period, "matchExact": True, "expression": expression, "label": label,
         "metricQueryType": 0, "metricEditorMode": 1, "sqlExpression": ""}
    if hide:
        t["statistic"] = "Average"
    return _hidden(t, hide)


def sql(expression):
    """Grafana 서버 식(SQL, MySQL 문법) — 같은 패널 쿼리를 refId 로 읽는다(hide 한 재료 쿼리도 실행된다). 시계열은 time · __value__ ·
    라벨 열, Prometheus instant 표는 라벨 열 · __value__. 재료가 0행이면 집계가 NULL — COALESCE 로 채운다. 결과는 표 하나(열 이름 = AS)
    재료 쿼리의 refId 는 dashboard() 가 차례로 매긴다(A, B, …) — 식 안 이름은 sql_refs 로 맞춘다"""
    return {"datasource": EXPR, "type": "sql", "expression": expression}


def sql_refs(*targets):
    """쿼리 목록의 refId(A, B, …) — SQL 식 안에서 재료 표 이름으로 쓴다. dashboard() 와 같은 규칙"""
    return [_ref(i) for i in range(len(targets))]


def ref_at(i):
    """i 번째(0 부터) 쿼리의 refId — 다음에 붙일 쿼리를 가리킬 때(of_max 의 ref_id 등)"""
    return _ref(i)


# ---------- 글자 라벨 (PromQL) — 숫자를 문장으로: Canvas 칸 · 표 열 · 범례 ----------
def text_labels(value, nums, texts, by="", keep=(), pad=(), commas=(), dash=()):
    """값 식(value)에 글자 라벨을 붙인다. 값은 그대로
    nums  = [(이름, 식)]: 식의 값(정수)을 라벨 이름="값" 으로 옮긴다(count_values). 식은 by 묶음마다 값 하나
    pad · commas = nums 이름 중 두 자리로 채울 것(5 → 05) · 천 단위 쉼표를 넣을 것(1743 → 1,743, 정수만)
    dash = nums 이름 중 값 -1 을 '–' 로(식 끝에 'or on() vector(-1)' — 지표가 없어도 다른 글자는 나오게)
    texts = [(라벨, [재료 라벨…], [(정규식, 틀)…])]: 재료를 ';' 로 이은 글자에 정규식을 차례로 대 맞으면 라벨 = 틀.
            정규식은 전체 일치, 틀의 묶음은 ${1} 처럼 중괄호로(바로 뒤 한글이 이름으로 읽힌다). 뒤에 맞은 것이 이긴다 — 일반 → 특수 순서로
    재료 라벨(nums 이름 · 이은 글자)은 끝에 지운다 — keep 에 든 이름만 남긴다"""
    on, cv = f"on({by})", f" by ({by})" if by else ""
    e, tmp = f"({value})", [n for n, _ in nums]
    for name, expr in nums:
        e = f'{e} * {on} group_left({name}) count_values{cv} ("{name}", {expr})'
    for name in pad:
        e = f'label_replace({e}, "{name}", "0${{1}}", "{name}", "([0-9])")'
    for name in commas:  # 두 번 — 999,999,999 까지
        for _ in range(2):
            e = f'label_replace({e}, "{name}", "${{1}},${{2}}${{3}}", "{name}", "([0-9]+)([0-9]{{3}})(,.*)?")'
    for name in dash:
        e = f'label_replace({e}, "{name}", "–", "{name}", "-1")'
    for dst, srcs, rules in texts:
        j = f"{dst}_src"
        e = f'label_join({e}, "{j}", ";", {", ".join(chr(34) + s + chr(34) for s in srcs)})'
        for rx, tpl in rules:
            e = f'label_replace({e}, "{dst}", "{tpl}", "{j}", "{rx}")'
        tmp.append(j)
    for t in tmp:
        if t not in keep:
            e = f'label_replace({e}, "{t}", "", "", "")'  # 빈 값 = 라벨 지우기
    return e


def kst_hhmm(ts, dst, before=()):
    """epoch 초 식(ts, 값 하나) → 라벨 dst = '<before 라벨…> HH:MM'(한국 시각, 두 자리). text_labels 의 (nums, texts 한 개)"""
    k = len(before)
    head = "".join(f"${{{i + 1}}} " for i in range(k))
    h, m, pre = f"${{{k + 1}}}", f"${{{k + 2}}}", "(.*);" * k
    rules = [(f"{pre}(.*);(.*)", f"{head}{h}:{m}"), (f"{pre}(.);(.*)", f"{head}0{h}:{m}"),
             (f"{pre}(.*);(.)", f"{head}{h}:0{m}"), (f"{pre}(.);(.)", f"{head}0{h}:0{m}")]
    return [("hh", f"hour({ts} + 32400)"), ("mm", f"minute({ts} + 32400)")], (dst, [*before, "hh", "mm"], rules)


# ---------- 패널 ----------
def _panel(kind, title, desc, w, targets=None, unit=None, thresholds=None, mappings=None, overrides=None,
           no_value=None, decimals=None, minmax=None, links=None, time_from=None, custom=None, options=None,
           transformations=None, transparent=False, color=None, display_name=None):
    p = {"type": kind, "title": title, "description": desc, "_w": w}
    if transparent:
        p["transparent"] = True
    if targets is not None:
        p["targets"] = targets
    d = {}
    if display_name:
        d["displayName"] = display_name
    if unit:
        d["unit"] = unit
    if decimals is not None:
        d["decimals"] = decimals
    if minmax:  # (최소, 최대) — None 이면 자동
        d.update({k: v for k, v in zip(("min", "max"), minmax) if v is not None})
    if no_value is not None:
        d["noValue"] = no_value
    if thresholds:
        d["color"] = {"mode": "thresholds"}
        d["thresholds"] = thresholds
    if color:
        d["color"] = color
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
        p["hideTimeOverride"] = True  # 제목 옆 "Last 24 hours" 를 숨긴다 — 기간은 제목 · 설명에 적는다
    return p


def gray_empty(text):
    """값이 없을 때(null · NaN) 값 자리 글자 = text, 빈 상태 색(EMPTY_TEXT) — stat · bar gauge 는 값 없음 글자도 임계값 색(초록 등)으로
    칠한다. 시계열 · 표는 no_value 만으로 작은 회색 글자(패널 가운데)"""
    return {"type": "special", "options": {"match": "null+nan", "result": {"text": text, "color": EMPTY_TEXT, "index": 0}}}


def stat(title, desc, w, targets, unit=None, thresholds=NEUTRAL, calc="lastNotNull", no_value="0", name=True,
         orientation="auto", color_mode="value", decimals=0, overrides=None, time_from=None, mappings=None,
         transparent=False, text_size=None):
    """숫자. 값이 여럿이면 나란히(name=True 면 이름도). calc: lastNotNull · sum · mean. text_size = (이름 px, 값 px) — 없으면 자동"""
    options = {"reduceOptions": {"values": False, "calcs": [calc], "fields": ""}, "orientation": orientation,
               "textMode": "value_and_name" if name else "value", "colorMode": color_mode, "graphMode": "none",
               "justifyMode": "auto", "wideLayout": True, "showPercentChange": False}
    if text_size:
        options["text"] = {"titleSize": text_size[0], "valueSize": text_size[1]}
    return _panel("stat", title, desc, w, targets, unit, thresholds, mappings, overrides, no_value, decimals,
                  time_from=time_from, transparent=transparent, options=options)


STRIP_TEXT = (14, 18)  # strip 글자 — 이름 14px · 값 18px (LCD 이름보다 크지 않게)
STRIP_MAX_H = 2  # strip 은 한 줄 — 높이 2 이하


def strip(desc, w, targets, unit=None, thresholds=NEUTRAL, calc="lastNotNull", decimals=0, overrides=None,
          time_from=None, no_value="0", transparent=False, empty=None, mappings=None):
    """제목 없는 한 줄(카드 배경) — 위 패널에 덧붙이는 숫자(이름 · 값, 글자 크기 STRIP_TEXT).
    stack 으로 위 패널 바로 아래(높이 STRIP_MAX_H 이하)에 둔다. build.py 는 is_strip 이면 제목 없이도 받는다
    empty = 값이 없을 때 글자(회색, no_value 대신). mappings = 값 → 글자 · 색 (value_map 등)"""
    if empty:
        no_value, mappings = empty, [gray_empty(empty)] + (mappings or [])
    return stat("", desc, w, targets, unit, thresholds, calc, no_value, decimals=decimals, overrides=overrides,
                time_from=time_from, transparent=transparent, text_size=STRIP_TEXT, mappings=mappings)


def is_strip(p):
    """생성된 패널 JSON 이 strip 인가 — stat · 글자 크기 STRIP_TEXT · 높이 STRIP_MAX_H 이하"""
    return (p.get("type") == "stat" and (p.get("options") or {}).get("text") == {"titleSize": STRIP_TEXT[0], "valueSize": STRIP_TEXT[1]}
            and (p.get("gridPos") or {}).get("h", 99) <= STRIP_MAX_H)


# ---------- 요약 칸 (Stat) — 배경색 + 추이선, 이름 줄에 '최대 · 그 시각' ----------
TILE_TEXT = (11, 28)  # 이름 줄 11px(1600px 폭에서 이름 · 시각 · 지금 값이 한 줄) · 큰 값 28px
TILE_STEP = "15s"  # 요약 칸 간격 = 앱 수집 간격 — 추이선 · 큰 값(max)과 이름 줄의 최대 시각이 같은 점을 본다
RANGE_STEP = f"[$__range:{TILE_STEP}] @ end()"  # 대시보드 시간 범위 전체를 15초마다 — 범위 끝에 한 번 계산해 모든 점에 같은 값


def nan_free(expr):
    """NaN(요청 0 인 구간의 p95 등)을 뺀다 — 최대값 · 마지막 값이 NaN 이 되지 않게"""
    return f"(({expr}) >= 0)"


def named(expr, name):
    """라벨 name = 글자 그대로 — 요약 칸 이름 줄(범례 {{name}})"""
    return f'label_replace({expr}, "name", "{name}", "", "")'


def tile_target(expr, title, labeled=None, alive=None, idle="", idle_out=False):
    """요약 칸 쿼리 — expr 에 이름 줄 라벨 name(labeled = peak_label 등이 만든 식, 없으면 title 그대로)
    범위 안에 값이 하나도 없으면 값 NaN 한 계열 — 칸은 회색 '–'(stat_tile), 이름 줄은 title.
    alive(범위 끝에 한 번 계산하는 식, 예: 이벤트 앱 up)가 있는데 값이 없으면 이름 줄 = '<title> · <idle>'(요청 없음 · 수집 없음)
    idle_out = alive 가 없어도(범위에 이벤트가 없어도) 이름 줄 '<title> · <idle>'
    labeled 가 비어도(라벨 식의 어느 조각이 빈 결과) 값과 이름 title 은 나온다 — 칸이 '–' 만 남지 않게"""
    x = nan_free(expr)
    seen = f"count_over_time({x}{RANGE_STEP})"
    blank = f'({named("vector(NaN)", title)} unless on() {seen})'
    if idle_out:
        blank = f'({named("vector(NaN)", f"{title} · {idle}")} unless on() {seen})'
    elif alive:
        blank = f'({named("vector(NaN)", f"{title} · {idle}")} unless on() {seen} and on() {alive}) or on() {blank}'
    value = f"{labeled} or on() {named(x, title)}" if labeled else named(x, title)
    return prom(f"{value} or on() {blank}", "{{name}}", interval=TILE_STEP)


NOW = "지\\u2060금\\u00a0"  # PromQL 글자 '지금 ' — 낱말 잇기(U+2060) · 줄바꿈 없는 공백(U+00A0)으로 '지금 <값>' 이 한 덩어리


def peak_label(expr, title, scale=1, suffix="", small=False, step=1, on=None):
    """요약 칸 이름 줄 — 라벨 name = '<title> · HH:MM · 지금 <마지막 값><suffix>'. HH:MM = 범위 안 최대에 처음 닿은 시각(한국),
    지금 = 범위 안 마지막 값(추이선의 끝). 최대가 0 이면 시각 없이 '<title> · 지금 0'. 최대 자체는 큰 값(stat_tile, max)
    scale = 표시 배율(초 → ms 1000, 비율 → % 100), step = 반올림 단위(0.1 = 소수 한 자리), small = 10 미만은 소수 둘째 자리까지
    on = 라벨을 붙일 식(없으면 expr) — 값만 이벤트 범위로 거를 때. in_event 처럼 @ end() 가 든 식은 expr 로 주지 않는다
    (@ end() 서브쿼리 안에 한 번 더 들어가면 Prometheus 가 빈 결과를 낸다).
    값은 범위 끝(@ end())에 한 번 계산 — 범위 쿼리의 모든 점에 같은 라벨이라 추이선과 이름 줄이 한 계열
    최대 시각은 서브쿼리 한 겹으로 — 값의 순위(log2 를 0.1% 단위로 반올림)와 시각을 숫자 하나로 묶어 max_over_time(큰 값이 이기고,
    같으면 이른 시각). '최대(@ end() 서브쿼리)와 같은 점'을 서브쿼리 안에서 고르면 범위가 15초의 배수가 아닐 때(이벤트 목록 링크의
    ms 단위 범위) 안쪽 최대가 다른 점에서 계산돼 빈 결과 → 이름 줄 · 값이 모두 사라진다"""
    x = nan_free(expr)
    m = f"max_over_time({x}{RANGE_STEP})"
    rank = f"(round(log2({x} > 0) * 1000) + 100000) * 1e10 + (2e9 - timestamp({x} > 0))"  # 1.2e15 미만 — float64 정수 그대로
    at = f"(2e9 - max_over_time(({rank}){RANGE_STEP}) % 1e10)"

    def shown(v):
        v = f"({v} * {scale})" if scale != 1 else v
        if small:
            return f"((round({v}) and on() ({v} >= 10)) or on() round({v}, 0.01))"
        return f"round({v}, {step})" if step != 1 else f"round({v})"

    return text_labels(on or x, [("pk", shown(m)), ("now", shown(f"last_over_time({x}{RANGE_STEP})")),
                                 ("hh", f"(hour({at} + 32400) or on() vector(0))"),  # 최대가 0 이면 시각 없음 — 0 으로 채운다
                                 ("mm", f"(minute({at} + 32400) or on() vector(0))")], [
        ("name", ["pk", "now", "hh", "mm"], [("(.*);(.*);(.*);(.*)", f"{title} · ${{3}}:${{4}} · {NOW}${{2}}{suffix}"),
                                             ("0;(.*);.*;.*", f"{title} · {NOW}${{1}}{suffix}")])],
        pad=("hh", "mm"), commas=("now",))


TILE_EMPTY = "–"  # 요약 칸 값 없음 — 큰 글자 대신 줄표, 배경 회색


def stat_tile(desc, w, targets, unit=None, thresholds=NEUTRAL, decimals=0, minmax=None, transformations=None, calc="max"):
    """요약 칸 (Stat) — 칸 전체 배경색(값 색, TILE_SHADE 로 진하게) · 이름 줄(라벨 name) · 큰 값 · 아래 추이선
    큰 값 = 시간 범위 안 최대(calc max — 끝난 이벤트도 마지막 0 이 아니라 최대, 색도 최대 기준). 이름 줄은 peak_label
    ('최대 시각 · 지금 값'). 쿼리는 tile_target — 값이 없으면 패널 바탕색(EMPTY_BG)에 '–'(이유는 이름 줄)
    점은 TILE_STEP 마다(maxDataPoints 를 크게 — 칸이 좁으면 Grafana 가 간격을 넓혀 최대를 놓친다)
    제목 없는 투명 패널 — 설명은 마우스를 올리면 (i). 이름 줄이 칸보다 길면 두 줄로 접힌다"""
    p = _panel("stat", "", desc, w, targets, unit, _shade(thresholds), decimals=decimals, minmax=minmax,
                  no_value=TILE_EMPTY, transparent=True, transformations=transformations,
                  mappings=[{"type": "special", "options": {"match": "null+nan",
                                                            "result": {"text": TILE_EMPTY, "color": EMPTY_BG, "index": 0}}}],
                  options={"reduceOptions": {"values": False, "calcs": [calc], "fields": ""}, "orientation": "auto",
                           "textMode": "value_and_name", "colorMode": "background_solid", "graphMode": "area",
                           "justifyMode": "auto", "wideLayout": True, "showPercentChange": False,
                           "text": {"titleSize": TILE_TEXT[0], "valueSize": TILE_TEXT[1]}})
    p["maxDataPoints"] = 5000  # 15초 × 5000 ≈ 20시간까지 TILE_STEP 그대로
    return p


def of_max(expr, ref_id="B", field=None, match="byName"):
    """요약 칸 큰 값을 '<값> / <최대>'로(예: Ready Pod 6 / 12) — expr(값 하나, 예: KEDA 최대 Pod)를 칸의 최대(max)와 단위 꼬리
    (suffix: / <최대>)로. 임계값 percentage 와 같이 쓰면 색 = 값 ÷ 최대. (쿼리, 변환) 을 돌려준다 — 쿼리는 칸의 ref_id 번째
    (instant 표: 라벨 max · unit 이 열이 된다, configFromData 는 열 이름으로 맞춘다)이고 그림에서 빠진다
    field = 이 값에만(막대 여러 개 중 한 줄, match = byName · byRegexp '/…/') — 없으면 모든 값"""
    q = prom(text_labels(expr, [("max", expr)], [("unit", ["max"], [("(.*)", "suffix: / ${1}")])], keep=("max",)),
             instant=True, table=True)
    opts = {"configRefId": ref_id, "mappings": [
        {"fieldName": "max", "handlerKey": "max", "reducerId": "lastNotNull"},
        {"fieldName": "unit", "handlerKey": "unit", "reducerId": "lastNotNull"}]}
    if field:
        opts["applyTo"] = {"id": match, "options": field}
    return q, {"id": "configFromData", "options": opts}


IDLE_LEVEL = -1  # level_color 단계 — 범위에 고른 이벤트가 없어 판정하지 않는다(칸 값은 0) → 빈 칸 바탕(EMPTY_BG)


def level_color(level, ref_id, field=None, match="byName", idle=False):
    """요약 칸 배경색을 값이 아니라 단계(level — LEVELS 의 0 · 2 · 3, PromQL 값 하나)로 — 지금 값과 기준이 여러 개인 칸(실제 입장 ·
    Ready Pod 등). (쿼리, 변환) 을 돌려준다 — 쿼리는 칸의 ref_id 번째(instant 표: 라벨 color = TILE_SHADE 색), configFromData 가
    필드 색을 고정색으로 바꾼다(임계값은 쓰이지 않는다). 값이 없으면(빈 칸) 매핑의 회색이 이긴다. field · match = of_max 와 같다
    idle = 단계 IDLE_LEVEL 도 받는다(칸 값이 0 인데 초록 · 빨강으로 보이면 안 될 때)"""
    rules = [(str(v), TILE_SHADE.get(c, c)) for v, _, c in LEVELS] + ([(str(IDLE_LEVEL), EMPTY_BG)] if idle else [])
    q = prom(text_labels("vector(1)", [("lv", level)], [("color", ["lv"], rules)]), instant=True, table=True)
    opts = {"configRefId": ref_id, "mappings": [{"fieldName": "color", "handlerKey": "color", "reducerId": "lastNotNull"}]}
    if field:
        opts["applyTo"] = {"id": match, "options": field}
    return q, {"id": "configFromData", "options": opts}


def bar_lcd(title, desc, w, targets, unit="percentunit", thresholds=USAGE, minmax=(0, 1), decimals=0,
            name_placement="auto", vertical=False, no_value="0", links=None, overrides=None, display_name=None, calc="lastNotNull",
            transformations=None):
    """막대 게이지 (Retro LCD) — 비율을 주의 · 위험 칸으로. name_placement top = 이름을 막대 위에,
    vertical = 세로 막대(값 위 · 이름 아래). 값이 없을 때 글자만 보이려면 lcd_placeholder
    막대가 하나면 Grafana 가 이름을 숨긴다 — 하나여도 보이려면 display_name(예: "${__field.labels.short}")
    calc = 계열 하나를 값 하나로(lastNotNull · max — CloudWatch 처럼 범위 계열이면 max 가 범위 최대)"""
    return _panel("bargauge", title, desc, w, targets, unit, thresholds, overrides=overrides, no_value=no_value,
                  decimals=decimals, minmax=minmax, links=links, display_name=display_name, transformations=transformations,
                  options={"displayMode": "lcd", "orientation": "vertical" if vertical else "horizontal",
                           "showUnfilled": True, "valueMode": "color", "namePlacement": name_placement,
                           "sizing": "auto", "minVizHeight": 16, "minVizWidth": 8, "maxVizHeight": 300,
                           "reduceOptions": {"values": False, "calcs": [calc], "fields": ""}})


def lcd_placeholder(label, text):
    """LCD 막대에 값이 없을 때 칸 없이 글자만 — 쿼리 끝에 붙이는 'or on() 빈 계열'(라벨 label = text, 값 NaN)과
    그 계열의 덮어쓰기(칸 색 투명 · 값 자리에 text 회색 · 이름 비움)를 돌려준다. Grafana 기본 '값 없음'은 회색 칸을 그린다
    글자는 값 자리(세로 막대면 위 가운데) — 세로 막대는 값 위 · 이름 아래라 상자 한가운데에는 둘 수 없다"""
    return (f' or on() label_replace(vector(NaN), "{label}", "{text}", "", "")',
            by_name(text, ("displayName", " "), ("color", {"mode": "thresholds"}), ("thresholds", steps(TRANSPARENT)),
                    ("mappings", [{"type": "special", "options": {"match": "null+nan",
                                                                   "result": {"text": text, "color": EMPTY_TEXT, "index": 0}}}])))


def bar_buckets(title, desc, w, targets, colors, unit="none", empty="0"):
    """구간별 개수를 세로 막대로 (Bar chart) — instant 쿼리마다 구간 하나(범례 = 구간 이름), colors = {구간 이름: 색}
    쿼리마다 한 줄(reduce) → x 축 = 구간 이름, 막대 위 값(14px), y 축 없음. 쿼리가 모두 비면 empty 글자(패널 가운데 작은 회색)
    — Bar gauge 는 값이 없어도 빈 막대 하나를 그려 아래에 선 · 작은 글자가 붙는다"""
    return _panel("barchart", title, desc, w, targets, unit, no_value=empty, decimals=0, minmax=(0, None),
                  custom={"axisPlacement": "auto", "fillOpacity": 80, "gradientMode": "none", "lineWidth": 0},
                  overrides=[by_name("Field", ("mappings", value_map(*[(n, n, c) for n, c in colors.items()]))),
                             by_name("Last *", ("custom.axisPlacement", "hidden"))],
                  transformations=[{"id": "reduce", "options": {"mode": "seriesToRows", "reducers": ["lastNotNull"],
                                                                "includeTimeField": False}}],
                  options={"orientation": "vertical", "xField": "Field", "colorByField": "Field", "showValue": "always",
                           "stacking": "none", "groupWidth": 0.7, "barWidth": 0.6, "barRadius": 0, "fullHighlight": False,
                           "xTickLabelRotation": 0, "xTickLabelSpacing": 0, "text": {"valueSize": 14},
                           "legend": {"showLegend": False, "displayMode": "list", "placement": "bottom", "calcs": []},
                           "tooltip": {"mode": "single", "sort": "none"}})


HEAT_ORANGE = ("Oranges", "dark-orange")  # (색 구성, 채움) — F1 그래프 상세
HEAT_BLUE = ("Blues", "dark-blue")  # F2 이벤트 인프라 시안


def heatmap(title, desc, w, targets, unit="s", scheme=HEAT_ORANGE):
    """히스토그램 버킷 히트맵 — 쿼리는 prom(..., heatmap=True)(범례 {{le}}), 칸 색이 진할수록 요청이 많다. y 축 = 버킷 상한(unit)
    값이 없을 때 글자는 Grafana 기본('No data', 화면 언어를 따른다) — heatmap 은 No value 옵션이 없어 저장해도 지워진다"""
    return _panel("heatmap", title, desc, w, targets, options={
        "calculate": False, "cellGap": 1, "cellValues": {"unit": "short", "decimals": 0},
        "color": {"mode": "scheme", "scheme": scheme[0], "fill": scheme[1], "scale": "exponential", "exponent": 0.5,
                  "steps": 64, "reverse": False},
        "exemplars": {"color": "rgba(255,0,255,0.7)"}, "filterValues": {"le": 1e-9},
        "legend": {"show": True}, "rowsFrame": {"layout": "auto"}, "selectionMode": "x", "showValue": "never",
        "tooltip": {"mode": "single", "yHistogram": False, "showColorScale": False},
        "yAxis": {"axisPlacement": "left", "reverse": False, "unit": unit}})


def table(title, desc, w, targets, rename, order, overrides=None, sort=None, exclude=("Time",), no_value=None,
          before=None, time_from=None, widths=None, links=None, cell_height="sm", align="auto"):
    """Prometheus instant 표(format table) 여러 개를 라벨로 합친다. rename = {원래 열: 새 이름}, order = 새 이름 순서
    before = 정리(organize) 앞 변환 — 없으면 merge(라벨로 합치기). widths = {새 이름: px} — 나머지 열은 남은 폭을 똑같이 나눈다
    (최소 80px). Grafana 표는 % 폭이 없다 — 패널 폭을 고르게 채우려면 widths 없이
    organize 는 순서를 이름 바꾸기 전에 정한다 — indexByName 은 원래 열 이름으로
    links = 칸을 누르면 가는 링크(모든 열, 글자마다 밑줄) — 한 열만이면 column_link. ${__data.fields.<원래 열 이름>} 으로 그 줄의
    값. 링크에만 쓰는 열은 hidden_column. cell_height = 줄 높이 sm · md · lg(화면 소 · 중 · 대), align = 칸 · 머리 줄 정렬
    (left 면 둘 다 왼쪽)"""
    excl = {k: True for k in exclude}
    original = {new: old for old, new in rename.items()}
    widths = [by_name(n, ("custom.width", px)) for n, px in (widths or {}).items()]
    return _panel("table", title, desc, w, targets, overrides=widths + (overrides or []), no_value=no_value, links=links,
                  time_from=time_from, custom={"align": align, "cellOptions": {"type": "auto"}, "inspect": False, "minWidth": 80},
                  options={"showHeader": True, "cellHeight": cell_height,
                           "sortBy": [{"displayName": k, "desc": v} for k, v in (sort or [])],
                           "footer": {"show": False, "reducer": ["sum"], "countRows": False, "fields": ""}},
                  transformations=(before or [{"id": "merge", "options": {}}])
                  + [{"id": "organize", "options": {"excludeByName": excl, "renameByName": rename,
                                                    "indexByName": {original.get(k, k): i for i, k in enumerate(order)}}}])


def hidden_column(name):
    """표에서 열을 숨긴다 — 값은 남아 링크(${__data.fields.<name>})에서 쓸 수 있다(organize 로 빼면 링크에서도 사라진다)
    표의 '숨기기'는 custom.hideFrom.viz(참 · 거짓) 하나 — 시계열처럼 custom.hideFrom 객체로 주면 표가 무시한다"""
    return by_name(name, ("custom.hideFrom.viz", True))


# ---------- 표 칸 모양 (Grafana 기본 칸만) ----------
def markdown_cell(name):
    """글자 칸을 Markdown 으로 — **굵게** 등. 칸 글자는 PromQL 글자 라벨(text_labels)로 만든다"""
    return by_name(name, ("custom.cellOptions", {"type": "markdown"}))


def pill_cell(name, colors):
    """배지(Pill) 칸 — 글자 값 → 색 {글자: 색}. Grafana Pill 칸은 링크를 걸지 못한다(배지를 눌러도 이동 없음)"""
    return by_name(name, ("custom.cellOptions", {"type": "pill"}),
                   ("mappings", [{"type": "value", "options": {t: {"color": c, "index": i} for i, (t, c) in enumerate(colors.items())}}]))


def number_cell(name, unit=None, thresholds=None, empty="–"):
    """숫자 칸(막대 없이) — thresholds 가 있으면 글자 색(color-text), 없으면 보통 글자. 값이 없으면 empty(회색은 글자 색 칸만)
    글자 색 칸은 고른 줄(row_highlight)에서도 그 색 그대로 — 다른 칸은 줄 배경에 맞춰 밝아진다
    empty=None = 값 매핑을 두지 않는다 — text_map 으로 만든 매핑을 덮어쓰지 않게(덮어쓰기의 mappings 는 통째로 바뀐다)"""
    props = []
    if thresholds:
        props += [("custom.cellOptions", {"type": "color-text"}), ("color", {"mode": "thresholds"}), ("thresholds", thresholds)]
    if empty is not None:
        props.append(("mappings", [gray_empty(empty)]))
    if unit:
        props.append(("unit", unit))
    return by_name(name, *props)


LEVEL_MARKS = (("!", RED), ("~", YELLOW), ("=", GREEN))  # 글자 앞 표시 → 칸 색(위험 · 주의 · 정상) — SQL 식이 붙이고 표가 지운다


def marked_cell(name, text=False):
    """글자 칸 배경 = 글자 맨 앞 표시(LEVEL_MARKS: '!' 위험 · '~' 주의 · '=' 정상)의 색, 표시는 지우고 나머지 글자만
    — 줄마다 단위 · 기준이 다른 표(계층별 오류 · 지연)에서 SQL 식이 판정해 붙인다. 표시가 없으면 배경 없음
    text = 배경 대신 글자 색 — SQL 이 만든 글자 막대('▮▮▮▯▯ 30%')에. 표 게이지 칸은 값이 없어도 빈 막대를 그려 '–' 만 둘 수 없다"""
    shade = {c: c if text else TILE_SHADE[c] for _, c in LEVEL_MARKS}  # 칸 배경은 흰 글자 칸 배경(TILE_SHADE)과 같다
    cell = {"type": "color-text"} if text else {"type": "color-background", "mode": "basic"}
    return by_name(name, ("custom.cellOptions", cell), ("color", {"mode": "fixed", "fixedColor": TEXT if text else TRANSPARENT}),
                   ("mappings", regex_map(*[(f"^\\{m}(.*)$", "$1", shade[c]) for m, c in LEVEL_MARKS])))


def column_link(name, title, url):
    """이 열의 칸만 링크(글자에 밑줄) — 표 links 는 모든 열에 걸린다. url 은 ${__data.fields.<원래 열 이름>} 으로 그 줄의 값"""
    return by_name(name, ("links", [data_link(title, url)]))
# 열 설명(description)은 표 머리 줄에 나오지 않는다(13.2.3 — 마우스를 올리면 열 이름만) — 열 뜻은 패널 설명에 적는다


def row_highlight(name, color):
    """값이 1 인 줄 전체 배경 = color (숨긴 열 name 의 색을 줄에 — color-background applyToRow). 다른 줄(빈 값)은 그대로"""
    return by_name(name, ("custom.cellOptions", {"type": "color-background", "mode": "basic", "applyToRow": True}),
                   ("color", {"mode": "fixed", "fixedColor": TRANSPARENT}),
                   ("mappings", [{"type": "value", "options": {"1": {"color": color, "index": 0}}},
                                 {"type": "special", "options": {"match": "null+nan", "result": {"color": TRANSPARENT, "index": 1}}}]),
                   ("custom.hideFrom.viz", True))


def text_map(name, mappings_ref, value_field, text_field):
    """숫자 열 name 의 값마다 다른 글자(예: Pod 칸 '6 / 12') — 쿼리 mappings_ref(그림에서 빠진다)의 줄마다 value_field → text_field
    값 매핑을 만든다(configFromData, 모든 값). 표 merge · join 앞에 둔다"""
    return {"id": "configFromData", "options": {"configRefId": mappings_ref, "applyTo": {"id": "byName", "options": name}, "mappings": [
        {"fieldName": value_field, "handlerKey": "mappings.value", "reducerId": "allValues"},
        {"fieldName": text_field, "handlerKey": "mappings.text", "reducerId": "allValues"}]}}


def series_matrix(row_label, column_label, reducer="sum"):
    """시계열 여러 개 → 행 = row_label 값 · 열 = column_label 값 표 (CloudWatch: 차원 라벨 · Series = 쿼리 label)
    시계열마다 reducer 로 한 값 → 같은 (행, 열) 은 더한다. 첫 열 이름은 '<row_label>\\<column_label>'"""
    name = {"sum": "Total", "lastNotNull": "Last *", "mean": "Mean"}[reducer]
    return [{"id": "reduce", "options": {"mode": "seriesToRows", "reducers": [reducer], "labelsToFields": True,
                                         "includeTimeField": False}},
            {"id": "groupBy", "options": {"fields": {
                row_label: {"operation": "groupby", "aggregations": []},
                column_label: {"operation": "groupby", "aggregations": []},
                name: {"operation": "aggregate", "aggregations": ["sum"]}}}},
            {"id": "groupingToMatrix", "options": {"rowField": row_label, "columnField": column_label,
                                                   "valueField": f"{name} (sum)", "emptyValue": "null"}}]


def divide(field, by, alias):
    """열 field ÷ by 를 새 열 alias 로 (예: ms → 초. 원래 열은 organize 에서 뺀다)"""
    return {"id": "calculateField", "options": {"mode": "binary", "alias": alias, "replaceFields": False, "binary": {
        "left": {"matcher": {"id": "byName", "options": field}}, "operator": "/", "right": {"fixed": str(by)}}}}


def timeseries(title, desc, w, targets, unit=None, bars=False, stack=False, thresholds=None, threshold_lines=False,
               minmax=None, links=None, overrides=None, decimals=None, no_value=None, step=False, by_value=False, soft_max=None,
               transformations=None, count=False, toggles=()):
    """by_value = 선 색을 값에 따라 thresholds 구간 색으로(같은 선이 1초 파랑 → 3초 노랑 …). 그때 계열 색 덮어쓰기는 쓰지 않는다
    toggles = 처음엔 숨길 기준선 이름들(쿼리 범례와 같게) — 범례에만 흐리게, 범례를 누르면 점선으로 그린다(새로 고치면 다시
    숨는다 — 누르면 보인다는 안내는 패널 설명에). 숨긴 선은 축 범위에 들지 않는다 — Pod 수에 따라 바뀌는 처리 가능 최대처럼 값이 커서 다른 선을
    바닥에 붙이는 선(고정 숫자 기준은 thresholds 점선). Ctrl+누르기는 쓰지 않는다 — Grafana 가 다른 선을 모두 숨긴다
    축은 자동 — 기준 임계선(threshold_lines)까지 늘리지 않는다(soft_max 가 기준 이상이면 오류, below_thresholds). 값이 작으면 선이
    바닥에 붙어 안 보이므로 기준값은 패널 제목 · 범례 글자로 남기고, 점선은 값이 기준에 가까워지면 보인다.
    soft_max 기본값 = ZERO_FLOOR[unit](값이 모두 0 일 때 축 끝), 횟수 축은 1
    Pod 별 계열(범례 {{p}} — short_pod)은 범례에서 숨기고 툴팁에만 — 범례에는 기준선 · 합계 같은 계열만. 모두 Pod 별이면 범례 없음
    no_value 글자는 계열이 하나도 없을 때만 — CloudWatch 처럼 빈 계열(0행)을 돌려주면 빈 축이 그려진다 → drop_empty_series
    count = 횟수 축(count_axis — 재시작 · 오류 수 등). 그림 높이가 150px 이하면 Grafana 가 y 눈금을 15px 마다(보통 30px) 찍어
    글자가 붙는다 — 작은 패널은 높이를 늘린다"""
    if count:
        decimals, minmax, soft_max = count_axis(decimals, minmax, soft_max)
    elif soft_max is None and not fixed_max(minmax):
        soft_max = ZERO_FLOOR.get(unit)  # 값이 모두 0 이면 0~100 대신 0~바닥
    below_thresholds(soft_max, thresholds if threshold_lines else None)
    pods = [_ref(i) for i, t in enumerate(targets) if t.get("legendFormat") == "{{p}}"]
    overrides = [{"matcher": {"id": "byFrameRefID", "options": r}, "properties": [
        {"id": "custom.hideFrom", "value": {"viz": False, "legend": True, "tooltip": False}}]} for r in pods] + (overrides or [])
    if toggles:  # 범례 숨김 규칙은 패널에 하나 — 맨 끝(Grafana 가 범례를 누를 때 쓰는 자리)
        names = list(toggles)
        overrides += [ref_line(n) for n in names] + [_hidden_by_default(names)]
    custom = {"drawStyle": "bars" if bars else "line", "lineWidth": 1, "fillOpacity": 80 if bars else 10,
              "lineInterpolation": "stepAfter" if step else "linear", "showPoints": "never", "spanNulls": False,
              "stacking": {"mode": "normal" if stack else "none", "group": "A"},
              "thresholdsStyle": {"mode": "dashed" if threshold_lines else "off"}, "axisSoftMin": 0}
    if by_value:
        custom["gradientMode"] = "scheme"
    if soft_max is not None:
        custom["axisSoftMax"] = soft_max
    color = {"mode": "palette-classic"} if thresholds and not by_value else None  # 임계값은 점선만 — 계열 색은 그대로
    return _panel("timeseries", title, desc, w, targets, unit, thresholds, overrides=overrides, no_value=no_value,
                  decimals=decimals, minmax=minmax, links=links, custom=custom, color=color, transformations=transformations,
                  options={"legend": {"showLegend": len(pods) < len(targets), "displayMode": "list", "placement": "bottom",
                                      "calcs": []},
                           "tooltip": {"mode": "multi", "sort": "desc"}})


def drop_empty_series():
    """시계열 변환 — 계열에 점이 하나도 없으면 계열을 없애 no_value 글자가 나오게 (CloudWatch 는 점이 없어도 빈 계열(0행)을 돌려준다)
    계열을 시간으로 합치고(outer join — 같은 주기 · 같은 시각 정렬일 때만, 예: CloudWatch 60 · Prometheus interval 1m),
    줄마다 0 인 열로 나눈다(partitionByValues) — 행이 0 이면 프레임도 0 개.
    partitionByValues 는 표시 이름에 라벨을 붙인다 — 라벨이 여럿이면 'ALB 5xx/분 {LoadBalancer=…}', 식(SEARCH 합 등)처럼
    Series 하나면 '대상 p99 대상 p99' → 붙은 부분을 지운다(renameByRegex).
    덮어쓰기(by_name · series)는 원래 계열 이름 그대로 맞는다"""
    return [{"id": "joinByField", "options": {"byField": "Time", "mode": "outer"}},
            {"id": "calculateField", "options": {"mode": "binary", "alias": "rows", "replaceFields": False,
                                                 "binary": {"left": {"fixed": "0"}, "operator": "*", "right": {"fixed": "0"}}}},
            {"id": "partitionByValues", "options": {"fields": ["rows"], "keepFields": False, "naming": {"asLabels": False}}},
            {"id": "renameByRegex", "options": {"regex": "/^(.+?) (?:\\{.*\\}|\\1)$/", "renamePattern": "$1"}}]


CW_LAG = 180  # 초 — CloudWatch 1분 지표가 늦게 들어오는 최대(1~3분). 범위 끝 이만큼은 '없음' 0 선을 긋지 않는다
TO_S = "${__to:date:seconds}"  # 범위 끝(epoch 초) — SQL 식 안에 쓰면 브라우저가 바꿔 넣는다(쿼리를 늘리지 않는다, vector(time()) 과 같은 값 — 2026-11-05 확인)


def cw_done(t, end=TO_S, period=60):
    """SQL 조건 — CloudWatch 1분 점 t(그 분 시작)의 분이 범위 끝(end, 초)까지 끝났다(점 시각 + 60초 ≤ 범위 끝). 범위 끝이 분 중간(13:20:10)이면
    그 분(13:20) 점은 범위 끝 뒤 요청까지 담아 쓰지 않는다(2026-11-05 — 이벤트 인프라 칸 · 자원 한계 · 이력 · 계층별 표, 장애 대응 칸 · 그래프)"""
    return f"UNIX_TIMESTAMP({t}) + {period} <= {end}"


def cw_zero_line(columns, zero, empty_of, grid, bucket=60, done=False):
    """CloudWatch 계열 + '없음' 0 선(SQL 식) — CloudWatch 는 횟수가 0 인 칸에 점을 주지 않아 0 인데 선이 없다.
    grid(Prometheus 식 — 값이 있는 처음 ~ 끝 칸 사이에만 0 을 긋는다: 이벤트 대시보드는 present(), 플랫폼은 vector(1)) 안에서 empty_of
    계열이 모두 점이 없는 칸에 zero 이름의 0. 처음 ~ 끝으로 보는 것은 범위가 길면 Prometheus 간격이 칸보다 커져 점이 듬성듬성해서.
    범위 끝은 아직 안 들어왔을 수 있어 칸이 끝나고 CW_LAG − 1분 지난 칸만(1분 칸이면 범위 끝 3분을 뺀다).
    columns = [(이름, 숨긴 CloudWatch 쿼리)] — 열마다 계열 하나(지표 하나 · SUM(SEARCH) 등). 재료를 숨기는 것은 SQL 식과 같이 보내면 보이는
    CloudWatch 계열이 long 형식(time · __value__)으로 와 이름 · 덮어쓰기가 깨져서 — SQL 이 Time · 이름 열 표 하나로 낸다(empty_of 밖의
    열은 다른 열의 분에 NULL 이 생기니 series(span=True) 로 이어 그린다 — 따로 그리던 때와 같은 모양).
    FILL(SUM(SEARCH), 0) 은 SEARCH 가 못 찾으면 0 을 채우지 못해(cw_expr) 쓰지 않는다. 지표 수(요금)는 columns 그대로. 돌려준 쿼리 목록을 패널 쿼리로
    done = 범위 끝까지 끝난 분만 그린다(cw_done — 장애 대응)"""
    assert all(q.get("hide") for _, q in columns), "CloudWatch 재료는 hide=True"
    none = -1  # grid 가 0행이면 SQL 표가 없다 — 이 값으로 채워 거른다
    targets = [q for _, q in columns] + [prom(f"({grid}) or on() vector({none})", interval=f"{bucket // 60}m", hide=True),
                                         prom("vector(time())", instant=True, table=True, hide=True)]  # 범위 끝 시각
    *cols, g, end = sql_refs(*targets)
    live = f"__value__ <> {none}"

    def per(ref, value="", where="__value__ IS NOT NULL"):
        return f"SELECT FLOOR(UNIX_TIMESTAMP(time) / {bucket}) AS m{value} FROM {ref} WHERE {where}"

    slots = " UNION ALL ".join([per(g, ", time AS t", live)] + [per(r, ", time AS t") for r in cols])
    names = [n for n, _ in columns]
    empty = " AND ".join(f"c{names.index(n)}.v IS NULL" for n in empty_of)
    q = (f"SELECT x.t AS Time, {', '.join(f'c{i}.v AS `{n}`' for i, n in enumerate(names))}, CASE WHEN x.m BETWEEN "
         f"(SELECT MIN(m) FROM ({per(g, where=live)}) lo) AND (SELECT MAX(m) FROM ({per(g, where=live)}) hi) AND {empty} "
         f"AND x.m * {bucket} <= (SELECT MAX(__value__) FROM {end}) - {CW_LAG + bucket - 60} THEN 0 END AS `{zero}` "
         f"FROM (SELECT m, MIN(t) AS t FROM ({slots}) u GROUP BY m) x "
         + " ".join(f"LEFT JOIN ({per(r, ', SUM(__value__) AS v')} GROUP BY m) c{i} ON c{i}.m = x.m" for i, r in enumerate(cols))
         + (f" WHERE (x.m + 1) * {bucket} <= (SELECT MAX(__value__) FROM {end})" if done else "") + " ORDER BY Time")
    return targets + [sql(q)]


def timeline(title, desc, w, targets, mappings, show_value="never", overrides=None, no_value=None):
    """상태 띠 — 값(숫자)을 mappings 로 글자 · 색(매핑 밖은 회색). show_value auto = 띠 안에 글자(자리가 있을 때)
    색은 고정 — 임계값 색이면 상태 띠가 값을 임계값 구간 글자(-∞+)로 바꿔 매핑을 건너뛴다. 줄마다 다른 매핑은 overrides(by_name)
    no_value = 빈 상태 글자 — 상태 띠는 빈 프레임(필드 없음)이 있으면 'Data does not have a time field' 를 내고 프레임이 하나도 없을
    때만 no_value 를 쓴다 → drop_empty_series 로 빈 프레임을 없앤다(Prometheus 도 결과가 없으면 빈 프레임을 돌려준다)"""
    return _panel("state-timeline", title, desc, w, targets, color={"mode": "fixed", "fixedColor": GRAY}, mappings=mappings,
                  overrides=overrides, no_value=no_value, transformations=drop_empty_series() if no_value else None,
                  custom={"lineWidth": 0, "fillOpacity": 80},
                  options={"mergeValues": True, "showValue": show_value, "alignValue": "left", "rowHeight": 0.85,
                           "legend": {"showLegend": False, "displayMode": "list", "placement": "bottom"},
                           "tooltip": {"mode": "single", "sort": "none"}})


def combined_map(first, second, color):
    """두 상태를 값 하나(첫째 × 10 + 둘째)로 합친 띠의 매핑. first · second = ((이름, 값), …), color(이름1, 이름2) → 색"""
    return value_map(*[(a * 10 + b, f"{s} · {t}", color(s, t)) for s, a in first for t, b in second])


def _canvas_text(name, top, height, size, text, color, valign="middle"):
    return {"type": "text", "name": name,
            "config": {"text": text, "color": {"fixed": color}, "size": size, "align": "left", "valign": valign},
            "constraint": {"horizontal": "leftright", "vertical": "top"},
            "placement": {"left": 12, "right": 8, "top": top, "height": height, "rotation": 0},
            "background": {"color": {"fixed": TRANSPARENT}}, "border": {"color": {"fixed": TRANSPARENT}}}


def _shade(thresholds):
    return {"mode": thresholds["mode"], "steps": [{**s, "color": TILE_SHADE.get(s["color"], s["color"])} for s in thresholds["steps"]]}


def tile(title, desc, w, target, value="Value", sub="", sub_field=None, thresholds=NEUTRAL, mappings=None, unit=None,
         decimals=0, no_value="0", time_from=None):
    """요약 칸 (Canvas) — 칸 이름 · 큰 값 · 보조 문구를 왼쪽 정렬로, 배경 = 값 필드 Value 의 색(TILE_SHADE 로 진하게)
    value = 큰 값 필드(숫자 Value 또는 글자 라벨), sub = 고정 문구 또는 sub_field = 글자 라벨. 값은 마지막 값(lastNotNull)
    제목 없는 투명 패널 — 칸 이름은 Canvas 글자, 설명은 마우스를 올리면 (i). 높이 3(106px) 기준 배치:
    칸 이름 13px · 큰 값 36px(굵기를 못 쓰니 크기로) · 보조 문구 11px 를 큰 값 바로 아래에 — 보조 문구가 두 줄이 돼도 칸 안"""
    white, dim = "#ffffff", "rgba(255, 255, 255, 0.85)"
    shade = _shade(thresholds)
    if mappings:
        mappings = [{**m, "options": {k: {**r, "color": TILE_SHADE.get(r.get("color"), r.get("color"))}
                                      for k, r in m["options"].items()}} for m in mappings]
    big = {"mode": "field", "field": value, "fixed": no_value}
    small = {"mode": "field", "field": sub_field, "fixed": ""} if sub_field else {"mode": "fixed", "fixed": sub}
    root = {"type": "frame", "name": "칸", "elements": [
        _canvas_text("칸 이름", 8, 18, 13, {"mode": "fixed", "fixed": title}, white),
        _canvas_text("큰 값", 25, 54, 36, big, white),
        _canvas_text("보조 문구", 74, 32, 11, small, dim, valign="top")],
        "background": {"color": {"field": "Value", "fixed": shade["steps"][0]["color"]}},
        "border": {"color": {"fixed": TRANSPARENT}, "radius": 4}}
    return _panel("canvas", "", desc, w, [target], unit, shade, mappings, no_value=no_value, decimals=decimals,
                  time_from=time_from, transparent=True,
                  options={"inlineEditing": False, "panZoom": False, "zoomToContent": False, "showAdvancedTypes": False,
                           "tooltip": {"mode": "none", "disableForOneClick": False}, "root": root})


# ---------- 계층 단계 — F2 계층 상태 카드(htmlgraphics/status_cards) · 이력 · 자원 지도가 같은 단계 ----------
LEVELS = ((0, "정상", GREEN), (0.5, "기동 중", BLUE), (1, "진행 중", BLUE), (2, "주의", YELLOW), (3, "위험", RED))  # 클수록 나쁘다 — 가장 나쁜 값 = max
# 기동 중 = 판정에서 뺀 기동 중 Pod 가 있다(event_common.starting) — 파랑은 지금 시점만, 주의 · 위험은 최근 창의 최악


def worst(warn=(), danger=(), progress=(), starting=()):
    """조건들 → 가장 나쁜 단계(LEVELS: 0 정상 · 0.5 기동 중 · 1 진행 중 · 2 주의 · 3 위험), 라벨 없는 값 하나(PromQL)
    조건 = 비교로 걸러 값이 남으면 참인 식('max_over_time(x[…]) >= 0.02' 등) — 비거나 지표가 없으면 거짓"""
    parts = ["vector(0)"]
    for level, conds in ((0.5, starting), (1, progress), (2, warn), (3, danger)):
        for c in conds:  # 조건마다 라벨 c 를 달리해야 or 가 앞 조각을 지우지 않는다
            parts.append(f'(label_replace(vector({level}), "c", "{len(parts)}", "", "") and on() ({c}))')
    return f"max({' or '.join(parts)})"


# ---------- 계층 판정 칸 (Canvas) — 배지(원인 · 의심 · 정상) · 계층 이름 · 기준 항목 줄(이름 · 지금 값) ----------
VERDICTS = ((0, "정상", GREEN), (1, "의심", YELLOW), (2, "원인", RED))  # 기준을 넘은 항목 수 0 · 1 · 2 이상
NO_DATA, NUMBER_ONLY = -1, 9  # 판정 값 — 이벤트는 있는데 항목이 모두 비었다('수집 없음') · 판정하지 않는 숫자(항목 글자 색 = 회색)
NO_VERDICT = -2  # 판정 값 — 범위에 고른 이벤트가 없다('판정 없음', 회색)
ITEM_ROW = 22  # 항목 줄 간격 px


def _verdict_map(shade):
    """판정 값 → 글자 · 색. shade = 배지 배경(TILE_SHADE 진한 색) / 아니면 항목 글자 색(밝은 색)"""
    items = [(v, t, TILE_SHADE.get(c, c) if shade else c) for v, t, c in VERDICTS]
    return value_map(*items, (NO_DATA, "수집 없음", GRAY), (NUMBER_ONLY, "", EMPTY_TEXT), (NO_VERDICT, "판정 없음", GRAY)) + [
        {"type": "special", "options": {"match": "null+nan", "result": {"text": TILE_EMPTY, "color": GRAY, "index": len(items) + 3}}}]


def verdict_cell(title, desc, w, targets, items, level="lv"):
    """계층 판정 칸 (Canvas) — 왼쪽 위 배지(필드 level: VERDICTS 글자 · 진한 색, 이벤트 밖 '–') · 계층 이름(고정 글자) · 항목 줄마다
    이름(고정) · 지금 값(글자 필드 v1, v2 … — 오른쪽 정렬, 색 = 필드 m1, m2 … 의 판정 값: 넘은 항목은 칸 판정 색, 아니면 초록,
    판정하지 않는 숫자는 회색). 필드는 SQL 식 한 줄(AS 이름). 제목 없는 투명 패널 — 기준은 설명 (i)"""
    def text(name, place, constraint, size, value, color, align="left"):
        return {"type": "text", "name": name, "config": {"text": value, "color": color, "size": size, "align": align, "valign": "middle"},
                "constraint": {"horizontal": constraint, "vertical": "top"}, "placement": {**place, "rotation": 0},
                "background": {"color": {"fixed": TRANSPARENT}}, "border": {"color": {"fixed": TRANSPARENT}}}

    badge = {"type": "rectangle", "name": "배지",
             "config": {"text": {"mode": "field", "field": level, "fixed": TILE_EMPTY}, "color": {"fixed": "#ffffff"}, "size": 12,
                        "align": "center", "valign": "middle"},
             "constraint": {"horizontal": "left", "vertical": "top"},
             "placement": {"left": 10, "top": 9, "width": 58, "height": 22, "rotation": 0},  # 58 = '판정 없음' · '수집 없음' 한 줄
             "background": {"color": {"field": level, "fixed": GRAY}}, "border": {"color": {"fixed": TRANSPARENT}, "radius": 3}}
    elements = [badge, text("계층", {"left": 76, "right": 8, "top": 8, "height": 24}, "leftright", 14,
                            {"mode": "fixed", "fixed": title}, {"fixed": "#ffffff"})]
    for i, name in enumerate(items, 1):
        top = 40 + (i - 1) * ITEM_ROW
        elements += [text(f"항목 {i}", {"left": 10, "right": 96, "top": top, "height": 20}, "leftright", 12,
                          {"mode": "fixed", "fixed": name}, {"fixed": EMPTY_TEXT}),
                     text(f"값 {i}", {"right": 10, "width": 92, "top": top, "height": 20}, "right", 12,
                          {"mode": "field", "field": f"v{i}", "fixed": TILE_EMPTY}, {"field": f"m{i}", "fixed": GRAY}, align="right")]
    root = {"type": "frame", "name": "칸", "elements": elements, "background": {"color": {"fixed": EMPTY_BG}},
            "border": {"color": {"fixed": TRANSPARENT}, "radius": 4}}
    marks = "/^m[0-9]+$/"
    return _panel("canvas", "", desc, w, targets, no_value=TILE_EMPTY, decimals=0, transparent=True,
                  color={"mode": "fixed", "fixedColor": GRAY},
                  overrides=[by_name(level, ("mappings", _verdict_map(True))),
                             {"matcher": {"id": "byRegexp", "options": marks}, "properties": [{"id": "mappings", "value": _verdict_map(False)}]}],
                  options={"inlineEditing": False, "panZoom": False, "zoomToContent": False, "showAdvancedTypes": False,
                           "tooltip": {"mode": "none", "disableForOneClick": False}, "root": root})


def outline_tile(title, desc, w, targets, value="Value", big="top", sub="sub"):
    """테두리 칸 (Canvas) — 칸 이름(고정) · 큰 글자(글자 필드 big) · 부제(글자 필드 sub). 테두리 · 큰 글자 색 = 필드 value 의 판정 값
    (VERDICTS 밝은 색, 값이 없으면 회색). 배경은 패널 바탕색 — 요약 칸(배경색) 옆에서 '판정 결과'로 구별된다"""
    name_px, big_px, sub_px = TILE_TEXT[0], 24, TILE_TEXT[0]
    texts = [_canvas_text("칸 이름", 8, 18, name_px, {"mode": "fixed", "fixed": title}, EMPTY_TEXT),
             _canvas_text("큰 글자", 28, 40, big_px, {"mode": "field", "field": big, "fixed": TILE_EMPTY}, "#ffffff"),
             _canvas_text("부제", 72, 34, sub_px, {"mode": "field", "field": sub, "fixed": ""}, EMPTY_TEXT, valign="top")]
    texts[1]["config"]["color"] = {"field": value, "fixed": GRAY}
    root = {"type": "frame", "name": "칸", "elements": texts, "background": {"color": {"fixed": EMPTY_BG}},
            "border": {"color": {"field": value, "fixed": GRAY}, "width": 2, "radius": 4}}
    return _panel("canvas", "", desc, w, targets, mappings=_verdict_map(False), no_value=TILE_EMPTY, decimals=0, transparent=True,
                  color={"mode": "fixed", "fixedColor": GRAY},
                  options={"inlineEditing": False, "panZoom": False, "zoomToContent": False, "showAdvancedTypes": False,
                           "tooltip": {"mode": "none", "disableForOneClick": False}, "root": root})


# ---------- 패널 플러그인 (PLUGIN_PANELS — values.yaml 에서 버전 고정 설치) ----------
def polystat(title, desc, w, targets, steps_, mappings=None, unit="percentunit", decimals=0, operator="max", radius=54, columns=7,
             text_px=(13, 18), chars=8):
    """벌집 (grafana-polystat-panel) — 계열마다 육각형 하나(이름 = 범례), 값 = 범위 안 operator(max · lastNotNull 등)
    steps_ = [(이 값 이상, 색)…] 낮은 값부터 — 가장 낮은 칸보다 작은 값도 첫 칸 색(값 매핑 -1 → '기동' 등).
    색은 플러그인이 그대로 칠한다(Grafana 이름 색이 아니라 #hex). 글자 색은 육각형마다 자동(밝은 칸 검정 · 어두운 칸 흰색)
    크기는 고정 — radius = 육각형 반지름 px(가로 = √3 × radius), 한 줄 columns 개(넘치면 다음 줄), 글자 text_px = (이름, 값) px,
    이름이 chars 자를 넘으면 말줄임. 값과 단위 사이 공백('1 %')은 플러그인이 늘 넣는다(바꿀 옵션 없음)"""
    thresholds = [{"value": v, "state": 1 if i == len(steps_) - 1 else 0, "color": c} for i, (v, c) in enumerate(steps_)]
    p = _panel("grafana-polystat-panel", title, desc, w, targets, unit=unit, decimals=decimals, mappings=mappings, options={
        "autoSizeColumns": False, "autoSizeRows": True, "autoSizePolygons": False, "layoutNumColumns": columns, "layoutNumRows": 8,
        "layoutDisplayLimit": 100, "globalPolygonSize": str(radius), "globalPolygonBorderSize": 2,
        "globalPolygonBorderColor": "rgba(0, 0, 0, 0)", "globalTextFontFamily": "Inter", "globalAutoScaleFonts": False,
        "globalLabelFontSize": text_px[0], "globalValueFontSize": text_px[1], "globalCompositeValueFontSize": text_px[1],
        "globalTextFontAutoColorEnabled": True, "globalTextFontColor": "#000000", "ellipseEnabled": True, "ellipseCharacters": chars, "sortByDirection": 7, "sortByField": "name",  # 7 = 자연 정렬(오름차순)
        "globalTooltipsEnabled": True, "globalTooltipsFontFamily": "Inter", "globalTooltipsShowTimestampEnabled": False,
        "globalTooltipsShowValueEnabled": True, "globalShowTooltipColumnHeadersEnabled": True, "tooltipDisplayMode": "all",
        "tooltipDisplayTextTriggeredEmpty": "OK", "tooltipPrimarySortDirection": 2, "tooltipPrimarySortByField": "thresholdLevel",
        "tooltipSecondarySortDirection": 2, "tooltipSecondarySortByField": "value", "globalDisplayMode": "all",
        "globalDisplayTextTriggeredEmpty": "OK", "globalShowValueEnabled": True, "globalShowTimestampEnabled": False,
        "globalShowTimestampFormat": "YYYY-MM-DD HH:mm:ss", "globalShowTimestampFontSize": 12, "globalShowTimestampPosition": "below",
        "globalShowTimestampYOffset": 0, "globalShape": "hexagon_pointed_top", "globalGradientsEnabled": False,
        "globalFillColor": steps_[0][1], "globalUnitFormat": unit, "globalOperator": operator, "globalDecimals": decimals,
        "globalThresholdsConfig": thresholds, "globalClickthrough": "", "globalClickthroughSanitizedEnabled": True,
        "globalClickthroughNewTabEnabled": False, "globalClickthroughCustomTargetEnabled": False, "globalClickthroughCustomTarget": "",
        "globalRegexPattern": "", "overrideConfig": {"overrides": []}, "compositeGlobalAliasingEnabled": False,
        "compositeConfig": {"composites": [], "enabled": False, "animationSpeed": "1500"}})
    p["pluginVersion"] = PLUGIN_PANELS["grafana-polystat-panel"]
    return p


def html_graphics(title, desc, w, targets, files, code_data, transparent=False, **field):
    """HTML graphics (gapit-htmlgraphics-panel) — 패널 안 HTML · CSS · JS. files = {html · css · onInit · onRender: tetra/ 기준 파일 경로
    (경로 목록이면 차례로 잇는다 — onRender 앞에 event_range.js 등)} — 여기에는 {"$file": 경로} 만 두고 build.py 가 파일 글자를 넣는다
    (JS 금지어 검사도 build.py). CSS 맨 앞에 상태색 변수(palette_css, "$head")를 붙인다. code_data = JS 가 읽는 설정(JSON)
    JS 는 패널 데이터(data.series)만 쓴다 — 외부 스크립트 · 네트워크 · eval 없음, 데이터 글자는 textContent 로만
    onInitOnResize — 패널 크기가 바뀌면 onInit 을 다시 돌린다(그림을 패널 비율에 맞춰 다시 그린다)
    transparent = 제목 없는 투명 패널(계층 상태 카드 줄). field = _panel 의 필드 설정(overrides · transformations · thresholds 등) —
    플러그인이 useFieldConfig 라 JS 의 field.display(값) 가 Bar gauge 와 같은 글자 · 색을 낸다(자원 한계)"""
    p = _panel("gapit-htmlgraphics-panel", title, desc, w, targets, transparent=transparent, **field, options={
        "html": {"$file": files["html"]}, "css": {"$file": files["css"], "$head": palette_css()}, "onInit": {"$file": files["onInit"]},
        "onRender": {"$file": files["onRender"]}, "rootCSS": "", "codeData": json.dumps(code_data, ensure_ascii=False, sort_keys=True),
        "add100Percentage": True, "centerAlignContent": True, "overflow": "hidden", "useGrafanaScrollbar": False, "SVGBaseFix": True,
        "renderOnMount": True, "panelupdateOnMount": True, "dynamicData": False, "dynamicFieldDisplayValues": False,
        "dynamicProps": False, "dynamicHtmlGraphics": False, "onInitOnResize": True, "importedPanelOptions": "",
        "calcsMutation": "none", "reduceOptions": {"values": False, "calcs": ["lastNotNull"], "fields": ""}})
    p["pluginVersion"] = PLUGIN_PANELS["gapit-htmlgraphics-panel"]
    return p


def text_panel(desc, w, content, title=""):
    """글 (markdown) — 제목이 없으면 투명. 글 안의 $변수 는 바뀌어 보인다(링크 목록 등). 대시보드에 설명 글은 두지 않는다 — 설명은 패널 (i)"""
    return _panel("text", title, desc, w, transparent=not title, options={
        "mode": "markdown", "content": content, "code": {"language": "plaintext", "showLineNumbers": False, "showMiniMap": False}})


def alert_list(title, desc, w, datasource, label_filter=""):
    """지금 울리는 경보 — 데이터 소스가 관리하는 규칙(Prometheus)의 firing · pending"""
    return _panel("alertlist", title, desc, w, options={
        "viewMode": "list", "groupMode": "default", "groupBy": [], "maxItems": 20, "sortOrder": 3,  # 3 = 중요도 순
        "dashboardAlerts": False, "alertName": "", "alertInstanceLabelFilter": label_filter,
        "datasource": DATASOURCE_NAMES[datasource["uid"]], "showInactiveAlerts": False,
        "stateFilter": {"firing": True, "pending": True, "recovering": True, "noData": False, "normal": False, "error": True}})


def link(uid, title, query="", keep_time=True, tooltip=""):
    """대시보드 위 링크 — 지금 시간 범위를 그대로 넘긴다. query = 덧붙일 주소 인자(var-namespace=tenant-$tenant 등, $변수 가능)
    keep_time=False = 시간 범위는 query 의 from · to 로(숨은 변수가 계산한 ms 등)"""
    return {"title": title, "type": "link", "url": f"/d/{uid}" + (f"?{query}" if query else ""), "icon": "dashboard",
            "tooltip": tooltip, "targetBlank": False,
            "asDropdown": False, "includeVars": False, "keepTime": keep_time, "tags": []}


def data_link(title, url):
    """값을 누르면 가는 링크 (패널 fieldConfig.links)"""
    return {"title": title, "url": url, "targetBlank": False}


# ---------- 변수 ----------
def query_var(name, label, query, regex="", hide=False, description="", refresh=1):
    """Prometheus 쿼리 변수 (데이터 소스 uid 고정). query_result(...) 의 줄마다 regex 의 이름 묶음 (?<value>…) · (?<text>…)
    순서는 쿼리 결과 그대로(sort_desc 등으로 정한다 — 첫 값이 기본). hide = 위에 안 보인다
    refresh 1 = 대시보드를 열 때(과 고른 변수가 바뀔 때) 한 번, 2 = 시간 범위가 바뀔 때마다 — 13.2.3 은 자동 새로고침마다도 다시 읽는다(2026-11-05 확인)"""
    return {"type": "query", "name": name, "label": label, "description": description, "datasource": dict(PROM),
            "query": {"query": query, "refId": f"{name}-Variable-Query"}, "definition": query, "regex": regex,
            "sort": 0, "refresh": refresh, "hide": 2 if hide else 0, "multi": False, "includeAll": False,
            "current": {}, "options": [], "skipUrlSync": False}


def custom_var(name, label, items, description=""):
    """고정 목록 변수 — items = [(보이는 글자, 값)…], 첫 항목이 기본. 값에 쉼표를 쓰지 않는다"""
    options = [{"text": t, "value": v, "selected": i == 0} for i, (t, v) in enumerate(items)]
    return {"type": "custom", "name": name, "label": label, "description": description,
            "query": ",".join(f"{t} : {v}" for t, v in items), "current": {"text": items[0][0], "value": items[0][1]},
            "options": options, "hide": 0, "multi": False, "includeAll": False, "skipUrlSync": False}


# ---------- 배치 ----------
def stack(w, *parts):
    """한 칸(폭 w)에 위에서 아래로 쌓는다 — parts = (높이, 패널) 또는 (높이, [패널…])
    패널 하나면 폭을 w 로 맞추고, 목록이면 그 층에 왼쪽부터 각자 폭으로 나란히(합 w 이하)"""
    layers = []
    for h, p in parts:
        if isinstance(p, list):
            total = sum(q["_w"] for q in p)
            if total > w:
                raise ValueError(f"stack 한 층 폭 합 {total} > {w}: {[q['title'] for q in p]}")
        else:
            p["_w"], p = w, [p]
        layers.append((h, p))
    return {"_w": w, "_stack": layers, "title": " + ".join(q["title"] or "(제목 없음)" for _, ps in layers for q in ps)}


def grid(cols, h, *panels):
    """패널을 cols 개씩 여러 층으로 — line 안의 한 칸(stack). 폭 = 첫 층 폭 합, 높이 = h × 층 수
    예: line(6, grid(3, 3, a, b, c, d, e, f), 경보) — 왼쪽에 칸 3 × 2, 오른쪽에 패널 하나(줄 높이 6)"""
    layers = [list(panels[i:i + cols]) for i in range(0, len(panels), cols)]
    return stack(sum(p["_w"] for p in layers[0]), *[(h, layer) for layer in layers])


def line(h, *panels):
    """한 줄 — 왼쪽부터 폭(w)을 채운다. 합은 24 이하, stack 의 높이 합은 h 이하"""
    total = sum(p["_w"] for p in panels)
    if total > 24:
        raise ValueError(f"한 줄 폭 합 {total} > 24: {[p['title'] for p in panels]}")
    for p in panels:
        if "_stack" in p and sum(sh for sh, _ in p["_stack"]) > h:
            raise ValueError(f"stack 높이 합 > 줄 높이 {h}: {p['title']}")
    return (h, panels)


def row(title, lines, collapsed=False):
    return {"title": title, "lines": lines, "collapsed": collapsed}


def _ref(i):
    return chr(ord("A") + i) if i < 26 else chr(ord("A") + i // 26 - 1) + chr(ord("A") + i % 26)


def dashboard(uid, title, description, rows, links, tags, time_from="now-24h", refresh="1m", head=(), variables=(),
              quick_ranges=()):
    """줄 묶음 → Grafana 대시보드 JSON (스키마 42). 패널 id · refId · gridPos · 패널 데이터 소스를 매긴다
    head = 첫 줄 묶음 위에 두는 줄들(이벤트 목록 등), variables = query_var · custom_var (위에 보이는 순서), refresh "" = 끔
    quick_ranges = 시간 선택의 대시보드별 빠른 범위 [(글자, from)…](to 는 now) — 고정 글자라 이벤트 구간은 대시보드 링크로"""
    panels, pid, y = [], 0, 0

    def place(p, x, y, w, h, out):
        nonlocal pid
        pid += 1
        p.pop("_w", None)
        q = {"type": p.pop("type"), "id": pid, "title": p.pop("title"), "description": p.pop("description"),
             "gridPos": {"h": h, "w": w, "x": x, "y": y}}
        targets = p.pop("targets", None)
        if targets is not None:
            uids = {t["datasource"]["uid"] for t in targets}
            q["datasource"] = dict(targets[0]["datasource"]) if len(uids) == 1 else dict(MIXED)
            for i, t in enumerate(targets):
                t["refId"] = _ref(i)
            q["targets"] = targets
        q.update(p)
        out.append(q)

    def place_lines(lines, y, out):
        for h, line_panels in lines:
            x = 0
            for p in line_panels:
                w = p["_w"]
                if "_stack" in p:
                    sy = y
                    for sh, layer in p["_stack"]:
                        sx = x
                        for sp in layer:
                            sw = sp["_w"]
                            place(sp, sx, sy, sw, sh, out)
                            sx += sw
                        sy += sh
                else:
                    place(p, x, y, w, h, out)
                x += w
            y += h
        return y

    y = place_lines(head, y, panels)
    for r in rows:
        pid += 1
        rp = {"type": "row", "title": r["title"], "id": pid, "collapsed": r["collapsed"],
              "gridPos": {"h": 1, "w": 24, "x": 0, "y": y}, "panels": []}
        panels.append(rp)
        y += 1
        bottom = place_lines(r["lines"], y, rp["panels"] if r["collapsed"] else panels)
        if not r["collapsed"]:
            y = bottom  # 접힌 줄의 패널은 펼칠 때 자리를 잡는다 — 다음 줄은 바로 아래
    timepicker = {"quick_ranges": [{"display": t, "from": f, "to": "now"} for t, f in quick_ranges]} if quick_ranges else {}
    return {"uid": uid, "title": title, "description": description, "tags": list(tags), "timezone": "browser",
            "editable": False, "graphTooltip": 1, "time": {"from": time_from, "to": "now"}, "timepicker": timepicker,
            "refresh": refresh, "schemaVersion": 42, "fiscalYearStartMonth": 0, "liveNow": False, "weekStart": "",
            "annotations": {"list": []}, "templating": {"list": list(variables)}, "links": list(links), "panels": panels}
