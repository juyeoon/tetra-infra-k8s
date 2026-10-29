#!/usr/bin/env python3
# Grafana 대시보드 ConfigMap 생성 · 검사 — platform/grafana-dashboards/dashboards.yaml → manifests/*.yaml (README 「Grafana 대시보드」)
#   python3 ci/gen-dashboards.py          manifests/ 를 다시 만든다 (목록에 없는 manifests/*.yaml 은 지운다)
#   python3 ci/gen-dashboards.py --check  아무것도 쓰지 않고 검사만 (CI dashboards:check)
#     원본 sha256 · 다시 만든 결과 = 커밋된 manifests/ · ref 는 원본 대비 허용 필드 밖 변경 없음(패널 그대로)
#     ConfigMap 크기 상한 · name · uid 중복 · 목록 형식
# 생성 규칙: id 가 있으면 null, uid 는 목록 값(tetra 는 덮어쓰지 않고 같은지만), vars 는 원본 변수의 필드를 덮어쓴다.
#   ref 가 바꿔도 되는 곳은 id · uid · templating · datasource 뿐. tetra 원본(tetra/json/)은 tetra/build.py 가 만들고 검사한다
# 표준 라이브러리만 쓴다 — 목록은 YAML 의 좁은 부분만 읽는다(parse_list). 시각 · 난수를 쓰지 않는다: 같은 입력이면 같은 출력
import copy
import hashlib
import json
import os
import re
import sys

BASE = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "platform", "grafana-dashboards"))
LIST = os.path.join(BASE, "dashboards.yaml")
OUT = os.path.join(BASE, "manifests")
NAMESPACE = "monitoring"
MAX_BYTES = 900 * 1024  # ConfigMap 한도 1MiB 아래로 여유
KINDS = ("ref", "tetra")
REQUIRED = ("name", "kind", "folder", "source", "uid")
REF_REQUIRED = ("url", "version", "license", "sha256")
OPTIONAL = ("vars",)
ALLOWED_TOP = ("id", "uid", "templating")  # ref 가 원본과 달라도 되는 최상위 필드 (+ 어디에 있든 datasource)

errors = []


def bad(msg):
    errors.append(msg)


# ---------- dashboards.yaml 읽기: 블록 매핑 · 블록 목록 · 한 줄 값 · # 주석 ----------
class ListError(Exception):
    pass


EMPTY = object()  # "key:" 뒤에 값이 없음 → 아래 블록이 값


def parse_value(s, no):
    """한 줄 값과 뒤 주석. null · true · false · "…"(JSON 문자열) · '…' · {…} / […](JSON) · 그 밖은 문자열"""
    s = s.lstrip(" ")
    if s == "" or s.startswith("#"):
        return EMPTY
    if s[0] in "\"{[":
        try:
            val, end = json.JSONDecoder().raw_decode(s)
        except ValueError as e:
            raise ListError(f"{no}번째 줄: JSON 값을 읽지 못했다 ({e.msg})")
        rest = s[end:]
    elif s[0] == "'":
        i, buf = 1, []
        while True:
            if i >= len(s):
                raise ListError(f"{no}번째 줄: ' 가 닫히지 않았다")
            if s[i] == "'":
                if s[i + 1:i + 2] == "'":
                    buf.append("'")
                    i += 2
                    continue
                break
            buf.append(s[i])
            i += 1
        val, rest = "".join(buf), s[i + 1:]
    else:
        m = re.match(r"^(.*?)(\s+#.*)?$", s)
        val, rest = m.group(1), ""
        if val[0] in "&*!|>%@`?-" or ": " in val or val.endswith(":"):
            raise ListError(f"{no}번째 줄: 이 스크립트가 읽지 않는 YAML 형식 — 따옴표로 감싼다")
        val = {"null": None, "~": None, "true": True, "false": False}.get(val, val)
    if not re.match(r"^\s*(#.*)?$", rest):
        raise ListError(f"{no}번째 줄: 값 뒤에 알 수 없는 내용")
    return val


