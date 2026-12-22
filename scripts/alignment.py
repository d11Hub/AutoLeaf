"""Map bilingual blocks to source ranges and rendered PDF words. Ask on ties."""
import difflib
import gzip
import re
import subprocess
import unicodedata
import xml.etree.ElementTree as ET
from pathlib import Path
from tex_base import digest, tool, ensure
from latex_source_map import reverse_sync, read_text

_XML_CTRL_BYTES = re.compile(rb"[\x00-\x08\x0b\x0c\x0e-\x1f]")
_XML_CTRL_ENTITY = re.compile(rb"&#(?:x0*[0-8bBcCeEfF]|0*[0-8]|1[124-9]|2\d|3[01]);")
_SYNCTEX_BOX = re.compile(r"^([\[\(hv])(\d+),(\d+):(-?\d+),(-?\d+):(-?\d+),(-?\d+),(-?\d+)")
_SYNCTEX_PT = re.compile(r"^([xgk\$])(\d+),(\d+):(-?\d+),(-?\d+)")
_SP_PER_BP = 65781.76


def norm(s):
    return "".join(c for c in unicodedata.normalize("NFKC", s).casefold() if c.isalnum())


def layout_pages(desk, record=None):
    record = record or desk.current
    folder = desk.directory(record)
    path = folder / "build" / record["documents"][0]["pdf"]
    if not path.is_file():
        return []
    try:
        mb = path.stat().st_size / (1024 * 1024)
        out = subprocess.run(
            [tool("pdftotext"), "-bbox-layout", str(path), "-"],
            capture_output=True,
            check=True,
            timeout=max(35, int(mb * 2) + 20),
        )
        cleaned = _XML_CTRL_BYTES.sub(b"", out.stdout)
        cleaned = _XML_CTRL_ENTITY.sub(b"", cleaned)
        pages = ET.fromstring(cleaned).findall(".//{*}page")
    except (ET.ParseError, ValueError, OSError, subprocess.SubprocessError):
        return []
    return pages


def _split_line_columns(word_items):
    """Split a Poppler line into separate column segments when a wide center gutter exists."""
    if len(word_items) <= 1:
        return [word_items] if word_items else []
    ordered = sorted(word_items, key=lambda item: item[1][0])
    segments = [[ordered[0]]]
    for item in ordered[1:]:
        prev_x1 = segments[-1][-1][1][2]
        cur_x0 = item[1][0]
        gap = cur_x0 - prev_x1
        # A genuine two-column gutter sits near page center (0.42..0.58) with gap > 0.032.
        if gap > 0.032 and prev_x1 <= 0.54 and cur_x0 >= 0.46:
            segments.append([item])
        else:
            segments[-1].append(item)
    return segments


def _order_page_segments(segments):
    """Detect two-column layout on a page and reorder segments in true reading order."""
    if not segments:
        return segments, None
    enriched = []
    for seg in segments:
        x0 = min(xy[0] for _, xy in seg)
        y0 = min(xy[1] for _, xy in seg)
        x1 = max(xy[2] for _, xy in seg)
        y1 = max(xy[3] for _, xy in seg)
        enriched.append((x0, y0, x1, y1, seg))
    lefts = [e for e in enriched if e[2] <= 0.52 and (e[2] - e[0]) < 0.48]
    rights = [e for e in enriched if e[0] >= 0.48 and (e[2] - e[0]) < 0.48]
    if len(lefts) < 4 or len(rights) < 4:
        enriched.sort(key=lambda e: (e[1], e[0]))
        return [e[4] for e in enriched], None
    gutter = (max(e[2] for e in lefts) + min(e[0] for e in rights)) / 2
    gutter = max(0.45, min(0.55, gutter))
    spans, left_col, right_col = [], [], []
    for e in enriched:
        x0, y0, x1, y1, _ = e
        if x1 <= gutter + 0.02:
            left_col.append(e)
        elif x0 >= gutter - 0.02:
            right_col.append(e)
        else:
            spans.append(e)
    spans.sort(key=lambda e: e[1])
    left_col.sort(key=lambda e: e[1])
    right_col.sort(key=lambda e: e[1])
    ordered = []
    y_prev = -1.0
    li, ri = 0, 0
    for sp in spans:
        y_cut = sp[1]
        while li < len(left_col) and left_col[li][1] < y_cut:
            ordered.append(left_col[li][4])
            li += 1
        while ri < len(right_col) and right_col[ri][1] < y_cut:
            ordered.append(right_col[ri][4])
            ri += 1
        ordered.append(sp[4])
        y_prev = sp[3]
    while li < len(left_col):
        ordered.append(left_col[li][4])
        li += 1
    while ri < len(right_col):
        ordered.append(right_col[ri][4])
        ri += 1
    return ordered, gutter


