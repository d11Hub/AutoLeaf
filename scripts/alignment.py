"""Map bilingual blocks to source ranges and rendered PDF words. Ask on ties."""
import difflib
import re
import subprocess
import unicodedata
import xml.etree.ElementTree as ET
from tex_base import digest, tool, ensure
from latex_source_map import reverse_sync


def norm(s):
    return "".join(c for c in unicodedata.normalize("NFKC", s).casefold() if c.isalnum())


def pdf_words(desk, record=None):
    record=record or desk.current
    folder = desk.directory(record)
    path = folder / "build" / record["documents"][0]["pdf"]
    try:
        out = subprocess.run(
            [tool("pdftotext"), "-bbox-layout", "-", "-"],
            input=path.read_bytes(),
            capture_output=True,
            check=True,
            timeout=35,
        )
        pages = ET.fromstring(out.stdout).findall(".//{*}page")
    except (ET.ParseError, ValueError, OSError, subprocess.SubprocessError):
        return "", [], {}
    chars = []
    spans = []
    dims = {}
    for num, page in enumerate(pages, 1):
        w, h = float(page.get("width")), float(page.get("height"))
        dims[num] = (w, h)
        for line in page.findall(".//{*}line"):
            for word in line.findall(".//{*}word"):
                s = norm(word.text or "")
                xy = [
                    float(word.get(k)) / dim
                    for k, dim in zip(("xMin", "yMin", "xMax", "yMax"), (w, h, w, h))
                ]
                chars.append(s)
                spans.extend([(num, line, xy)] * len(s))
    return "".join(chars), spans, dims


