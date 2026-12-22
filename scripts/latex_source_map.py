"""Readable LaTeX paragraphs, SyncTeX hints and conservative quote matching."""
import re
import subprocess
import unicodedata
from pathlib import Path, PurePosixPath

from tex_base import tool

_COMMENT_ZONE = re.compile(
    r"(\\begin\{(verbatim\*?|lstlisting|minted)\}.*?\\end\{\2\})"
    r"|(\\verb\*?([^a-zA-Z\s]).*?\4)"
    r"|(\\url\{[^{}\n]*\})"
    r"|((?<!\\)(?:\\\\)*)(%[^\n]*)",
    re.S,
)

_ASSET_EXTS = ("", ".pdf", ".png", ".jpg", ".jpeg", ".eps", ".webp", ".tif", ".tiff")


def strip_comments(raw):
    """Strip LaTeX % comments while preserving verbatim, lstlisting, minted, \\verb and \\url."""

    def repl(m):
        if m.group(7) is not None:
            return m.group(6) or ""
        return m.group(0)

    return _COMMENT_ZONE.sub(repl, raw)


def expand(root, main, origins=None):
    included = set()
    base = (root / main).parent
    chunks = []

    def visit(path, parents):
        rel = path.relative_to(root).as_posix()
        if rel in parents or len(parents) > 32:
            return
        included.add(rel)
        raw = strip_comments(path.read_text("utf-8-sig"))

        def append(s, pos):
            chunks.append(s)
            if origins is not None:
                line = raw.count("\n", 0, pos) + 1
                for i, piece in enumerate(s.splitlines(True)):
                    origins.extend([(rel, line + i)] * len(piece))

        pos = 0
        for m in re.finditer(r"\\(?:input|include|subfile)\s*\{([^{}]+)\}", raw):
            name = m[1].strip()
            if not name.endswith(".tex"):
                name += ".tex"
            for parent in [base, path.parent, root]:
                child = (parent / name).resolve()
                if child.is_relative_to(root) and child.is_file():
                    append(raw[pos : m.start()] + "\n\n", pos)
                    visit(child, parents | {rel})
                    append("\n\n", m.end())
                    pos = m.end()
                    break
        append(raw[pos:], pos)

    visit(root / main, set())
    return "".join(chunks), included


def argument(s, start=0, opening="{", closing="}"):
    i = start
    while i < len(s) and s[i].isspace():
        i += 1
    if not s.startswith(opening, i):
        return "", start
    depth = 0
    for j in range(i, len(s)):
        if j and s[j - 1] == "\\":
            bs = 0
            k = j - 1
            while k >= 0 and s[k] == "\\":
                bs += 1
                k -= 1
            if bs % 2 == 1:
                continue
        depth += (s[j] == opening) - (s[j] == closing)
        if not depth:
            return s[i + 1 : j], j + 1
    return "", start


def extract_graphicspaths(text):
    """Extract directories declared via \\graphicspath{{figs/}{img/}}."""
    paths = []
    for m in re.finditer(r"\\graphicspath\b", text):
        outer, _ = argument(text, m.end())
        if not outer:
            continue
        pos = 0
        while pos < len(outer):
            item, nxt = argument(outer, pos)
            if nxt == pos:
                pos += 1
                continue
            cleaned = item.strip().replace("\\", "/")
            if cleaned:
                paths.append(cleaned)
            pos = nxt
    return paths


def _norm_posix(path_str):
    parts = []
    for part in path_str.replace("\\", "/").split("/"):
        if not part or part == ".":
            continue
        if part == "..":
            if parts:
                parts.pop()
        else:
            parts.append(part)
    return "/".join(parts)


def resolve_asset(tex_file, raw_arg, graphicspaths, all_files):
    """Resolve \\includegraphics argument with ./, \\graphicspath and default extensions."""
    arg = raw_arg.strip().strip('"').replace("\\", "/")
    if not arg:
        return None
    normalized_files = {_norm_posix(f): f for f in all_files}
    tex_dir = str(PurePosixPath(tex_file).parent) if tex_file else ""
    if tex_dir == ".":
        tex_dir = ""
    prefixes = [""]
    if tex_dir:
        prefixes.append(tex_dir)
    for gp in graphicspaths or ():
        gp_clean = gp.strip("/")
        if gp_clean not in prefixes:
            prefixes.append(gp_clean)
        if tex_dir:
            joined = _norm_posix(f"{tex_dir}/{gp_clean}")
            if joined not in prefixes:
                prefixes.append(joined)
    has_ext = bool(PurePosixPath(arg).suffix)
    exts = ("",) if has_ext else _ASSET_EXTS
    for prefix in prefixes:
        base = _norm_posix(f"{prefix}/{arg}" if prefix else arg)
        for ext in exts:
            cand = base + ext
            if cand in normalized_files:
                return normalized_files[cand]
    if has_ext:
        for prefix in prefixes:
            base = _norm_posix(f"{prefix}/{arg}" if prefix else arg)
            for ext in _ASSET_EXTS[1:]:
                cand = base + ext
                if cand in normalized_files:
                    return normalized_files[cand]
    return None


