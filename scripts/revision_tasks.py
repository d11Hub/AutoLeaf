"""Bounded handoffs, review rounds and repeatable local checks."""
import json
import struct
import zlib
from pathlib import Path
from review_patches import selected_changes, explanation
import re
import subprocess
from uuid import uuid4

from continuity import page_hash, pdf_path
from review_detail import detail
from tex_base import digest, ensure, write_json, tool, save


def ticket(desk, req):
    proposal = desk.records["proposal"] or {}
    ensure(req["current"] == desk.current["id"], "基准稿已更新，请重新选择。")
    groups = {g["ids"][0]: g for g in desk.groups(proposal)}
    choices = req.get("choices", {})
    feedback = req.get("feedback", {})
    ensure(
        set(choices) <= groups.keys() and all(type(x) is bool for x in choices.values()), "审核选择与建议稿不匹配。"
    )
    ensure(set(feedback) <= groups.keys() and not set(feedback) & set(choices), "重改范围已变化。")
    ids = req.get("ids", [])
    if feedback:
        ids = []
        for key, item in feedback.items():
            ensure(item["base"] in ("current", "previous") and isinstance(item["text"], str), "重改要求无效。")
            ids.extend(groups[key]["ids"])
    else:
        ensure(not set(ids) & set(proposal.get("results", {})), "已有修改请在修订页重改。")
    request = dict(
        current=req["current"],
        version=req["version"],
        revision=req["revision"],
        proposal=req["proposal"],
        choices=choices,
        feedback=feedback,
        ids=ids,
        termsHash=digest(json.dumps(desk.terms, sort_keys=True).encode()),
    )
    request["commentGuard"] = desk.packet(request)["commentGuard"]
    task = "R" + uuid4().hex[:12]
    folder = desk.store / "tasks"
    folder.mkdir(exist_ok=True)
    write_json(folder / (task + ".json"), request)
    return dict(task=task, count=len(ids))


def load_ticket(desk, key):
    ensure(re.fullmatch("R[0-9a-f]{12}", key), "任务编号无效。")
    path = desk.store / "tasks" / (key + ".json")
    ensure(path.is_file(), "没有该任务，请核对工作台地址。")
    req = json.loads(path.read_text("utf8"))
    ensure(
        req["current"] == desk.current["id"]
        and req["termsHash"] == digest(json.dumps(desk.terms, sort_keys=True).encode()),
        "版本或术语已更新，请重新复制指令。",
    )
    req["revision"] = desk.guard_comments(req)["revision"]
    return req


