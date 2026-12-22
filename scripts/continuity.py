"""Durable comment states and conservative PDF re-anchoring across project snapshots."""
import re
import subprocess
from uuid import uuid4
from alignment import pdf_words, pdf_boxes, norm, overlap
from latex_source_map import reverse_sync, extract_graphicspaths, resolve_asset
from tex_base import digest, ensure, tool, write_json


def pdf_path(desk, r):
    return desk.directory(r) / "build" / r["documents"][0]["pdf"]


def page_hash(path, n):
    proc = subprocess.run(
        [tool("pdftoppm"), "-r", "120", "-singlefile", "-f", str(n), "-l", str(n), str(path)],
        capture_output=True,
        timeout=24,
    )
    if proc.returncode or not proc.stdout.startswith(b"P6"):
        return None
    return digest(proc.stdout)


def forward(desk, record, file, line):
    path = pdf_path(desk, record)
    try:
        name = (desk.directory(record) / "build" / file).relative_to(path.parent).as_posix()
        data = subprocess.run(
            [tool("synctex"), "view", "-i", f"{line}:0:{name}", "-o", path.name],
            cwd=path.parent,
            capture_output=True,
            timeout=6,
        )
        fields = dict(
            re.findall(
                r"^(\w+):([0-9.]+)", data.stdout.decode("utf8", "replace").split("before:")[0], re.M
            )
        )
        return int(fields["Page"]), float(fields["x"]), float(fields["y"])
    except (KeyError, ValueError, OSError, subprocess.SubprocessError):
        return None


FLOAT = re.compile(
    r"\\begin\{(figure\*?|table\*?|sidewaysfigure\*?|sidewaystable\*?|longtblr)\}.*?\\end\{\1\}",
    re.S,
)


def floats(desk, record):
    for file in sorted(desk.text(record, desk.mains[0])[1]):
        raw = (desk.directory(record) / "source" / file).read_text("utf-8-sig")
        for m in FLOAT.finditer(raw):
            body = m[0]
            env = m[1]
            label_val = ""
            if env == "longtblr":
                lm = re.search(r"\blabel\s*=\s*\{?([^,\]}]+)\}?", body[:400])
                if lm:
                    label_val = lm[1].strip()
            if not label_val:
                # Prefer the outer/last \label (avoids picking a subfigure's \label before parent \caption).
                all_labels = re.findall(r"\\label\{([^}]+)\}", body)
                if all_labels:
                    label_val = all_labels[-1]
            start = raw.count("\n", 0, m.start()) + 1
            kind = "figure" if env.startswith(("figure", "sidewaysfigure")) else "table"
            yield dict(
                file=file,
                start=start,
                end=start + body.count("\n"),
                label=label_val,
                body=body,
                kind=kind,
            )


def moved_region(desk, old, new, pdf, dims, old_dims):
    hint = reverse_sync(desk.directory(old), desk.mains[0], pdf, desk.text(old, desk.mains[0])[1])
    if not hint:
        return None
    here = [
        g
        for g in floats(desk, old)
        if g["file"] == hint["file"] and g["start"] <= hint["line"] <= g["end"] and g["label"]
    ]
    if len(here) != 1:
        return None
    g = here[0]
    there = [h for h in floats(desk, new) if h["label"] == g["label"]]
    if len(there) != 1 or there[0]["body"] != g["body"]:
        return None
    old_gp = extract_graphicspaths(
        (desk.directory(old) / "source" / desk.mains[0]).read_text("utf-8-sig", errors="replace")
    )
    new_gp = extract_graphicspaths(
        (desk.directory(new) / "source" / desk.mains[0]).read_text("utf-8-sig", errors="replace")
    )
    for asset in re.findall(r"\\includegraphics(?:\[[^\]]*\])?\{([^}]+)\}", g["body"]):
        old_resolved = resolve_asset(g["file"], asset, old_gp, old["files"]) or asset
        new_resolved = resolve_asset(there[0]["file"], asset, new_gp, new["files"]) or asset
        if not old["files"].get(old_resolved) or old["files"][old_resolved] != new["files"].get(
            new_resolved
        ):
            return None
    a = forward(desk, old, g["file"], hint["line"])
    b = forward(desk, new, there[0]["file"], there[0]["start"] + hint["line"] - g["start"])
    if not a or not b or a[0] != pdf["page"] or b[0] not in dims or old_dims.get(a[0]) != dims[b[0]]:
        return None
    w, h = dims[b[0]]
    shifted = [[x + (b[1] - a[1]) / w, y + (b[2] - a[2]) / h, r, t] for x, y, r, t in pdf["boxes"]]
    if any(x < 0 or y < 0 or x + r > 1 or y + t > 1 for x, y, r, t in shifted):
        return None
    point = [pdf["point"][0] + b[1] - a[1], pdf["point"][1] + b[2] - a[2]]
    check = reverse_sync(
        desk.directory(new),
        desk.mains[0],
        dict(page=b[0], point=point),
        desk.text(new, desk.mains[0])[1],
    )
    if (
        not check
        or check["file"] != there[0]["file"]
        or not there[0]["start"] <= check["line"] <= there[0]["end"]
    ):
        return None
    return dict(pdf, page=b[0], point=point, boxes=shifted)