def extract_macros(preamble):
    """Collect simple parameterless \\newcommand / \\renewcommand / \\def macros."""
    macros = {}
    for m in re.finditer(r"\\(?:re)?newcommand\*?\s*\{\\([A-Za-z@]+)\}\s*", preamble):
        name = m[1]
        tail = preamble[m.end() :]
        if tail.startswith("["):
            continue
        body, end = argument(preamble, m.end())
        if end > m.end() and len(body) <= 120 and r"\begin" not in body and ("\\" + name) not in body:
            macros[name] = body
    for m in re.finditer(r"\\def\s*\\([A-Za-z@]+)\s*(?=\{)", preamble):
        name = m[1]
        body, end = argument(preamble, m.end())
        if end > m.end() and len(body) <= 120 and r"\begin" not in body and ("\\" + name) not in body:
            macros.setdefault(name, body)
    return macros


def _strip_balanced_commands(s, cmd_pattern):
    out = []
    pos = 0
    for m in cmd_pattern.finditer(s):
        if m.start() < pos:
            continue
        out.append(s[pos : m.start()])
        cursor = m.end()
        if cursor < len(s) and s[cursor] == "[":
            _, cursor = argument(s, cursor, "[", "]")
        _, next_pos = argument(s, cursor)
        pos = next_pos if next_pos > cursor else m.end()
    out.append(s[pos:])
    return "".join(out)


def _unwrap_href(s):
    out = []
    pos = 0
    for m in re.finditer(r"\\href\b", s):
        if m.start() < pos:
            continue
        out.append(s[pos : m.start()])
        _, p1 = argument(s, m.end())
        label, p2 = argument(s, p1)
        if p2 > p1:
            out.append(label)
            pos = p2
        else:
            pos = m.end()
    out.append(s[pos:])
    return "".join(out)


def _extract_tcolorbox_title(body):
    stripped = body.lstrip()
    if not stripped.startswith("["):
        return "", body
    offset = len(body) - len(stripped)
    opts, end = argument(body, offset, "[", "]")
    if end == offset:
        return "", body
    title = ""
    tm = re.search(r"\btitle\s*=\s*", opts)
    if tm:
        rest = opts[tm.end() :]
        if rest.startswith("{"):
            title, _ = argument(rest, 0)
        else:
            title = rest.split(",", 1)[0].strip()
    return title, body[end:]


_FOOTNOTE_CMD = re.compile(r"\\(?:footnote|footnotetext|thanks|marginpar)\b")


def plain(s):
    s = _strip_balanced_commands(s, _FOOTNOTE_CMD)
    s = _unwrap_href(s)
    s = re.sub(
        r"\\(?:begin|end)\{center\}|\\(?:centering|noindent|selectfont|bfseries|itshape|small|footnotesize|scriptsize|tiny|large|Large|LARGE|normalsize|maketitle|tableofcontents|newpage|clearpage|smallskip|medskip|bigskip|xspace)\b",
        "",
        s,
    )
    s = re.sub(
        r"\\fontsize\s*\{[^{}]*\}\s*\{[^{}]*\}|\\(?:label|color|vspace|hspace|thispagestyle|pagestyle)\*?(?:\[[^]]*\])?\s*\{[^{}]*\}",
        "",
        s,
    )
    for _ in range(8):
        s, n = re.subn(
            r"\\(?:textbf|emph|textrm|textit|textsf|texttt|textsc|textsl|textnormal|textup|underline|mbox|mathrm|mathbf|url|textcolor\{[^{}]*\}|multicolumn\{[^{}]*\}\{[^{}]*\})\s*\{([^{}]*)\}",
            r"\1",
            s,
        )
        if not n:
            break
    s = re.sub(r"\\verb\*?([^a-zA-Z\s])(.*?)\1", r"\2", s)
    s = re.sub(r"\\\\(?:\[[^]]*\])?", " ", s)
    s = re.sub(r"(?m)^\s*\{([^{}\n]*)\}\s*$", r"\1", s)
    s = s.replace("~", " ")
    for esc, ch in (
        (r"\%", "%"),
        (r"\&", "&"),
        (r"\_", "_"),
        (r"\$", "$"),
        (r"\#", "#"),
        (r"\{", "{"),
        (r"\}", "}"),
        (r"\textasciitilde", "~"),
        (r"\textasciicircum", "^"),
        (r"\textbackslash", "\\"),
    ):
        s = s.replace(esc, ch)
    return s.strip()


