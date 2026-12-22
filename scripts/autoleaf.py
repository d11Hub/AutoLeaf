"""AutoLeaf project and bilingual review state."""
import io
import json
import re
import zipfile
from uuid import uuid4

from latex_revision import RevisionDesk
from tex_base import BASE, digest, ensure, write_json
from project_review import ProjectReview
from continuity import archive, migrate
import revision_tasks
from alignment import map_blocks, match_selection


def read_json(path, default):
    return json.loads(path.read_text("utf8")) if path.exists() else default


def paragraphs(text):
    return [s.strip() for s in re.split(r"\n\s*\n", text) if s.strip()]


def clean_terms(items):
    ensure(isinstance(items, list) and len(items) <= 3000, "请导入不超过 3000 项的术语数组。")
    seen, output = set(), []
    for item in items:
        ensure(isinstance(item, dict), "术语格式错误")
        term = {k: str(item.get(k, "")).strip()[:300] for k in ("en", "zh", "short", "note", "state")}
        ensure(term["en"] and term["zh"], "中英文术语均须填写。")
        ensure(term["en"].casefold() not in seen, "英文术语重复，请编辑已有词条。")
        seen.add(term["en"].casefold())
        if term["state"] not in ("已确认", "锁定", "待确认"):
            term["state"] = "待确认"
        output.append(term)
    return output