def unique_range(flat, q):
    if not q:
        return None
    pos = flat.find(q)
    if pos >= 0 and flat.find(q, pos + 1) < 0:
        return pos, pos + len(q)
    if len(q) < 25:
        return None
    # Equations, citations, optional line breaks and page headers may interrupt a paragraph.
    hits = []
    size = min(24, len(q) // 3)
    for i in sorted(set([0, len(q) - size, *range(0, len(q) - size, max(12, len(q) // 8))])):
        anchor = q[i : i + size]
        start = flat.find(anchor)
        if start >= 0 and flat.find(anchor, start + 1) < 0:
            hits.append((start, start + size))
    if (
        len(hits) > 1
        and all(0 <= b[0] - a[0] for a, b in zip(hits, hits[1:]))
        and hits[-1][1] - hits[0][0] < 2 * len(q) + 180
    ):
        return hits[0][0], hits[-1][1]
    return None


def pdf_boxes(spans, match):
    rects = {}
    if match:
        for page, line, xy in spans[slice(*match)]:
            rect = rects.setdefault((page, line), list(xy))
            for i in range(4):
                rect[i] = (min if i < 2 else max)(rect[i], xy[i])
    pages = {}
    for (page, _), (x, y, r, b) in rects.items():
        pages.setdefault(page, []).append([round(c, 6) for c in (x, y, r - x, b - y)])
    return [dict(page=i, boxes=v) for i, v in pages.items()]


def map_blocks(desk, rows):
    main = desk.mains[0]
    tree = desk.directory(desk.current) / "source"
    flat, spans, dims = pdf_words(desk)
    sources = {}
    for name in sorted(desk.text(desk.current, main)[1]):
        text = (tree / name).read_text("utf-8-sig")
        lines = [norm(re.sub(r"(?<!\\)%.*", "", s)) for s in text.splitlines()]
        sources[name] = ("".join(lines), [i for i, line in enumerate(lines, 1) for _ in line], text)
    meta = []
    counts = {}
    section = ""
    for row in rows:
        s = row["text"]
        if row["heading"]:
            section = s
        q = norm(re.sub(r"^(?:Table \d*\. |(?:\d+\.)+\s*)", "", s))
        locations = pdf_boxes(spans, unique_range(flat, q))
        refs = []
        for name, (src, ls, text) in sources.items():
            source_q = norm(s.split("$$")[1]) if s.startswith("$$") else q
            hit = unique_range(src, source_q)
            if row["heading"]:
                headings = [
                    m
                    for m in re.finditer(r"\\(?:begin|(?:sub)*section\*?|chapter\*?)\{([^}]+)\}", text)
                    if norm(m[1]) == q
                ]
                if len(headings) == 1:
                    line = text.count("\n", 0, headings[0].start()) + 1
                    refs.append(dict(file=name, line=line, end=line, kind="heading"))
                    continue
            if not hit:
                continue
            begin, end = ls[hit[0]], ls[hit[1] - 1]
            kind = ""
            for m in re.finditer(
                r"\\begin\{(figure\*?|table\*?|equation\*?|align\*?)\}.*?\\end\{\1\}", text, re.S
            ):
                l = text.count("\n", 0, m.start()) + 1
                r = text.count("\n", 0, m.end()) + 1
                if l <= begin <= r:
                    begin, end, kind = l, r, m[1].rstrip("*")
                    break
            refs.append(dict(file=name, line=begin, end=end, kind=kind))
        src = refs[0] if len(refs) == 1 else {}
        if not locations and src and len(dims) and src.get("kind") in ("equation", "align"):
            pdf = (desk.directory(desk.current) / "build" / main).with_suffix(".pdf")
            try:
                name = (
                    (desk.directory(desk.current) / "build" / src["file"])
                    .relative_to(pdf.parent)
                    .as_posix()
                )
                result = subprocess.run(
                    [tool("synctex"), "view", "-i", f'{src["line"]+1}:0:{name}', "-o", pdf.name],
                    cwd=pdf.parent,
                    capture_output=True,
                    timeout=4,
                )
                fields = dict(
                    re.findall(
                        r"^(\w+):([0-9.]+)",
                        result.stdout.decode("utf8", "replace").split("before:")[0],
                        re.M,
                    )
                )
                page = int(fields["Page"])
                w, h = dims[page]
                y = float(fields["y"]) / h
                locations = [dict(page=page, boxes=[[0.15, max(0, y - 0.024), 0.7, 0.044]], approx=True)]
            except (KeyError, ValueError, OSError, subprocess.SubprocessError):
                pass
        base = digest((src.get("file", "") + "\n" + section + "\n" + s).encode())[:16]
        counts[base] = counts.get(base, 0) + 1
        meta.append(dict(pid=f"{base}-{counts[base]}", section=section, location=locations, source=src))
    # For repeated identical paragraphs use document order only when every occurrence maps one-to-one.
    groups = {}
    for row, m in zip(rows, meta):
        if not m["location"]:
            groups.setdefault(norm(row["text"]), []).append(m)
    for q, items in groups.items():
        if len(q) < 15 or len(items) < 2:
            continue
        hits = list(re.finditer(re.escape(q), flat))
        if len(hits) == len(items):
            for m, hit in zip(items, hits):
                m["location"] = pdf_boxes(spans, hit.span())
    return meta


def match_selection(desk, rows, req):
    from live_server import sanitize_comment_item

    event = sanitize_comment_item(
        dict(comment_id="locate", target_type="pdf", body="定位", pdf=req["pdf"])
    )
    ensure(event, "选区无效。")
    pdf = event["pdf"]
    ensure(pdf["hash"] == desk.current["documents"][0]["hash"], "该选区属于旧版本，请先重新定位。")
    main = desk.mains[0]
    hint = reverse_sync(desk.directory(desk.current), main, pdf, desk.text(desk.current, main)[1])
    q = norm(req.get("quote", "")[:6000])
    region = pdf["mode"] == "region"
    scores = []
    for i, row in enumerate(rows):
        src = row["source"]
        sync = bool(
            hint and src and src["file"] == hint["file"] and src["line"] <= hint["line"] <= src["end"]
        )
        boxes = next((p["boxes"] for p in row["location"] if p["page"] == pdf["page"]), [])
        overlap = any(
            x < l + w and x + u > l and y < t + h and y + v > t
            for x, y, u, v in boxes
            for l, t, w, h in pdf["boxes"][:10]
        )
        txt = norm(row["text"])
        if region:
            caption = src.get("kind") in ("figure", "table") and not row["text"].startswith("|")
            score = 75 * sync + 25 * overlap + 12 * bool(boxes) + 35 * caption * (sync or bool(boxes))
        else:
            match = bool(q and q in txt)
            score = 60 * match + 36 * sync + 25 * overlap + 6 * bool(boxes)
            if not match and (boxes or sync) and len(q) >= 6:
                common = (
                    difflib.SequenceMatcher(None, q, txt[:6000], autojunk=False)
                    .find_longest_match()
                    .size
                )
                score += round(42 * common / len(q))
        if score:
            scores.append((score, i))
    scores.sort(reverse=True)
    certain = bool(
        scores and scores[0][0] >= 75 and (len(scores) < 2 or scores[0][0] - scores[1][0] >= 13)
    )
    return dict(certain=certain, indices=[i for _, i in scores[:6]], hint=hint)