TABLE = r"tabular\*?|tabularx|tabulary|longtable"
EQUATION_ENVS = (
    "equation",
    "equation*",
    "align",
    "align*",
    "displaymath",
    "gather",
    "gather*",
    "multline",
    "multline*",
    "flalign",
    "flalign*",
    "alignat",
    "alignat*",
)
VERBATIM_ENVS = ("verbatim", "verbatim*", "lstlisting", "minted")
LIST_ENVS = ("itemize", "enumerate", "description")
THEOREM_ENVS = (
    "theorem",
    "lemma",
    "proposition",
    "corollary",
    "definition",
    "remark",
    "proof",
    "example",
    "assumption",
)


def parse_table_rows(env, body):
    _, pos = argument(body, 0, "[", "]")
    if env in ("tabular*", "tabularx", "tabulary"):
        _, pos = argument(body, pos)
        _, pos = argument(body, pos, "[", "]")
    _, pos = argument(body, pos)
    data = re.sub(
        r"\\(?:toprule|midrule|bottomrule|hline|endhead|endfirsthead|endfoot|endlastfoot)(?:\[[^]]*\])?|\\(?:cline|cmidrule)(?:\([^)]*\))?\{[^{}]*\}",
        "",
        body[pos:],
    )
    rows = []
    for row in re.split(r"\\\\(?:\[[^]]*\])?|\\tabularnewline\b", data):
        cells = [plain(cell) for cell in re.split(r"(?<!\\)&", row)]
        if any(cells):
            rows.append(cells)
    return rows


def table_text(env, body):
    rows = parse_table_rows(env, body)
    if not rows:
        return ""
    escaped = [[cell.replace("|", r"\|") for cell in row] for row in rows]
    escaped.insert(1, ["---"] * len(escaped[0]))
    return "\n".join("| " + " | ".join(row) + " |" for row in escaped)


def table_rows_from_raw(raw):
    """Extract clean 2D cell arrays from a raw LaTeX table/tabular/longtable snippet."""
    cleaned = strip_comments(raw)
    tab = re.search(r"\\begin\{(" + TABLE + r")\}(.*?)\\end\{\1\}", cleaned, re.S)
    if tab:
        return parse_table_rows(tab[1], tab[2])
    return []


def _list_text(body):
    parts = re.split(r"\\item\b(?:\s*\[([^\]]*)\])?", body)
    lines = []
    if parts[0].strip():
        lead = plain(parts[0])
        if lead:
            lines.append(lead)
    for idx in range(1, len(parts), 2):
        label = plain(parts[idx] or "")
        item = plain(parts[idx + 1] if idx + 1 < len(parts) else "")
        if not item and not label:
            continue
        prefix = f"• {label}: " if label else "• "
        lines.append(prefix + item)
    return "\n".join(lines)


def _bib_text(body):
    _, pos = argument(body, 0)
    rest = body[pos:]
    items = re.split(r"\\bibitem(?:\[[^\]]*\])?\{[^{}]*\}", rest)
    lines = [plain(it) for it in items if plain(it)]
    return "\n".join(lines)


