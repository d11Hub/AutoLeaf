"""Enrich revision groups with independent, per-version locations and paragraph context."""
import re
from difflib import SequenceMatcher
from types import SimpleNamespace
from alignment import map_blocks
from continuity import floats


def blocks(desk, record):
    cache = desk.__dict__.setdefault("_review_index", {})
    if record["id"] in cache:
        return cache[record["id"]]
    doc = SimpleNamespace(current=record, mains=desk.mains, directory=desk.directory, text=desk.text)
    text = desk.text(record, desk.mains[0])[0]
    rows = [
        dict(heading=s.strip().startswith("## "), text=s.strip().removeprefix("## "))
        for s in re.split(r"\n\s*\n", text)
        if s.strip()
    ]
    metadata = map_blocks(doc, rows)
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


def position(rows, i):
    if i is None or not rows[i]["location"]:
        return
    row = rows[i]
    point = row["location"][0]
    page = point["page"]
    y = min(x[1] for x in point["boxes"])
    bottom = max(x[1] + x[3] for x in point["boxes"])
    kind = row.get("float", {}).get("kind")
    if kind == "figure":
        # Bound the figure with its preceding text, leaving room for the full caption.
        above = [
            b[1] + b[3]
            for r in rows[:i]
            for p in r["location"]
            if p["page"] == page
            for b in p["boxes"]
            if b[1] + b[3] < y - 0.01
        ]
        y = min(y, max(above, default=0.055) + 0.012)
        below = [
            box[1]
            for r in rows[i + 1 :]
            for loc in r["location"]
            if loc["page"] == page
            for box in loc["boxes"]
            if box[1] > bottom + 0.005
        ]
        bottom = max(bottom, min(below, default=0.94) - 0.016)
    if kind == "table" and i + 1 < len(rows):
        for p in rows[i + 1]["location"]:
            if p["page"] == page and rows[i + 1]["text"].startswith("|"):
                bottom = max(bottom, max(b[1] + b[3] for b in p["boxes"]))
    return dict(page=page, y=max(0, y - 0.008), end=min(1, bottom + 0.008))


def affected(rows, edit, side):
    refkey, content = ("newLine", "after") if side else ("line", "before")
    first = edit.get(refkey, 0)
    end = first + edit[content].count("\n")
    found = []
    for i, row in enumerate(rows):
        ref = row["source"]
        if not ref:
            continue
        if ref["file"] == edit["file"] and ref["line"] <= end and first <= ref["end"]:
            if edit[content] or ref.get("kind") in ("figure", "table"):
                found.append(i)
        elif edit.get("media") and ("{" + edit["file"] + "}") in row.get("float", {}).get("body", ""):
            found.append(i)
    return found


def clips(rows, indices):
    regions = {}
    for i in sorted(indices):
        row = rows[i]
        for j, loc in enumerate(row["location"]):
            if not j and row.get("float"):
                area = position(rows, i)
            else:
                boxes = loc["boxes"]
                area = dict(
                    page=loc["page"],
                    y=max(0, min(b[1] for b in boxes) - 0.009),
                    end=min(1, max(b[1] + b[3] for b in boxes) + 0.009),
                )
            page = regions.setdefault(area["page"], dict(area))
            page["y"] = min(page["y"], area["y"])
            page["end"] = max(page["end"], area["end"])
    return [regions[p] for p in sorted(regions)]


