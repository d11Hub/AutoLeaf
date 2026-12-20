"""Bounded handoffs, review rounds and repeatable local checks."""
import json
import re
import subprocess
from uuid import uuid4

from alignment import pdf_words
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
    desk.packet(request)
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
    return req


def prepare_copy(desk, packet, base, request):
    from latex_compiler import copy_tree

    previous = desk.records["proposal"] or {}
    choices = request.get("choices", {})
    feedback = request.get("feedback", {})
    keep, reset = [], set()
    for group in packet["priorGroups"]:
        key = group["ids"][0]
        if choices.get(key) is False:
            reset.update(group["files"])
            continue
        if feedback.get(key, {}).get("base") == "current":
            reset.update(group["files"])
        keep.append(group)
    packet.update(priorGroups=keep, feedback=feedback, choices=choices)
    source = previous or desk.current
    project = base / "project"
    copy_tree(desk.directory(source) / "source", project, source["files"])
    for name in reset:
        target = project / name
        if name in desk.current["files"]:
            raw = (desk.directory(desk.current) / "source" / name).read_bytes()
            ensure(digest(raw) == desk.current["files"][name], "原稿快照已变化。")
            target.parent.mkdir(exist_ok=True, parents=True)
            target.write_bytes(raw)
        else:
            target.unlink(missing_ok=True)
    packet["excluded"] = [g for g in desk.groups(previous) if choices.get(g["ids"][0]) is False]
    packet["startFiles"] = {**source["files"]}
    for name in reset:
        if name in desk.current["files"]:
            packet["startFiles"][name] = desk.current["files"][name]
        else:
            packet["startFiles"].pop(name, None)


def brief(desk, packet):
    tasks = []
    headings = {r["text"].replace(".", ""): r for r in desk.bilingual()[0] if r["heading"]}
    context = []
    for c in packet["comments"]:
        src = c["source"]
        hint = src if src.get("match") == "exact" else src.get("sync") or {}
        anchor = c.get("pdf", {})
        item = dict(
            id=c["comment_id"],
            request=c["body"],
            page=anchor.get("page"),
            selection=c.get("quote", "") or anchor.get("mode", "全文"),
            match=src["match"],
        )
        if hint:
            item["at"] = [hint.get("file"), hint.get("line")]
        if anchor.get("mode") == "region":
            item["region"] = [[round(n, 4) for n in box] for box in anchor.get("boxes", [])]
        for g in packet["priorGroups"]:
            if c["comment_id"] in g["ids"]:
                item["last"] = g["why"]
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
    relevant = desk.term_context(" ".join(context))
    terms = [t for t in desk.terms if t["state"] == "锁定" or t in relevant]
    report = {
        k: packet[k] for k in ("job", "project", "main", "engine", "pdf", "previousPdf") if k in packet
    }
    report.update(tasks=tasks, terms=[[t["en"], t["zh"], t["state"]] for t in terms])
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
            "feedback",
            "rounds",
        )
        if k in previous
    }
    write_json(desk.directory(previous) / "round.json", archive)
    record["rounds"] = previous.get("rounds", []) + [previous["id"]]
    record["feedback"] = {**previous.get("feedback", {}), **packet.get("feedback", {})}
    record["inherited"] = {}
    prior = {g["ids"][0]: g for g in desk.groups(previous)}
    for g in record["groups"]:
        key = g["ids"][0]
        if (
            key in prior
            and key in packet.get("choices", {})
            and set(g["files"]) == set(prior[key]["files"])
            and set(g["ids"]) == set(prior[key]["ids"])
            and all(record["files"].get(f) == previous["files"].get(f) for f in g["files"])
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


def audit(desk, record):
    """Compare actual page rasters. Do not interpret a failed render as a match."""
    versions = [desk.current, record]
    pages = [len(pdf_words(desk, r)[2]) for r in versions]
    ensure(all(pages), "无法读取 PDF 页数。")
    changed = []
    for n in range(1, max(pages) + 1):
        if n > min(pages):
            changed.append(n)
            continue
        hashes = [page_hash(pdf_path(desk, r), n) for r in versions]
        ensure(all(hashes), "PDF 渲染失败。")
        if hashes[0] != hashes[1]:
            changed.append(n)
    warnings = record["documents"][0]["warnings"]
    return dict(
        pages=pages,
        changedPages=changed,
        newWarnings=[w for w in warnings if w not in desk.current["documents"][0]["warnings"]],
    )


def proof(desk, req):
    """Render only distinct review regions for the current revision."""
    versions = desk.available()
    pos = next((i for i, record in enumerate(versions) if record["id"] == req["id"]), None)
    ensure(pos, "请指定有效的修订版本。")
    records = [versions[pos - 1], versions[pos]]
    review = detail(desk, dict(left=records[0]["id"], right=records[1]["id"]))
    folder = desk.directory(records[1]) / "proof" / records[0]["id"]
    folder.mkdir(exist_ok=True, parents=True)
    files = {}
    audit_data = records[1].get("audit", {})
    covered = set()
    unlocated = []
    for change in review["changes"]:
        for part in change["parts"]:
            for side, regions in enumerate(part["clips"]):
                if not regions:
                    unlocated.append(change["cid"])
                for region in regions:
                    page = region["page"]
                    covered.add(page)
                    # Scale to a fixed height to make normalized PDF locations reproducible.
                    y = int(1350 * region["y"])
                    height = max(1, int(1350 * region["end"] + 1) - y)
                    name = f"{side}-{page}-{y}-{height}.png"
                    target = folder / name
                    if not target.is_file():
                        proc = subprocess.run(
                            [
                                tool("pdftoppm"),
                                "-scale-to-y",
                                "1350",
                                "-scale-to-x",
                                "-1",
                                "-f",
                                str(page),
                                "-l",
                                str(page),
                                "-singlefile",
                                "-y",
                                str(y),
                                "-H",
                                str(height),
                                "-png",
                                "-",
                            ],
                            input=pdf_path(desk, records[side]).read_bytes(),
                            capture_output=True,
                            timeout=28,
                            check=True,
                        )
                        ensure(proc.stdout.startswith(b"\x89PNG"), "预览生成失败，请查看完整 PDF。")
                        save(target, proc.stdout)
                    files.setdefault(name, []).append(change["cid"])
    return dict(
        folder=str(folder),
        images=files,
        checkManually=sorted(set(unlocated)),
        extraPages=sorted(set(audit_data.get("changedPages", [])) - covered),
    )