class AutoLeaf(ProjectReview, RevisionDesk):
    def __init__(self, *args):
        super().__init__(*args)
        self.busy = False
        self.updates = uuid4().hex
        self.index = {}
        self.terms = read_json(self.store / "terms.json", [])
        self.translations = read_json(self.store / "translations.json", {})

    def seed_demo(self):
        """Seed only the matching synthetic manuscript on the first launch."""
        first = self.store / "initialized"
        if first.exists():
            return
        seed = read_json(BASE / "references" / "ml-example.json", {})
        if self.current["version"] != seed.get("version"):
            return
        if not (self.store / "terms.json").exists():
            self.terms = seed["terms"]
            write_json(self.store / "terms.json", self.terms)
        if not (self.store / "translations.json").exists():
            self.translations = seed["translations"]
            write_json(self.store / "translations.json", self.translations)
        if not self.server_state.inbox_path.exists():
            from live_server import sanitize_comment_item

            notes = []
            for item in seed["comments"]:
                item["pdf"]["hash"] = self.current["documents"][0]["hash"]
                notes.append(sanitize_comment_item(item))
            self.server_state.write_comments(notes, 0, self.payload({}))
        first.touch()

    def language(self):
        parts = paragraphs(self.text(self.current, self.mains[0])[0])
        content = re.sub(r"\\[A-Za-z@]+\*?(?:\{[^{}\n]*\})?", " ", " ".join(parts))
        zh = len(re.findall("[一-鿿]", content)) * 3 > len(re.findall("[a-zA-Z]", content))
        return parts, ("中译英" if zh else "英译中")

    def term_context(self, text):
        return [
            t
            for t in self.terms
            if t["state"] != "待确认"
            and any(
                word and word.casefold() in text.casefold() for word in [t["en"], t["zh"], t["short"]]
            )
        ]

    def check_locked(self, before, after, direction=None):
        for term in self.term_context(before):
            if term["state"] != "锁定":
                continue
            if direction:
                source, target = ("zh", "en") if direction == "中译英" else ("en", "zh")
                if term[source].casefold() in before.casefold():
                    ensure(
                        any(
                            x and x.casefold() in after.casefold()
                            for x in (term[target], term["short"])
                        ),
                        "译文缺少锁定术语 " + term[target],
                    )
            else:
                for word in (term["zh"], term["en"], term["short"]):
                    if word and word.casefold() in before.casefold():
                        ensure(word.casefold() in after.casefold(), "改动涉及锁定术语 " + word)

    def round_records(self, target=None):
        return revision_tasks.round_records(
            self, target or self.records["proposal"] or self.current or {}
        )

    def review_text(self, text):
        direction = self.language()[1]
        key = digest(json.dumps([direction, text, self.term_context(text)], sort_keys=True).encode())
        return dict(key=key, text=text, other=self.translations.get(key, ""))

    def bilingual(self):
        parts, direction = self.language()
        peer = paragraphs(self.text(self.current, self.mains[1])[0]) if len(self.mains) > 1 else []
        rows = []
        for i, raw in enumerate(parts):
            s = raw.removeprefix("## ")
            key = digest(json.dumps([direction, s, self.term_context(s)], sort_keys=True).encode())
            other = self.translations.get(key, "")
            if not other and len(peer) == len(parts) and len(self.records["history"]) == 1:
                other = peer[i].removeprefix("## ")
            if s.startswith("$$"):
                other = s
            rows.append(dict(key=key, text=s, other=other, heading=raw.startswith("## ")))
        key = self.current["id"]
        if key not in self.index:
            cache_path = self.directory(self.current) / "blocks_cache.json"
            pdf_hash = self.current["documents"][0].get("hash", "")
            cached = None
            if cache_path.is_file():
                try:
                    blob = json.loads(cache_path.read_text("utf8"))
                    if (
                        blob.get("parserVersion") == "1.5.0"
                        and blob.get("pdfHash") == pdf_hash
                        and len(blob.get("meta", [])) == len(rows)
                    ):
                        cached = blob["meta"]
                except (OSError, ValueError, KeyError):
                    cached = None
            if cached is not None:
                self.index = {key: cached}
            else:
                meta = map_blocks(self, rows)
                self.index = {key: meta}
                try:
                    write_json(
                        cache_path,
                        dict(
                            parserVersion="1.5.0",
                            pdfHash=pdf_hash,
                            meta=[
                                {k: v for k, v in m.items() if k != "wordSpans"} for m in meta
                            ],
                        ),
                    )
                except OSError:
                    pass
        for row, meta in zip(rows, self.index[key]):
            row.update(meta)
        return rows, direction

    def view(self):
        with self.lock:
            p = self.records.get("proposal")
            info = self.info()
            rows, direction = self.bilingual() if self.current else ([], "")
            # Strip backend-only fields (candidates, wordSpans) to keep /tex/view lightweight on large PDFs.
            slim_rows = [
                {k: v for k, v in r.items() if k not in ("candidates", "wordSpans")} for r in rows
            ]
            current_diags = []
            if self.current:
                try:
                    from quality import messages

                    current_diags = messages(self, self.current)
                except (OSError, ValueError):
                    current_diags = []
            return dict(
                info,
                rows=slim_rows,
                direction=direction,
                hasTranslations=bool(self.translations),
                diagnostics=current_diags,
                terms=self.terms,
                project=self.root.name,
                projectId=self.store.name,
                current=self.current and self.current["id"],
                busy=self.busy,
                approvalIds=[g["ids"][0] for g in self.groups(p)],
                inherited=(p or {}).get("inherited", {}),
                rounds=[dict(id=r["id"], time=r["time"]) for r in self.round_records()],
                audit=(p or {}).get("audit", {}),
                included=list(p["results"]) if p else [],
                selection=self.selection(),
                receipts=self.records["receipts"],
                candidates=self.records.get("candidates", {}),
                migrated={
                    cid: entry["reason"]
                    for group in self.records.get("migrations", [])
                    for cid, entry in group.items()
                    if entry["version"] == self.current["label"]
                },
                proposal=p and p["id"],
                stale=bool(self.current and self.current["files"] != self.inputs()),
                patches=p.get("patches", []) if p else [],
                review=p.get("review", []) if p else [],
            )

    def get(self, path):
        if path.startswith("/tex/origin/"):
            from urllib.parse import unquote

            cid = unquote(path.split("/")[-1])
            note = next(
                (c for c in self.server_state.read_comments()[1]["comments"] if c["comment_id"] == cid),
                None,
            )
            ensure(note and note.get("pdf"), "选区不存在。")
            pdf = note["pdf"]
            r = next(
                (r for r in self.records["history"] if r["documents"][0]["hash"] == pdf["hash"]), None
            )
            ensure(r, "历史版本不可用。")
            return revision_tasks.region_png(revision_tasks.pdf_path(self, r), pdf), "image/png"
        if path.startswith("/tex/preview/"):
            return self.preview(path)
        if path == "/tex/view":
            return json.dumps(self.view(), ensure_ascii=False).encode(), "application/json"
        if path.startswith("/tex/zip/"):
            record = next(
                (r for r in self.available() + self.round_records() if r["id"] == path.split("/")[-1]),
                None,
            )
            ensure(record, "无效版本")
            buf = io.BytesIO()
            with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as out:
                for name in record["files"]:
                    out.write(self.directory(record) / "source" / name, name)
            return buf.getvalue(), "application/zip"
        return super().get(path)

    def post(self, action, req):
        with self.lock:
            self.load()
            if action == "ticket":
                return revision_tasks.ticket(self, req)
            if action == "proof":
                return revision_tasks.proof(self, req)
            if action == "missing":
                rows = revision_tasks.review_rows(self, req)
                missing = {k: r["text"] for k, r in rows.items() if not r["other"]}
                return dict(
                    id=req["id"],
                    version=self.current["version"],
                    direction=self.language()[1],
                    terms=self.term_context(" ".join(missing.values())),
                    missing=missing,
                )
            if action == "archive":
                return archive(self, req)
            if action == "review":
                from review_detail import detail

                return detail(self, req)
            if action == "resolve":
                p = self.records["proposal"]
                ensure(p and p["id"] == req["id"], "建议稿已变化。")
                ids = {g["ids"][0] for g in self.groups(p)}
                chosen = set(req["ids"])
                ensure(chosen and chosen <= ids, "选中的修改组无效。")
                self.guard_comments(p)
                if ids != chosen:
                    from review_detail import detail

                    def local(record):
                        review = detail(self, dict(left=self.current["id"], right=record["id"]))
                        return {
                            c["cid"]: [
                                (
                                    part.get("op"),
                                    part["clips"][1],
                                    part["clips"][0] if part.get("op") == "delete" else [],
                                    [r["key"] for r in part["paragraphs"][1]],
                                    part.get("formulas", [[], []])[1],
                                    part.get("tableDigest", [None, None])[1],
                                )
                                for part in c["parts"]
                            ]
                            for c in review["changes"]
                            if not c.get("responseOnly")
                            if c["id"] in chosen
                        }

                    def unlocated(entry):
                        op, after_boxes, before_boxes, *_ = entry
                        if op == "delete":
                            return not before_boxes
                        if op in ("code", "preamble", "media"):
                            return False
                        return not after_boxes

                    before = local(p)
                    shared = any(
                        chosen.intersection(e.get("groupIds", []))
                        and set(e.get("groupIds", [])) - chosen
                        for e in p.get("patches", [])
                    )
                    prior_pages = p.get("audit", {}).get("pages", [])
                    self.subset(req)
                    p = self.records["proposal"]
                    pages = p["audit"].get("pages", [])
                    if p["files"] == self.current["files"] and p.get("responses"):
                        super().post("apply", dict(id=p["id"]))
                        return dict(migrated={})
                    from quality import messages, difference

                    base_diags = messages(self, self.current)
                    prop_diags = messages(self, p)
                    new_diags = list(
                        difference(base_diags, prop_diags, ("type", "key", "severity", "file"))
                    )
                    critical_new = [
                        d
                        for d in new_diags
                        if d.get("severity") == "error"
                        or d.get("type")
                        in ("compileError", "undefinedReference", "undefinedCitation", "duplicateLabel")
                    ]
                    if critical_new:
                        return dict(recheck=True, reason="筛选后的 PDF 出现新增编译错误或未解析引用，请核对再应用。")
                    if not pages or pages[0] != pages[1] or pages != prior_pages:
                        return dict(recheck=True, reason="筛选后页数改变或无法确认，请复核分页。")
                    if shared:
                        return dict(recheck=True, reason="已保留接受项与拒绝项共享的补丁，请复核跨规则影响。")
                    if before != local(p) or any(
                        unlocated(entry) for parts in before.values() for entry in parts
                    ):
                        return dict(recheck=True, reason="筛选影响局部内容、位置或定位不确定，请复核筛选稿。")
                super().post("apply", dict(id=p["id"]))
                return dict(migrated=migrate(self))
            if action == "compare":
                return self.differences(
                    *[
                        next(r for r in self.available() + self.round_records() if r["id"] == req[k])
                        for k in ("left", "right")
                    ],
                    full=True
                )
            if action == "terms":
                ensure(req["base"] == self.terms, "术语表已变化，请刷新。")
                new = clean_terms(req["terms"])
                write_json(self.store / "terms.json", new)
                self.terms = new
                self.updates = uuid4().hex
                return new
            if action == "translations":
                self.verify(req)
                rows, direction = self.bilingual()
                lookup = {r["key"]: r["text"] for r in rows}
                if req.get("id"):
                    lookup.update(
                        {k: row["text"] for k, row in revision_tasks.review_rows(self, req).items()}
                    )
                changed = dict(self.translations)
                for key, value in req["translations"].items():
                    ensure(key in lookup and isinstance(value, str) and value.strip(), "译文为空或原文与术语已变化。")
                    self.check_locked(lookup[key], value, direction)
                    changed[key] = value.strip()
                write_json(self.store / "translations.json", changed)
                self.translations = changed
                self.updates = uuid4().hex
                return {"updated": len(req["translations"])}
            if action == "locate":
                ensure(self.current and req["current"] == self.current["id"], "版本已更新，请刷新。")
                return match_selection(self, self.bilingual()[0], req)
            if action == "pending":
                return self.packet(req)
            if action in ("checkout", "files", "patches", "check", "submit", "subset", "select"):
                return getattr(self, action)(req)
            result = super().post(action, req)
            if action in ("apply", "restore", "build"):
                migrate(self)
            return result