def read_text(folder, main, refs=None):
    origins = [] if refs is not None else None
    text, included = expand(folder / "source", main, origins)
    aux = (folder / "build" / main).with_suffix(".aux")
    labels, cites = {}, {}
    for file in [aux] + [(folder / "build" / p).with_suffix(".aux") for p in included if p != main]:
        if file.is_file():
            data = file.read_text("utf8", errors="replace")
            labels.update(re.findall(r"\\newlabel\{([^}]+)\}\{\{([^{}]*)\}", data))
            cites.update(re.findall(r"\\bibcite\{([^}]+)\}\{([^{}]*)\}", data))
    start = text.find(r"\begin{document}")
    start = start + len(r"\begin{document}") if start >= 0 else 0
    stop = text.find(r"\end{document}", start)
    stop = len(text) if stop < 0 else stop
    preamble = text[:start]
    macros = extract_macros(preamble)
    title_match = re.search(r"\\title(?:\[[^\]]*\])?\s*(?=\{)", text)
    title_text = ""
    title_span = None
    if title_match:
        t_val, t_end = argument(text, title_match.end())
        if t_end > title_match.end():
            title_text = t_val
            title_span = (title_match.start(), t_end)
    tbox_aliases = set(re.findall(r"\\newtcolorbox(?:\[[^]]*\])?\s*\{([^{}]+)\}", preamble))
    tbox_aliases.add("tcolorbox")
    thm_aliases = set(THEOREM_ENVS) | set(
        re.findall(r"\\newtheorem\*?\s*\{([^{}]+)\}", preamble)
    )
    box_envs = tbox_aliases | thm_aliases
    env_list = (
        [TABLE, r"table\*?", r"figure\*?", "thebibliography"]
        + [re.escape(e) for e in (*EQUATION_ENVS, *VERBATIM_ENVS, *LIST_ENVS)]
        + [re.escape(e) for e in sorted(box_envs)]
    )
    pattern = re.compile(
        r"\\begin\{(" + "|".join(env_list) + r")\}(.*?)\\end\{\1\}"
        r"|\\(chapter|(?:sub)*section|paragraph)(\*?)(?:\[[^]]*\])?\s*(?=\{)"
        r"|\\(begin|end)\{abstract\}|\n\s*\n",
        re.S,
    )
    result = []
    counts = [0] * 4

    def emit(s, left, right, kind):
        s = s.strip()
        if not s:
            return
        s = re.sub(r"\n\s*\n", "\n", s)
        result.append(s)
        if refs is not None:
            file, line = origins[left]
            last, end = origins[right - 1]
            refs.append(dict(file=file, line=line, end=end if last == file else line, kind=kind))

    def expand_macros(s):
        if not macros:
            return s
        for _ in range(2):
            changed = False
            for name, replacement in macros.items():
                token = "\\" + name
                if token in s:
                    updated, n = re.subn(
                        r"\\" + re.escape(name) + r"(?:\{\}|(?![A-Za-z@]))",
                        lambda _: replacement,
                        s,
                    )
                    if n:
                        s = updated
                        changed = True
            if not changed:
                break
        return s

    def resolve(s):
        s = expand_macros(s)
        s = re.sub(
            r"\\(eqref|ref)\{([^{}]*)\}",
            lambda m: ("({})" if m[1] == "eqref" else "{}").format(labels.get(m[2], m[2])),
            s,
        )
        return re.sub(
            r"\\cite[pt]?\{([^{}]+)\}",
            lambda m: "[" + ", ".join(cites.get(k.strip(), k.strip()) for k in m[1].split(",")) + "]",
            s,
        )

    if title_span:
        emit(plain(resolve(title_text)), title_span[0], title_span[1], "heading")
        if title_text in text[start:stop] and r"\begin{abstract}" in text[start:stop]:
            start = text.index(r"\begin{abstract}", start)
    pos = start
    while pos <= stop:
        m = pattern.search(text, pos, stop)
        end = m.start() if m else stop
        raw = text[pos:end]
        if raw.strip():
            emit(
                plain(resolve(raw)),
                pos + len(raw) - len(raw.lstrip()),
                pos + len(raw.rstrip()),
                "paragraph",
            )
        if not m:
            break
        pos = m.end()
        if m[3]:
            cmd = m[3]
            heading_raw, next_pos = argument(text, pos)
            if next_pos > pos:
                pos = next_pos
                heading_clean = plain(resolve(heading_raw))
                if cmd == "paragraph":
                    emit("## " + heading_clean, end, pos, "heading")
                else:
                    level = 0 if cmd == "chapter" else min(3, cmd.count("sub"))
                    counts[level] += 1
                    for k in range(level + 1, 4):
                        counts[k] = 0
                    prefix = "" if m[4] else ".".join(map(str, counts[: level + 1])) + ". "
                    emit("## " + prefix + heading_clean, end, pos, "heading")
        elif m[5] == "begin":
            emit("## Abstract", end, pos, "heading")
        elif m[1]:
            env = m[1]
            if env in VERBATIM_ENVS:
                code_body = m[2]
                if env in ("lstlisting", "minted"):
                    code_body = re.sub(r"^\s*\[[^\]]*\]", "", code_body)
                    if env == "minted":
                        _, skip = argument(code_body, 0)
                        code_body = code_body[skip:]
                emit(code_body.strip(), end, pos, "verbatim")
                continue
            body = resolve(m[2])
            label = re.search(r"\\label\{([^{}]+)\}", body)
            number = labels.get(label[1], "") if label else ""
            if env in box_envs:
                if env in tbox_aliases:
                    box_title, inner = _extract_tcolorbox_title(body)
                    content = plain(inner)
                    combined = f"{plain(box_title)}: {content}" if box_title and content else (plain(box_title) or content)
                    emit(combined, end, pos, "box")
                else:
                    box_title = ""
                    inner = body
                    if inner.lstrip().startswith("["):
                        off = len(inner) - len(inner.lstrip())
                        box_title, tail = argument(inner, off, "[", "]")
                        if tail > off:
                            inner = inner[tail:]
                    content = plain(inner)
                    head = f"{env.capitalize()}" + (f" ({plain(box_title)})" if box_title else "")
                    emit(f"{head}. {content}" if content else head, end, pos, "box")
            elif env in EQUATION_ENVS:
                expr = re.sub(r"\\label\{[^{}]+\}", "", body).strip()
                emit("$$" + expr + "$$" + (" (" + number + ")" if number else ""), end, pos, "equation")
            elif env in LIST_ENVS:
                emit(_list_text(body), end, pos, "list")
            elif env == "thebibliography":
                emit(_bib_text(body), end, pos, "bibliography")
            else:
                figure = env.startswith("figure")
                cap = re.search(r"\\caption(?:\[[^]]*\])?\s*", body)
                if cap:
                    caption, tail = argument(body, cap.end())
                    prefix = "" if figure else "Table " + number + ". "
                    emit(prefix + plain(caption), end, pos, "figure" if figure else "table")
                    body = body[: cap.start()] + body[tail:]
                if not figure:
                    if env in ("table", "table*"):
                        for tab in re.finditer(
                            r"\\begin\{(" + TABLE + r")\}(.*?)\\end\{\1\}", body, re.S
                        ):
                            emit(table_text(tab[1], tab[2]), end, pos, "table")
                    else:
                        emit(table_text(env, body), end, pos, "table")
    return "\n\n".join(result), included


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


