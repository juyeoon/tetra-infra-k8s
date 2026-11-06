#!/usr/bin/env python3
# Tetra 대시보드 JSON 생성 · 검사 — dash_*.py → json/<이름>.json (README 「Grafana 대시보드」)
#   python3 platform/grafana-dashboards/tetra/build.py          json/ 을 다시 만든다 → 이어서 python3 ci/gen-dashboards.py
#   python3 platform/grafana-dashboards/tetra/build.py --check  쓰지 않고 검사만 (CI dashboards:check)
#     다시 만든 결과 = 커밋 · 두 번 만들어도 같다 · 패널 id 중복 · gridPos(폭 24 안, 같은 줄 묶음 안에서 겹침)
#     · 데이터 소스 허용 목록(grafana.DATASOURCE_UIDS) · 기본 패널 또는 허용한 패널 플러그인(grafana.PLUGIN_PANELS — 버전이
#       kube-prometheus-stack values.yaml 의 preinstall 과 같다) · 패널마다 설명, 제목은 투명 패널 · strip 만 비울 수 있다
#     · HTML graphics 의 JS · HTML 은 tetra/ 아래 파일({"$file": 경로}, CSS 는 앞에 상태색 변수 "$head")을 넣는다 — 금지어(네트워크 · eval · innerHTML · 외부 주소) 없음
#     · Canvas 가 읽는 필드 이름이 쿼리(또는 SQL 식의 AS 이름)에 있다 · /d/<uid> 링크가 dashboards.yaml 에 있다 · 대시보드 uid = dashboards.yaml
#     · 변수: 데이터 소스 허용 목록 안(데이터 소스 변수는 두지 않는다) · 쿼리 · 링크의 $변수 가 대시보드에 있다($__ 내장 제외)
# 표준 라이브러리만, 시각 · 난수 없음
import sys

sys.dont_write_bytecode = True  # __pycache__ 를 만들지 않는다 (import 전에)
import json  # noqa: E402
import os  # noqa: E402
import re  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)  # python -I 로 돌려도 같은 폴더 모듈을 읽는다
import dash_event_graph  # noqa: E402
import dash_event_infra  # noqa: E402
import dash_incident  # noqa: E402
import dash_platform  # noqa: E402
import grafana  # noqa: E402

DASHBOARDS = {"platform": dash_platform, "event-graph": dash_event_graph,
              "event-infra": dash_event_infra, "incident": dash_incident}  # 이름 → 모듈. json/<이름>.json = dashboards.yaml 의 source
OUT = os.path.join(HERE, "json")
LIST = os.path.join(HERE, "..", "dashboards.yaml")
VALUES = os.path.join(HERE, "..", "..", "kube-prometheus-stack", "values.yaml")  # grafana.ini plugins.preinstall
FORBIDDEN_JS = re.compile(r"\beval\b|\bFunction\s*\(|\bfetch\b|XMLHttpRequest|WebSocket|EventSource|sendBeacon|\bimport\b|innerHTML|"
                          r"outerHTML|insertAdjacentHTML|document\.write|https?:|setTimeout\s*\(\s*['\"`]")  # HTML graphics JS 금지어
FORBIDDEN_HTML = re.compile(r"<script|<iframe|<object|<embed|\son[a-z]+\s*=|\b(?:src|href)\s*=|https?:|@import|url\s*\(")  # HTML · CSS


def read_file(path):
    with open(os.path.join(HERE, path), encoding="utf-8") as f:
        return f.read()


def inline_files(o):
    """{"$file": tetra/ 기준 경로 또는 경로 목록[, "$head": 앞에 붙일 글자]} → 그 파일 글자(목록이면 차례로 이어서)
    (HTML graphics 의 HTML · CSS · JS — CSS 앞 "$head" = grafana.palette_css 상태색 변수)"""
    if isinstance(o, dict):
        if "$file" in o and set(o) <= {"$file", "$head"}:
            paths = o["$file"] if isinstance(o["$file"], list) else [o["$file"]]
            return o.get("$head", "") + "".join(read_file(p) for p in paths)
        return {k: inline_files(v) for k, v in o.items()}
    if isinstance(o, list):
        return [inline_files(v) for v in o]
    return o


