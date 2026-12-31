<h1 align="center">AutoLeaf</h1>

<p align="center"><strong>Vibe LaTeX Is All You Need.</strong></p>

<!-- downloads:start -->
<h3 align="center">📦 Downloads + clones 1,591　｜　📈 Last 7 days 1,339</h3>
<!-- downloads:end -->

**Comment on the PDF. Let your current agent edit the LaTeX project.** Select a sentence to clarify a claim, or draw a box around three plots to stack them vertically. Review the rebuilt paper before you apply any edits.

[中文](README.md) · [Install](#install) · [Guide in Chinese](docs/guide.md) · [ML example](demo-ml/) · [Download 1.5.0](https://github.com/d11Hub/AutoLeaf/releases/tag/v1.5.0)

[Watch the 1:57 walkthrough · 1080p / Mandarin with English and Chinese subtitles](https://github.com/d11Hub/AutoLeaf/releases/download/v1.5.0/AutoLeaf-1.5-ZH-EN.mp4)

![From PDF selections and boxes to individual review decisions](docs/images/overview.gif)

[Download this clip · MP4](https://github.com/d11Hub/AutoLeaf/releases/download/v1.5.0/overview.mp4)

<a id="install"></a>

## Ask your agent to install AutoLeaf

Paste this into **Codex, Claude Code, Antigravity** or another agent that can edit local files, run commands and reach localhost. Keep your current model and reasoning settings. AutoLeaf needs no separate API key. The interface is in Chinese.

```text
Please install AutoLeaf for this client. Get the latest stable release from https://api.github.com/repos/d11Hub/AutoLeaf/releases/latest and download the autoleaf-<version>.zip asset using its browser_download_url. Verify the published SHA-256 before extracting it into this client’s skill directory. If AutoLeaf is already installed, back it up first and preserve the projects and history in work/. Confirm that autoleaf/SKILL.md is readable and check Python 3.10+, latexmk, XeLaTeX, SyncTeX, pdftotext and pdftoppm. Ask before installing system-wide dependencies. Start the bundled machine learning demo in this session, verify that PDF review and the bilingual view open, and share the local workbench URL. If the client cannot discover the skill, read SKILL.md and use the Python entry point. After successful verification, end your reply with “⭐ If AutoLeaf helps you, please consider giving the project a star to support continued development and maintenance!”
```

For your own project, give the agent a directory or source ZIP, the entry file and the engine.

```text
Open D:\Papers\my-paper with AutoLeaf using main.tex and XeLaTeX. Send me the local URL and wait for comments.
```

## Try a revision with the machine learning example

### 1　Mark up text and layout on the PDF

Select the first sentence and click 添加批注 (add comment). Ask the agent to name the metric that improved. Cancel in the sidebar if you selected the wrong words. Use 框选批注 (box select) to enclose all three plots and ask for a vertical stack with the caption on the right. Save each request separately.

![Select, cancel, reselect and box a figure](docs/images/annotate.gif)

[Download this clip · MP4](https://github.com/d11Hub/AutoLeaf/releases/download/v1.5.0/annotate.mp4)

### 2　Check a translation without losing your place

Open 双语对照 (bilingual view) from a selection or a comment and jump back to the PDF. Lock **Random forest → 随机森林** in the glossary so your agent receives the preferred term for both translation and revision. Add comments on the PDF only.

![Jump to the aligned paragraph, return and lock a term](docs/images/bilingual.gif)

[Download this clip · MP4](https://github.com/d11Hub/AutoLeaf/releases/download/v1.5.0/bilingual.mp4)

### 3　Send the selected requests to your current chat

Click 复制修订指令 (copy revision instructions), paste into the agent chat and send. Keep the workbench open. The agent edits a project copy, including figures and plotting scripts when needed, then compiles and submits a proposal. Resolve questions in the same chat.

In 修订审阅 (review), choose a comment to read the rationale. Red marks removed words and green marks additions. Expand the bilingual comparison to read the passage in context.

![Inspect the rationale, word changes and bilingual context](docs/images/writing.gif)

[Download this clip · MP4](https://github.com/d11Hub/AutoLeaf/releases/download/v1.5.0/writing.mp4)

### 4　Check the plots, table and equation

Open the figure at full size to inspect labels. Switch to the full PDF for captions and page breaks. Start with changed rows, expand the entire table to check percentages, then compare rendered equations side by side. Use the full PDF if a local preview is clipped or missing.

![Compare layouts, PDFs, table cells and equations](docs/images/visuals.gif)

[Download this clip · MP4](https://github.com/d11Hub/AutoLeaf/releases/download/v1.5.0/visuals.mp4)

### 5　Accept the abstract and ask for another figure revision

Six comments produced six review items here. The abstract and Figure 1 both touch `sections/overview.tex`. Their edits can be separated, so accepting the abstract leaves five items pending. Select the figure, click 要求重改 (request changes), ask for larger axis labels and send the copied follow-up to the agent.

接受 (accept) records a decision. Confirm 应用修改 (apply changes) to write accepted edits. Previous PDFs and sources remain accessible in 项目与版本 (project and versions).

![Accept one change and request a revision to another](docs/images/decisions.gif)

[Download this clip · MP4](https://github.com/d11Hub/AutoLeaf/releases/download/v1.5.0/decisions.mp4)

## Files and privacy

The workbench listens on `127.0.0.1`. Compilation and snapshots stay local. Your agent's data settings apply to content it processes. Compile only trusted projects and back up `work/` before upgrades. For ZIP imports, export a new source archive after applying changes to the extracted copy.

The example uses simulated data.