def navigation(rows, anchor, hint):
    """Intersect the full selection with mapped blocks, including the body above a caption."""
    from review_detail import position, intersects

    if not anchor.get("boxes") and not hint.get("file"):
        return []
    links = {}
    lookup = {}
    for i, row in enumerate(rows):
        src = row["source"]
        raw = row.get("raw", "")
        for m in re.finditer(r"\\(label|\w*ref)\*?\{([^}]+)\}", raw):
            for key in m[2].split(","):
                loc = dict(file=src["file"], line=src["line"] + raw[: m.start()].count("\n"))
                bucket = lookup.setdefault(key.strip(), [])
                if loc not in bucket:
                    bucket.append(loc)
        hit = anchor.get("boxes") and any(
            loc["page"] == anchor["page"] and intersects(position(rows, i, loc), anchor)
            for loc in row["location"]
        )
        if not hit and (
            anchor.get("boxes")
            or not (
                hint.get("file") == src["file"] and src["line"] <= hint.get("line", 0) <= src["end"]
            )
        ):
            continue
        key = src["file"], src["line"], src["end"]
        if key not in links:
            links[key] = dict(
                src, section=row["section"], neighbors=[], resources=[], labels=[], refs=[]
            )
        target = links[key]
        for j in (i - 1, i + 1):
            if (
                0 <= j < len(rows)
                and rows[j]["source"] != src
                and rows[j]["source"] not in target["neighbors"]
            ):
                target["neighbors"].append(rows[j]["source"])
        target["labels"] = re.findall(r"\\label\{([^}]+)\}", raw)
        target["refs"] = re.findall(r"\\\w*ref\*?\{([^}]+)\}", raw)
        target["resources"] = re.findall(
            r"\\(?:includegraphics|input|include|addplot\s+table|pgfplotstableread)(?:\[[^]]*\])?\s*\{([^}]+)\}",
            raw,
        )
    for target in links.values():
        target["references"] = {k: lookup.get(k, []) for k in target["labels"] + target["refs"]}
    return list(links.values())