def parse_list(text):
    rows = []  # [줄 번호, 들여쓰기, '- ' 인지, 키, 값]
    for no, line in enumerate(text.split("\n"), 1):
        line = line.rstrip(" \r")
        if not line.strip() or line.lstrip(" ").startswith("#"):
            continue
        if "\t" in line[:len(line) - len(line.lstrip(" \t"))]:
            raise ListError(f"{no}번째 줄: 탭 들여쓰기")
        m = re.match(r"^( *)(- +)?(.*)$", line)
        ind, dash, rest = len(m.group(1)), m.group(2), m.group(3)
        km = re.match(r"^([A-Za-z0-9_.-]+):(?:( +.*))?$", rest)
        if km:
            rows.append([no, ind + len(dash or ""), bool(dash), km.group(1), parse_value(km.group(2) or "", no)])
        elif dash and not rest.startswith("#"):
            rows.append([no, ind, True, None, parse_value(rest, no)])
        else:
            raise ListError(f"{no}번째 줄: '키: 값' 형식이 아니다")
        if dash and km:
            rows[-1].append(ind)  # 목록 기호의 들여쓰기
    pos = 0

    def ind_of(r):  # 목록 항목은 기호 위치로 비교
        return r[5] if r[2] and r[3] is not None else r[1]

    def block(ind):
        return seq(ind) if rows[pos][2] else mapping(ind)

    def mapping(ind):
        nonlocal pos
        out = {}
        while pos < len(rows) and not rows[pos][2] and rows[pos][1] == ind:
            no, _, _, key, val = rows[pos][:5]
            if key is None:
                raise ListError(f"{no}번째 줄: 매핑 안에 키가 없다")
            if key in out:
                raise ListError(f"{no}번째 줄: 키 {key} 가 두 번")
            pos += 1
            if val is EMPTY:
                if pos < len(rows) and (ind_of(rows[pos]) > ind or (rows[pos][2] and ind_of(rows[pos]) == ind)):
                    val = block(ind_of(rows[pos]))
                else:
                    val = None
            out[key] = val
        if pos < len(rows) and ind_of(rows[pos]) > ind:
            raise ListError(f"{rows[pos][0]}번째 줄: 들여쓰기가 맞지 않는다")
        return out

    def seq(ind):
        nonlocal pos
        out = []
        while pos < len(rows) and rows[pos][2] and ind_of(rows[pos]) == ind:
            r = rows[pos]
            if r[3] is None:
                if r[4] is EMPTY:
                    raise ListError(f"{r[0]}번째 줄: 빈 목록 항목")
                out.append(r[4])
                pos += 1
            else:  # "- 키: 값" → 키 들여쓰기의 매핑
                rows[pos] = [r[0], r[1], False, r[3], r[4]]
                out.append(mapping(r[1]))
        if pos < len(rows) and ind_of(rows[pos]) > ind:
            raise ListError(f"{rows[pos][0]}번째 줄: 들여쓰기가 맞지 않는다")
        return out

    if not rows:
        raise ListError("비어 있다")
    if rows[0][1] != 0 or rows[0][2]:
        raise ListError(f"{rows[0][0]}번째 줄: 최상위는 들여쓰기 없는 매핑")
    data = block(0)
    if pos != len(rows):
        raise ListError(f"{rows[pos][0]}번째 줄: 읽지 못한 줄")
    return data


# ---------- 목록 검사 ----------
def load_list():
    """→ (통과한 항목, 목록에 적힌 manifests 파일 이름 · 목록을 못 읽으면 None)"""
    try:
        with open(LIST, encoding="utf-8") as f:
            data = parse_list(f.read())
    except (OSError, UnicodeDecodeError, ListError) as e:
        bad(f"dashboards.yaml: {e}")
        return [], None
    if not isinstance(data, dict) or list(data) != ["dashboards"] or not isinstance(data["dashboards"], list):
        bad("dashboards.yaml: 최상위는 dashboards: 목록 하나")
        return [], None
    items, names, uids, listed = [], {}, {}, set()
    for i, d in enumerate(data["dashboards"]):
        where = f"dashboards[{i}]"
        if not isinstance(d, dict):
            bad(f"{where}: 매핑이 아니다")
            continue
        if isinstance(d.get("kind"), str) and isinstance(d.get("name"), str):
            listed.add(f"{d['kind']}-{d['name']}.yaml")
        where += f" {d.get('name', '')}"
        ok = True
        for k in d:
            if k not in REQUIRED + REF_REQUIRED + OPTIONAL:
                bad(f"{where}: 모르는 키 {k}")
                ok = False
        need = REQUIRED + (REF_REQUIRED if d.get("kind") == "ref" else ())
        for k in need:
            if not isinstance(d.get(k), str) or not d[k]:
                bad(f"{where}: {k} 가 없거나 문자열이 아니다")
                ok = False
        for k in REF_REQUIRED:  # tetra 는 없어도 되지만 있으면 문자열
            if d.get("kind") != "ref" and k in d and not isinstance(d[k], str):
                bad(f"{where}: {k} 가 문자열이 아니다")
                ok = False
        if not ok:
            continue
        if d["kind"] not in KINDS:
            bad(f"{where}: kind 는 {' · '.join(KINDS)}")
            ok = False
        if not re.match(r"^[a-z0-9]([a-z0-9-]{0,48}[a-z0-9])?$", d["name"]):
            bad(f"{where}: name 은 소문자 · 숫자 · - (50자 안)")
            ok = False
        segs = d["folder"].split("/")
        if len(segs) > 2 or any(not s or s != s.strip() or s in (".", "..") or not s.isprintable() for s in segs):
            bad(f"{where}: folder 는 / 로 나눈 두 단계까지, 빈 단계 · 앞뒤 공백 없이")
            ok = False
        if not re.match(r"^[A-Za-z0-9_-]{1,40}$", d["uid"]):
            bad(f"{where}: uid 는 영문 · 숫자 · _ · - 40자 안")
            ok = False
        if "sha256" in d and not re.match(r"^[0-9a-f]{64}$", d["sha256"]):
            bad(f"{where}: sha256 은 소문자 16진수 64자")
            ok = False
        src = d["source"]
        if os.path.isabs(src) or ".." in src.replace("\\", "/").split("/") or not src.endswith(".json"):
            bad(f"{where}: source 는 이 폴더 안의 .json 상대 경로")
            ok = False
        elif d["kind"] == "ref" and not src.startswith("sources/"):
            bad(f"{where}: ref 원본은 sources/ 에 둔다")
            ok = False
        elif d["kind"] == "tetra" and not src.startswith("tetra/json/"):
            bad(f"{where}: tetra 원본은 tetra/json/ 에 둔다 (tetra/build.py 가 만든다)")
            ok = False
        v = d.get("vars")
        if v is not None:
            if not isinstance(v, dict) or not all(
                    re.match(r"^[A-Za-z_][A-Za-z0-9_]*$", n) and isinstance(f, dict) and f
                    and all(re.match(r"^[A-Za-z_][A-Za-z0-9_]*$", k) for k in f) for n, f in v.items()):
                bad(f"{where}: vars 는 <변수 이름>: {{<필드>: <값>}}")
                ok = False
        if d["name"] in names:
            bad(f"{where}: name 이 {names[d['name']]} 와 같다")
            ok = False
        if d["uid"] in uids:
            bad(f"{where}: uid {d['uid']} 가 {uids[d['uid']]} 와 같다")
            ok = False
        names.setdefault(d["name"], where)
        uids.setdefault(d["uid"], where)
        if ok:
            items.append(d)
    return items, listed