def render(module):
    return (json.dumps(inline_files(module.build()), ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def preinstalled():
    """values.yaml grafana.ini plugins.preinstall → {플러그인 id: 버전}"""
    with open(VALUES, encoding="utf-8") as f:
        m = re.search(r"^\s+preinstall:\s*(\S+)\s*$", f.read(), re.M)
    return dict(p.split("@", 2)[:2] for p in m.group(1).split(",")) if m else {}


def list_uids():
    """dashboards.yaml → ({source: uid}, {모든 uid}) — 항목 순서대로 source · uid 줄만 읽는다"""
    by_source, uids, cur = {}, set(), {}
    with open(LIST, encoding="utf-8") as f:
        for raw in f:
            s = raw.split(" #", 1)[0].rstrip()
            if re.match(r"^\s*- name:", s):
                cur = {}
            m = re.match(r"^\s+-?\s*(source|uid):\s*(\S+)$", s)
            if m:
                cur[m.group(1)] = m.group(2)
                if m.group(1) == "uid":
                    uids.add(m.group(2))
                if "source" in cur and "uid" in cur:
                    by_source[cur["source"]] = cur["uid"]
    return by_source, uids


def walk(o, path=""):
    if isinstance(o, dict):
        for k, v in o.items():
            yield f"{path}/{k}", k, v
            yield from walk(v, f"{path}/{k}")
    elif isinstance(o, list):
        for i, v in enumerate(o):
            yield from walk(v, f"{path}/{i}")


def canvas_fields(p):
    """Canvas 가 읽는 필드 이름 → 쿼리에 없는 것. 있는 것 = Value(값) · Series(CloudWatch 쿼리 label) · PromQL 안의 "라벨 이름"
    (label_replace · label_join · count_values 가 만드는 라벨, table 형식이면 라벨이 열이 된다)"""
    known = {"Value", "Series"}
    for t in p.get("targets") or []:
        known.update(re.findall(r'"([A-Za-z_][A-Za-z0-9_]*)"', t.get("expr", "")))
        if t.get("type") == "sql":  # SQL 서버 식 — 결과 열 = AS 이름
            known.update(re.findall(r"\bAS\s+([A-Za-z_][A-Za-z0-9_]*)\b", t.get("expression", "")))
    used = {v["field"] for _, k, v in walk(p.get("options", {})) if k in ("text", "color") and isinstance(v, dict) and v.get("field")}
    return sorted(used - known)


VAR_REF = re.compile(r"\$\{([A-Za-z_]\w*)[^}]*\}|\[\[([A-Za-z_]\w*)[^\]]*\]\]|\$([A-Za-z_]\w*)")  # ${이름…} · [[이름]] · $이름


def strings(o):
    """o 안의 모든 글자 — dict 값 · list 항목(글자가 list 에 바로 들어 있어도)"""
    if isinstance(o, str):
        yield o
    elif isinstance(o, dict):
        for v in o.values():
            yield from strings(v)
    elif isinstance(o, list):
        for v in o:
            yield from strings(v)


def var_refs(o):
    """o 안 글자의 $변수 이름 — $__ 로 시작하는 내장($__rate_interval · ${__data.fields.x} 등) · $1 같은 정규식 묶음은 뺀다"""
    found = set()
    for s in strings(o):
        for m in VAR_REF.finditer(s):
            name = next(g for g in m.groups() if g)
            if not name.startswith("__"):
                found.add(name)
    return found


def check_variables(dash):
    """변수 데이터 소스 허용 목록 · 데이터 소스 변수 없음 · 쿼리(targets · 변수 쿼리) · 링크의 $변수 가 대시보드에 있다"""
    errs, names = [], set()
    for v in (dash.get("templating") or {}).get("list") or []:
        names.add(v.get("name"))
        if v.get("type") == "datasource":
            errs.append(f"변수 {v.get('name')}: 데이터 소스 변수 — 두지 않는다(데이터 소스 uid 고정)")
        ds = v.get("datasource")
        if ds is not None and (not isinstance(ds, dict) or ds.get("uid") not in grafana.DATASOURCE_UIDS):
            errs.append(f"변수 {v.get('name')}: 데이터 소스 {ds!r} — 허용 목록 밖 ({', '.join(grafana.DATASOURCE_UIDS)})")
    used = {}
    for v in (dash.get("templating") or {}).get("list") or []:
        for n in var_refs({k: v.get(k) for k in ("query", "definition")}):
            used.setdefault(n, f"변수 {v.get('name')}")
    for p in dash.get("panels", []):
        for q in [p] + list(p.get("panels") or []):
            where = f"{q.get('title') or q.get('type')} (id {q.get('id')})"
            for n in var_refs([q.get("targets") or [], q.get("fieldConfig") or {}, (q.get("options") or {}).get("content", "")]):
                used.setdefault(n, where)
    for n in var_refs([lk.get("url", "") for lk in dash.get("links", [])]):
        used.setdefault(n, "대시보드 링크")
    for n, where in sorted(used.items()):
        if n not in names:
            errs.append(f"{where}: ${n} — 대시보드에 그 변수가 없다")
    return errs


def check(name, dash, by_source, uids):
    errs = check_variables(dash)
    plugins = preinstalled()
    src = f"tetra/json/{name}.json"
    if by_source.get(src) != dash.get("uid"):
        errs.append(f"uid {dash.get('uid')!r} 가 dashboards.yaml 의 {src} uid {by_source.get(src)!r} 와 다르다")
    sections, ids = [], set()
    for p in dash.get("panels", []):
        if p.get("type") == "row":
            sections.append((p, list(p.get("panels") or [])))
        elif sections:
            sections[-1][1].append(p)
        else:
            sections.append((None, [p]))
    for rowp, children in sections:
        for p in ([rowp] if rowp else []) + children:
            where = f"{p.get('title') or p.get('type')} (id {p.get('id')})"
            if p.get("id") in ids:
                errs.append(f"{where}: 패널 id 가 겹친다")
            ids.add(p.get("id"))
            if p.get("type") in grafana.PLUGIN_PANELS:
                want = grafana.PLUGIN_PANELS[p["type"]]
                if p.get("pluginVersion") != want or plugins.get(p["type"]) != want:
                    errs.append(f"{where}: 플러그인 {p['type']} 버전 — 패널 {p.get('pluginVersion')} · grafana.py {want} · "
                                f"values.yaml preinstall {plugins.get(p['type'])} 가 같아야 한다")
                if p["type"] == "gapit-htmlgraphics-panel":
                    for k, rx in (("html", FORBIDDEN_HTML), ("css", FORBIDDEN_HTML), ("onInit", FORBIDDEN_JS), ("onRender", FORBIDDEN_JS)):
                        for m in rx.finditer(str((p.get("options") or {}).get(k, ""))):
                            errs.append(f"{where}: HTML graphics {k} 에 금지어 {m.group(0)!r} — 패널 데이터만 쓴다")
            elif p.get("type") not in grafana.CORE_PANELS:
                errs.append(f"{where}: 기본 패널도 허용한 플러그인도 아니다({p.get('type')}) — grafana.PLUGIN_PANELS")
            if p.get("type") != "row" and not p.get("description"):
                errs.append(f"{where}: 설명(i)이 없다 — 패널마다 한 줄 해석")
            if p.get("type") != "row" and not p.get("title") and not (p.get("transparent") or grafana.is_strip(p)):
                errs.append(f"{where}: 제목이 없다 — 제목은 투명 패널(tile · text_panel)과 strip(한 줄 stat)만 비울 수 있다")
            if p.get("type") == "canvas":
                for f in canvas_fields(p):
                    errs.append(f"{where}: Canvas 필드 {f!r} 가 쿼리에 없다 — 칸이 비거나 고정 글자로 보인다")
            g = p.get("gridPos") or {}
            if not (g.get("w", 0) > 0 and g.get("h", 0) > 0 and g.get("x", -1) >= 0 and g.get("x", 0) + g.get("w", 0) <= 24):
                errs.append(f"{where}: gridPos {g} — 폭 24 안이어야 한다")
            if rowp and p is not rowp and g.get("y", 0) <= rowp["gridPos"]["y"]:
                errs.append(f"{where}: 줄 '{rowp['title']}' 보다 위에 있다")
            for path, k, v in walk({kk: vv for kk, vv in p.items() if kk != "panels"}):
                if k != "datasource":
                    if isinstance(v, str):
                        for u in re.findall(r"/d/([A-Za-z0-9_-]+)", v):
                            if u not in uids:
                                errs.append(f"{where}: 링크 /d/{u} 가 dashboards.yaml 에 없다")
                    continue
                if isinstance(v, str):  # Alert list 는 데이터 소스 이름
                    if not (p.get("type") == "alertlist" and v in grafana.DATASOURCE_NAMES.values()):
                        errs.append(f"{where}: 데이터 소스 {v!r} — 허용 목록 밖")
                elif not isinstance(v, dict) or not (
                        v.get("uid") in grafana.DATASOURCE_UIDS or (path == "/datasource" and v == grafana.MIXED)):
                    errs.append(f"{where}: 데이터 소스 {v!r} — 허용 목록 밖 ({', '.join(grafana.DATASOURCE_UIDS)})")
        if (rowp is None or not rowp.get("collapsed")) and children:  # 펼친 줄 · 맨 위: 다음 줄은 이 패널들 아래에 와야 한다
            bottom = max(c["gridPos"]["y"] + c["gridPos"]["h"] for c in children if "gridPos" in c)
            top = rowp["gridPos"]["y"] if rowp else -1
            nxt = [r for r, _ in sections if r and r["gridPos"]["y"] > top]
            if nxt and min(r["gridPos"]["y"] for r in nxt) < bottom:
                errs.append(f"줄 '{rowp['title'] if rowp else '(맨 위)'}' 의 패널이 다음 줄과 겹친다")
        boxes = [(c.get("title"), c["gridPos"]) for c in children if "gridPos" in c]
        for i, (ta, a) in enumerate(boxes):
            for tb, b in boxes[i + 1:]:
                if a["x"] < b["x"] + b["w"] and b["x"] < a["x"] + a["w"] and a["y"] < b["y"] + b["h"] and b["y"] < a["y"] + a["h"]:
                    errs.append(f"'{ta}' 와 '{tb}' 가 겹친다 ({a} · {b})")
    for lk in dash.get("links", []):
        for u in re.findall(r"/d/([A-Za-z0-9_-]+)", lk.get("url", "")):
            if u not in uids:
                errs.append(f"대시보드 링크 /d/{u} 가 dashboards.yaml 에 없다")
    return errs


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # Windows Git Bash 에서도 한글이 깨지지 않게
    if sys.argv[1:] not in ([], ["--check"]):
        print("사용: python3 platform/grafana-dashboards/tetra/build.py [--check]")
        return 2
    check_only = sys.argv[1:] == ["--check"]
    by_source, uids = list_uids()
    errors, built = [], {}
    for name, module in DASHBOARDS.items():
        try:
            body = render(module)
            again = render(module)
        except (ValueError, KeyError) as e:
            errors.append(f"{name}: 만들지 못했다 — {e}")
            continue
        if body != again:
            errors.append(f"{name}: 두 번 만든 결과가 다르다 — 시각 · 난수 · 순서 없는 집합을 쓰지 않는다")
        dash = json.loads(body)
        errors += [f"{name}: {e}" for e in check(name, dash, by_source, uids)]
        n = sum(1 for p in dash["panels"] for q in [p] + (p.get("panels") or []) if q["type"] != "row")
        print(f"== {name}: uid {dash['uid']}, 패널 {n}개, {len(body)}B")
        built[f"{name}.json"] = body
    existing = sorted(os.listdir(OUT)) if os.path.isdir(OUT) else []
    for f in existing:
        if f not in {f"{n}.json" for n in DASHBOARDS}:
            errors.append(f"json/{f}: build.py 의 DASHBOARDS 에 없다")
    if check_only:
        for f, body in built.items():
            path = os.path.join(OUT, f)
            if not os.path.isfile(path):
                errors.append(f"json/{f}: 없다 — python3 platform/grafana-dashboards/tetra/build.py 로 만든다")
            else:
                with open(path, "rb") as fh:
                    if fh.read() != body:
                        errors.append(f"json/{f}: 다시 만든 결과와 다르다 — 손으로 고쳤거나 생성을 안 했다")
    elif not errors:
        os.makedirs(OUT, exist_ok=True)
        for f, body in built.items():
            with open(os.path.join(OUT, f), "wb") as fh:
                fh.write(body)
    for e in errors:
        print(f"!! {e}")
    if errors:
        print("tetra build 실패 — 위 !! 줄" + ("" if check_only else " (json/ 은 그대로)"))
        return 1
    print(f"tetra build OK — {len(built)}개" + (" (검사)" if check_only else " → 이어서 python3 ci/gen-dashboards.py"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