def moved_text(pdf, quote, words):
    flat, spans, dims = words
    q = norm(quote)
    if len(q) < 7 or flat.count(q) != 1 or re.search(r"[=<>±−+%]", quote):
        return None
    start = flat.index(q)
    end = start + len(q)
    if start and spans[start - 1][2] is spans[start][2]:
        return None
    if end < len(flat) and spans[end - 1][2] is spans[end][2]:
        return None
    hits = pdf_boxes(spans, (start, end))
    if len(hits) != 1 or not 0 < len(hits[0]["boxes"]) <= 150:
        return None
    item = hits[0]
    w, h = dims[item["page"]]
    x, y, r, t = item["boxes"][0]
    return dict(pdf, **item, point=[(x + r / 2) * w, (y + t / 2) * h])


def stamp_context(comment, rows):
    pdf = comment.get("pdf", {})
    q = norm(comment.get("quote", ""))
    if not q or pdf.get("mode") != "text":
        return
    choices = []
    for row in rows:
        text = norm(row["text"])
        if q not in text:
            continue
        score = sum(
            overlap(b, a)
            for loc in row["location"]
            if loc["page"] == pdf["page"]
            for b in loc["boxes"]
            for a in pdf["boxes"]
        )
        if score:
            choices.append((score, text, row.get("section", "")))
    if not choices:
        return
    _, text, section = max(choices)
    comment.update(paragraph_hash=digest(text.encode()), section_heading=section)
    if text.count(q) == 1:
        i = text.index(q)
        comment.update(prefix=text[max(0, i - 24) : i], suffix=text[i + len(q) : i + len(q) + 24])


def candidates(comment, words, rows):
    """Score each occurrence separately. Poppler can pack a whole CJK run in one word."""
    flat, spans, dims = words
    q = norm(comment.get("quote", ""))
    if not q or re.search(r"[=<>±−+%]", comment["quote"]):
        return []
    hits = []
    for match in re.finditer(re.escape(q), flat):
        start, end = match.span()
        if spans[start][0] != spans[end - 1][0]:
            continue
        sliced = []
        for j in range(start, end):
            page, line, box = spans[j]
            a, b = j, j + 1
            while a and spans[a - 1][2] is box:
                a -= 1
            while b < len(flat) and spans[b][2] is box:
                b += 1
            if (a < start or b > end) and not re.fullmatch("[一-鿿]+", q):
                break
            x, y, r, t = box
            step = (r - x) / (b - a)
            sliced.append((page, line, [x + step * (j - a), y, x + step * (j - a + 1), t]))
        if len(sliced) != len(q):
            continue
        item = pdf_boxes(sliced, (0, len(q)))[0]
        if len(item["boxes"]) > 150:
            continue
        w, h = dims[page]
        x, y, r, t = item["boxes"][0]
        pdf = dict(comment["pdf"], **item, point=[(x + r / 2) * w, (y + t / 2) * h])
        probe = dict(pdf=pdf, quote=comment["quote"])
        stamp_context(probe, rows)
        fingerprint = bool(
            comment.get("paragraph_hash") and probe.get("paragraph_hash") == comment["paragraph_hash"]
        )
        before, after = norm(comment.get("prefix", ""))[-12:], norm(comment.get("suffix", ""))[:12]
        matched = sum(
            len(s)
            for s, hit in (
                (before, flat[:start].endswith(before)),
                (after, flat[end:].startswith(after)),
            )
            if hit
        )
        score = (
            matched
            + 16 * fingerprint
            + 2
            * bool(
                comment.get("section_heading")
                and comment["section_heading"] == probe.get("section_heading")
            )
        )
        hits.append(
            dict(
                pdf=pdf,
                score=score,
                high=fingerprint and matched >= 6,
                excerpt=flat[max(0, start - 14) : end + 14],
                section=probe.get("section_heading", ""),
            )
        )
    hits.sort(key=lambda c: -c["score"])
    return hits


