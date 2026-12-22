"""Non-blocking signals for proofreading. Compare source semantics and rendered geometry."""
from collections import Counter
from pathlib import Path
import re
from alignment import layout_pages


def diagnostics(log, main):
    result, stack = [], []
    # TeX logs nest input files in parentheses. Ignore line shifts between builds.
    lines = log.splitlines()
    for i, line in enumerate(lines):
        # TeX wraps diagnostics at max_print_line, including long citation keys.
        if "Warning:" in line:
            j = i
            while j + 1 < len(lines) and len(lines[j]) >= 76 and lines[j + 1].strip():
                j += 1
                line += lines[j]
        current = next((f for f in reversed(stack) if f), main)
        err = re.match(r"^(.+?\.tex):(\d+):\s*(.+)", line)
        warn = re.search(r"(Reference|Citation|Label)\s+[\x60'‘]([^'’]+)['’]", line, re.I)
        overflow = re.search(r"Overfull \\([hv])box\s+\(([\d.]+)pt", line)
        num = re.search(r"(?:input line|lines?)\s+(\d+)", line)
        item = dict(
            file=current,
            key="",
            severity="warning",
            message=line.strip(),
            line=int(num[1]) if num else None,
        )
        if err or line.startswith("! "):
            item.update(type="compileError", severity="error")
            if err:
                item.update(file=err[1].removeprefix("./"), line=int(err[2]))
        elif warn and ("undefined" in line or "multiply defined" in line):
            item.update(
                type={
                    "label": "duplicateLabel",
                    "reference": "undefinedReference",
                    "citation": "undefinedCitation",
                }[warn[1].lower()],
                key=warn[2],
            )
        elif overflow:
            amount = float(overflow[2])
            item.update(
                type="overfull",
                key=overflow[1],
                pt=amount,
                severity="major" if amount >= 5 else "warning",
            )
        elif "Warning:" in line and (
            "undefined" in line or "multiply defined" in line or "multiply-defined" in line
        ):
            item.update(type="summary")
        else:
            for token in re.finditer(r'\((?:"?([^()\s"]+\.tex)\b)?|\)', line):
                if token[0] == ")":
                    if stack:
                        stack.pop()
                else:
                    path = token[1]
                    stack.append(
                        (Path(main).parent / path.removeprefix("./")).as_posix() if path else ""
                    )
            continue
        result.append(item)
    return result


def messages(desk, record):
    out = []
    for doc in record["documents"]:
        if "diagnostics" in doc:
            out.extend(doc["diagnostics"])
        else:
            log = (desk.directory(record) / "build" / doc["pdf"]).with_suffix(".log")
            text = (
                log.read_text("utf8", errors="replace") if log.exists() else "\n".join(doc["warnings"])
            )
            out.extend(diagnostics(text, doc["file"]))
    return out


def difference(old, new, keys):
    remaining = Counter(tuple(d.get(k) for k in keys) for d in old)
    for d in new:
        key = tuple(d.get(k) for k in keys)
        if remaining[key]:
            remaining[key] -= 1
        else:
            yield d


def risks(pages, areas):
    seen = set()
    for n, page in enumerate(pages, 1):
        w, h = float(page.get("width")), float(page.get("height"))
        for block in page.findall(".//{*}block"):
            rows = []
            for line in block.findall("./{*}line"):
                x, y, r, b = [float(line.get(k)) for k in ("xMin", "yMin", "xMax", "yMax")]
                text = "".join(t.text or "" for t in line.findall("./{*}word")).strip()
                rows.append((x, y, r, b, text))
            for i, (x, y, r, b, text) in enumerate(rows[1:], 1):
                l, t, u, v, prev = rows[i - 1]
                height = b - y
                if height <= 0 or abs(x - l) > height * 2 or not 0.45 * height < y - t < 2.3 * height:
                    continue
                area = next(
                    (
                        a
                        for a in areas.get(n, [])
                        if a["x"] <= x / w <= a["x"] + a["w"] and a["y"] <= y / h <= a["end"]
                    ),
                    {},
                )
                kind = area.get("kind", "paragraph")
                if kind == "equation":
                    continue
                label = None
                if (
                    i == len(rows) - 1
                    and kind != "table"
                    and u - l > 5 * height
                    and r - x < 0.30 * (u - l)
                    and re.fullmatch(r"[一-鿿]{1,3}[。！？，；]?", text)
                    and not re.fullmatch("[一二三四五六七八九十]+", text)
                    and re.search("[一-鿿]", prev)
                ):
                    label = "orphan" if len(text) == 1 else "shortLastLine"
                elif kind in ("figure", "table", "box") and y < v - 0.12 * height and len(text) > 3:
                    label = "crowded"
                if label and (n, x, y) not in seen:
                    seen.add((n, x, y))
                    yield dict(
                        type=label,
                        page=n,
                        text=text[:45],
                        previous=prev[-22:],
                        box=[x / w, y / h, (r - x) / w, height / h],
                        area=area.get("name", kind),
                        kind=kind,
                        source=area.get("source"),
                    )


