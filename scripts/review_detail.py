"""Enrich revision groups with independent, per-version locations and paragraph context."""
import difflib
import json
import re
from pathlib import Path
from types import SimpleNamespace

from alignment import map_blocks, overlap, choose_candidate, norm, pdf_boxes
from continuity import floats
from latex_source_map import (
    extract_graphicspaths,
    plain,
    resolve_asset,
    strip_comments,
    table_rows_from_raw,
)
from quality import values, MATH, TABLE
from review_patches import explanation
from tex_base import digest

_DIFF_TOKEN_RE = re.compile(
    r"-?\d+(?:[.,]\d+)*(?:[eE][+-]?\d+)?|[A-Za-z_][A-Za-z0-9_]*|[\u4e00-\u9fff]|\s+|."
)
_PREVIEW_MEDIA_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".pdf"}
_TEX_EXTS = {".tex", ".ltx"}


def _box_col(box):
    """Classify normalized clip dict into column band: 1=left, 2=right, 0=full/span."""
    x, w = box["x"], box["w"]
    if w < 0.49 and x + w <= 0.525:
        return 1
    if w < 0.49 and x >= 0.475:
        return 2
    return 0


def _same_col_clip(a, b):
    ca, cb = _box_col(a), _box_col(b)
    if ca and cb:
        return ca == cb
    return min(a["x"] + a["w"], b["x"] + b["w"]) > max(a["x"], b["x"])


def blocks(desk, record):
    cache = desk.__dict__.setdefault("_review_index", {})
    if record["id"] in cache:
        return cache[record["id"]]
    doc = SimpleNamespace(current=record, mains=desk.mains, directory=desk.directory, text=desk.text)
    text, included = desk.text(record, desk.mains[0])
    rows = [
        dict(heading=s.strip().startswith("## "), text=s.strip().removeprefix("## "))
        for s in re.split(r"\n\s*\n", text)
        if s.strip()
    ]
    # Reuse persistent blocks_cache.json on large documents (>12 pages) to avoid repeating map_blocks.
    cache_path = desk.directory(record) / "blocks_cache.json"
    pdf_hash = record["documents"][0].get("hash", "")
    metadata = None
    if len(rows) > 80 and cache_path.is_file():
        try:
            blob = json.loads(cache_path.read_text("utf8"))
            if (
                blob.get("parserVersion") == "1.5.0"
                and blob.get("pdfHash") == pdf_hash
                and len(blob.get("meta", [])) == len(rows)
            ):
                metadata = blob["meta"]
        except (OSError, ValueError, KeyError):
            metadata = None
    if metadata is None:
        metadata = map_blocks(doc, rows, precise=len(rows) <= 80)
        if len(rows) > 80:
            try:
                from tex_base import write_json

                write_json(
                    cache_path,
                    dict(
                        parserVersion="1.5.0",
                        pdfHash=pdf_hash,
                        meta=[{k: v for k, v in m.items() if k != "wordSpans"} for m in metadata],
                    ),
                )
            except OSError:
                pass
    sources = {}
    gpaths = []
    for inc in sorted(included):
        path = desk.directory(record) / "source" / inc
        if path.is_file():
            raw_inc = path.read_bytes().decode("utf8", errors="replace")
            for gp in extract_graphicspaths(raw_inc):
                if gp not in gpaths:
                    gpaths.append(gp)
    for meta in metadata:
        if not meta.get("source"):
            continue
        src = meta["source"]
        name = src["file"]
        if name not in sources:
            raw = (desk.directory(record) / "source" / name).read_bytes().decode("utf8", errors="replace")
            offsets = [0]
            for line in raw.splitlines(True):
                offsets.append(offsets[-1] + len(line))
            sources[name] = (raw, offsets)
        raw, offsets = sources[name]
        start_idx = min(max(0, src["line"] - 1), len(offsets) - 1)
        end_idx = min(max(start_idx, src["end"]), len(offsets) - 1)
        meta["offset"] = offsets[start_idx]
        meta["raw"] = raw[meta["offset"] : offsets[end_idx]]
    figures = list(floats(desk, record))
    labels = {}
    for path in (desk.directory(record) / "build").rglob("*.aux"):
        labels.update(
            re.findall(r"\\newlabel\{([^}]+)\}\{\{([^{}]*)\}", path.read_text("utf8", errors="ignore"))
        )
    counts = {}
    for item in figures:
        k = item["kind"]
        counts[k] = counts.get(k, 0) + 1
        item["name"] = ("图 " if k == "figure" else "表 ") + labels.get(item["label"], str(counts[k]))
        assets = set()
        for raw_arg in re.findall(r"\\includegraphics(?:\[[^\]]*\])?\{([^}]+)\}", item["body"]):
            cleaned = raw_arg.strip()
            assets.add(cleaned)
            resolved = resolve_asset(item["file"], cleaned, gpaths, record["files"])
            if resolved:
                assets.add(resolved)
        item["assets"] = assets
    for row, meta in zip(rows, metadata):
        row.update(meta)
        ref = row["source"]
        if not ref:
            continue
        item = next(
            (f for f in figures if f["file"] == ref["file"] and f["start"] <= ref["line"] <= f["end"]),
            None,
        )
        if item:
            row["float"] = item
    if len(cache) >= 4:
        cache.pop(next(iter(cache)))
    cache[record["id"]] = rows
    return rows


