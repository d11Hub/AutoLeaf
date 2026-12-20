"""Readable LaTeX paragraphs, SyncTeX hints and conservative quote matching."""
import re
import subprocess
import unicodedata
from pathlib import Path

from tex_base import tool


def expand(root, main):
    included = set()
    base = (root / main).parent

    def visit(path, parents):
        rel = path.relative_to(root).as_posix()
        if rel in parents or len(parents) > 32:
            return ""
        included.add(rel)
        raw = path.read_text("utf-8-sig")
        raw = re.sub(r"(?<!\\)%[^\n]*", "", raw)

        def inline(m):
            name = m[1].strip()
            if not name.endswith(".tex"):
                name += ".tex"
            for parent in [base, path.parent, root]:
                child = (parent / name).resolve()
                if child.is_relative_to(root) and child.is_file():
                    return "\n\n" + visit(child, parents | {rel}) + "\n\n"
            return m[0]

        return re.sub(r"\\(?:input|include)\s*\{([^{}]+)\}", inline, raw)

    return visit(root / main, set()), included


def read_text(folder, main):
    text, included = expand(folder / "source", main)
    aux = (folder / "build" / main).with_suffix(".aux")
    labels, cites = {}, {}
    for file in [aux] + [(folder / "build" / p).with_suffix(".aux") for p in included if p != main]:
        if file.is_file():
            data = file.read_text("utf8", errors="replace")
            labels.update(re.findall(r"\\newlabel\{([^}]+)\}\{\{([^{}]*)\}", data))
            cites.update(re.findall(r"\\bibcite\{([^}]+)\}\{([^{}]*)\}", data))
    title = re.search(r"\\title(?:\[[^\]]*\])?\{([^{}]+)\}", text)
    body = text.split(r"\begin{document}")[-1].split(r"\end{document}")[0]
    if title and title[1] in body and r"\begin{abstract}" in body:
        body = body[body.index(r"\begin{abstract}") :]
    body = re.sub(
        r"\\begin\{figure\*?\}(.*?)\\end\{figure\*?\}",
        lambda m: "\n\n" + next(iter(re.findall(r"\\caption\{([^{}]+)\}", m[1])), "") + "\n\n",
        body,
        flags=re.S,
    )
    body = re.sub(r"\\(?:maketitle|tableofcontents|newpage|clearpage|centering|noindent)\b", "", body)
    body = re.sub(
        r"\\(?:eqref|ref)\{([^{}]*)\}",
        lambda m: (
            "(" + labels.get(m[1], m[1]) + ")" if m[0].startswith(r"\eqref") else labels.get(m[1], m[1])
        ),
        body,
    )
    body = re.sub(
        r"\\cite[pt]?\{([^{}]+)\}",
        lambda m: "[" + ", ".join(cites.get(k.strip(), k.strip()) for k in m[1].split(",")) + "]",
        body,
    )

    def equation(m):
        label = re.search(r"\\label\{([^{}]+)\}", m[2])
        expr = re.sub(r"\\label\{[^{}]+\}", "", m[2]).strip()
        num = " (" + labels[label[1]] + ")" if label and label[1] in labels else ""
        return "\n\n$$" + expr + "$$" + num + "\n\n"

    def table(m):
        lines = m[0].splitlines()[1:-1]
        rows = []
        for line in lines:
            line = re.sub(r"\\(?:toprule|midrule|bottomrule|hline)", "", line)
            for row in line.split(r"\\"):
                if "&" in row:
                    rows.append([v.strip() for v in re.split(r"(?<!\\)&", row)])
        if len(rows) < 2:
            return "\n\n"
        rows.insert(1, ["---"] * len(rows[0]))
        return "\n\n" + "\n".join("| " + " | ".join(row) + " |" for row in rows) + "\n\n"

    def caption(m):
        label = re.search(r"\\label\{([^{}]+)\}", m[2])
        cap = re.search(r"\\caption\{([^{}]+)\}", m[2])
        number = labels.get(label[1], "") if label else ""
        name = "Fig. " if m[1].startswith("figure") else "Table "
        content = re.sub(
            r"\\(?:caption|label)\{[^{}]*\}|\\includegraphics(?:\[[^\]]*\])?\{[^{}]*\}", "", m[2]
        )
        return "\n\n" + (name + number + ". " + cap[1] if cap else "") + "\n\n" + content + "\n\n"

    body = re.sub(
        r"\\begin\{(equation\*?|align\*?|displaymath)\}(.*?)\\end\{\1\}", equation, body, flags=re.S
    )
    body = re.sub(
        r"\\begin\{(table\*?|figure\*?)\}(?:\[[^]]*\])?(.*?)\\end\{\1\}", caption, body, flags=re.S
    )
    body = re.sub(r"\\begin\{tabular\*?\}.*?\\end\{tabular\*?\}", table, body, flags=re.S)
    body = re.sub(r"\\label\{[^{}]+\}|\\(?:vspace|hspace)\*?\{[^{}]+\}", "", body)
    body = re.sub(r"\\begin\{abstract\}", "\n\n## Abstract\n\n", body)
    body = body.replace(r"\end{abstract}", "\n\n")
    count = [0, 0, 0, 0]

    def heading(m):
        level = min(3, m[1].count("sub"))
        count[level] += 1
        for k in range(level + 1, 4):
            count[k] = 0
        prefix = "" if m[2] else ".".join(str(i) for i in count[: level + 1]) + ". "
        return "\n\n## " + prefix + m[3] + "\n\n"

    body = re.sub(
        r"\\((?:sub)*section|chapter|paragraph)(\*?)(?:\[[^]]*\])?\{([^{}]+)\}", heading, body
    )
    body = body.replace("~", " ").replace(r"\%", "%").replace(r"\&", "&")
    return ((title[1] + "\n\n" if title else "") + body.strip(), included)