def revision_parts(desk, versions, edits, spans):
    # Pair the complete rendered paragraphs, including splits and joins.
    texts = [[r["text"] for r in rows] for rows in versions]
    parts = []
    for edit in edits:
        affected_rows = [set(affected(rows, edit, side)) for side, rows in enumerate(versions)]
        prose = [set(), set()]
        for pair in spans:
            if not any(pair[side] & affected_rows[side] for side in (0, 1)):
                continue
            for side in (0, 1):
                for i in pair[side]:
                    row = versions[side][i]
                    src = row["source"]
                    if src and src["file"] != edit["file"] and i not in affected_rows[side]:
                        continue
                    affected_rows[side].add(i)
                    if not row["text"].startswith("$$"):
                        prose[side].add(i)
        # Repeated source hunks and a regenerated asset can describe one figure.
        if not any(affected_rows):
            continue
        for prior in parts[:]:
            if any(prior[0][k] & affected_rows[k] for k in (0, 1)):
                for k in (0, 1):
                    affected_rows[k].update(prior[0][k])
                    prose[k].update(prior[1][k])
                parts.remove(prior)
        parts.append((affected_rows, prose))
    result = []
    for indices, prose in parts:
        picked = [versions[k][min(indices[k])] for k in (1, 0) if indices[k]]
        row = picked[0]
        area = row.get("float", {}).get("name") or row.get("section") or "正文"
        boxes = [clips(rows, indices[k]) for k, rows in enumerate(versions)]
        paragraphs = [[desk.review_text(texts[k][i]) for i in sorted(prose[k])] for k in (0, 1)]
        result.append(
            dict(
                area=area,
                clips=boxes,
                paragraphs=paragraphs,
                anchors=[x[0] if x else None for x in boxes],
            )
        )
    return sorted(
        result, key=lambda p: next(((a["page"], a["y"]) for a in p["anchors"] if a), (99999, 0))
    )


def detail(desk, req):
    history = desk.available()
    lookup = {r["id"]: r for r in history + desk.round_records()}
    a, b = lookup[req["left"]], lookup[req["right"]]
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
    prior_files = {name: key for key, g in removed.items() for name in g["files"]}
    buckets = {g["ids"][0]: [] for g in groups}
    for edit in desk.differences(a, b, groups):
        bucket = edit.get("id", "file:" + edit["file"])
        if previous and "id" not in edit:
            bucket = prior_files.get(edit["file"], bucket)
        buckets.setdefault(bucket, []).append(edit)
    by_group = {g["ids"][0]: g for g in groups}
    texts = [[r["text"] for r in rows] for rows in versions]
    spans = [
        (set(range(i, j)), set(range(k, l)))
        for op, i, j, k, l in SequenceMatcher(None, *texts, autojunk=False).get_opcodes()
        if op != "equal"
    ]
    output = []
    for key, edits in buckets.items():
        group = by_group.get(key, removed.get(key, {}))
        ids = group.get("ids", [])
        parts = revision_parts(desk, versions, edits, spans)
        if not parts:
            area = "本轮无变化" if not edits else "项目排版"
            parts = [dict(area=area, clips=[[], []], anchors=[None, None], paragraphs=[[], []])]
        if consecutive and edits:
            audit = b.get("audit", {})
            pages = audit.get("changedPages", [])
            if len(pages) == 1 and not any(p["anchors"][k] for p in parts for k in (0, 1)):
                # One known changed page is safe to show in full even without SyncTeX.
                for k, count in enumerate(audit["pages"]):
                    if pages[0] <= count:
                        page = dict(page=pages[0], y=0, end=1)
                        parts[0]["anchors"][k] = page
                        parts[0]["clips"][k] = [page]
        for cid in ids or [key]:
            title = notes.get(cid) or group.get("why") or key.removeprefix("file:")
            # Linked comments share the decision, but open at their own closest region.
            ordered = parts
            anchor = comments.get(cid, {}).get("pdf")
            if anchor and len(ids) > 1 and len(parts) > 1:

                def distance(part):
                    point = part["anchors"][0] or part["anchors"][1]
                    if not point:
                        return float("inf")
                    y = anchor["boxes"][0][1]
                    return abs(point["page"] - anchor["page"]) + max(0, point["y"] - y, y - point["end"])

                ordered = sorted(parts, key=distance)
            output.append(
                dict(
                    id=key,
                    cid=cid,
                    ids=ids,
                    topic=title,
                    withdrawn=key in removed,
                    why="此项已从本轮建议稿中移除，对照展示回退效果。" if key in removed else group.get("why", ""),
                    area=ordered[0]["area"],
                    parts=ordered,
                    anchors=ordered[0]["anchors"],
                    instruction=b.get("feedback", {}).get(key, {}).get("text", ""),
                )
            )
    byid = {r["pid"]: i for i, r in enumerate(versions[1])}
    anchors = []
    for i, row in enumerate(versions[0]):
        j = byid.get(row["pid"])
        if j is not None:
            pair = [position(versions[0], i), position(versions[1], j)]
            if all(pair):
                anchors.append(pair)
    return dict(changes=output, sync=anchors, direction=desk.language()[1])