def rectangle(page, boxes, dx=0, dy=0):
    x = max(0, min(b[0] for b in boxes) - dx)
    y = max(0, min(b[1] for b in boxes) - dy)
    right = min(1, max(b[0] + b[2] for b in boxes) + dx)
    end = min(1, max(b[1] + b[3] for b in boxes) + dy)
    return dict(page=page, x=x, y=y, w=right - x, h=end - y, end=end)


def position(rows, i, loc=None):
    row = rows[i]
    if not loc:
        if not row["location"]:
            return
        loc = row["location"][0]
    page, boxes = loc["page"], list(loc["boxes"])
    kind = row["source"].get("kind")
    if kind == "table":
        for other in rows:
            if other["source"] == row["source"]:
                boxes.extend(b for p in other["location"] if p["page"] == page for b in p["boxes"])
        return rectangle(page, boxes, 0.018, 0.011)
    if kind == "box":
        return rectangle(page, boxes, 0.032, 0.013)
    if kind == "figure":
        cap = rectangle(page, boxes)
        cap_col = _box_col(cap)

        def same_col(b):
            if cap_col == 1:
                return b[0] + b[2] <= 0.54
            if cap_col == 2:
                return b[0] >= 0.46
            return True

        others = [
            b
            for j, r in enumerate(rows)
            if i != j
            for p in r["location"]
            if p["page"] == page
            for b in p["boxes"]
            if same_col(b)
        ]
        above_vals = [b[1] + b[3] for b in others if b[1] + b[3] < cap["y"] - 0.01]
        below_vals = [b[1] for b in others if b[1] > cap["end"] + 0.005]
        if above_vals:
            top = max(above_vals)
        elif cap["y"] > 0.42 and not below_vals:
            top = max(0.05, cap["y"] - 0.38)
        else:
            top = 0.05
        if below_vals:
            end = min(below_vals)
        elif cap["end"] < 0.55 and not above_vals:
            end = min(0.95, cap["end"] + 0.38)
        else:
            end = min(0.95, cap["end"] + 0.04) if above_vals else 0.95
        if cap_col == 1:
            col_x = max(0.04, min(cap["x"], 0.065))
            col_w = min(0.495 - col_x, max(cap["w"] + 0.02, 0.42))
        elif cap_col == 2:
            col_x = max(0.505, min(cap["x"], 0.515))
            col_w = min(0.96 - col_x, max(cap["w"] + 0.02, 0.42))
        else:
            col_x, col_w = 0.065, 0.87
        boxes.append([col_x, min(top + 0.009, cap["y"]), col_w, max(0, end - top - 0.018)])
    return rectangle(page, boxes, 0.009, 0.006)


def intersects(clip, anchor):
    return clip["page"] == anchor["page"] and any(
        overlap([clip[k] for k in ("x", "y", "w", "h")], b) for b in anchor["boxes"]
    )


def affected(rows, edit, side):
    refkey, content = ("newLine", "after") if side else ("line", "before")
    first = edit.get(refkey, 0)
    text = edit[content]
    opposite = edit["before" if side else "after"]
    norm_text = text.replace("\r\n", "\n")
    if text and (
        (not text.strip() and "\n" in norm_text)
        or (opposite.strip() and norm_text.endswith("\n\n"))
    ):
        # Paragraph split/merge boundary crosses the blank line into the adjacent paragraph.
        end = first + norm_text.count("\n")
    else:
        end = first + text.rstrip("\r\n").count("\n")
    # Avoid dragging an unrelated next paragraph via a tiny stray boundary tail.
    if text and "\n\n" in text:
        head, tail = text.rsplit("\n\n", 1)
        if len(head.strip()) >= 40 and 0 < len(tail.strip()) <= 4 and "\n" not in tail:
            end = first + head.rstrip("\r\n").count("\n")
    for i, row in enumerate(rows):
        ref = row["source"]
        if edit.get("media"):
            flt = row.get("float", {})
            if edit["file"] in flt.get("assets", set()) or ("{" + edit["file"] + "}") in flt.get("body", ""):
                yield i
        if (
            not ref
            or not first
            or ref["file"] != edit["file"]
            or ref["line"] > end
            or first > ref["end"]
        ):
            continue
        # A whole-line deletion/insertion has no opposite block at its boundary.
        opposite = edit["before" if side else "after"]
        if text or (edit.get("patchId") and "\n" not in opposite):
            yield i


def clips(rows, indices, anchor=None):
    regions = []
    for i in sorted(indices):
        row = rows[i]
        locs = row["location"]
        if anchor and row.get("candidates"):
            locs = choose_candidate(row["candidates"], anchor)
        for loc in locs:
            if loc.get("approx") and not loc.get("confirmed"):
                continue
            area = position(rows, i, loc)
            if loc.get("approx"):
                area["approx"] = True
            if area not in regions:
                regions.append(area)
    # Merge vertically adjacent regions on the same page and same column.
    merged = []
    for area in sorted(regions, key=lambda a: (a["page"], _box_col(a), a["y"])):
        if (
            merged
            and merged[-1]["page"] == area["page"]
            and not merged[-1].get("approx")
            and not area.get("approx")
            and _same_col_clip(merged[-1], area)
            and area["y"] - merged[-1]["end"] <= 0.025
        ):
            prev = merged[-1]
            x0 = min(prev["x"], area["x"])
            y0 = min(prev["y"], area["y"])
            x1 = max(prev["x"] + prev["w"], area["x"] + area["w"])
            y1 = max(prev["end"], area["end"])
            merged[-1] = dict(page=prev["page"], x=x0, y=y0, w=x1 - x0, h=y1 - y0, end=y1)
        else:
            merged.append(area)
    return merged