def prepare_copy(desk, packet, base, request):
    from latex_compiler import copy_tree

    previous = desk.records["proposal"] or {}
    choices = request.get("choices", {})
    feedback = request.get("feedback", {})
    keep, active = [], []
    for group in packet["priorGroups"]:
        key = group["ids"][0]
        if choices.get(key) is False:
            continue
        keep.append(group)
        if feedback.get(key, {}).get("base") != "current":
            active.append(group)
    history = {cid: list(items) for cid, items in previous.get("feedbackHistory", {}).items()}
    for g in packet["priorGroups"]:
        key = g["ids"][0]
        for cid in g["ids"]:
            chain = history.setdefault(cid, [])
            if not chain and key in previous.get("feedback", {}):
                chain.append(previous["feedback"][key])
            if key in feedback:
                item = feedback[key]
                if item.get("target"):
                    ensure(item["target"].get("version") == previous["id"], "重改定位版本已变化。")
                chain.append(
                    dict(
                        item,
                        previousWhy=explanation(g, cid) or g.get("why", ""),
                        round=len(previous.get("rounds", [])) + 1,
                    )
                )
    for key, item in feedback.items():
        target = item.get("target") or {}
        area = target.get("region")
        if not area or not re.fullmatch(r"[\w.-]+", key):
            continue
        try:
            box = [float(area[k]) for k in ("x", "y", "w", "h")]
            ensure(all(0 <= x <= 1 for x in box) and box[2] * box[3] > 0, "重改区域无效。")
            image = region_png(pdf_path(desk, previous), dict(page=int(target["page"]), boxes=[box]))
            path = base / "regions" / ("retry-" + key + ".png")
            path.parent.mkdir(exist_ok=True, parents=True)
            save(path, image)
            target["image"] = str(path)
        except (KeyError, ValueError, TypeError, OSError, subprocess.SubprocessError):
            pass
    packet.update(priorGroups=keep, feedback=feedback, feedbackHistory=history, choices=choices)
    project = base / "project"
    copy_tree(desk.directory(desk.current) / "source", project, desk.current["files"])
    packet["excluded"] = [g for g in desk.groups(previous) if choices.get(g["ids"][0]) is False]
    packet["startFiles"] = dict(desk.current["files"])
    for name, raw in selected_changes(desk, previous, active)[0].items():
        target = project / name
        ensure(target.resolve().is_relative_to(project), "项目路径越界。")
        if raw is None:
            target.unlink(missing_ok=True)
            packet["startFiles"].pop(name, None)
        else:
            target.parent.mkdir(exist_ok=True, parents=True)
            target.write_bytes(raw)
            packet["startFiles"][name] = digest(raw)
    for comment in packet["comments"]:
        anchor = comment.get("pdf") or {}
        cid = comment["comment_id"]
        if anchor.get("mode") != "region" or not re.fullmatch(r"[\w.-]+", cid):
            continue
        try:
            path = base / "regions" / (cid + ".png")
            path.parent.mkdir(exist_ok=True)
            doc = next((d for d in desk.current["documents"] if d["file"] == comment.get("file")), None)
            pdf = desk.directory(desk.current) / "build" / doc["pdf"] if doc else Path(packet["pdf"])
            save(path, region_png(pdf, anchor))
            comment["regionImage"] = str(path)
        except (ValueError, KeyError, OSError, subprocess.SubprocessError):
            continue


def raster(pdf, number):
    page = str(number)
    ppm = subprocess.run(
        [tool("pdftoppm"), "-scale-to", "1800", "-singlefile", "-f", page, "-l", page, str(pdf)],
        capture_output=True,
        check=True,
        timeout=30,
    ).stdout
    header = re.match(rb"P6\s+(\d+)\s+(\d+)\s+255\r?\n", ppm)
    ensure(header, "无法解析参考图。")
    w, h = map(int, header.groups())
    pixels = memoryview(ppm)[header.end() :]
    ensure(len(pixels) == w * h * 3, "参考图不完整。")
    return w, h, pixels


def region_png(pdf, anchor):
    """Draw the selection on a P6 raster, encode the crop as an RGB PNG."""
    w, h, pixels = raster(pdf, anchor["page"])
    boxes = [
        (
            max(0, int(x * w)),
            max(0, int(y * h)),
            min(w, int((x + u) * w) + 1),
            min(h, int((y + v) * h) + 1),
        )
        for x, y, u, v in anchor["boxes"]
    ]
    left = max(0, min(b[0] for b in boxes) - 90)
    top = max(0, min(b[1] for b in boxes) - 80)
    right = min(w, max(b[2] for b in boxes) + 90)
    bottom = min(h, max(b[3] for b in boxes) + 80)
    rows = []
    for y in range(top, bottom):
        row = bytearray(pixels[(y * w + left) * 3 : (y * w + right) * 3])
        for x1, y1, x2, y2 in boxes:
            if y1 <= y < y2:
                a, b = x1 - left, x2 - left
                ranges = (
                    [(a, b)]
                    if min(y - y1, y2 - y - 1) < 4
                    else [(a, min(b, a + 4)), (max(a, b - 4), b)]
                )
                for i, j in ranges:
                    row[3 * i : 3 * j] = b"\xff\x00\x00" * (j - i)
        rows.append(b"\0" + row)

    return png(right - left, rows)


def png(width, rows):
    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data))

    info = struct.pack(">IIBBBBB", width, len(rows), 8, 2, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", info)
        + chunk(b"IDAT", zlib.compress(b"".join(rows)))
        + chunk(b"IEND", b"")
    )


