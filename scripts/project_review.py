"""Hand off a complete working copy to the current conversation. No model runs here."""
import difflib
import json
from pathlib import Path
import re
import subprocess
from uuid import uuid4
from latex_compiler import manifest
from revision_tasks import brief, prepare_copy, load_ticket, remember, audit, review_rows
from tex_base import ensure, write_json, tool, digest

TEXT = {
    ".tex",
    ".sty",
    ".cls",
    ".bib",
    ".bst",
    ".bbl",
    ".py",
    ".r",
    ".m",
    ".jl",
    ".txt",
    ".md",
    ".csv",
    ".tsv",
    ".json",
    ".tikz",
    ".pgf",
    ".svg",
    ".dat",
    ".cfg",
    ".yaml",
    ".yml",
}
MEDIA = {".pdf", ".jpg", ".jpeg", ".png", ".eps", ".webp", ".tif", ".tiff"}


def read(path, default):
    return json.loads(path.read_text("utf8")) if path.exists() else default


def changed(a, b):
    return sorted(k for k in set(a) | set(b) if a.get(k) != b.get(k))


class ProjectReview:
    def verify(self, req):
        ensure(
            self.current
            and self.current["version"] == req["version"]
            and self.inputs() == self.current["files"],
            "基准稿已变化，请刷新并重新交接。",
        )

    def selection(self):
        sel = read(self.store / "selection.json", {})
        if (
            self.server_state
            and sel.get("revision") == self.server_state.read_comments()[1].get("revision")
            and self.current
            and sel.get("version") == self.current["version"]
            and sel.get("proposal") == (self.records["proposal"] or {}).get("id")
        ):
            return sel.get("ids")

    def select(self, req):
        self.verify(req)
        allowed = {c["comment_id"] for c in self.inbox(req["revision"])}
        ensure(set(req["ids"]) <= allowed, "批注清单已更新。")
        selected = dict(
            version=req["version"],
            revision=req["revision"],
            ids=req["ids"],
            proposal=(self.records["proposal"] or {}).get("id"),
        )
        write_json(self.store / "selection.json", selected)
        return selected

    def packet(self, req):
        self.verify(req)
        notes = self.inbox(req["revision"])
        p = self.records["proposal"]
        ensure(req.get("proposal") == (p or {}).get("id"), "建议稿已更新，请重新交接。")
        ids = req.get("ids")
        if ids is None:
            ids = self.selection()
        if ids is None:
            ids = [
                n["comment_id"]
                for n in notes
                if self.records["receipts"].get(n["comment_id"], {}).get("resolution")
                not in ("applied", "closed")
                and n["comment_id"] not in (p or {}).get("results", {})
            ]
        ensure(ids, "没有选中的待处理批注。请勾选批注，或明确要重改的批注。")
        ensure(
            not set(ids)
            & {
                k
                for k, v in self.records["receipts"].items()
                if v.get("resolution") in ("applied", "closed")
            },
            "请先重新打开历史批注。",
        )
        result = self.handoff(dict(req, ids=ids))
        result.update(
            ids=ids,
            main=self.mains[0],
            engine=self.engine,
            terms=self.terms,
            proposal=(p or {}).get("id"),
            current=self.current["id"],
            pdf=str(self.directory(self.current) / "build" / self.current["documents"][0]["pdf"]),
            priorGroups=self.groups(p),
            priorComments=[n for n in notes if n["comment_id"] in (p or {}).get("results", {})],
        )
        if p:
            result["previousPdf"] = str(self.directory(p) / "build" / p["documents"][0]["pdf"])
        return result

    def checkout(self, req):
        task = req.get("task")
        compact = task or req.get("brief")
        if task:
            req = load_ticket(self, task)
        packet = self.packet(req)
        ensure(
            all(c.get("source", {}).get("match") != "stale" for c in packet["comments"]),
            "选中批注属于旧稿。先在 PDF 重新定位，或单独处理其他意见。",
        )
        job = uuid4().hex
        base = self.store / "jobs" / job
        prepare_copy(self, packet, base, req)
        packet.update(job=job, project=str(base / "project"), instructions=str(base / "request.json"))
        write_json(base / "request.json", packet)
        return brief(self, packet) if compact else {k: v for k, v in packet.items() if k != "startFiles"}

    def groups(self, p):
        if not p:
            return []
        if "groups" in p:
            return p["groups"]
        # Legacy proposals keep all changes to one file together.
        grouped = {}
        for e in p.get("patches", []):
            g = grouped.setdefault(e["file"], dict(ids=[], files=[e["file"]], why=""))
            if e["id"] not in g["ids"]:
                g["ids"].append(e["id"])
            g["why"] += e.get("why", "") + " "
        return list(grouped.values())

    def files(self, req):
        ensure(re.fullmatch("[a-f0-9]{32}", req["job"] or ""), "请用 --id 指定工作副本编号。")
        base = self.store / "jobs" / req["job"]
        packet = read(base / "request.json", {})
        self.verify(packet)
        p = self.records["proposal"]
        ensure(packet["proposal"] == (p or {}).get("id"), "建议稿已更换，请重新交接。")
        self.inbox(packet["revision"])
        files = manifest(base / "project", self.mains)
        diff = changed(self.current["files"], files)
        return dict(
            files=diff,
            deleted=[x for x in diff if x not in files],
            added=[x for x in diff if x not in self.current["files"]],
            sinceCheckout=changed(packet.get("startFiles", (p or self.current)["files"]), files),
            priorGroups=packet["priorGroups"],
        )

    def submit(self, req):
        ensure(re.fullmatch("[a-f0-9]{32}", req["job"]), "无效工作副本。")
        base = self.store / "jobs" / req["job"]
        packet = read(base / "request.json", {})
        self.verify(packet)
        ensure(
            self.current["id"] == packet["current"] and packet["terms"] == self.terms, "快照或术语已改变，请重新核对。"
        )
        p = self.records["proposal"]
        ensure(packet["proposal"] == (p or {}).get("id"), "建议稿已变化，不能覆盖。")
        tree = base / "project"
        ensure(tree.resolve() == tree, "工作目录无效。")
        inputs = manifest(tree, self.mains)
        diff = changed(self.current["files"], inputs)
        ensure(diff and all(k in inputs for k in self.mains), "没有改动或主文件缺失。")
        ensure(
            len({n.casefold() for n in set(inputs) | set(self.current["files"])})
            == len(set(inputs) | set(self.current["files"])),
            "请勿仅改变文件名大小写。",
        )
        for rel in diff:
            ensure(
                Path(rel).suffix.lower() in TEXT | MEDIA
                and not any(p.startswith(".") for p in Path(rel).parts),
                "不支持发布此文件，请从副本中排除：" + rel,
            )
        groups = req.get("groups")
        ensure(isinstance(groups, list) and groups, "请明确列出批注、对应文件和修改说明。")
        selected = set(packet["ids"])
        if packet.get("feedback"):
            for previous in packet["priorGroups"]:
                if previous["ids"][0] in packet["feedback"]:
                    ensure(
                        any(inputs.get(name) != p["files"].get(name) for name in previous["files"])
                        or any(
                            set(g["ids"]) & set(previous["ids"])
                            and set(g["files"]) - set(previous["files"])
                            for g in groups
                        ),
                        "存在尚未修改的重改项，请检查后重新提交。",
                    )
        for rejected in packet.get("excluded", []):
            ensure(not set(rejected["files"]) & set(diff), "本轮包含已拒绝文件，请核对依赖。")
        retained = {cid for g in packet["priorGroups"] for cid in g["ids"]}
        allowed = selected | retained
        submitted = {cid for group in groups for cid in group["ids"]}
        for prior in packet["priorGroups"]:
            if not set(prior["ids"]) & (selected | submitted):
                groups.append(prior)
        names = []
        ids = []
        for g in groups:
            ensure(
                g["files"] and g["ids"] and isinstance(g["why"], str) and g["why"].strip(),
                "每组均需填写批注 ID、文件与修改说明。",
            )
            names += g["files"]
            ids += g["ids"]
        ensure(sorted(names) == diff, "每个变化文件须恰好归入一组。实际变动：" + json.dumps(diff, ensure_ascii=False))
        ensure(
            len(set(ids)) == len(ids)
            and set(ids) <= allowed
            and retained <= set(ids)
            and set(packet["ids"]) & set(ids),
            "请核对批注归属，保留之前的修改组，同一意见不能跨组。",
        )
        if p:
            ensure(inputs != p["files"], "与原建议稿相同，无新修改。")
            for g in packet["priorGroups"]:
                if not set(g["ids"]) & set(packet["ids"]):
                    ensure(
                        all(
                            inputs.get(f) == p["files"].get(f)
                            for f in g["files"]
                            if f
                            not in {
                                k
                                for group in groups
                                if set(group["ids"]) & set(packet["ids"])
                                for k in group["files"]
                            }
                        ),
                        "未选中的既有修订已改变。",
                    )
        return self.stage(tree, inputs, groups, packet["revision"], req.get("title", "当前对话修订"), packet)

    def stage(self, tree, inputs, groups, revision, title, packet=None):
        self.inbox(revision)
        edits = {}
        for group in groups:
            for name in group["files"]:
                if name in inputs:
                    src = tree / name
                    ensure(src.resolve().is_relative_to(tree), "项目路径越界。")
                    edits[name] = src.read_bytes()
                    ensure(digest(edits[name]) == inputs[name], "工作副本已变化。")
                else:
                    edits[name] = None
        record = self.build(title, changes=edits)
        ensure(record["files"] == inputs, "建议稿的文件列表与副本不符。")
        self.inbox(revision)
        results = {k: dict(resolution="applied", why=g["why"]) for g in groups for k in g["ids"]}
        notes = {c["comment_id"]: c["body"] for c in self.inbox(revision) if c["comment_id"] in results}
        record.update(label="建议稿", groups=groups, revision=revision, results=results, originalNotes=notes)
        record["patches"] = self.differences(self.current, record, groups)
        remember(self, record, packet or {})
        try:
            record["audit"] = audit(self, record)
        except (ValueError, OSError, subprocess.SubprocessError) as error:
            record["audit"] = {"manualCheck": str(error)}
        self.inbox(revision)
        self.records["proposal"] = record
        write_json(self.db, self.records)
        result = dict(
            id=record["id"],
            audit=record["audit"],
            pdf=str(self.directory(record) / "build" / record["documents"][0]["pdf"]),
            warnings=record["documents"][0]["warnings"],
            files=sorted(edits),
            handled=list(results),
        )

        try:
            rows = review_rows(self, result)
            result["missingTranslations"] = sum(not row["other"] for row in rows.values())
        except (ValueError, OSError, subprocess.SubprocessError, KeyError):
            result["translationCheck"] = "请核对双语段落定位。"
        return result

    def subset(self, req):
        p = self.records["proposal"]
        ensure(p and p["id"] == req["id"], "建议稿已变化。")
        groups = [g for g in self.groups(p) if g["ids"][0] in req["ids"]]
        ensure(groups and set(req["ids"]) == {g["ids"][0] for g in groups}, "请按完整关联组选择修改。")
        inputs = dict(self.current["files"])
        for group in groups:
            for name in group["files"]:
                if name in p["files"]:
                    inputs[name] = p["files"][name]
                else:
                    inputs.pop(name, None)
        return self.stage(self.directory(p) / "source", inputs, groups, p["revision"], "已筛选的修订")

    def differences(self, a, b, groups=(), full=False):
        owner = {f: g for g in groups for f in g["files"]}
        result = []
        diff = changed(a["files"], b["files"])
        for f in sorted(
            set(diff) | ({k for k in a["files"] if k.lower().endswith(".tex")} if full else set())
        ):
            g = owner.get(f, {})
            meta = dict(
                file=f, why=g.get("why", ""), ids=g.get("ids", []), groupSize=len(g.get("files", []))
            )
            if meta["ids"]:
                meta["id"] = meta["ids"][0]
            ext = Path(f).suffix.lower()

            def lines(r):
                if f not in r["files"]:
                    return []
                raw = (self.directory(r) / "source" / f).read_bytes()
                return (
                    raw.decode("utf-8-sig", "replace").splitlines()
                    if len(raw) < 600000 and ext in TEXT
                    else None
                )

            old, new = lines(a), lines(b)
            if old is None or new is None:
                result.append(
                    dict(
                        meta,
                        media=ext in {".jpg", ".png", ".pdf", ".jpeg", ".webp"},
                        before=a["files"].get(f, ""),
                        after=b["files"].get(f, ""),
                        binary=True,
                    )
                )
                continue
            before = len(result)
            for op, i, j, k, l in difflib.SequenceMatcher(None, old, new).get_opcodes():
                if op == "equal" and not full:
                    continue
                result.append(
                    dict(
                        meta,
                        line=i + 1,
                        newLine=k + 1,
                        before="\n".join(old[i:j]),
                        after="\n".join(new[k:l]),
                        same=op == "equal",
                    )
                )
            if f in diff and not any(not e.get("same") for e in result[before:]):
                result.append(
                    dict(meta, binary=True, before=a["files"].get(f, ""), after=b["files"].get(f, ""))
                )
        return result

    def preview(self, path):
        _, _, _, key, checksum = path.split("/")
        r = next((r for r in self.available() if r["id"] == key), None)
        ensure(r, "无效版本。")
        name = next((f for f, h in r["files"].items() if h == checksum), None)
        ensure(name, "图件不存在。")
        source = self.directory(r) / "source" / name
        ext = source.suffix.lower()
        if ext == ".pdf":
            command = [tool("pdftoppm"), "-png", "-singlefile", "-scale-to", "900", "-"]
            return (
                subprocess.run(
                    command, input=source.read_bytes(), capture_output=True, timeout=20, check=True
                ).stdout,
                "image/png",
            )
        ensure(ext in {".png", ".jpg", ".jpeg", ".webp"}, "不支持预览。")
        return source.read_bytes(), "image/" + ("jpeg" if ext == ".jpg" else ext[1:])
