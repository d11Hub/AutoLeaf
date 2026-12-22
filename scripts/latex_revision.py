"""Connect compiled versions to the original viewer, inbox and revision comparison."""
import json
import threading


from latex_compiler import Library

from latex_source_map import locate, read_text
from tex_base import BASE, digest, ensure, write_json


class RevisionDesk(Library):
    def __init__(self, root, mains, engine):
        super().__init__(root, mains, engine)
        self.lock = threading.RLock()
        self.cache = {}
        self.server_state = None
        self.build_error = ""

    def text(self, record, main):
        key = record["id"], main
        if key not in self.cache:
            self.cache[key] = read_text(self.directory(record), main)
        return self.cache[key]

    def available(self):
        return self.records["history"] + (
            [self.records["proposal"]] if self.records["proposal"] else []
        )

    def info(self):
        return dict(
            main=self.mains[0],
            release="1.5.0",
            store=str(self.store),
            updates=self.updates,
            root=str(self.root),
            engine=self.engine,
            error=self.build_error,
            versions=[
                dict(
                    {key: r[key] for key in ("id", "version", "label", "title", "documents", "time")},
                    resolved=list(r.get("results", {})),
                )
                for r in self.available()
            ],
        )

    def analyze(self, root, skip_image_embed=False):
        return dict(project_name="AutoLeaf", version_tag="")

    def payload(self, model, live_asset_mode=False):
        return dict(
            project_name=self.root.name,
            project_id=self.store.name,
            version_tag=self.current["label"] if self.current else "",
            manuscripts=[dict(curr_rel=self.mains[0])],
            latex=self.info(),
            comment_results=self.records["receipts"],
        )

    def inbox(self, revision):
        code, packet = self.server_state.read_comments()
        ensure(code == 200 and packet["revision"] == revision, "批注清单已变化，请重新交接。")
        return packet["comments"]

    def guard_comments(self, snapshot, live=None):
        """An unchanged selected set survives unrelated inbox writes."""
        code, inbox = live if live is not None else self.server_state.read_comments()
        ensure(code == 200, "无法读取批注。")
        guard = snapshot.get("commentGuard")
        if guard is None:
            ensure(inbox["revision"] == snapshot["revision"], "批注清单已变化，请重新交接。")
        else:
            notes = {c["comment_id"]: c for c in inbox["comments"]}
            for cid, pair in guard.items():
                ensure(pair == [notes.get(cid), self.records["receipts"].get(cid)], "所选批注已变化，请重新交接。")
        return inbox

    def handoff(self, req):
        ensure(self.current and self.inputs() == self.current["files"], "请先编译当前稿。")
        ensure(req["version"] == self.current["version"], "版本已切换，请重新交接。")
        wanted = set(req["ids"])
        items = [c for c in self.inbox(req["revision"]) if c["comment_id"] in wanted]
        ensure(len(items) == len(wanted) and items, "所选批注无效。")
        output = []
        for c in items:
            cid = c["comment_id"]
            ensure(
                self.records["receipts"].get(cid, {}).get("resolution") in (None, "partial"),
                "存在已处理批注，请刷新。",
            )
            main = c.get("file")
            row = dict(c)
            if main in self.mains:
                text, included = self.text(self.current, main)
                pdf = next(d for d in self.current["documents"] if d["file"] == main)
                if (c.get("content_hash") and c["content_hash"] != digest(text.encode())) or (
                    c.get("pdf") and c["pdf"]["hash"] != pdf["hash"]
                ):
                    row["source"] = dict(match="stale", reason="批注版本与当前稿不一致")
                elif c.get("points"):
                    row["source"] = dict(
                        match="review",
                        points=[
                            locate(self.directory(self.current), main, p, included) for p in c["points"]
                        ],
                    )
                else:
                    row["source"] = locate(self.directory(self.current), main, c, included)
            else:
                row["source"] = dict(match="review", reason="请核对图件或非主稿位置")
            output.append(row)
        return dict(
            root=str(self.root),
            version=self.current["version"],
            revision=req["revision"],
            comments=output,
        )

    def post(self, action, req):
        with self.lock:
            self.load()
            if action == "handoff":
                return self.handoff(req)
            if action == "build":
                ensure(not self.records["proposal"], "请先处理建议稿。")
                self.baseline(force=True)
                self.build_error = ""
            elif action in ("apply", "discard"):
                p = self.records["proposal"]
                ensure(p and p["id"] == req["id"], "建议稿已变化。")
                if action == "apply":
                    with self.server_state._lock:
                        status, packet = self.server_state._read_comments_unlocked()
                        self.guard_comments(p, (status, packet))
                        only_answers = p["files"] == self.current["files"] and p.get("responses")
                        stamp = (
                            self.current["label"]
                            if only_answers
                            else f'v{len(self.records["history"])+1:02}'
                        )
                        if only_answers:
                            ensure(self.inputs() == self.current["files"], "源文件已改变，请重新核对。")
                            self.records["receipts"].update(
                                {cid: dict(result, label=stamp) for cid, result in p["results"].items()}
                            )
                            self.records["proposal"] = None
                            write_json(self.db, self.records)
                            return self.info()
                        self.publish(
                            p,
                            {
                                **self.records["receipts"],
                                **{
                                    cid: dict(result, label=stamp)
                                    for cid, result in p["results"].items()
                                },
                            },
                        )
                else:
                    self.records["proposal"] = None
                    write_json(self.db, self.records)
            elif action == "restore":
                ensure(
                    not self.records["proposal"] and req["version"] == self.current["id"],
                    "当前版本已变化或有待确认稿。",
                )
                source = next((r for r in self.records["history"][:-1] if r["id"] == req["id"]), None)
                ensure(source, "找不到指定的快照。")
                restored = self.build("恢复 " + source["label"], restore=source)
                self.publish(restored, source.get("receipts", {}))
            else:
                raise ValueError("操作不存在。")
            return self.info()

    def get(self, path):
        if path == "/tex/info":
            return (
                json.dumps(self.info(), ensure_ascii=False).encode(),
                "application/json; charset=utf-8",
            )
        if path.startswith("/tex/pdf/"):
            _, _, _, key, index = path.split("/")
            record = next((r for r in self.available() + self.round_records() if r["id"] == key), None)
            ensure(record and index.isdigit() and int(index) < len(self.mains), "无效版本。")
            doc = record["documents"][int(index)]
            return (self.directory(record) / "build" / doc["pdf"]).read_bytes(), "application/pdf"
        base = BASE / "templates"
        name = path[5:]
        target = (base / name).resolve()
        ensure(
            target.is_relative_to(base / "pdfjs")
            or target.is_relative_to(base / "katex")
            or name in ("latex.js", "latex.css", "app.js", "review.js", "icons.js"),
            "无效资源。",
        )
        mime = {
            ".mjs": "text/javascript",
            ".js": "text/javascript",
            ".css": "text/css",
            ".woff2": "font/woff2",
            ".wasm": "application/wasm",
        }.get(target.suffix, "application/octet-stream")
        return target.read_bytes(), mime