def semantic(raw):
    raw = re.sub(r"(?<!\\)%.*", "", raw)
    raw = re.sub(r"\\(?:label|tag)\{[^}]*\}|\\(?:quad|qquad|displaystyle)\b|\\[,;!:]", "", raw)
    return re.sub(r"\s+", "", raw)


MATH = re.compile(
    r"\\begin\{((?:equation|align|gather|multline|displaymath)\*?)\}.*?\\end\{\1\}"
    r"|\\\[.*?\\\]|\\\(.*?\\\)|\$\$.*?\$\$|(?<!\\)\$(?!\$).*?(?<!\\)\$",
    re.S,
)
TABLE = re.compile(r"\\begin\{(tabularx?|tabulary|longtable|tabular\*|tblr|longtblr)\}.*?\\end\{\1\}", re.S)


def values(raw, pattern):
    result = []
    for m in pattern.finditer(re.sub(r"(?<!\\)%.*", "", raw)):
        body = m[0]
        if pattern == TABLE:
            body = re.sub(r"^\\begin\{[^}]+\}(?:\[[^]]*\])?(?:\{[^{}]*\}){1,2}", "", body)
            body = re.sub(r"\\(?:toprule|bottomrule|midrule|hline)\b(?:\[[^]]*\])?", "", body)
        result.append(semantic(body))
    return result


def describe(desk, record, pages):
    from review_detail import blocks, position

    text, files = desk.text(record, desk.mains[0])
    raw = "\n".join(
        (desk.directory(record) / "source" / f).read_text("utf-8-sig") for f in sorted(files)
    )
    raw = re.sub(r"(?<!\\)%.*", "", raw)
    cites = {
        key.strip()
        for group in re.findall(r"\\(?:\w*cite\w*|\w*ref)\*?(?:\[[^]]*\])*\{([^}]+)\}", raw)
        for key in group.split(",")
    }
    tables = values(raw, TABLE)
    counts = dict(
        characters=len(re.findall("[一-鿿]", text)),
        words=len(re.findall(r"[A-Za-z]+(?:[-'][A-Za-z]+)*", text)),
        pages=len(pages),
        figures=len(re.findall(r"\\begin\{(?:sideways)?figure\*?\}", raw)),
        tables=len(tables) or len(re.findall(r"\\begin\{(?:sideways)?table\*?\}", raw)),
    )
    areas = {}
    rows = blocks(desk, record)
    for i, row in enumerate(rows):
        if row["kind"] in ("figure", "table", "box", "equation"):
            for loc in row["location"]:
                box = position(rows, i, loc)
                areas.setdefault(box["page"], []).append(
                    dict(
                        box,
                        kind=row["kind"],
                        source=row["source"],
                        name=row.get("float", {}).get("name", row["kind"]),
                    )
                )
    return counts, cites, values(raw, MATH), tables, list(risks(pages, areas))


def summarize(desk, records, layouts):
    a, b = [describe(desk, r, p) for r, p in zip(records, layouts)]
    impact = {k: [v, b[0][k]] for k, v in a[0].items()}
    impact.update(
        referencesAdded=sorted(b[1] - a[1]),
        referencesRemoved=sorted(a[1] - b[1]),
        formulaChanged=a[2] != b[2],
        tableChanged=a[3] != b[3],
    )
    old, new = [messages(desk, r) for r in records]
    keys = ("type", "key", "file", "severity")
    added = list(difference(old, new, keys))
    return dict(
        impact=impact,
        diagnostics=new,
        newDiagnostics=added,
        resolvedDiagnostics=list(difference(new, old, keys)),
        newWarnings=[d["message"] for d in added],
        layoutRisks=list(difference(a[4], b[4], ("type", "kind", "text", "previous"))),
    )
