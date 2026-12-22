"""Optional read-only acceptance test. Pass a v01/v02 archive path. Work only on copies."""
import json
from pathlib import Path
import shutil
import sys
import tempfile
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import latex_compiler
from autoleaf import AutoLeaf
from review_detail import blocks, position, detail
from tex_base import write_json
from review_patches import selected_changes


def exercise(archive, tmp):
    records = json.loads((archive / "versions.json").read_text("utf8"))
    a, b = (records["history"] + [records.get("proposal")])[:2]
    assert b
    packet = json.loads((archive / "comments.json").read_text("utf8"))
    comments = packet["comments"]
    ids = [c["comment_id"] for c in comments]
    assert len(set(ids)) == 6
    assert [c.get("pdf", {}).get("mode") for c in comments] == [
        "region",
        "region",
        None,
        "text",
        "text",
        None,
    ]
    root = tmp / "project"
    shutil.copytree(archive / a["id"] / "source", root)
    latex_compiler.BASE = tmp
    desk = AutoLeaf(root, ["main.tex"], "xelatex")
    for record in (a, b):
        shutil.copytree(archive / record["id"], desk.directory(record))
    desk.server_state = SimpleNamespace(read_comments=lambda: (200, packet))
    desk.records = records
    for record in (a, b):
        rows = blocks(desk, record)
        for line, kind, page in [
            (98, "table", 1),
            (160, "box", 1),
            (222, "table", 2),
            (246, "table", 3),
        ]:
            i = next(i for i, r in enumerate(rows) if r["source"]["line"] == line)
            area = position(rows, i)
            print(
                record["label"],
                line,
                kind,
                area["page"],
                [round(area[k], 4) for k in ("x", "y", "w", "h")],
                flush=True,
            )
            assert area["page"] == page and rows[i]["kind"] == kind
            assert 0.7 < area["w"] < 0.95 and 0.04 < area["h"] < 0.16
            expected = {
                98: (0.128, 0.128),
                160: (0.686, 0.741),
                222: (0.728, 0.776),
                246: (0.170, 0.226),
            }
            assert abs(area["y"] - expected[line][int(record is b)]) < 0.01
            if line in (222, 246):
                assert rows[i + 1]["text"].startswith("|") and position(rows, i + 1) == area
                assert area["h"] > 0.09
    legacy = detail(desk, dict(left=a["id"], right=b["id"]))
    assert len(legacy["changes"]) == 6
    assert all(c["status"] == "located" for c in legacy["changes"])
    print(
        "legacy", [(c["cid"][:4], len(c["parts"]), c["status"]) for c in legacy["changes"]], flush=True
    )
    desk.records = dict(history=[a], proposal=None, receipts={}, mains=desk.mains)
    write_json(desk.db, desk.records)
    job = desk.checkout(
        dict(version=a["version"], revision=packet["revision"], proposal=None, ids=ids, brief=True)
    )
    assert sum("regionImage" in item for item in job["tasks"]) == 2
    task = job["tasks"][1]
    print("targets", task, flush=True)
    assert task["intent"] == comments[1]["intent"]
    assert {(111, 111), (113, 156)} <= {(s["line"], s["end"]) for s in task["targets"]}
    edited = (desk.directory(b) / "source/main.tex").read_bytes()
    (Path(job["project"]) / "main.tex").write_bytes(edited)
    catalog = desk.patches(dict(job, raw=True))
    ps = catalog["patches"]
    dense = [x for x in catalog["blocks"] if x["line"] == 111]
    assert len(dense) == 1 and dense[0]["count"] > 10
    print("blocks", len(catalog["blocks"]), dense[0]["count"], flush=True)
    notes = [
        "替换抬头表的导师字段，保留两列信息并遵循全文匿名要求。",
        "以临时代管审批替代复杂代审情境，同步调整图中传播路径。",
        "删除表内导师信息与正文指称，避免全文出现报考对象。",
        "将实验主体改为本研究，突出实验设计。",
        "概括模型微调和后训练经历，避免过细的实现信息。",
        "统一相关及无关关联实体的定义，同步更新公式和表格。",
    ]
    groups = []
    for i, cid in enumerate(ids):
        locations = {0: [101], 1: [111, 122, 132, 139, 141, 142], 2: [101, 168], 3: [220], 4: [277]}
        selected = [
            e
            for e in ps
            if (
                e["line"] in locations[i]
                if i < 5
                else all(e["line"] not in lines for lines in locations.values())
            )
        ]
        why = {e["patchId"]: f'第 {e["line"]} 行 · ' + e["preview"] for e in selected}
        groups.append(dict(ids=[cid], patches=list(why), whyByComment={cid: notes[i]}, patchWhy=why))
    print("patches", len(ps), "groups", [len(g["patches"]) for g in groups], flush=True)
    check = desk.post("check", job)
    print("check", check, flush=True)
    assert check["ok"] and 1 <= len(check["proof"]["images"]) <= 7
    assert any(r["area"] == "图 1" and r["text"] == "判" for r in check["audit"]["layoutRisks"])
    groups[1]["blocks"] = [dense[0]["blockId"]]
    groups[1]["patches"] = [
        e["patchId"] for e in ps if e["patchId"] in groups[1]["patches"] and e["line"] != 111
    ]
    res = desk.submit(dict(job=job["job"], groups=groups))
    print("audit", res["audit"], flush=True)
    proposal = desk.records["proposal"]
    assert selected_changes(desk, proposal, proposal["groups"])[0]["main.tex"] == edited
    assert res["reused"] and res["audit"]["pages"] == [4, 4]
    assert res["audit"]["changedPages"] == [1, 2, 3] and res["audit"]["newWarnings"] == []
    assert res["audit"]["impact"]["tableChanged"] and res["audit"]["impact"]["formulaChanged"]
    assert check["pdf"] == res["pdf"]
    comments[0]["pdf"]["page"] = 4
    review = detail(desk, dict(left=a["id"], right=res["id"]))
    print(
        "cards",
        [
            (c["cid"][:4], c["status"], len(c["parts"]), [p["source"]["line"] for p in c["parts"]])
            for c in review["changes"]
        ],
        flush=True,
    )
    assert review["changes"][0]["originBox"]["page"] == 1
    assert review["changes"][0]["parts"][0]["shared"]
    # The same approval unit can have legitimate changes beyond the origin.
    original = proposal["originalAnchors"][ids[1]]
    proposal["originalAnchors"][ids[1]] = dict(original, boxes=[[0.12, 0.38, 0.5, 0.03]])
    narrowed = detail(desk, dict(left=a["id"], right=res["id"]))["changes"][1]
    assert [p["relation"] for p in narrowed["parts"]] == ["direct", "linked"]
    proposal["originalAnchors"][ids[1]] = original
    for c in review["changes"]:
        assert c["why"] == notes[ids.index(c["cid"])] and c["status"] == "located"
        assert all(p["patchWhy"] for p in c["parts"])
    try:
        desk.guard_comments(proposal)
        raise AssertionError("edited comment accepted")
    except ValueError:
        pass
    comments[0]["pdf"]["page"] = 1
    card = review["changes"][1]
    print("local", [(p["kind"], p["section"], p["pages"], p["clips"][1]) for p in card["parts"]])
    assert card["scope"] == "local" and [p["kind"] for p in card["parts"]] == ["paragraph", "figure"]
    import subprocess

    subprocess.run(
        ["node", str(Path(__file__).with_name("review_ui.js")), "--archive"],
        input=json.dumps(card).encode(),
        check=True,
    )
    proof = desk.post("proof", dict(id=res["id"]))
    all_images = desk.post("proof", dict(id=res["id"], all=True))
    prior = {
        str(box) for c in review["changes"] for p in c["parts"] for side in p["clips"] for box in side
    }
    import struct, zlib

    for path in all_images["images"]:
        data = (Path(all_images["folder"]) / path).read_bytes()
        width, height = struct.unpack(">II", data[16:24])
        assert width > 800 and height > 0
        assert len(zlib.decompress(data[data.index(b"IDAT") + 4 :])) == (width * 3 + 1) * height
    print("images", len(prior), len(proof["images"]), len(all_images["images"]), flush=True)
    assert len(proof["images"]) <= 7 < len(prior) and len(all_images["images"]) >= len(proof["images"])
    outcome = desk.post(
        "resolve", dict(id=res["id"], ids=[cid for cid in ids if cid not in (ids[0], ids[3])])
    )
    print("resolve", outcome, flush=True)
    assert outcome["recheck"] and desk.current == a
    filtered = desk.records["proposal"]
    src = (desk.directory(filtered) / "source/main.tex").read_bytes()
    assert src == edited.replace("本研究拟按时序".encode(), "本人拟按时序".encode())
    for key in ("pages", "changedPages", "newWarnings"):
        assert filtered["audit"][key] == res["audit"][key]
    from continuity import migrate
    from copy import deepcopy

    filtered["label"] = "v02"
    desk.records.update(history=[a, filtered], proposal=None)
    copied = deepcopy(comments[3])
    inbox = dict(comments=[copied], revision=packet["revision"])
    desk.server_state = SimpleNamespace(
        read_comments=lambda: (200, inbox),
        write_comments=lambda notes, rev, meta: (200, dict(revision=rev + 1)),
    )
    migration = migrate(desk)
    print("本人", migration, desk.records.get("candidates"), flush=True)
    assert migration[ids[3]]["reason"] == "上下文与段落指纹"
    assert copied["pdf"]["hash"] == filtered["documents"][0]["hash"] and copied["paragraph_hash"]
    assert copied["pdf"]["page"] == 2
    print("filtered", filtered["audit"], "PASS")


if __name__ == "__main__":
    work = Path(__file__).resolve().parents[2] / "work"
    work.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=work) as tmp:
        exercise(Path(sys.argv[1]), Path(tmp))