def inline_clip(row, items, side):
    """Restrict an exact paragraph match to words touched in this approval unit."""
    if not row["location"] or not row.get("wordSpans") or not all(e.get("patchId") for e in items):
        return []
    raw = row["raw"]
    q = norm(row["text"])
    if norm(raw) != q:
        return []
    left = min(e["newStart" if side else "start"] for e in items) - row["offset"]
    right = max(e["newEnd" if side else "end"] for e in items) - row["offset"]
    if not 0 <= left <= right <= len(raw):
        return []
    start = len(norm(raw[:left]))
    end = len(norm(raw[:right]))
    # Include context for punctuation and insertion boundaries.
    if start == end:
        start, end = max(0, start - 1), min(len(q), end + 1)
    locs = pdf_boxes(row["wordSpans"], (start, end))
    return [rectangle(loc["page"], loc["boxes"], 0.009, 0.006) for loc in locs]


def location_notes(pids, group, groups):
    reasons = []
    shared = {}
    retained = group.get("retainedShared", {})
    for pid in pids:
        why = group.get("patchWhy", {}).get(pid)
        if why and why not in reasons:
            reasons.append(why)
        for g in groups:
            if g is not group and pid in g.get("patches", []):
                key = g["ids"][0]
                why = g.get("patchWhy", {}).get(pid) or explanation(g, key) or g.get("why", "")
                shared.setdefault(key, [])
                if why and why not in shared[key]:
                    shared[key].append(why)
        for key, notes in retained.get(pid, {}).items():
            shared.setdefault(key, [])
            for note in notes:
                if note and note not in shared[key]:
                    shared[key].append(note)
    return "\n".join(reasons), shared


def _apply_local_patches(row, items):
    """Apply only this approval unit's patches to a base block raw slice (in-memory isolation)."""
    if not row.get("raw") or "offset" not in row or not items or not all(e.get("patchId") for e in items):
        return None
    base_raw = row["raw"]
    off = row["offset"]
    end = off + len(base_raw)
    scoped = sorted(
        (
            e
            for e in items
            if e.get("file") == row.get("source", {}).get("file")
            and off <= e["start"] <= e["end"] <= end
        ),
        key=lambda e: (e["start"], e["end"]),
    )
    if not scoped:
        return None
    out = []
    cur = 0
    for e in scoped:
        x, y = e["start"] - off, e["end"] - off
        if x < cur or base_raw[x:y] != e["before"]:
            return None
        out.append(base_raw[cur:x])
        out.append(e["after"])
        cur = y
    out.append(base_raw[cur:])
    return "".join(out)


def _token_diff(before_text, after_text, max_tokens=160):
    """Compute compact word/CJK-level inline diff tokens with context elision."""
    b_clean = re.sub(r"\s+", " ", before_text or "").strip()
    a_clean = re.sub(r"\s+", " ", after_text or "").strip()
    if b_clean == a_clean:
        return []
    if not b_clean:
        return [dict(t="ins", v=a_clean[:500] + ("…" if len(a_clean) > 500 else ""))]
    if not a_clean:
        return [dict(t="del", v=b_clean[:500] + ("…" if len(b_clean) > 500 else ""))]
    bt = _DIFF_TOKEN_RE.findall(b_clean)
    at = _DIFF_TOKEN_RE.findall(a_clean)
    tokens = []
    matcher = difflib.SequenceMatcher(None, bt, at, autojunk=max(len(bt), len(at)) > 4000)
    ops = matcher.get_opcodes()
    for idx, (op, i, j, k, l) in enumerate(ops):
        if op == "equal":
            chunk = "".join(bt[i:j])
            if len(chunk) > 72:
                if idx == 0:
                    chunk = "…" + chunk[-32:]
                elif idx == len(ops) - 1:
                    chunk = chunk[:32] + "…"
                else:
                    chunk = chunk[:26] + " … " + chunk[-26:]
            if chunk:
                tokens.append(dict(t="eq", v=chunk))
        elif op == "delete":
            tokens.append(dict(t="del", v="".join(bt[i:j])))
        elif op == "insert":
            tokens.append(dict(t="ins", v="".join(at[k:l])))
        else:
            tokens.append(dict(t="del", v="".join(bt[i:j])))
            tokens.append(dict(t="ins", v="".join(at[k:l])))
        if len(tokens) >= max_tokens:
            tokens.append(dict(t="eq", v=" …"))
            break
    return tokens