def pdf_words(desk, record=None):
    pages = layout_pages(desk, record)
    chars = []
    spans = []
    dims = {}
    for num, page in enumerate(pages, 1):
        w, h = float(page.get("width")), float(page.get("height"))
        dims[num] = (w, h)
        raw_segments = []
        for line in page.findall(".//{*}line"):
            words = []
            for word in line.findall(".//{*}word"):
                s = norm(word.text or "")
                if not s:
                    continue
                xy = [
                    float(word.get(k)) / dim
                    for k, dim in zip(("xMin", "yMin", "xMax", "yMax"), (w, h, w, h))
                ]
                words.append((s, xy))
            if words:
                raw_segments.extend(_split_line_columns(words))
        ordered, _ = _order_page_segments(raw_segments)
        for seg in ordered:
            seg_key = object()
            for s, xy in seg:
                chars.append(s)
                spans.extend([(num, seg_key, xy)] * len(s))
    return "".join(chars), spans, dims


def unique_range_ex(flat, q):
    """Return ((start, end), approx) where multi-anchor fallback is explicitly marked approx=True."""
    if not q:
        return None, False
    pos = flat.find(q)
    if pos >= 0 and flat.find(q, pos + 1) < 0:
        return (pos, pos + len(q)), False
    if len(q) < 25:
        return None, False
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
        return (hits[0][0], hits[-1][1]), True
    return None, False


def unique_range(flat, q):
    span, _ = unique_range_ex(flat, q)
    return span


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


def overlap(a, b):
    x, y, w, h = a
    l, t, u, v = b
    return max(0, min(x + w, l + u) - max(x, l)) * max(0, min(y + h, t + v) - max(y, t))


def synctex_index(folder, main, dims, included=None):
    """Stream-parse main.synctex(.gz) once using stdlib gzip into an in-memory inverted index."""
    pdf = (folder / "build" / main).with_suffix(".pdf")
    gz = pdf.with_suffix(".synctex.gz")
    plain_st = pdf.with_suffix(".synctex")
    target = gz if gz.is_file() else (plain_st if plain_st.is_file() else None)
    if target is None:
        return None
    src_root = folder / "source"
    known = set(included) if included else None
    if known is None and src_root.is_dir():
        known = {p.relative_to(src_root).as_posix() for p in src_root.rglob("*.tex")}
    tags = {}
    unit = 1.0
    mag = 1000.0
    x_off = 0.0
    y_off = 0.0
    page = 0
    by_file_line = {}
    first_page = {}
    try:
        opener = gzip.open if target.suffix == ".gz" else open
        with opener(target, "rt", encoding="utf-8", errors="replace") as fh:
            for raw in fh:
                if not raw:
                    continue
                c0 = raw[0]
                if c0 == "I" and raw.startswith("Input:"):
                    parts = raw.rstrip("\r\n").split(":", 2)
                    if len(parts) == 3:
                        raw_p = parts[2].replace("\\", "/").replace("/./", "/")
                        while "//" in raw_p:
                            raw_p = raw_p.replace("//", "/")
                        if known:
                            matches = [
                                rel
                                for rel in known
                                if raw_p.endswith("/" + rel) or raw_p == rel
                            ]
                            if len(matches) == 1:
                                tags[parts[1]] = matches[0]
                            elif len(matches) > 1:
                                best = max(matches, key=len)
                                tags[parts[1]] = best
                elif c0 == "U" and raw.startswith("Unit:"):
                    unit = float(raw.split(":", 1)[1].strip() or 1)
                elif c0 == "M" and raw.startswith("Magnification:"):
                    mag = float(raw.split(":", 1)[1].strip() or 1000)
                elif c0 == "X" and raw.startswith("X Offset:"):
                    x_off = float(raw.split(":", 1)[1].strip() or 0)
                elif c0 == "Y" and raw.startswith("Y Offset:"):
                    y_off = float(raw.split(":", 1)[1].strip() or 0)
                elif c0 == "{":
                    num = raw[1:].strip()
                    if num.isdigit():
                        page = int(num)
                elif c0 == "}":
                    page = 0
                elif page and page in dims and tags:
                    m = _SYNCTEX_BOX.match(raw)
                    if m:
                        rel = tags.get(m[2])
                        if not rel:
                            continue
                        ln = int(m[3])
                        scale = unit * (mag / 1000.0) / _SP_PER_BP
                        w, h = dims[page]
                        x = (float(m[4]) + x_off) * scale / w
                        bottom = (float(m[5]) + y_off) * scale / h
                        bw = max(0.006, abs(float(m[6])) * scale / w)
                        bh = max(0.012, abs(float(m[7])) * scale / h)
                        if 0 <= x < 1 and 0 < bottom <= 1.02 and 0 < bw <= 1 and 0 < bh < 0.45:
                            rect = (
                                round(max(0.0, x), 4),
                                round(max(0.0, bottom - bh), 4),
                                round(min(bw, 1.0 - max(0.0, x)), 4),
                                round(min(bh, min(1.0, bottom)), 4),
                            )
                            if rect[2] > 0 and rect[3] > 0:
                                bucket = by_file_line.setdefault((rel, ln), set())
                                if len(bucket) < 16:
                                    bucket.add((page, rect))
                                prev_fp = first_page.get(rel)
                                cur_fp = (page, rect[1])
                                if prev_fp is None or cur_fp < prev_fp:
                                    first_page[rel] = cur_fp
                        continue
                    mp = _SYNCTEX_PT.match(raw)
                    if mp:
                        rel = tags.get(mp[2])
                        if not rel:
                            continue
                        ln = int(mp[3])
                        scale = unit * (mag / 1000.0) / _SP_PER_BP
                        w, h = dims[page]
                        x = (float(mp[4]) + x_off) * scale / w
                        bottom = (float(mp[5]) + y_off) * scale / h
                        if 0 <= x < 1 and 0 < bottom <= 1.02:
                            rect = (
                                round(max(0.0, x), 4),
                                round(max(0.0, bottom - 0.015), 4),
                                0.04,
                                0.015,
                            )
                            bucket = by_file_line.setdefault((rel, ln), set())
                            if len(bucket) < 16:
                                bucket.add((page, rect))
                            prev_fp = first_page.get(rel)
                            cur_fp = (page, rect[1])
                            if prev_fp is None or cur_fp < prev_fp:
                                first_page[rel] = cur_fp
    except (OSError, ValueError, EOFError):
        return None
    if not by_file_line:
        return None
    return dict(by_file_line=by_file_line, first_page=first_page)


