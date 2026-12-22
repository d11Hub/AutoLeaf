"""Hand off a complete working copy to the current conversation. No model runs here."""
import difflib
import shutil
from revision_tasks import evidence
from copy import deepcopy
import review_patches as rp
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
        tracked = set(ids) | set((p or {}).get("results", {}))
        result["commentGuard"] = {
            n["comment_id"]: [n, self.records["receipts"].get(n["comment_id"])]
            for n in notes
            if n["comment_id"] in tracked
        }
        if p:
            self.guard_comments(p)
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
        return (
            brief(self, packet) if compact else {k: v for k, v in packet.items() if k != "startFiles"}
        )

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
        self.guard_comments(packet)
        ensure((base / "project").resolve() == base / "project", "工作目录无效。")
        files = manifest(base / "project", self.mains)
        diff = changed(self.current["files"], files)
        return dict(
            files=diff,
            deleted=[x for x in diff if x not in files],
            added=[x for x in diff if x not in self.current["files"]],
            sinceCheckout=changed(packet.get("startFiles", (p or self.current)["files"]), files),
            priorGroups=packet["priorGroups"],
        )

    def _locked_priors(self, packet, submitted_ids=None):
        p = self.records["proposal"]
        if not p or not packet.get("priorGroups"):
            return {}, None
        selected = set(packet.get("ids", [])) | (submitted_ids or set())
        wanted = {
            pid
            for prior in packet["priorGroups"]
            if not set(prior.get("ids", [])) & selected
            for pid in prior.get("patches", [])
        }
        if not wanted:
            return {}, p
        by_file = {}
        for patch in p.get("patches", []):
            if patch.get("patchId") in wanted:
                by_file.setdefault(patch["file"], []).append(patch)
        return by_file, p

    def patches(self, req):
        result = self.files(req)
        base = self.store / "jobs" / req["job"]
        packet = read(base / "request.json", {})
        tree = base / "project"
        inputs = manifest(tree, self.mains)
        locked, prev = self._locked_priors(packet)
        patches = rp.catalog(
            self, tree, inputs, result["files"], TEXT, locked_by_file=locked, prev_record=prev
        )
        blocks = list(rp.blocks(patches, self.directory(self.current) / "source"))
        result.update(
            blocks=[{k: v for k, v in b.items() if k != "patches"} for b in blocks],
            wholeFiles=sorted(set(result["files"]) - {p["file"] for p in patches}),
        )
        if req.get("raw", False):
            result.update(blocks=blocks, patches=patches)
        else:
            result.pop("priorGroups", None)
        return result

    def checked(self, packet, inputs, edits, title):
        cache = self.__dict__.setdefault("_checks", {})
        record = cache.get(packet.get("job"))
        if (
            record
            and record["files"] == inputs
            and record["engine"] == self.engine
            and packet.get("current") == self.current["id"]
            and manifest(self.directory(record) / "source", self.mains) == inputs
            and all(
                (self.directory(record) / "build" / d["pdf"]).is_file()
                and digest((self.directory(record) / "build" / d["pdf"]).read_bytes()) == checksum
                for d, checksum in zip(record["documents"], record["_pdfDigests"])
            )
        ):
            return dict(deepcopy(record), title=title), True
        if not edits:
            from tex_base import now

            record = dict(deepcopy(self.current), id=uuid4().hex, title=title, time=now())
            for key in (
                "rounds",
                "feedback",
                "feedbackHistory",
                "inherited",
                "audit",
                "groups",
                "results",
                "patches",
                "commentGuard",
                "responses",
                "receipts",
            ):
                record.pop(key, None)
            for sub in ("source", "build"):
                shutil.copytree(self.directory(self.current) / sub, self.directory(record) / sub)
        else:
            record = self.build(title, changes=edits)
        ensure(record["files"] == inputs, "工作副本已变化。")
        return record, False

    def check(self, req):
        self.files(req)
        base = self.store / "jobs" / req["job"]
        tree = base / "project"
        packet = read(base / "request.json", {})
        inputs = manifest(tree, self.mains)
        edits = {
            f: rp.snapshot(tree, inputs, f) if f in inputs else None
            for f in changed(self.current["files"], inputs)
        }
        try:
            record, reused = self.checked(packet, inputs, edits, "工作副本")
        except ValueError as error:
            return dict(
                ok=False,
                diagnostics=getattr(error, "diagnostics", None)
                or [dict(type="compileError", severity="error", message=str(error))],
            )
        if not reused:
            record["audit"] = audit(self, record, scan_pages=False)
        proof = evidence(self, [self.current, record], req.get("all"), scan_pages=not reused)
        record["_pdfDigests"] = [
            digest((self.directory(record) / "build" / doc["pdf"]).read_bytes())
            for doc in record["documents"]
        ]
        self._checks[req["job"]] = record
        return dict(
            ok=True,
            digest=record["version"],
            reused=reused,
            audit=record["audit"],
            pdf=str(self.directory(record) / "build" / record["documents"][0]["pdf"]),
            proof=proof,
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
        self.guard_comments(packet)
        ensure(all(k in inputs for k in self.mains), "主文件缺失。")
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
        groups = deepcopy(req.get("groups", []))
        ensure(isinstance(groups, list), "请明确列出修改组。")
        whole = {
            f
            for g in groups
            if isinstance(g, dict) and isinstance(g.get("files"), list)
            for f in g["files"]
            if isinstance(f, str)
        }
        submitted_ids = {
            cid
            for g in groups
            if isinstance(g, dict) and isinstance(g.get("ids"), list)
            for cid in g["ids"]
            if isinstance(cid, str)
        }
        locked, prev = self._locked_priors(packet, submitted_ids)
        patches = rp.catalog(
            self,
            tree,
            inputs,
            sorted(set(diff) - whole),
            TEXT,
            locked_by_file=locked,
            prev_record=prev,
        )
        index = {
            b["blockId"]: b["patches"]
            for b in rp.blocks(patches, self.directory(self.current) / "source")
        }
        for g in groups:
            rp.expand(g, index)
            ensure("responses" not in g, "答复请在顶层 responses 提交。")
        rp.attach_responses(groups, req.get("responses", []))
        selected = set(packet["ids"])
        retained = {cid for g in packet["priorGroups"] for cid in g["ids"]}
        allowed = selected | retained
        submitted = {cid for group in groups for cid in group["ids"]}
        for prior in packet["priorGroups"]:
            if not set(prior["ids"]) & (selected | submitted):
                groups.append(prior)
        names = [f for g in groups for f in g.get("files", [])]
        ids = [cid for g in groups for cid in g["ids"]]
        ensure(
            len(set(ids)) == len(ids)
            and set(ids) <= allowed
            and retained <= set(ids)
            and selected <= set(ids),
            "请保留之前的修改组，同一意见不能跨组。",
        )
        claims = {pid for g in groups for pid in g.get("patches", [])}
        ensure(len(set(names)) == len(names) and set(names) <= set(diff), "整文件须恰好归入一组。")
        partial = sorted(set(diff) - set(names))
        ensure(
            set(partial) == {e["file"] for e in patches} and claims == {e["patchId"] for e in patches},
            "变化文件或补丁未完整覆盖，或编号已过期。",
        )
        for f in partial:
            base_raw = rp.snapshot(self.directory(self.current) / "source", self.current["files"], f)
            raw = rp.compose(base_raw, f, [e for e in patches if e["file"] == f])
            ensure(digest(raw) == inputs[f], "补丁重组与副本不符。")
        if p:
            ensure(
                inputs != p["files"]
                or req.get("responses")
                or any(g.get("responses") for g in packet["priorGroups"]),
                "与原建议稿相同，无新修改。",
            )
            kept = {pid for g in packet["priorGroups"] for pid in g.get("patches", [])}
            for rejected in packet.get("excluded", []):
                ensure(not set(rejected.get("files", [])) & set(diff), "本轮包含已拒绝文件。")
                banned = set(rejected.get("patches", [])) - kept
                for old in p.get("patches", []):
                    if old.get("patchId") in banned:
                        ensure(old["file"] not in names and old["patchId"] not in claims, "本轮包含已拒绝补丁。")
            for prior in packet["priorGroups"]:
                related = [g for g in groups if set(g["ids"]) & set(prior["ids"])]
                same = (
                    len(related) == 1
                    and related[0].get("responses") == prior.get("responses")
                    and set(related[0].get("patches", [])) == set(prior.get("patches", []))
                    and set(related[0].get("files", [])) == set(prior.get("files", []))
                    and all(inputs.get(f) == p["files"].get(f) for f in prior.get("files", []))
                )
                if prior["ids"][0] in packet.get("feedback", {}):
                    ensure(not same, "存在尚未修改的重改项，请检查后重新提交。")
                if not selected.intersection(prior["ids"]):
                    ensure(
                        same
                        or (
                            not prior.get("patches")
                            and any(
                                selected.intersection(g["ids"])
                                and set(prior["files"]) <= set(g["files"])
                                for g in related
                            )
                        ),
                        "未选中的既有修订已改变。",
                    )
        return self.stage(
            tree,
            inputs,
            groups,
            packet["revision"],
            req.get("title", "当前对话修订"),
            packet,
            patches=patches,
        )

    def stage(self, tree, inputs, groups, revision, title, packet=None, patches=(), edits=None):
        guard = packet or self.records["proposal"] or dict(revision=revision)
        comments = self.guard_comments(guard)["comments"]
        if edits is None:
            edits = {
                name: rp.snapshot(tree, inputs, name) if name in inputs else None
                for name in changed(self.current["files"], inputs)
            }
        record, reused = self.checked(packet or {}, inputs, edits, title)
        record.pop("_pdfDigests", None)
        answers = {k: v for g in groups for k, v in g.get("responses", {}).items()}
        live = self.guard_comments(guard)
        results = {
            k: dict(resolution="applied", why=rp.explanation(g, k) or g["why"])
            for g in groups
            for k in g["ids"]
        }
        for cid, response in answers.items():
            result = results[cid]
            if response["why"] != result["why"]:
                result["why"] += "\n" + response["why"]
            result["response"] = response
            if not any(cid in g["ids"] and (g.get("patches") or g.get("files")) for g in groups):
                result["resolution"] = "closed"
        notes = {c["comment_id"]: c["body"] for c in comments if c["comment_id"] in results}
        anchors = {
            c["comment_id"]: deepcopy(c.get("pdf")) for c in comments if c["comment_id"] in results
        }
        record.update(
            label="建议稿",
            groups=groups,
            revision=live["revision"],
            commentGuard={k: v for k, v in guard.get("commentGuard", {}).items() if k in results}
            if guard.get("commentGuard") is not None
            else None,
            responses=list(answers.values()),
            results=results,
            originalNotes=notes,
            originalAnchors=anchors,
            baseId=self.current["id"],
        )
        record["patches"] = list(rp.annotate(patches, groups))
        record["patches"] = self.differences(self.current, record, groups)
        remember(self, record, packet or {})
        try:
            record["audit"] = record.get("audit") or audit(self, record)
        except (ValueError, OSError, subprocess.SubprocessError) as error:
            record["audit"] = {"manualCheck": str(error)}
        live = self.guard_comments(guard)
        self._checks.pop((packet or {}).get("job"), None)
        self.records["proposal"] = record
        write_json(self.db, self.records)
        result = dict(
            id=record["id"],
            audit=record["audit"],
            pdf=str(self.directory(record) / "build" / record["documents"][0]["pdf"]),
            warnings=record["documents"][0]["warnings"],
            files=sorted(edits),
            handled=list(results),
            reused=reused,
            responses=list(answers.values()),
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
        all_groups = self.groups(p)
        chosen_ids = set(req["ids"])
        groups = [deepcopy(g) for g in all_groups if g["ids"][0] in chosen_ids]
        ensure(groups and chosen_ids == {g["ids"][0] for g in groups}, "请按完整关联组选择修改。")
        dropped = [g for g in all_groups if g["ids"][0] not in chosen_ids]
        for g in groups:
            kept_shared = {}
            for pid in g.get("patches", []):
                for other in dropped:
                    if pid in other.get("patches", []):
                        key = other["ids"][0]
                        why = (
                            other.get("patchWhy", {}).get(pid)
                            or rp.explanation(other, key)
                            or other.get("why", "")
                        )
                        kept_shared.setdefault(pid, {}).setdefault(key, [])
                        if why and why not in kept_shared[pid][key]:
                            kept_shared[pid][key].append(why)
            if kept_shared:
                merged_shared = deepcopy(g.get("retainedShared", {}))
                for pid, sources in kept_shared.items():
                    for key, notes in sources.items():
                        bucket = merged_shared.setdefault(pid, {}).setdefault(key, [])
                        for note in notes:
                            if note not in bucket:
                                bucket.append(note)
                g["retainedShared"] = merged_shared
        edits, patches = rp.selected_changes(self, p, groups)
        inputs = dict(self.current["files"])
        for name, raw in edits.items():
            if raw is None:
                inputs.pop(name, None)
            else:
                inputs[name] = digest(raw)
        return self.stage(None, inputs, groups, p["revision"], "已筛选的修订", patches=patches, edits=edits)

    def differences(self, a, b, groups=(), full=False):
        owner = {f: g for g in groups for f in g.get("files", [])}
        result = []
        if not full and b.get("baseId") == a["id"]:
            result.extend(e for e in b.get("patches", []) if e.get("patchId"))
        if not full and a["id"] in b.get("rounds", []):
            # A round diff uses proposal coordinates, while IDs refer to the official base.
            active = {cid: g["ids"][0] for g in groups for cid in g["ids"]}
            sides = [[e for e in r.get("patches", []) if e.get("patchId")] for r in (a, b)]
            for name in sorted({e["file"] for side in sides for e in side}):
                if name in owner or any(name not in r["files"] for r in (a, b)):
                    continue
                left, right = [
                    rp.snapshot(self.directory(r) / "source", r["files"], name).decode("utf8")
                    for r in (a, b)
                ]
                for edit in rp.split(name, left, right):
                    if edit.get("eolOnly"):
                        continue
                    keys = {}
                    for patches, x, y in (
                        (sides[0], edit["start"], edit["end"]),
                        (sides[1], edit["newStart"], edit["newEnd"]),
                    ):
                        for patch in patches:
                            if patch["file"] != name:
                                continue
                            lo, hi = patch["newStart"], patch["newEnd"]
                            if (
                                max(x, lo) < min(y, hi)
                                or (lo == hi and x <= lo <= y)
                                or (x == y and lo <= x <= hi)
                            ):
                                for cid in patch["groupIds"]:
                                    keys[active.get(cid, "withdrawn:" + cid)] = patch["patchId"]
                    if not keys:
                        # Fallback to line overlap when boundary deletion/insertion shifts offsets.
                        for patches, line_lo, text_span in (
                            (sides[0], edit.get("line", 0), edit.get("before", "")),
                            (sides[1], edit.get("newLine", 0), edit.get("after", "")),
                        ):
                            line_hi = line_lo + text_span.rstrip("\r\n").count("\n")
                            for patch in patches:
                                if patch["file"] != name:
                                    continue
                                p_lo = patch.get("newLine", 0)
                                p_hi = p_lo + patch.get("after", "").rstrip("\r\n").count("\n")
                                if p_lo and line_lo and p_lo <= line_hi and line_lo <= p_hi:
                                    for cid in patch["groupIds"]:
                                        keys[active.get(cid, "withdrawn:" + cid)] = patch["patchId"]
                    if keys:
                        for key, pid in keys.items():
                            result.append(dict(edit, patchId=pid, id=key, groupIds=[key]))
                    else:
                        result.append(dict(edit, unowned=True))
        covered = {e["file"] for e in result}
        diff = changed(a["files"], b["files"])
        for f in sorted(
            set(diff) | ({k for k in a["files"] if k.lower().endswith(".tex")} if full else set())
        ):
            if f in covered:
                continue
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
        r = next((r for r in self.available() + self.round_records() if r["id"] == key), None)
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