def _table_diff(before_rows, after_rows):
    """Compute header + changed-rows-only diff with per-cell flags for tables/longtables."""
    if not before_rows and not after_rows:
        return None
    header = (after_rows or before_rows)[0]
    b_body = before_rows[1:] if len(before_rows) > 1 else []
    a_body = after_rows[1:] if len(after_rows) > 1 else []
    b_keys = ["\x1f".join(r) for r in b_body]
    a_keys = ["\x1f".join(r) for r in a_body]
    changed_rows = []
    for op, i, j, k, l in difflib.SequenceMatcher(None, b_keys, a_keys, autojunk=False).get_opcodes():
        if op == "equal":
            continue
        if op == "replace" and (j - i) == (l - k):
            for offset in range(j - i):
                br, ar = b_body[i + offset], a_body[k + offset]
                width = max(len(br), len(ar))
                cols = [
                    c
                    for c in range(width)
                    if (br[c] if c < len(br) else "") != (ar[c] if c < len(ar) else "")
                ]
                changed_rows.append(
                    dict(rowIndex=k + offset + 2, kind="mod", before=br, after=ar, changedCols=cols)
                )
        else:
            for r_idx in range(i, j):
                changed_rows.append(
                    dict(
                        rowIndex=r_idx + 2,
                        kind="del",
                        before=b_body[r_idx],
                        after=[],
                        changedCols=list(range(len(b_body[r_idx]))),
                    )
                )
            for r_idx in range(k, l):
                changed_rows.append(
                    dict(
                        rowIndex=r_idx + 2,
                        kind="add",
                        before=[],
                        after=a_body[r_idx],
                        changedCols=list(range(len(a_body[r_idx]))),
                    )
                )
    if before_rows and after_rows and before_rows[0] != after_rows[0]:
        br, ar = before_rows[0], after_rows[0]
        width = max(len(br), len(ar))
        cols = [
            c
            for c in range(width)
            if (br[c] if c < len(br) else "") != (ar[c] if c < len(ar) else "")
        ]
        changed_rows.insert(0, dict(rowIndex=1, kind="mod", before=br, after=ar, changedCols=cols))
    total = max(len(before_rows), len(after_rows))
    return dict(
        header=header,
        totalRows=total,
        changedRows=changed_rows[:40],
        truncated=len(changed_rows) > 40,
        allRows=after_rows[:60] if total <= 60 else [],
    )


def _code_diff(desk, record_pair, file, items, max_lines=60):
    """Build a compact line-level source diff for non-TeX scripts or preamble edits."""
    lines = []
    if not items:
        return lines
    base_rec = record_pair[0] if record_pair else None
    base_lines = []
    if base_rec and file in base_rec.get("files", {}):
        path = desk.directory(base_rec) / "source" / file
        if path.is_file():
            base_lines = path.read_bytes().decode("utf8", errors="replace").splitlines()
    for e in items:
        if len(lines) >= max_lines:
            break
        ln = e.get("line") or 1
        if base_lines and 1 <= ln - 1 <= len(base_lines):
            ctx_idx = ln - 2
            if ctx_idx >= 0:
                lines.append(dict(t="ctx", line=ctx_idx + 1, v=base_lines[ctx_idx][:220]))
        for idx, s in enumerate((e.get("before") or "").splitlines()):
            lines.append(dict(t="del", line=ln + idx, v=s[:220]))
        nln = e.get("newLine") or ln
        for idx, s in enumerate((e.get("after") or "").splitlines()):
            lines.append(dict(t="ins", line=nln + idx, v=s[:220]))
    return lines[:max_lines]


def _media_preview(record_pair, file):
    if not record_pair or Path(file).suffix.lower() not in _PREVIEW_MEDIA_EXTS:
        return None
    urls = []
    for rec in record_pair:
        checksum = rec.get("files", {}).get(file)
        urls.append(f"/tex/preview/{rec['id']}/{checksum}" if checksum else None)
    return urls if any(urls) else None


def _pair_moves(parts):
    """Detect same-group delete + add pairs with high text similarity and merge into op='move'."""
    dels = [i for i, p in enumerate(parts) if p.get("op") == "delete"]
    adds = [i for i, p in enumerate(parts) if p.get("op") == "add"]
    if not dels or not adds:
        return parts
    used = set()
    replacements = {}
    for di in dels:
        dp = parts[di]
        d_txt = norm(" ".join(r["text"] for r in dp["paragraphs"][0]) + " " + " ".join(dp["formulas"][0]))
        if len(d_txt) < 16:
            continue
        best_ai, best_ratio = None, 0.0
        for ai in adds:
            if ai in used:
                continue
            ap = parts[ai]
            a_txt = norm(" ".join(r["text"] for r in ap["paragraphs"][1]) + " " + " ".join(ap["formulas"][1]))
            if len(a_txt) < 16:
                continue
            ratio = difflib.SequenceMatcher(None, d_txt[:1000], a_txt[:1000], autojunk=False).ratio()
            if ratio > best_ratio:
                best_ratio, best_ai = ratio, ai
        if best_ai is not None and best_ratio >= 0.80:
            used.add(di)
            used.add(best_ai)
            ap = parts[best_ai]
            merged = dict(ap)
            merged["op"] = "move"
            merged["area"] = f"{dp['area']} → {ap['area']}" if dp["area"] != ap["area"] else ap["area"]
            merged["clips"] = [dp["clips"][0], ap["clips"][1]]
            merged["pages"] = [dp["pages"][0], ap["pages"][1]]
            merged["paragraphs"] = [dp["paragraphs"][0], ap["paragraphs"][1]]
            merged["formulas"] = [dp["formulas"][0], ap["formulas"][1]]
            merged["anchors"] = [dp["anchors"][0], ap["anchors"][1]]
            merged["patches"] = list(dict.fromkeys(dp["patches"] + ap["patches"]))
            merged["direct"] = dp["direct"] or ap["direct"]
            merged["moveFrom"] = dp["source"]
            # Suppress false formula/table change warnings when content moved unchanged.
            merged["major"] = [
                m
                for m in merged.get("major", [])
                if not (
                    m == "公式内容变化"
                    and values(" ".join(dp["formulas"][0]), MATH)
                    == values(" ".join(ap["formulas"][1]), MATH)
                )
            ]
            if best_ratio < 0.99:
                before_str = "\n".join(r["text"] for r in dp["paragraphs"][0])
                after_str = "\n".join(r["text"] for r in ap["paragraphs"][1])
                merged["textDiff"] = _token_diff(before_str, after_str)
            else:
                merged["textDiff"] = []
            replacements[best_ai] = merged
    out = []
    for idx, p in enumerate(parts):
        if idx in replacements:
            out.append(replacements[idx])
        elif idx not in used:
            out.append(p)
    return out


