"""Immutable UTF-8 edits. Offsets count Python characters, including BOM and CRLF."""
from bisect import bisect_right
from difflib import SequenceMatcher
from pathlib import Path
import json
import re

from tex_base import digest, ensure

_TOKEN_RE = re.compile(
    r"\\(?:input|include|subfile|includegraphics)\*?(?:\[[^\]\n]*\])?\{[^{}\n]*\}"
    r"|\\[A-Za-z@]+\*?"
    r"|\\[^A-Za-z@\s]"
    r"|-?\d+(?:[.,]\d+)*(?:[eE][+-]?\d+)?"
    r"|[A-Za-z_][A-Za-z0-9_]*"
    r"|[\u4e00-\u9fff]"
    r"|\r\n|\n|\r"
    r"|[ \t]+"
    r"|."
)


def _norm_eol(text):
    return text.replace("\r\n", "\n").replace("\r", "\n")


def _tokenize(text):
    raws = _TOKEN_RE.findall(text)
    norms = ["\n" if t in ("\r\n", "\r") else t for t in raws]
    pos = [0]
    for tok in raws:
        pos.append(pos[-1] + len(tok))
    return raws, norms, pos


def _line_offsets(text):
    positions = [0]
    for row in text.splitlines(True):
        positions.append(positions[-1] + len(row))
    return positions


def patch_id(file, checksum, start, end, after):
    return "p" + digest(json.dumps([file, checksum, start, end, after]).encode())[:24]


def _make_patch(file, checksum, original, edited, a, b, x, y, u, v, eol_only=False):
    before, after = original[x:y], edited[u:v]
    item = dict(
        patchId=patch_id(file, checksum, x, y, after),
        file=file,
        line=bisect_right(a, x) if x < len(original) else original.count("\n") + 1,
        newLine=bisect_right(b, u) if u < len(edited) else edited.count("\n") + 1,
        start=x,
        end=y,
        newStart=u,
        newEnd=v,
        before=before,
        after=after,
        preview=original[max(0, x - 16) : x]
        + "【"
        + before[:40]
        + " → "
        + after[:40]
        + "】"
        + original[y : y + 16],
    )
    if eol_only or (before != after and _norm_eol(before) == _norm_eol(after)):
        item["eolOnly"] = True
    return item


def _split_span(file, checksum, original, edited, a, b, ox, oy, eu, ev):
    sub_orig, sub_edit = original[ox:oy], edited[eu:ev]
    if sub_orig == sub_edit:
        return []
    old, new = sub_orig.splitlines(True), sub_edit.splitlines(True)
    old_norm = [_norm_eol(row) for row in old]
    new_norm = [_norm_eol(row) for row in new]
    sa, sb = [ox], [eu]
    for row in old:
        sa.append(sa[-1] + len(row))
    for row in new:
        sb.append(sb[-1] + len(row))
    result = []

    def emit(x, y, u, v, eol_only=False):
        if original[x:y] == edited[u:v]:
            return
        result.append(_make_patch(file, checksum, original, edited, a, b, x, y, u, v, eol_only))

    def emit_eol_line(x0, x1, u0, u1):
        left, right = original[x0:x1], edited[u0:u1]
        if left == right:
            return
        body = len(left.rstrip("\r\n"))
        emit(x0 + body, x1, u0 + body, u1, eol_only=True)

    def refine(x, y, u, v):
        left, right = original[x:y], edited[u:v]
        if not left or not right:
            emit(x, y, u, v)
            return
        if _norm_eol(left) == _norm_eol(right):
            l_lines, r_lines = left.splitlines(True), right.splitlines(True)
            lx, lu = x, u
            for lr, rr in zip(l_lines, r_lines):
                if lr != rr:
                    emit_eol_line(lx, lx + len(lr), lu, lu + len(rr))
                lx += len(lr)
                lu += len(rr)
            return
        l_raw, l_norm, l_pos = _tokenize(left)
        r_raw, r_norm, r_pos = _tokenize(right)
        matcher = SequenceMatcher(
            None, l_norm, r_norm, autojunk=max(len(l_norm), len(r_norm)) > 8000
        )
        for op, i, j, k, l in matcher.get_opcodes():
            if op == "equal":
                for ti, tk in zip(range(i, j), range(k, l)):
                    if l_raw[ti] != r_raw[tk]:
                        emit(x + l_pos[ti], x + l_pos[ti + 1], u + r_pos[tk], u + r_pos[tk + 1], eol_only=True)
            else:
                emit(x + l_pos[i], x + l_pos[j], u + r_pos[k], u + r_pos[l])

    raw_ops = SequenceMatcher(None, old_norm, new_norm, autojunk=False).get_opcodes()
    # Do not let lone blank lines sandwiched between adjacent edits act as false anchors
    # (prevents 1->3 paragraph splits from misaligning against the following paragraph).
    ops = []
    idx = 0
    while idx < len(raw_ops):
        op, i, j, k, l = raw_ops[idx]
        if op == "equal":
            ops.append((op, i, j, k, l))
            idx += 1
            continue
        while (
            idx + 2 < len(raw_ops)
            and raw_ops[idx + 1][0] == "equal"
            and raw_ops[idx + 2][0] != "equal"
            and all(not old_norm[r].strip() for r in range(raw_ops[idx + 1][1], raw_ops[idx + 1][2]))
        ):
            _, _, j, _, l = raw_ops[idx + 2]
            op = "replace"
            idx += 2
        ops.append((op, i, j, k, l))
        idx += 1

    for op, i, j, k, l in ops:
        if op == "equal":
            for x, u in zip(range(i, j), range(k, l)):
                if old[x] != new[u]:
                    emit_eol_line(sa[x], sa[x + 1], sb[u], sb[u + 1])
            continue
        if j - i == l - k and all(old_norm[r].strip() for r in range(i, j)) and all(new_norm[r].strip() for r in range(k, l)):
            for x, u in zip(range(i, j), range(k, l)):
                refine(sa[x], sa[x + 1], sb[u], sb[u + 1])
        else:
            refine(sa[i], sa[j], sb[k], sb[l])
    return result