def reverse_sync(folder, main, anchor, included):
    root = folder / "build"
    pdf = (root / main).with_suffix(".pdf")
    x, y = anchor["point"]
    try:
        result = subprocess.run(
            [tool("synctex"), "edit", "-o", f'{anchor["page"]}:{x}:{y}:{pdf.name}'],
            cwd=pdf.parent,
            timeout=8,
            capture_output=True,
        )
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return None
    for encoding in ("utf8", "gb18030"):
        report = result.stdout.decode(encoding, "replace")
        for raw, line in re.findall(r"Input:([^\r\n]+)\r?\nLine:(\d+)", report):
            path = Path(raw.replace("\\", "/")).as_posix()
            matches = [rel for rel in included if path.endswith("/" + rel) or path == rel]
            if len(matches) == 1:
                return dict(file=matches[0], line=int(line))
    return None


def compact(text):
    return re.sub(r"\s+|\u00ad", "", unicodedata.normalize("NFKC", text))


def locate(folder, main, comment, included):
    anchor = comment.get("pdf")
    hint = reverse_sync(folder, main, anchor, included) if anchor else None
    quote = compact(comment.get("quote", ""))
    hits = []
    if quote:
        for rel in sorted(included):
            text = (folder / "source" / rel).read_text("utf-8-sig")
            visible, offsets = [], []
            for i, char in enumerate(text):
                part = compact(char)
                if part:
                    visible.append(part)
                    offsets.extend([i] * len(part))
            flat = "".join(visible)
            index = flat.find(quote)
            while index >= 0 and len(hits) < 128:
                start, end = offsets[index], offsets[index + len(quote) - 1] + 1
                line = text.count("\n", 0, start) + 1
                hits.append(dict(file=rel, start=start, line=line, before=text[start:end]))
                index = flat.find(quote, index + 1)
    if len(hits) == 1:
        return dict(match="exact", **hits[0], sync=hint)
    if hint and len(hits) > 1:
        near = [h for h in hits if h["file"] == hint["file"] and h["line"] == hint["line"]]
        if len(near) == 1:
            return dict(match="exact", **near[0], sync=hint)
    return dict(
        match="review", sync=hint, candidates=hits[:5], reason="区域或排版内容需核对" if not hits else "有多处相同原文"
    )
