# AutoLeaf

[![GitHub Stars](https://img.shields.io/github/stars/d11Hub/AutoLeaf?style=social)](https://github.com/d11Hub/AutoLeaf)

**Vibe LaTeX Is All You Need.**

Select text or draw boxes directly on a compiled PDF, send the annotations to your active AI agent session, and inspect every rebuilt change in a clean visual review workbench before writing approved edits back to your LaTeX project.

[中文首页](README.md) · [Illustrated Guide (Chinese)](docs/guide.md) · [Example Project](demo-ml/) · [MIT License](LICENSE)

**Bring your own agent · Zero extra API keys.** Works with Codex, Claude Code, Antigravity, or any local agent that can read/write files and run commands. AutoLeaf runs on pure Python standard library with zero third-party Python dependencies. Writing and translation stay inside your current chat session using your existing model and context. The UI is in Chinese and supports both English and Chinese manuscripts.

---

## Ask your agent to install AutoLeaf

Paste this prompt into your active agent chat:

```text
Install AutoLeaf from https://github.com/d11Hub/AutoLeaf for this agent.
Find this client's skill directory and install the autoleaf package from the latest stable release. Verify its SHA-256 against the release metadata when available. Back up any existing installation and preserve work/. Confirm that autoleaf/SKILL.md is readable.
Check Python 3.10+, latexmk, XeLaTeX, SyncTeX, pdftotext and pdftoppm. Ask before system-wide dependency installs.
Start the bundled machine learning demo in this session, verify the PDF and bilingual view, and give me the local URL. If this client cannot discover skills, read SKILL.md directly and run the Python entry point.
After successful verification, end your reply with these two lines.
⭐ If AutoLeaf helps you, please consider giving the project a star
to support continued development and maintenance!
```

---

## Interactive Revision Review

Once your agent submits a proposal, open **修订审阅** to inspect every annotation at a glance—seeing **what changed, why it changed, and how it renders** in seconds:

![Interactive revision review walkthrough: inline word diffs, bilingual comparison, changed-rows-only table diff, KaTeX equations, script source diff, AI replies, targeted redo, and full PDF semantic highlights](docs/images/compare.gif)

- **Prose edits**: A single global impact summary tracks word/character counts, pages, figures, and tables. Each card shows an inline red/green word diff strip (**改动速览**), before/after PDF crops, and expandable English–Chinese parallel text.
- **Table edits**: Long tables and `booktabs` tables display **only the modified rows** by default with cell-level highlights, plus a one-click toggle to expand the full table.
- **Equations**: Side-by-side KaTeX math rendering alongside compiled PDF excerpts, with automatic formula verification during partial acceptance.
- **Figures, scripts & preamble**: External images render side-by-side; plotting scripts (`.py`, `.r`, etc.) and preamble/layout edits show clean unified source diffs and affected page numbers.
- **Verification-only replies**: When a comment requires checking rather than editing, the agent can submit a dedicated **AI 核对答复** (`keep` / `partial` / `needsDecision`) that closes cleanly without touching source files.
- **Patch-level approval & multi-round redo**: Independent edits inside the same file, paragraph, or table stay isolated for individual **Accept / Reject / Redo** decisions. Switch to **完整 PDF** anytime for synchronized side-by-side reading with semantic highlights.

---

## Four-step revision workflow

1. **Annotate the PDF.** Highlight prose or use **框选批注** to draw a box around figures, tables, or equations, then save your comments.
2. **Send to your active session.** Check the target comments and click **复制修订指令**, then paste it into your agent chat (keep the local workbench running). The agent edits an isolated working copy and runs pre-submit build and layout checks.
3. **Review and iterate.** Accept, reject, or request targeted revisions per comment group. Each redo can start from either the current proposal or the official baseline, and round-to-round comparison partitions items into *Changed*, *Withdrawn*, and *Unchanged*.
4. **Apply with snapshots.** Click **应用修改** to write only accepted patches back to your project and auto-migrate remaining annotations. Download any snapshot's PDF or source ZIP—or restore an earlier version—from **项目与版本**.

![Box-select a figure panel in the PDF, write a comment and save it](docs/images/annotate.gif)

---

## Built for real-world LaTeX

| Capability | How AutoLeaf handles it |
| --- | --- |
| **Diverse LaTeX projects** | Supports multi-file `\input` / `\include` / `\subfile`, two-column conference papers (column-aware reading order and figure/table bounds), `\graphicspath` and extensionless `\includegraphics`, `longtable` / `tabularx`, `tcolorbox`, `lstlisting` / `\verb` (`%`-safe), macros, and theorem environments. |
| **Token-level patches & structural ops** | LaTeX-aware token diffing immune to CRLF/LF noise; automatically models modifications, insertions, deletions, cross-section moves, paragraph splits/merges, external media swaps, script edits, and preamble updates. |
| **Multi-round safety** | Rebinds untouched patch groups during same-line redos to prevent submission deadlocks; partial acceptance checks compiler warnings, page counts, formulas, and table digests before applying. |
| **Bilingual view & locked glossary** | Paragraph-aligned English–Chinese reading with two-way PDF navigation, locked terminology, and incremental translation of only missing or edited paragraphs. |

### Two-way PDF & bilingual navigation

Click **双语对照** on any PDF comment to jump directly to the aligned paragraph and glossary, then return to the exact PDF location:

![Jump from a PDF comment to the aligned bilingual paragraph, inspect the glossary, and return to the PDF](docs/images/translate.gif)

---

## Manual setup

Requirements: **Python 3.10+**, a TeX distribution (`latexmk`, `synctex`, and `xelatex` / `pdflatex`), and Poppler (`pdftotext`, `pdftoppm`). The bundled demo uses XeLaTeX and `newtx` fonts (regenerating its figures additionally uses NumPy, Matplotlib, and scikit-learn).

Clone the repository or extract the [release ZIP](https://github.com/d11Hub/AutoLeaf/releases/download/v1.5.0/autoleaf-1.5.0.zip) so that `autoleaf/SKILL.md` sits inside your client's skills directory:

```sh
git clone https://github.com/d11Hub/AutoLeaf.git "$HOME/.codex/skills/autoleaf"
```

Start the bundled demo directly from the repository root (keep the terminal open while reviewing):

```sh
python -B -X utf8 scripts/viewer.py serve --demo --open
```

Or ask your agent to open your own paper folder or Overleaf source ZIP:

```text
Use AutoLeaf to open /path/to/paper with main.tex as the entry point and XeLaTeX as the engine.
```

---

## Privacy, security & credits

- AutoLeaf binds strictly to loopback (`127.0.0.1`). Compilation, PDF alignment, and snapshot storage stay local; writing and translation run in your active agent session under its own model and data settings.
- The gitignored `work/` directory stores working copies, comments, translation caches, and snapshots—back it up before replacing an installation. Compilation disables shell escape; compile only trusted projects.
- AutoLeaf builds on [Scientific Project Viewer](https://github.com/deathcats4/scientific-project-viewer) and retains the original MIT license and notice. Bundled assets include [PDF.js](templates/pdfjs/LICENSE), [KaTeX](templates/katex/LICENSE), and [Lucide](templates/ICONS-LICENSE.txt). The bundled demo paper uses simulated data.