def split(file, original, edited):
    checksum = digest(original.encode())
    a, b = _line_offsets(original), _line_offsets(edited)
    return _split_span(file, checksum, original, edited, a, b, 0, len(original), 0, len(edited))


def split_reconciled(file, original, edited, prev_text=None, locked=()):
    """Preserve untouched priorGroup patchIds when same-line edits shift SequenceMatcher alignment."""
    base_patches = split(file, original, edited)
    if not locked or prev_text is None:
        return base_patches
    present = {p["patchId"] for p in base_patches}
    if all(p["patchId"] in present for p in locked):
        return base_patches
    checksum = digest(original.encode())
    a, b = _line_offsets(original), _line_offsets(edited)
    ordered = sorted(locked, key=lambda p: (p["start"], p["end"]))
    for idx, p in enumerate(ordered):
        if (
            p.get("file") != file
            or not (0 <= p["start"] <= p["end"] <= len(original))
            or original[p["start"] : p["end"]] != p["before"]
            or not (0 <= p["newStart"] <= p["newEnd"] <= len(prev_text))
            or prev_text[p["newStart"] : p["newEnd"]] != p["after"]
            or patch_id(file, checksum, p["start"], p["end"], p["after"]) != p["patchId"]
        ):
            return base_patches
        if idx and ordered[idx - 1]["end"] > p["start"]:
            return base_patches
    _, p_norm, p_pos = _tokenize(prev_text)
    _, e_norm, e_pos = _tokenize(edited)
    equal_spans = []
    for op, i, j, k, l in SequenceMatcher(
        None, p_norm, e_norm, autojunk=max(len(p_norm), len(e_norm)) > 8000
    ).get_opcodes():
        if op == "equal":
            ps, pe = p_pos[i], p_pos[j]
            es, ee = e_pos[k], e_pos[l]
            if pe - ps == ee - es and prev_text[ps:pe] == edited[es:ee]:
                equal_spans.append((ps, pe, es, ee))
    mapped = []
    min_u = 0
    for p in ordered:
        ns, ne = p["newStart"], p["newEnd"]
        found = None
        for ps, pe, es, ee in equal_spans:
            if ps <= ns and ne <= pe:
                u = es + (ns - ps)
                v = es + (ne - ps)
                if u >= min_u and edited[u:v] == p["after"]:
                    found = (u, v)
                    break
        if found is None:
            return base_patches
        mapped.append((p, found[0], found[1]))
        min_u = found[1]
    rebuilt = []
    oc, ec = 0, 0
    for p, u, v in mapped:
        if oc < p["start"] or ec < u:
            rebuilt.extend(_split_span(file, checksum, original, edited, a, b, oc, p["start"], ec, u))
        rebuilt.append(
            _make_patch(
                file,
                checksum,
                original,
                edited,
                a,
                b,
                p["start"],
                p["end"],
                u,
                v,
                eol_only=bool(p.get("eolOnly")),
            )
        )
        oc, ec = p["end"], v
    if oc < len(original) or ec < len(edited):
        rebuilt.extend(
            _split_span(file, checksum, original, edited, a, b, oc, len(original), ec, len(edited))
        )
    return rebuilt