def archive(desk, req):
    code, p = desk.server_state.read_comments()
    cid = req["id"]
    ensure(
        code == 200 and req["revision"] == p["revision"] and req["current"] == desk.current["id"],
        "版本或批注已变化，请刷新。",
    )
    ensure(any(c["comment_id"] == cid for c in p["comments"]), "批注不存在。")
    ensure(cid not in (desk.records["proposal"] or {}).get("results", {}), "该批注有待审修改，请先处理建议稿。")
    previous = desk.selection()
    receipts = desk.records["receipts"]
    status = receipts.get(cid, {}).get("resolution")
    ensure((status in ("closed", "applied")) == bool(req["reopen"]), "状态已变化，请刷新。")
    if req["reopen"]:
        receipts.pop(cid, None)
    else:
        receipts[cid] = dict(resolution="closed", label=desk.current["label"], why="作者关闭批注")
    # Change the revision as well so an outstanding checkout cannot resolve a closed note.
    code, out = desk.server_state.write_comments(p["comments"], p["revision"], desk.payload({}))
    ensure(code == 200, "写入批注失败。")
    if desk.records["proposal"]:
        desk.records["proposal"]["revision"] = out["revision"]
    write_json(desk.db, desk.records)
    desk.updates = uuid4().hex
    if previous is not None:
        chosen = [i for i in previous if i != cid]
        if req["reopen"]:
            chosen.append(cid)
        desk.select(dict(ids=chosen, revision=out["revision"], version=desk.current["version"]))
    return migrate(desk)


def migrate(desk):
    if not desk.current or not desk.server_state:
        return {}
    code, packet = desk.server_state.read_comments()
    if code != 200:
        return {}
    doc = desk.current["documents"][0]
    history = {r["documents"][0]["hash"]: r for r in desk.records["history"]}
    oldpages = {}
    words = {}
    changed = {}
    notes = packet["comments"]
    pending = {}

    def indexed(r):
        if r["id"] not in words:
            words[r["id"]] = pdf_words(desk, r)
        return words[r["id"]]

    for c in notes:
        pdf = c.get("pdf")
        cid = c["comment_id"]
        if not pdf or pdf["hash"] == doc["hash"] or c["file"] != desk.mains[0]:
            continue
        if desk.records["receipts"].get(cid, {}).get("resolution") in ("applied", "closed"):
            continue
        old = history.get(pdf["hash"])
        if not old:
            continue
        key = (old["id"], pdf["page"])
        try:
            if key not in oldpages:
                a = page_hash(pdf_path(desk, old), pdf["page"])
                oldpages[key] = bool(a and a == page_hash(pdf_path(desk, desk.current), pdf["page"]))
            if oldpages[key]:
                updated = pdf
                reason = "页面一致"
            elif pdf["mode"] == "text":
                updated = moved_text(pdf, c.get("quote", ""), indexed(desk.current))
                reason = "唯一选文"
                if not updated:
                    from review_detail import blocks

                    context = dict(c)
                    if not context.get("paragraph_hash"):
                        stamp_context(context, blocks(desk, old))
                    hits = candidates(context, indexed(desk.current), blocks(desk, desk.current))
                    if (
                        hits
                        and hits[0]["high"]
                        and (len(hits) == 1 or hits[0]["score"] > hits[1]["score"] + 3)
                    ):
                        updated = hits[0]["pdf"]
                        reason = "上下文与段落指纹"
                    elif hits and hits[0]["score"] >= 4:
                        pending[cid] = dict(
                            old=pdf,
                            version=desk.current["id"],
                            options=[
                                dict(hit, pdf=dict(hit["pdf"], hash=doc["hash"]))
                                for hit in hits[:4]
                                if hit["score"] >= 4
                            ],
                        )
            else:
                updated = moved_region(
                    desk, old, desk.current, pdf, indexed(desk.current)[2], indexed(old)[2]
                )
                reason = "图表标签"
        except (ValueError, OSError, subprocess.SubprocessError, KeyError, IndexError):
            continue
        if updated:
            c.update(pdf=dict(updated, hash=doc["hash"]), content_hash="")
            if pdf["mode"] == "text":
                stamp_context(c, desk.bilingual()[0])
            changed[cid] = dict(reason=reason, previous=pdf, version=desk.current["label"])
    if pending != desk.records.get("candidates", {}):
        desk.records["candidates"] = pending
        write_json(desk.db, desk.records)
    if changed:
        selected = desk.selection()
        code, out = desk.server_state.write_comments(notes, packet["revision"], desk.payload({}))
        ensure(code == 200, "批注变化，自动迁移已停止。请刷新。")
        desk.records.setdefault("migrations", []).append(changed)
        if desk.records["proposal"]:
            desk.records["proposal"]["revision"] = out["revision"]
        write_json(desk.db, desk.records)
        if selected is not None:
            desk.select(dict(ids=selected, revision=out["revision"], version=desk.current["version"]))
        desk.updates = uuid4().hex
    return changed