def brief(desk, packet):
    from latex_source_map import navigation
    from review_detail import blocks

    rows = blocks(desk, desk.current)
    tasks = []
    headings = {r["text"].replace(".", ""): r for r in rows if r["heading"]}
    context = []
    for c in packet["comments"]:
        src = c["source"]
        hint = src if src.get("match") == "exact" else src.get("sync") or {}
        anchor = c.get("pdf", {})
        item = dict(
            id=c["comment_id"],
            request=c["body"],
            intent=c.get("intent", ""),
            targets=navigation(rows, anchor, hint),
            feedbackHistory=packet.get("feedbackHistory", {}).get(c["comment_id"], []),
            page=anchor.get("page"),
            selection=c.get("quote", "") or anchor.get("mode", "全文"),
            match=src["match"],
        )
        if hint:
            item["at"] = [hint.get("file"), hint.get("line")]
        if anchor.get("mode") == "region":
            if comment_image := c.get("regionImage"):
                item["regionImage"] = comment_image
            item["region"] = [[round(n, 4) for n in box] for box in anchor.get("boxes", [])]
        for g in packet["priorGroups"]:
            if c["comment_id"] in g["ids"]:
                item["last"] = explanation(g, c["comment_id"]) or g["why"]
                item["retry"] = packet["feedback"].get(g["ids"][0])
        tasks.append(item)
        context.extend([item["request"], item["selection"], (item.get("retry") or {}).get("text", "")])
        if hint and hint.get("file") in desk.current["files"]:
            file = desk.directory(desk.current) / "source" / hint["file"]
            line = hint.get("line", 1)
            lines = file.read_text("utf-8-sig").splitlines()
            context.extend(lines[max(0, line - 4) : line + 3])
            if line > len(lines):
                item["match"] = "核对原 PDF 及章节，行号超出文件范围"
                item["at"] = [hint["file"]]
        heading = headings.get(item["selection"].replace(".", ""))
        if heading and anchor.get("page") in [p["page"] for p in heading["location"]]:
            item["near"] = heading["section"]
            ref = heading.get("source")
            if ref:
                item["at"] = [ref["file"], ref["line"]]
                item["match"] = "heading"

    def links(task):
        return {(t["file"], t["line"]) for t in task["targets"]} | {
            (ref["file"], ref["line"])
            for t in task["targets"]
            for refs in t["references"].values()
            for ref in refs
        }

    for task in tasks:
        task["related"] = [
            other["id"]
            for other in tasks
            if task is not other
            and (links(task) & links(other) or "全文" in (task["selection"], other["selection"]))
        ]
    relevant = desk.term_context(" ".join(context))
    terms = [t for t in desk.terms if t["state"] == "锁定" or t in relevant]
    report = {
        k: packet[k] for k in ("job", "project", "main", "engine", "pdf", "previousPdf") if k in packet
    }
    report.update(
        guidance="定位和关联仅供导航，可自由通读和联动修改。保留有效反馈，以最新要求为准。",
        tasks=tasks,
        terms=[[t["en"], t["zh"], t["state"]] for t in terms],
    )
    return report


def remember(desk, record, packet):
    previous = desk.records["proposal"]
    if not previous:
        return
    # Each prior round is archived once and never enters the list of official versions.
    archive = {
        k: previous[k]
        for k in (
            "id",
            "label",
            "title",
            "files",
            "documents",
            "time",
            "version",
            "engine",
            "groups",
            "originalNotes",
            "originalAnchors",
            "patches",
            "baseId",
            "audit",
            "feedback",
            "feedbackHistory",
            "responses",
            "rounds",
        )
        if k in previous
    }
    write_json(desk.directory(previous) / "round.json", archive)
    record["rounds"] = previous.get("rounds", []) + [previous["id"]]
    record["feedbackHistory"] = packet.get("feedbackHistory", previous.get("feedbackHistory", {}))
    record["feedback"] = {**previous.get("feedback", {}), **packet.get("feedback", {})}
    record["inherited"] = {}
    prior = {g["ids"][0]: g for g in desk.groups(previous)}
    for g in record["groups"]:
        key = g["ids"][0]
        if (
            key in prior
            and key in packet.get("choices", {})
            and g.get("responses") == prior[key].get("responses")
            and set(g.get("patches", [])) == set(prior[key].get("patches", []))
            and set(g.get("files", [])) == set(prior[key].get("files", []))
            and set(g["ids"]) == set(prior[key]["ids"])
            and all(record["files"].get(f) == previous["files"].get(f) for f in g.get("files", []))
        ):
            record["inherited"][key] = packet["choices"][key]