# ---------- 생성 ----------
def mask(o):  # datasource 는 어디에 있든 비교에서 뺀다 (데이터 소스 uid 는 바꿔도 된다)
    if isinstance(o, dict):
        return {k: ("<datasource>" if k == "datasource" else mask(v)) for k, v in o.items()}
    if isinstance(o, list):
        return [mask(v) for v in o]
    return o


def diff_paths(a, b, path="", out=None):
    out = [] if out is None else out
    if len(out) >= 5:
        return out
    if isinstance(a, dict) and isinstance(b, dict):
        for k in list(a) + [k for k in b if k not in a]:
            if k not in a or k not in b:
                out.append(f"{path}/{k}")
            else:
                diff_paths(a[k], b[k], f"{path}/{k}", out)
    elif isinstance(a, list) and isinstance(b, list) and len(a) == len(b):
        for i, (x, y) in enumerate(zip(a, b)):
            diff_paths(x, y, f"{path}/{i}", out)
    elif a != b:
        out.append(path or "/")
    return out


def yaml_safe(s):
    """YAML 블록에 그대로 둘 수 없는 문자(제어 문자 · U+2028 등)를 JSON 이스케이프로 — JSON 문자열 안에만 나온다"""
    return re.sub(r"[^\t\n\x20-\x7e\xa0-퟿-�\U00010000-\U0010ffff]|[  ﻿]",
                  lambda m: "\\u%04x" % ord(m.group(0)), s)


