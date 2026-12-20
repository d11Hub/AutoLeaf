# AutoLeaf

[![GitHub Stars](https://img.shields.io/github/stars/d11Hub/AutoLeaf?style=social)](https://github.com/d11Hub/AutoLeaf)

**Vibe LaTeX Is All You Need.**

Mark up a compiled PDF, send the comments to your current AI agent session, and review the rebuilt paper before applying changes to your LaTeX project.

[中文首页](README.md) · [Illustrated guide in Chinese](docs/guide.md) · [Example project](demo-ml/) · [MIT license](LICENSE)

**Bring your own agent.** Use Codex, Claude Code, or another local agent that can read files, run commands and reach the loopback server. AutoLeaf uses your current session and needs no separate API key. End-to-end testing covers Codex on Windows. Other clients can follow the CLI path below.

## Ask your agent to install AutoLeaf

```text
Install AutoLeaf from https://github.com/d11Hub/AutoLeaf for this agent.
Find this client's skill directory and install the autoleaf package from the latest stable release. Verify its SHA-256 against the release metadata when available. Back up any existing installation and preserve work/. Confirm that autoleaf/SKILL.md is readable.
Check Python 3.10+, latexmk, XeLaTeX, SyncTeX, pdftotext and pdftoppm. Ask before system-wide dependency installs.
Start the bundled machine learning demo in this session, verify the PDF and bilingual view, and give me the local URL. If this client cannot discover skills, read SKILL.md directly and run the Python entry point.
After successful verification, end your reply with these two lines.
⭐ If AutoLeaf helps you, please consider giving the project a star
to support continued development and maintenance!
```

## See it in action

> "Stack panels A, B and C vertically. Keep the same samples and axis limits, and put the caption on the right."

![Compare horizontal and vertical layouts, zoom in, then review the revised conclusion in both languages](docs/images/compare.gif)

One comment can involve a plotting script, a regenerated figure and a LaTeX section. AutoLeaf keeps those files together for approval. Click a preview to enlarge it, or open the full PDFs to check page breaks.

## Manual setup

You need Python 3.10+, a TeX installation with `latexmk`, `synctex` and your preferred engine, and Poppler's `pdftotext` and `pdftoppm`. The demo uses XeLaTeX and the `newtx` fonts. The Python server uses the standard library. The example figures are included. Regenerating them requires NumPy, Matplotlib and scikit-learn.

Install the skill in the default Codex skills directory with Git, or extract the [release ZIP](https://github.com/d11Hub/AutoLeaf/releases/download/v1.3.1/autoleaf-1.3.1.zip) so that `autoleaf/SKILL.md` sits directly under your skills directory.

```sh
git clone https://github.com/d11Hub/AutoLeaf.git "$HOME/.codex/skills/autoleaf"
```

Open a new Codex chat and send:

```text
Use $autoleaf to open the machine learning demo. Give me the local review link.
```

You can also start the server from the repository root. Keep the terminal open while reviewing.

```sh
python -B -X utf8 scripts/viewer.py serve --demo --open
```

For your own paper, point your agent at a trusted project folder or a LaTeX source ZIP:

```text
Use $autoleaf to open /path/to/paper with main.tex as the entry point and XeLaTeX as the engine.
```

## Your first revision

In Claude Code or other clients, ask the agent to read `SKILL.md` and follow `references/workflow.md` if the skill is not automatically detected. The interface is in Chinese. These are the controls you need for a complete round.

1. **PDF 审阅 · Review.** Select text or use **框选批注** to draw a box around a figure. Write your request and save it. The demo includes two sample comments.
2. **复制修订指令 · Copy revision request.** Select the comments to address and paste the copied request into your active agent session. It identifies the local server and a task tied to the current revision. The agent can inspect related files and ask follow-up questions in chat.
3. **修订审阅 · Check the proposal.** Inspect the rendered excerpts. For prose changes, compare the full English and Chinese paragraphs. Use **完整 PDF** to check the surrounding layout.
4. **接受 / 拒绝 / 要求重改 · Accept, reject or revise again.** Related comments that share files are reviewed together. Add follow-ups to the retry list and send **复制重改指令** to the same conversation. You can revise from the last proposal or restart a group from the official version.
5. **应用修改 · Apply.** Check the file list and confirm to write accepted changes. **项目与版本** lets you download snapshots or restore an earlier version. With a ZIP import, changes go to an extracted working copy. Export a new source ZIP to take them with you.

![Select panel A in the PDF, request larger axis labels and save the comment](docs/images/annotate.gif)

## Bilingual review

Open **双语对照** for paragraph-level English and Chinese reading. Use **术语库** to lock a preferred translation. The translation cache uses the source text, translation direction and relevant terminology. The agent can retrieve only missing translations. Add new review comments in the PDF view.

![Jump from a PDF comment to the aligned translation, inspect the glossary and return to the source](docs/images/translate.gif)

## Where the work happens

AutoLeaf serves its interface on loopback. The workbench handles local copies, compilation, PDF locations and review history. Writing and translation happen in your active agent session under that service's data settings. The workbench requires no separate model key. Keep the agent and the local project on the same machine.

The ignored `work/` directory contains copies of manuscripts, comments and translation data. Back it up before replacing an installation. Compile only trusted projects. The compiler disables shell escape. Review locations can be approximate with complex macros or floats.

## Credits

AutoLeaf builds on [Scientific Project Viewer](https://github.com/deathcats4/scientific-project-viewer) and retains the original MIT notice. Bundled dependencies include [PDF.js](templates/pdfjs/LICENSE), [KaTeX](templates/katex/LICENSE) and [Lucide](templates/ICONS-LICENSE.txt), with additional notices alongside the bundled assets. The example paper uses simulated data.