def round_records(desk, target):
    records = []
    for key in target.get("rounds", []):
        path = desk.store / key / "round.json"
        if path.exists():
            records.append(json.loads(path.read_text("utf8")))
    return records


def review_rows(desk, req):
    versions = desk.available()
    pos = next((i for i, r in enumerate(versions) if r["id"] == req["id"]), None)
    ensure(pos, "请指定有效的修订版本。")
    left = req.get("left") or versions[pos - 1]["id"]
    review = detail(desk, dict(left=left, right=req["id"]))
    return {
        row["key"]: row
        for c in review["changes"]
        for part in c["parts"]
        for side in part["paragraphs"]
        for row in side
    }


def _layout_page_sig(page_elem):
    """Fast structural digest of a pdftotext -bbox-layout page element for large-PDF prefiltering."""
    parts = [page_elem.get("width", ""), page_elem.get("height", "")]
    for w in page_elem.findall(".//{*}word"):
        parts.append(
            f"{w.text or ''}|{w.get('xMin', '')[:5]}|{w.get('yMin', '')[:5]}|{w.get('xMax', '')[:5]}|{w.get('yMax', '')[:5]}"
        )
    return digest("\x1f".join(parts).encode())


def _candidate_pages(desk, versions, layouts):
    pages = list(map(len, layouts))
    total = max(pages)
    common = min(pages)
    if total <= 12:
        return list(range(1, total + 1))
    # Prefilter large PDFs by fast XML layout digest + pages whose embedded media changed.
    cand_set = set(range(common + 1, total + 1))
    for n in range(1, common + 1):
        if _layout_page_sig(layouts[0][n - 1]) != _layout_page_sig(layouts[1][n - 1]):
            cand_set.add(n)
    changed_media = {
        f
        for f in set(versions[0]["files"]) | set(versions[1]["files"])
        if versions[0]["files"].get(f) != versions[1]["files"].get(f)
        and Path(f).suffix.lower() in {".pdf", ".png", ".jpg", ".jpeg", ".eps", ".webp"}
    }
    if changed_media:
        from review_detail import blocks as review_blocks

        for rec in versions:
            for row in review_blocks(desk, rec):
                if row.get("float", {}).get("assets", set()) & changed_media:
                    for loc in row.get("location", []):
                        cand_set.add(loc["page"])
    return sorted(cand_set)


def audit(desk, record, *, scan_pages=True):
    """Compare compiled layouts and diagnostics against the current version."""
    from quality import summarize, layout_pages

    versions = [desk.current, record]
    layouts = [layout_pages(desk, r) for r in versions]
    pages = list(map(len, layouts))
    ensure(all(pages), "无法读取 PDF 页数。")
    changed = []
    if scan_pages:
        common = min(pages)
        for n in _candidate_pages(desk, versions, layouts):
            if n <= common:
                hashes = [page_hash(pdf_path(desk, r), n) for r in versions]
                ensure(all(hashes), "PDF 渲染失败。")
                if hashes[0] == hashes[1]:
                    continue
            changed.append(n)
    return dict(pages=pages, changedPages=changed, **summarize(desk, versions, layouts))


def proof(desk, req):
    versions = desk.available()
    pos = next((i for i, r in enumerate(versions) if r["id"] == req["id"]), None)
    ensure(pos, "请指定有效的修订版本。")
    return evidence(desk, versions[pos - 1 : pos + 1], req.get("all"))