def sync_candidates(folder, main, src, dims, *, index=None):
    pdf = (folder / "build" / main).with_suffix(".pdf")
    if not pdf.with_suffix(".synctex.gz").exists() and not pdf.with_suffix(".synctex").exists():
        return []
    first, last = src["line"], src["end"]
    lines = {first, last, (first + last) // 2, min(last, first + 1), max(first, last - 1)}
    boxes = {}
    if index is not None:
        by_fl = index["by_file_line"]
        rel = src["file"]
        for line in sorted(lines):
            hits = by_fl.get((rel, line))
            if not hits:
                # Try immediate neighbor lines (+/-1) when LaTeX emits nodes on adjacent line.
                hits = by_fl.get((rel, line + 1)) or by_fl.get((rel, line - 1))
            for page, rect in hits or ():
                boxes.setdefault((page, rect), set()).add(line)
        return [(page, list(rect), len(ls)) for (page, rect), ls in boxes.items()]
    try:
        name = (folder / "build" / src["file"]).relative_to(pdf.parent).as_posix()
        for line in sorted(lines):
            proc = subprocess.run(
                [tool("synctex"), "view", "-i", f"{line}:0:{name}", "-o", pdf.name],
                cwd=pdf.parent,
                capture_output=True,
                timeout=5,
            )
            for entry in re.split(r"(?m)(?=^Page:)", proc.stdout.decode("utf8", "replace")):
                fields = dict(re.findall(r"(?m)^(\w+):(-?[\d.]+)", entry))
                if not all(k in fields for k in ("Page", "x", "y")):
                    continue
                page = int(fields["Page"])
                if page not in dims:
                    continue
                w, h = dims[page]
                x = float(fields.get("h", fields["x"])) / w
                bottom = float(fields.get("v", fields["y"])) / h
                width = max(0.006, abs(float(fields.get("W", 0))) / w)
                height = max(0.012, abs(float(fields.get("H", 0))) / h)
                rect = (max(0, x), max(0, bottom - height), min(width, 1 - x), min(height, bottom))
                if 0 < rect[2] <= 1 and 0 < rect[3] < 0.5:
                    boxes.setdefault((page, rect), set()).add(line)
    except (ValueError, OSError, subprocess.SubprocessError):
        pass
    return [(page, list(rect), len(ls)) for (page, rect), ls in boxes.items()]


def _same_column_boxes(a, b):
    x1, _, w1, _ = a
    x2, _, w2, _ = b
    if min(x1 + w1, x2 + w2) > max(x1, x2):
        return True
    if x1 + w1 <= 0.52 and x2 + w2 <= 0.52:
        return True
    if x1 >= 0.48 and x2 >= 0.48:
        return True
    return False


def choose_candidate(candidates, anchor=None):
    scored = []
    for item in candidates:
        score = item["score"]
        if anchor and item["page"] == anchor["page"]:
            score += 10 * any(overlap(item["box"], b) for b in anchor["boxes"])
        scored.append((score, item))
    scored.sort(key=lambda pair: -pair[0])
    if not scored or scored[0][0] < 3:
        return []
    best, top = scored[0]
    tied = [r for s, r in scored if best - s < 1]
    if len(tied) > 1:
        if any(r["page"] != top["page"] for r in tied):
            return []
        if not all(_same_column_boxes(r["box"], top["box"]) for r in tied[1:]):
            return []
        boxes = sorted((r["box"] for r in tied), key=lambda b: b[1])
        x0 = min(b[0] for b in boxes)
        y0 = min(b[1] for b in boxes)
        x1 = max(b[0] + b[2] for b in boxes)
        y1 = max(b[1] + b[3] for b in boxes)
        max_gap = max(
            (boxes[i + 1][1] - (boxes[i][1] + boxes[i][3]) for i in range(len(boxes) - 1)),
            default=0,
        )
        if y1 - y0 > 0.36 or max_gap > 0.055:
            return []
        return [
            dict(
                page=top["page"],
                boxes=[[round(x0, 6), round(y0, 6), round(x1 - x0, 6), round(y1 - y0, 6)]],
                approx=True,
                confirmed=best >= 6,
            )
        ]
    return [dict(page=top["page"], boxes=[top["box"]], approx=True, confirmed=best >= 6)]


def table_locations(s, flat, spans, candidates):
    # Poppler often orders a table by column. Anchor individual cells, then include
    # the complete row bands (including short or repeated cells) within the same column.
    rows = [[norm(cell) for cell in re.split(r"(?<!\\)\|", row) if norm(cell)] for row in s.splitlines()]
    hits = []
    for row in rows:
        for cell in row:
            hit = unique_range(flat, cell) if len(cell) >= 2 else None
            if hit:
                hits.extend(spans[slice(*hit)])
    if not hits:
        return []
    pages = {}
    for page, _, xy in hits:
        pages.setdefault(page, []).append(xy)
    result = []
    for page, boxes in pages.items():
        top, bottom = min(x[1] for x in boxes), max(x[3] for x in boxes)
        x_lo, x_hi = min(x[0] for x in boxes), max(x[2] for x in boxes)
        col_left = x_hi <= 0.52
        col_right = x_lo >= 0.48

        def in_col(l, r):
            if col_left:
                return r <= 0.525
            if col_right:
                return l >= 0.475
            return True

        bands = [
            b
            for p, b, _ in candidates
            if p == page
            and top - 0.018 <= b[1] + b[3] / 2 <= bottom + 0.018
            and in_col(b[0], b[0] + b[2])
        ]
        if bands:
            top = min(top, min(b[1] for b in bands))
            bottom = max(bottom, max(b[1] + b[3] for b in bands))
        words = [
            xy
            for p, _, xy in spans
            if p == page
            and top - 0.003 <= (xy[1] + xy[3]) / 2 <= bottom + 0.003
            and in_col(xy[0], xy[2])
        ]
        if words:
            l, t = min(x[0] for x in words), min(x[1] for x in words)
            r, b = max(x[2] for x in words), max(x[3] for x in words)
            for x, y, w, h in bands:
                if w >= 0.6 * (r - l) and y >= top - 0.01 and y + h <= bottom + 0.01:
                    l, r = min(l, x), max(r, x + w)
            result.append(dict(page=page, boxes=[[l, t, r - l, b - t]]))
    return result


def map_blocks(desk, rows, *, precise=False):
    main = desk.mains[0]
    folder = desk.directory(desk.current)
    flat, spans, dims = pdf_words(desk)
    refs = []
    _, included = read_text(folder, main, refs)
    meta, counts, struct_counts = [], {}, {}
    section = ""
    for row, src in zip(rows, refs):
        s = row["text"]
        if row["heading"]:
            section = s
        q = norm(re.sub(r"^(?:Table \d*\. |(?:\d+\.)+\s*)", "", s))
        hit, is_approx = unique_range_ex(flat, q)
        locations = pdf_boxes(spans, hit)
        if is_approx and locations:
            matched_text = flat[slice(*hit)]
            ratio = difflib.SequenceMatcher(None, q[:800], matched_text[:800], autojunk=False).ratio()
            for loc in locations:
                loc["approx"] = True
                loc["confirmed"] = ratio >= 0.45
        base = digest((src["file"] + "\n" + section + "\n" + s).encode())[:16]
        counts[base] = counts.get(base, 0) + 1
        skey = (src["file"], section, src["kind"])
        struct_counts[skey] = struct_counts.get(skey, 0) + 1
        struct_id = digest(f"{skey[0]}\n{skey[1]}\n{skey[2]}\n{struct_counts[skey]}".encode())[:16]
        meta.append(
            dict(
                pid=f"{base}-{counts[base]}",
                structId=struct_id,
                section=section,
                location=locations,
                source=src,
                kind=src["kind"],
            )
        )
        if precise and src["kind"] == "paragraph" and hit and not is_approx and flat[slice(*hit)] == q:
            meta[-1]["wordSpans"] = spans[slice(*hit)]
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

    if not dims:
        return meta
    st_index = synctex_index(folder, main, dims, included)
    # Pre-bucket characters & coordinates by page to avoid O(candidates * total_chars) scans.
    page_chars_spans = {}
    for ch, (p, _, xy) in zip(flat, spans):
        page_chars_spans.setdefault(p, []).append((ch, xy))
    twocol_pages = set()
    page_cols = {}
    for page, _, xy in spans:
        c = page_cols.setdefault(page, [0, 0])
        if xy[2] <= 0.52 and (xy[2] - xy[0]) < 0.48:
            c[0] += 1
        elif xy[0] >= 0.48 and (xy[2] - xy[0]) < 0.48:
            c[1] += 1
    for page, (lc, rc) in page_cols.items():
        if lc >= 20 and rc >= 20:
            twocol_pages.add(page)

    def reading_key(page, box):
        x, y, w, h = box
        cy = y + h / 2
        if page not in twocol_pages:
            return (page, 0, cy)
        if x + w <= 0.52:
            col = 1
        elif x >= 0.48:
            col = 2
        else:
            col = 0 if cy < 0.5 else 3
        return (page, col, cy)

    for i, (row, m) in enumerate(zip(rows, meta)):
        if m["location"]:
            continue
        src = m["source"]
        candidates = sync_candidates(folder, main, src, dims, index=st_index)
        if src["kind"] == "table" and row["text"].startswith("|"):
            m["location"] = table_locations(row["text"], flat, spans, candidates)
            if m["location"]:
                continue

        def bound(items, last):
            for other in items:
                if other["location"] and not other["location"][0].get("approx"):
                    loc = other["location"][-1 if last else 0]
                    keys = [reading_key(loc["page"], b) for b in loc["boxes"]]
                    return (max if last else min)(keys)

        above, below = bound(reversed(meta[:i]), True), bound(meta[i + 1 :], False)
        ranked = []
        q = norm(row["text"])
        for page, box, votes in candidates:
            point = reading_key(page, box)
            inside = (not above or above < point) and (not below or point < below)
            match = "".join(
                c
                for c, (x, y, r, b) in page_chars_spans.get(page, ())
                if overlap(box, (x, y, r - x, b - y))
            )
            common = difflib.SequenceMatcher(None, q, match, autojunk=False).find_longest_match().size
            score = min(votes, 3) + 2 * inside + min(common, 8) + bool(match)
            if common < min(3, len(q)) and src["kind"] in ("paragraph", "heading", "box"):
                score = min(score, 4)
            if not inside and src["kind"] not in ("figure", "table"):
                score -= 6
            ranked.append(dict(page=page, box=box, score=score))
        m["candidates"] = ranked
        m["location"] = choose_candidate(ranked)
    # The caption and body of a float form a single review target.
    tables = {}
    for item in meta:
        if item["kind"] == "table":
            src = item["source"]
            tables.setdefault((src["file"], src["line"], src["end"]), []).append(item)
    for group in tables.values():
        if len(group) < 2:
            continue
        pages = {}
        for item in group:
            for loc in item["location"]:
                if not loc.get("approx"):
                    pages.setdefault(loc["page"], []).extend(loc["boxes"])
        if pages:
            for item in group:
                item["location"] = [dict(page=p, boxes=boxes) for p, boxes in pages.items()]
                item.pop("candidates", None)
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