def snapshot(tree, files, name):
    path = tree / name
    ensure(path.resolve().is_relative_to(tree) and name in files, "快照路径无效。")
    raw = path.read_bytes()
    ensure(digest(raw) == files[name], "快照或副本已变化：" + name)
    return raw


def catalog(desk, tree, inputs, names, text_types, locked_by_file=None, prev_record=None):
    current = desk.current["files"]
    root = desk.directory(desk.current) / "source"
    prev_root = desk.directory(prev_record) / "source" if prev_record else None
    prev_files = prev_record["files"] if prev_record else {}
    patches = []
    for name in names:
        if name not in current or name not in inputs or Path(name).suffix.lower() not in text_types:
            continue
        try:
            a = snapshot(root, current, name).decode("utf8")
            b = snapshot(tree, inputs, name).decode("utf8")
        except UnicodeDecodeError:
            continue
        if "\0" not in a + b:
            locked = (locked_by_file or {}).get(name, ())
            prev_text = None
            if locked and prev_root and name in prev_files:
                try:
                    prev_text = snapshot(prev_root, prev_files, name).decode("utf8")
                except (UnicodeDecodeError, ValueError):
                    prev_text = None
            patches.extend(split_reconciled(name, a, b, prev_text=prev_text, locked=locked))
    return patches


def compose(raw, name, patches):
    """Validate against the immutable base and rebase only the destination coordinates."""
    original, checksum = raw.decode("utf8"), digest(raw)
    output, cursor, length, line = [], 0, 0, 1
    for patch in sorted(patches, key=lambda e: (e["start"], e["end"])):
        x, y, after = patch["start"], patch["end"], patch["after"]
        ensure(
            patch["file"] == name
            and cursor <= x <= y <= len(original)
            and original[x:y] == patch["before"]
            and patch_id(name, checksum, x, y, after) == patch["patchId"],
            "补丁重叠、原文或编号无效。",
        )
        gap = original[cursor:x]
        length += len(gap)
        line += gap.count("\n")
        patch.update(newStart=length, newEnd=length + len(after), newLine=line)
        output.extend([gap, after])
        cursor = y
        line += after.count("\n")
        length += len(after)
    return ("".join(output) + original[cursor:]).encode()


def selected_changes(desk, proposal, groups):
    if not groups:
        return {}, []
    source = desk.directory(proposal) / "source"
    files = proposal["files"]
    edits = {
        f: snapshot(source, files, f) if f in files else None
        for g in groups
        for f in g.get("files", [])
    }
    wanted = {pid for g in groups for pid in g.get("patches", [])}
    patches = [dict(p) for p in proposal.get("patches", []) if p.get("patchId") in wanted]
    ensure(len(patches) == len(wanted), "缺少已选补丁。")
    for name in {p["file"] for p in patches}:
        ensure(name not in edits, "同一文件不可同时按整文件和补丁审批。")
        base = snapshot(desk.directory(desk.current) / "source", desk.current["files"], name)
        edits[name] = compose(base, name, [p for p in patches if p["file"] == name])
    return edits, patches


def annotate(patches, groups):
    for patch in patches:
        pid = patch["patchId"]
        owners = [g for g in groups if pid in g.get("patches", [])]
        ids = [cid for g in owners for cid in g["ids"]]
        yield dict(
            patch,
            id=ids[0],
            ids=ids,
            groupIds=[g["ids"][0] for g in owners],
            why=owners[0]["why"],
            groupSize=len(owners),
            same=False,
        )


def explanation(group, cid):
    notes = group.get("whyByComment", group.get("notes", {}))
    return notes.get(cid, group.get("why", "") if len(group.get("ids", [])) <= 1 else "")