def build(d):
    """→ (파일 이름, 내용) · 실패면 None"""
    where = f"{d['kind']}-{d['name']}"
    path = os.path.join(BASE, d["source"])
    try:
        with open(path, "rb") as f:
            raw = f.read()
    except OSError:
        bad(f"{where}: 원본 {d['source']} 가 없다")
        return None
    if "sha256" in d and hashlib.sha256(raw).hexdigest() != d["sha256"]:
        bad(f"{where}: {d['source']} sha256 이 목록과 다르다 — 원본은 내려받은 그대로 둔다(버전을 바꿀 때는 url · version · sha256 을 같이)")
        return None
    try:
        src = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as e:
        bad(f"{where}: {d['source']} 가 UTF-8 JSON 이 아니다 ({e})")
        return None
    if not isinstance(src, dict):
        bad(f"{where}: 대시보드 JSON 은 객체")
        return None
    dash = copy.deepcopy(src)
    if "id" in dash:  # 내보낸 Grafana 의 DB id — 없으면 그대로 둔다
        dash["id"] = None
    if d["kind"] == "tetra":  # 자체 대시보드는 생성 스크립트의 uid 가 기준 — 덮어쓰지 않고 같은지만 본다
        if dash.get("uid") != d["uid"]:
            bad(f"{where}: JSON uid {dash.get('uid')!r} 가 목록 uid {d['uid']!r} 와 다르다 — tetra/dash_*.py 와 목록을 같이 고친다")
            return None
    else:
        dash["uid"] = d["uid"]
    for name, fields in (d.get("vars") or {}).items():
        found = [v for v in (dash.get("templating") or {}).get("list") or [] if isinstance(v, dict) and v.get("name") == name]
        if len(found) != 1:
            bad(f"{where}: vars {name} — 원본 templating 에 그 변수가 {len(found)}개 (새 변수 추가는 아직 지원하지 않는다)")
            return None
        found[0].update(copy.deepcopy(fields))
    if d["kind"] == "ref":
        before = mask({k: v for k, v in src.items() if k not in ALLOWED_TOP})
        after = mask({k: v for k, v in dash.items() if k not in ALLOWED_TOP})
        if before != after:
            bad(f"{where}: 원본 대비 허용 필드(id · uid · templating · datasource) 밖이 바뀌었다 — {' '.join(diff_paths(before, after))}")
            return None
    payload = yaml_safe(json.dumps(dash, ensure_ascii=False, indent=2))
    size = len(payload.encode("utf-8"))
    if size > MAX_BYTES:
        bad(f"{where}: JSON {size}B — 상한 {MAX_BYTES}B (ConfigMap 1MiB)")
        return None
    key = f"{where}.json"
    lines = ["# 생성 파일 — 고치지 않는다. platform/grafana-dashboards/dashboards.yaml 을 고치고 python3 ci/gen-dashboards.py"]
    if "url" in d:
        lines.append(f"# 원본 {d['url']} ({d['version']}, {d['license']})")
    elif d["kind"] == "tetra":
        lines.append(f"# 원본 {d['source']} — python3 platform/grafana-dashboards/tetra/build.py 가 만든다")
    lines += [
        "apiVersion: v1",
        "kind: ConfigMap",
        "metadata:",
        f"  name: grafana-dashboard-{where}",
        f"  namespace: {NAMESPACE}",
        "  labels:",
        '    grafana_dashboard: "1"',
        "  annotations:",
        f"    grafana_folder: {json.dumps(d['folder'], ensure_ascii=False)}",
        "data:",
        f"  {key}: |",
    ]
    lines += ["    " + line for line in payload.split("\n")]
    changed = [k for k in dash if src.get(k, object()) != dash[k]]
    print(f"== grafana-dashboard-{where}: {size}B, 폴더 {d['folder']}, 원본과 다른 곳 {' · '.join(changed) or '없음'}")
    return f"{where}.yaml", ("\n".join(lines) + "\n").encode("utf-8")


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # Windows Git Bash 에서도 한글이 깨지지 않게
    check = sys.argv[1:] == ["--check"]
    if sys.argv[1:] not in ([], ["--check"]):
        print("사용: python3 ci/gen-dashboards.py [--check]")
        return 2
    built = {}
    items, listed = load_list()
    for d in items:
        r = build(d)
        if r:
            built[r[0]] = r[1]
    existing = sorted(os.listdir(OUT)) if os.path.isdir(OUT) else []
    stray = [n for n in existing if listed is not None and n not in listed]
    if check:
        for name in stray:
            bad(f"manifests/{name}: 목록에 없는 파일 — ArgoCD 가 그대로 올린다 (생성으로 지우거나 목록에 넣는다)")
        for name, body in sorted(built.items()):
            path = os.path.join(OUT, name)
            if not os.path.isfile(path):
                bad(f"manifests/{name}: 없다 — python3 ci/gen-dashboards.py 로 만든다")
            else:
                with open(path, "rb") as f:
                    if f.read() != body:
                        bad(f"manifests/{name}: 다시 만든 결과와 다르다 — 손으로 고쳤거나 생성을 안 했다 (python3 ci/gen-dashboards.py)")
    else:
        for name in stray:
            if not name.endswith(".yaml"):
                bad(f"manifests/{name}: 생성 파일이 아니다 — ArgoCD 가 그대로 올린다 (옮기거나 지운다)")
    if not check and not errors:
        os.makedirs(OUT, exist_ok=True)
        for name in stray:
            os.remove(os.path.join(OUT, name))
            print(f"-- manifests/{name} 지움 (목록에 없음)")
        for name, body in sorted(built.items()):
            with open(os.path.join(OUT, name), "wb") as f:
                f.write(body)
    for e in errors:
        print(f"!! {e}")
    if errors:
        print("gen-dashboards 실패 — 위 !! 줄" + ("" if check else " (manifests/ 는 그대로)"))
        return 1
    print(f"gen-dashboards OK — {len(built)}개" + (" (검사)" if check else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