def regions(review, audit_data):
    """Merge touching vertical bands, keeping both sides even after repagination."""
    bands = {}
    unlocated = set()
    for change in review["changes"]:
        if change.get("responseOnly"):
            continue
        for part in change["parts"]:
            weight = 3 if part["kind"] in ("figure", "table", "box", "equation") else 1
            if not all(part["clips"]):
                unlocated.add(change["cid"])
            for side, clips in enumerate(part["clips"]):
                for box in clips:
                    bands.setdefault(box["page"], []).append(
                        (box["y"], box["end"], weight, change["cid"])
                    )
    for risk in audit_data.get("layoutRisks", []):
        _, y, _, h = risk["box"]
        bands.setdefault(risk["page"], []).append(
            (max(0, y - 0.055), min(1, y + h + 0.025), 6, "layout")
        )
    merged = []
    for page, items in bands.items():
        for top, bottom, weight, cid in sorted(items):
            if merged and merged[-1][0] == page and top <= merged[-1][2] + 0.012:
                last = merged[-1]
                last[2] = max(bottom, last[2])
                last[3] = max(weight, last[3])
                last[4].add(cid)
            else:
                merged.append([page, top, bottom, weight, {cid}])
    return sorted(merged, key=lambda r: (-r[3], r[0], r[1])), sorted(unlocated)


def evidence(desk, records, everything=False, *, scan_pages=False):
    review = detail(desk, {}, records)
    audit_data = records[1].get("audit", {})
    if not audit_data.get("pages"):
        audit_data = audit(desk, records[1], scan_pages=False)
        scan_pages = True
    folder = desk.directory(records[1]) / "proof" / records[0]["id"]
    folder.mkdir(exist_ok=True, parents=True)
    bands, missing = regions(review, audit_data)
    pages = audit_data.get("changedPages", [])
    sizes = audit_data.get("pages", [])
    files = {}
    chosen = bands if everything else bands[:6]
    overview = []
    if scan_pages:
        if max(sizes) <= 12:
            rendered = list(range(1, max(sizes) + 1))
        else:
            from quality import layout_pages

            layouts = [layout_pages(desk, r) for r in records]
            rendered = sorted(set(_candidate_pages(desk, records, layouts)) | {b[0] for b in chosen})
    else:
        rendered = sorted(set(pages) | {b[0] for b in chosen})
    for page in rendered:
        pair = [
            raster(pdf_path(desk, record), page) if page <= sizes[side] else None
            for side, record in enumerate(records)
        ]
        if scan_pages:
            checksums = [(im[0], im[1], digest(im[2])) if im else None for im in pair]
            if checksums[0] != checksums[1] and page not in pages:
                pages.append(page)
        if page in pages:
            overview.extend(pair_rows(pair, 0, 1, step=4, width=450))
            overview += [b"\0" + b"\xde" * 906 * 3] * 3
            if (pages.index(page) + 1) % 6 == 0:
                index = pages.index(page) // 6
                name = f"overview-{index+1}.png"
                files[name] = pages[index * 6 : index * 6 + 6]
                save(folder / name, png(906, overview))
                overview = []
        for n, y, end, _, ids in chosen:
            if n != page:
                continue
            width = max(im[0] for im in pair if im)
            name = f"page-{page}-{round(1800*y)}-{round(1800*end)}.png"
            rows = list(pair_rows(pair, max(0, y - 0.006), min(1, end + 0.006), 1, width))
            save(folder / name, png(width * 2 + 6, rows))
            files[name] = sorted(ids)
    if overview:
        index = len(pages) // 6
        name = f"overview-{index+1}.png"
        files[name] = pages[6 * index :]
        save(folder / name, png(906, overview))
    return dict(
        folder=str(folder),
        images=files,
        checkManually=missing,
        extraPages=sorted(set(pages) - {b[0] for b in chosen}),
        totalRegions=len(bands),
    )


def pair_rows(pair, top, bottom, step, width):
    """Join two independent PPM crops. Missing pages and shorter sides are white."""

    def crop(im, y):
        out = bytearray(b"\xff" * width * 3)
        if im:
            w, h, pixels = im
            row = int(top * h) + y
            if row < min(h, int(bottom * h) + 1):
                raw = pixels[3 * w * row : 3 * w * (row + 1)]
                if step == 1:
                    out[: len(raw)] = raw
                else:
                    for channel in range(3):
                        sample = raw[channel :: step * 3]
                        out[channel : len(sample) * 3 : 3] = sample.tobytes()
        return out

    height = max(int(bottom * im[1]) - int(top * im[1]) for im in pair if im)
    for y in range(0, max(height, 1), step):
        yield b"\0" + crop(pair[0], y) + b"\xde" * 18 + crop(pair[1], y)