def revision_parts(
    desk,
    versions,
    edits,
    anchor,
    group,
    groups,
    *,
    record_pair=None,
    isolated=False,
    page_changes=(),
):
    # Skip pure EOL-only edits unless the entire approval unit is EOL-only.
    content_edits = [e for e in edits if not e.get("eolOnly")]
    if content_edits:
        edits = content_edits
    # File-level historical diffs may join several consecutive, unrelated paragraphs.
    expanded = []
    for edit in edits:
        old, new = edit["before"].splitlines(), edit["after"].splitlines()
        if not edit.get("patchId") and len(old) == len(new) > 1 and edit.get("line"):
            expanded.extend(
                dict(edit, line=edit["line"] + i, newLine=edit["newLine"] + i, before=x, after=y)
                for i, (x, y) in enumerate(zip(old, new))
                if x != y
            )
        else:
            expanded.append(edit)
    # Merge edits that touch overlapping blocks on either the before or after side.
    clusters = []  # [file, [set_before, set_after], items]
    for edit in expanded:
        cur = [set(affected(rows, edit, k)) for k, rows in enumerate(versions)]
        if not any(cur):
            # Cluster adjacent non-block edits (preamble, \input, scripts, standalone media) in the same file.
            ln = edit.get("line") or edit.get("newLine") or 0
            merged_raw = False
            for c in reversed(clusters):
                if c[0] == edit["file"] and not any(c[1]):
                    last_ln = max(
                        (e.get("line") or e.get("newLine") or 0) + e.get("before", "").count("\n")
                        for e in c[2]
                    )
                    if edit.get("media") or edit.get("binary") or abs(ln - last_ln) <= 8:
                        c[2].append(edit)
                        merged_raw = True
                        break
            if not merged_raw:
                clusters.append([edit["file"], cur, [edit]])
            continue
        hits = [
            c
            for c in clusters
            if c[0] == edit["file"] and any(c[1][k] & cur[k] for k in (0, 1))
        ]
        if not hits:
            clusters.append([edit["file"], cur, [edit]])
        else:
            head = hits[0]
            for k in (0, 1):
                head[1][k].update(cur[k])
            head[2].append(edit)
            for extra in hits[1:]:
                for k in (0, 1):
                    head[1][k].update(extra[1][k])
                head[2].extend(extra[2])
                clusters.remove(extra)
    # Iteratively attach pure inserted/deleted blocks immediately adjacent to an edited block
    # in the same section & same approval unit (handles 1->3 split and 2->1 merge cleanly).
    changed_flag = True
    while changed_flag:
        changed_flag = False
        i = 0
        while i < len(clusters):
            file, sides, items = clusters[i]
            attached = False
            if not sides[0] and sides[1]:
                lo, hi = min(sides[1]), max(sides[1])
                sec = versions[1][lo].get("section")
                for j, prev in enumerate(clusters):
                    if j != i and prev[0] == file and prev[1][1]:
                        p_lo, p_hi = min(prev[1][1]), max(prev[1][1])
                        if (p_hi + 1 == lo or hi + 1 == p_lo) and versions[1][p_hi].get("section") == sec:
                            prev[1][1].update(sides[1])
                            prev[2].extend(items)
                            clusters.pop(i)
                            attached = True
                            changed_flag = True
                            break
            elif not sides[1] and sides[0]:
                lo, hi = min(sides[0]), max(sides[0])
                sec = versions[0][lo].get("section")
                for j, prev in enumerate(clusters):
                    if j != i and prev[0] == file and prev[1][0]:
                        p_lo, p_hi = min(prev[1][0]), max(prev[1][0])
                        if (p_hi + 1 == lo or hi + 1 == p_lo) and versions[0][p_hi].get("section") == sec:
                            prev[1][0].update(sides[0])
                            prev[2].extend(items)
                            clusters.pop(i)
                            attached = True
                            changed_flag = True
                            break
            if not attached:
                i += 1
    result = []
    for file, sides, items in clusters:
        indices = tuple(tuple(sorted(s)) for s in sides)
        boxes = [clips(rows, indices[k], anchor if not k else None) for k, rows in enumerate(versions)]
        for k, rows in enumerate(versions):
            if len(indices[k]) == 1 and len(indices[1 - k]) <= 1:
                boxes[k] = inline_clip(rows[indices[k][0]], items, k) or boxes[k]
        direct = bool(anchor and any(intersects(c, anchor) for c in boxes[0]))
        picked = [versions[k][indices[k][0]] for k in (1, 0) if indices[k]]
        row = picked[0] if picked else {}
        src = row.get("source", {})
        ext = Path(file).suffix.lower()
        is_media = any(e.get("media") for e in items) or ext in _PREVIEW_MEDIA_EXTS
        is_code = (not any(indices)) and (ext not in _TEX_EXTS) and not is_media
        is_tex_unmapped = (not any(indices)) and (ext in _TEX_EXTS) and not is_media
        is_preamble = False
        if is_tex_unmapped:
            # Only edits strictly before \begin{document} in the main file count as preamble.
            if file == desk.mains[0] and record_pair:
                main_path = desk.directory(record_pair[0]) / "source" / file
                if main_path.is_file():
                    m_txt = main_path.read_text("utf-8-sig", errors="replace")
                    bd = m_txt.find(r"\begin{document}")
                    bd_line = m_txt.count("\n", 0, bd) + 1 if bd >= 0 else 0
                    first_ln = items[0].get("line") or items[0].get("newLine") or 0
                    if bd_line and first_ln <= bd_line:
                        is_preamble = True
            elif file == desk.mains[0] and (items[0].get("line") or 999) <= 40:
                is_preamble = True
        if is_media:
            op = "media"
        elif is_code:
            op = "code"
        elif is_preamble:
            op = "preamble"
        elif is_tex_unmapped:
            op = "unmapped"
        elif indices[0] and not indices[1]:
            op = "delete"
        elif indices[1] and not indices[0]:
            op = "add"
        else:
            op = "modify"
        area = (
            row.get("float", {}).get("name")
            or row.get("section")
            or (
                {
                    "table": "独立表格",
                    "box": "文本框",
                    "equation": "公式",
                    "verbatim": "代码块",
                    "list": "列表",
                    "glossary": "符号表",
                }.get(src.get("kind"), "正文")
                if row
                else (
                    file
                    if is_code or is_media
                    else ("导言区与全局排版" if is_preamble else f"{file} (正文未索引)")
                )
            )
        )
        paragraphs = [
            [
                desk.review_text(rows[i]["text"])
                for i in indices[k]
                if not rows[i]["text"].startswith("$$")
            ]
            for k, rows in enumerate(versions)
        ]
        formulas = [
            [
                rows[i]["text"]
                for i in indices[k]
                if rows[i]["text"].startswith("$$") or rows[i].get("kind") == "equation"
            ]
            for k, rows in enumerate(versions)
        ]
        pids = [e["patchId"] for e in items if e.get("patchId")]
        summary, shared = location_notes(pids, group, groups)
        before_raw = "".join(versions[0][i].get("raw", "") for i in indices[0])
        after_raw = "".join(versions[1][i].get("raw", "") for i in indices[1])
        # Compute per-group isolated raw when this approval unit shares a block with other groups.
        isolated_after_raw = None
        if isolated and op == "modify" and len(indices[0]) == 1 and pids:
            isolated_after_raw = _apply_local_patches(versions[0][indices[0][0]], items)
        eff_after_raw = isolated_after_raw if isolated_after_raw is not None else after_raw
        major = []
        if values(before_raw, MATH) != values(eff_after_raw, MATH):
            major.append("公式内容变化")
        if values(before_raw, TABLE) != values(eff_after_raw, TABLE):
            major.append("数据表变化")
        if sum(len(e.get("before", "")) for e in items) >= 120:
            major.append("大段删改")
        # Structured diffs for fast 5-second scanning.
        kind = src.get("kind", "file")
        text_diff = []
        table_diff = None
        table_digest = [None, None]
        code_diff = []
        media_preview = None
        if op == "media":
            media_preview = _media_preview(record_pair, file)
        elif op in ("code", "preamble", "unmapped"):
            code_diff = _code_diff(desk, record_pair, file, items)
        elif kind == "table":
            b_tbl = table_rows_from_raw(before_raw)
            a_tbl = table_rows_from_raw(eff_after_raw)
            if b_tbl or a_tbl:
                table_digest = [
                    digest(json.dumps(b_tbl, ensure_ascii=False).encode())[:16],
                    digest(json.dumps(a_tbl, ensure_ascii=False).encode())[:16],
                ]
                table_diff = _table_diff(b_tbl, a_tbl)
        elif kind == "figure":
            # Figures are reviewed visually via PDF crops; only diff human-readable captions, never raw TikZ code.
            b_plain = "\n".join(r["text"] for r in paragraphs[0])
            a_plain = "\n".join(r["text"] for r in paragraphs[1])
            text_diff = _token_diff(b_plain, a_plain)
        elif kind != "equation":
            if isolated_after_raw is not None:
                b_plain = plain(strip_comments(before_raw))
                a_plain = plain(strip_comments(isolated_after_raw))
            else:
                b_plain = "\n".join(r["text"] for r in paragraphs[0])
                a_plain = "\n".join(r["text"] for r in paragraphs[1])
            text_diff = _token_diff(b_plain, a_plain)
        result.append(
            dict(
                op=op,
                area=area,
                section=row.get("section") or ("导言区与文件" if op in ("code", "preamble", "media") else "正文前或未分节"),
                kind=kind,
                direct=direct,
                major=major,
                pages=[sorted({box["page"] for box in side}) for side in boxes],
                clips=boxes,
                paragraphs=paragraphs,
                formulas=formulas,
                textDiff=text_diff,
                tableDiff=table_diff,
                tableDigest=table_digest,
                codeDiff=code_diff,
                mediaPreview=media_preview,
                changedPages=list(page_changes[:8]) if op == "preamble" else [],
                patches=pids,
                patchWhy=summary,
                shared=shared,
                source=dict(
                    file=file,
                    line=items[0].get("line"),
                    newLine=items[0].get("newLine"),
                    end=max((e.get("line") or 0) + e.get("before", "").count("\n") for e in items),
                    newEnd=max((e.get("newLine") or 0) + e.get("after", "").count("\n") for e in items),
                    block=src,
                ),
                anchors=[x[0] if x else None for x in boxes],
            )
        )
    return _pair_moves(result)