def validate_group(g):
    ensure(isinstance(g, dict), "修改组必须是对象。")
    for field in ("ids", "files", "patches"):
        values = g.setdefault(field, [])
        ensure(
            isinstance(values, list)
            and all(isinstance(x, str) and x for x in values)
            and len(set(values)) == len(values),
            "批注、文件和补丁必须为无重复的字符串列表。",
        )
    ensure(g["ids"] and (g["files"] or g["patches"]), "每组须指定批注和改动。")
    for key, targets in (("whyByComment", "ids"), ("notes", "ids"), ("patchWhy", "patches")):
        notes = g.get(key, {})
        ensure(
            isinstance(notes, dict)
            and notes.keys() <= set(g[targets])
            and all(isinstance(s, str) and s.strip() for s in notes.values()),
            "说明内容或归属无效。",
        )
    why = g.setdefault("why", "")
    notes = g.get("whyByComment", g.get("notes", {}))
    ensure(
        isinstance(why, str) and (why.strip() or notes) and (not notes or set(notes) == set(g["ids"])),
        "请填写修改说明或完整的逐条说明。",
    )


def blocks(patches, root=None):
    """A disposable index over immutable patches. Never compose from a preview."""
    from itertools import groupby

    for file, edits in groupby(patches, lambda e: e["file"]):
        file_edits = list(edits)
        eol_edits = [e for e in file_edits if e.get("eolOnly")]
        content_edits = [e for e in file_edits if not e.get("eolOnly")]
        lines = (root / file).read_bytes().decode("utf8").splitlines(True) if root else []
        offsets = [0]
        for text in lines:
            offsets.append(offsets[-1] + len(text))
        for line, group in groupby(content_edits, lambda e: e["line"]):
            items = list(group)
            raw = lines[line - 1] if line <= len(lines) else ""
            # Dense rewrites often retain a whole short clause between replaced spans.
            gap = 48 if len(items) >= 6 else 10
            start = offsets[min(line - 1, len(lines))]
            batch = []
            for e in items:
                if batch:
                    prev = batch[-1]
                    between = raw[prev["end"] - start : e["start"] - start]
                    if (
                        e["newLine"] != prev["newLine"]
                        or e["start"] - prev["end"] > gap
                        or re.search(r"\\(?:begin|end)\s*\{", between + prev["before"] + prev["after"])
                    ):
                        yield _block(batch)
                        batch = []
                batch.append(e)
            yield _block(batch)
        if eol_edits:
            blk = _block(eol_edits)
            blk["eolOnly"] = True
            blk["preview"] = f"仅换行符格式变化 ({len(eol_edits)} 行 CRLF↔LF)"
            yield blk


def _block(batch):
    ids = [e["patchId"] for e in batch]
    first = batch[0]
    return dict(
        blockId="b" + digest("".join(ids).encode())[:24],
        file=first["file"],
        line=first["line"],
        newLine=first["newLine"],
        count=len(ids),
        patches=ids,
        preview=first["preview"] + (" … " + batch[-1]["preview"] if len(ids) > 1 else ""),
    )


def expand(group, index):
    ensure(isinstance(group, dict), "修改组必须是对象。")
    keys = group.pop("blocks", [])
    ensure(
        isinstance(keys, list)
        and all(isinstance(k, str) and k in index for k in keys)
        and len(set(keys)) == len(keys),
        "修改块编号无效或已过期。",
    )
    for key in keys:
        ensure(isinstance(group.setdefault("patches", []), list), "补丁必须为列表。")
        group["patches"].extend(index[key])
    validate_group(group)


def attach_responses(groups, responses):
    ensure(isinstance(responses, list), "responses 必须为列表。")
    for response in responses:
        ensure(isinstance(response, dict), "答复格式无效。")
        cid, status, why = (response.get(k) for k in ("id", "status", "why"))
        ensure(
            isinstance(cid, str)
            and cid
            and status in ("keep", "partial", "needsDecision")
            and isinstance(why, str)
            and why.strip(),
            "请填写批注 id、答复状态和理由。",
        )
        group = next((g for g in groups if cid in g["ids"]), None)
        if group is None:
            group = dict(ids=[cid], files=[], patches=[], why=why)
            groups.append(group)
        ensure(
            cid not in group.get("responses", {})
            and (status != "keep" or not (group["files"] or group["patches"])),
            "重复答复或保留项包含改动。",
        )
        group.setdefault("responses", {})[cid] = dict(id=cid, status=status, why=why)