def detail(desk, req, pair=None):
    history = desk.available()
    lookup = {r["id"]: r for r in history + desk.round_records()}
    a, b = pair or (lookup[req["left"]], lookup[req["right"]])
    previous = a["id"] in b.get("rounds", [])
    consecutive = b in history and a in history and history.index(b) == history.index(a) + 1
    groups = desk.groups(b) if consecutive or previous else []
    versions = [blocks(desk, r) for r in (a, b)]
    comments = {c["comment_id"]: c for c in desk.server_state.read_comments()[1]["comments"]}
    notes = {key: c["body"] for key, c in comments.items()}
    notes.update(b.get("originalNotes", {}))
    removed = {}
    if previous:
        notes = {**a.get("originalNotes", {}), **notes}
        active = {cid for g in groups for cid in g["ids"]}
        removed = {
            "withdrawn:" + g["ids"][0]: g for g in desk.groups(a) if not active.intersection(g["ids"])
        }
    prior_files = {name: key for key, g in removed.items() for name in g.get("files", [])}
    buckets = {g["ids"][0]: [] for g in groups}
    buckets.update({key: [] for key in removed})
    for edit in desk.differences(a, b, groups):
        if previous and edit.get("unowned"):
            continue
        keys = edit.get("groupIds") or [
            edit.get("id", prior_files.get(edit["file"], "file:" + edit["file"]))
        ]
        for key in keys:
            buckets.setdefault(key, []).append(edit)
    by_group = {g["ids"][0]: g for g in groups}
    page_changes = b.get("audit", {}).get("changedPages", []) if consecutive else []
    isolated_mode = b.get("baseId") == a["id"]
    output = []
    for key, edits in buckets.items():
        group = by_group.get(key, removed.get(key, {}))
        ids = group.get("ids", [])
        for cid in ids or [key]:
            title = notes.get(cid) or group.get("why") or key.removeprefix("file:")
            anchor = b.get("originalAnchors", {}).get(cid, comments.get(cid, {}).get("pdf"))
            scope = (
                "local"
                if anchor or comments.get(cid, {}).get("target_type") not in ("document", None)
                else "global"
            )
            response = group.get("responses", {}).get(cid)
            response_only = bool(response and not group.get("patches") and not group.get("files"))
            if previous:
                # The frozen anchor refers to the official base, never to a previous proposal PDF.
                anchor = None
            if anchor and anchor.get("hash") and anchor["hash"] != a["documents"][0]["hash"]:
                anchor = None
            origin = (
                rectangle(anchor["page"], anchor["boxes"]) if anchor and anchor.get("boxes") else None
            )
            parts = revision_parts(
                desk,
                versions,
                edits,
                anchor if origin else None,
                group,
                groups,
                record_pair=(a, b),
                isolated=isolated_mode,
                page_changes=page_changes,
            )
            prev_resp = (
                next(
                    (g.get("responses", {}).get(cid) for g in desk.groups(a) if cid in g.get("ids", [])),
                    None,
                )
                if previous
                else None
            )
            unchanged_resp = bool(
                previous
                and response_only
                and key not in removed
                and prev_resp == response
                and (response or {}).get("status") != "needsDecision"
            )
            unchanged_in_round = bool(
                (previous and not edits and key not in removed and not response_only) or unchanged_resp
            )
            if not parts:
                hint = edits[0] if edits and (len(edits) == 1 or group.get("patches")) else {}
                missing = [e["patchId"] for e in edits if e.get("patchId")]
                summary, shared = location_notes(missing, group, groups)
                fallback_area = (
                    "AI 核对答复"
                    if response_only
                    else ("本轮无变化" if not edits else ("局部位置待确认" if origin else "项目排版"))
                )
                if unchanged_in_round and not response_only:
                    # Preserve human-readable chapter/section/float area from proposal b's indexed blocks.
                    b_patch = next(
                        (p for p in b.get("patches", []) if p.get("patchId") in set(group.get("patches", []))),
                        None,
                    )
                    if b_patch:
                        b_line = b_patch.get("newLine") or b_patch.get("line", 1)
                        matched_row = next(
                            (
                                r
                                for r in versions[1]
                                if r.get("source", {}).get("file") == b_patch["file"]
                                and r["source"]["line"] <= b_line <= r["source"]["end"]
                            ),
                            None,
                        )
                        if matched_row:
                            fallback_area = (
                                matched_row.get("float", {}).get("name")
                                or matched_row.get("section")
                                or f"{b_patch['file']}:L{b_line}"
                            )
                        else:
                            fallback_area = f"{b_patch['file']}:L{b_line}"
                    elif group.get("files"):
                        fallback_area = group["files"][0]
                parts = [
                    dict(
                        op="responseOnly" if response_only else ("unchanged" if unchanged_in_round else "preamble"),
                        area=fallback_area,
                        clips=[[], []],
                        section="其他",
                        kind="file",
                        pages=[[], []],
                        major=[],
                        direct=bool(origin),
                        anchors=[None, None],
                        paragraphs=[[], []],
                        formulas=[[], []],
                        textDiff=[],
                        tableDiff=None,
                        tableDigest=[None, None],
                        codeDiff=[],
                        mediaPreview=None,
                        changedPages=list(page_changes[:8]) if edits else [],
                        shared=shared,
                        patchWhy=summary,
                        patches=missing,
                        source=dict(
                            file=hint.get("file"), line=hint.get("line"), newLine=hint.get("newLine")
                        ),
                    )
                ]
            if not origin:
                parts.sort(key=lambda p: (p["source"].get("file") or "", p["source"].get("line") or 0))
            else:
                parts.sort(key=lambda p: not p["direct"])
            for part in parts:
                part["relation"] = (
                    ("direct" if part["direct"] else "linked") if scope == "local" else "global"
                )
                part["originBox"] = origin if part["direct"] else None
                op = part.get("op", "modify")
                if part["originBox"] and not part["clips"][1] and op != "delete":
                    part["anchors"][0] = origin
                if op == "delete":
                    located = bool(part["clips"][0])
                    approx = any(b.get("approx") for b in part["clips"][0])
                elif op in ("code", "media", "responseOnly", "unchanged"):
                    located = True
                    approx = False
                elif op == "preamble":
                    located = True
                    approx = False
                elif op == "unmapped":
                    # Never fake high-confidence PDF location when body .tex edits have empty clips!
                    located = False
                    approx = False
                elif op == "move":
                    located = bool(part["clips"][0] and part["clips"][1])
                    approx = any(b.get("approx") for b in part["clips"][0] + part["clips"][1])
                else:
                    located = bool(part["clips"][1])
                    approx = any(b.get("approx") for b in part["clips"][1])
                part["status"] = "located" if located else "unconfirmed"
                # Only genuinely unlocated items trigger "定位待确认" alarm (never approx_confirmed!).
                if edits and op in ("modify", "add", "move", "delete", "unmapped") and not located:
                    if "定位待确认" not in part["major"]:
                        part["major"].append("定位待确认")
                if consecutive and any(
                    intersects(box, dict(page=r["page"], boxes=[r["box"]]))
                    for box in part["clips"][1]
                    for r in b.get("audit", {}).get("layoutRisks", [])
                ):
                    part["major"].append("新增版式风险")
                part["confidence"] = (
                    "source"
                    if op in ("code", "preamble")
                    else (("medium" if approx else "high") if located else "unknown")
                )
            output.append(
                dict(
                    id=key,
                    cid=cid,
                    ids=ids,
                    topic=title,
                    scope=scope,
                    response=response,
                    responseOnly=response_only,
                    withdrawn=key in removed,
                    unchangedInRound=unchanged_in_round,
                    why="此项已从本轮建议稿中移除，对照展示回退效果。" if key in removed else explanation(group, cid),
                    groupWhy=group.get("why", "")
                    if len(ids) > 1 and cid == ids[0] and not explanation(group, cid)
                    else "",
                    area=parts[0]["area"],
                    parts=parts,
                    anchors=parts[0]["anchors"],
                    originBox=origin,
                    status=parts[0]["status"],
                    confidence=parts[0]["confidence"],
                    instruction=(
                        b.get("feedbackHistory", {}).get(cid) or [b.get("feedback", {}).get(key, {})]
                    )[-1].get("text", ""),
                )
            )
    byid = {r["pid"]: i for i, r in enumerate(versions[1])}
    bystruct = {}
    for i, r in enumerate(versions[1]):
        if r.get("structId"):
            bystruct.setdefault(r["structId"], i)
    anchors = []
    seen_pairs = set()
    for i, row in enumerate(versions[0]):
        j = byid.get(row["pid"])
        if j is None and row.get("structId"):
            j = bystruct.get(row["structId"])
        if j is not None:
            pair_pos = [position(versions[0], i), position(versions[1], j)]
            if all(pair_pos):
                key_pair = (pair_pos[0]["page"], round(pair_pos[0]["y"], 3), pair_pos[1]["page"], round(pair_pos[1]["y"], 3))
                if key_pair not in seen_pairs:
                    seen_pairs.add(key_pair)
                    anchors.append(pair_pos)
    for ch in output:
        for part in ch["parts"]:
            if all(part["anchors"]):
                p0, p1 = part["anchors"]
                key_pair = (p0["page"], round(p0["y"], 3), p1["page"], round(p1["y"], 3))
                if key_pair not in seen_pairs:
                    seen_pairs.add(key_pair)
                    anchors.append([p0, p1])
    return dict(
        changes=output,
        impact=b.get("audit", {}).get("impact") if consecutive else None,
        pageChanges=page_changes,
        sync=anchors,
        direction=desk.language()[1],
        hasTranslations=bool(desk.translations),
    )
