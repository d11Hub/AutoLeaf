<h1 align="center">AutoLeaf</h1>

<p align="center"><strong>Vibe LaTeX Is All You Need.</strong></p>

<!-- downloads:start -->
<h3 align="center">📦 Downloads + clones 1,592　｜　📈 Last 7 days 1,336</h3>
<!-- downloads:end -->

**Comment on a PDF and let your current AI agent revise the LaTeX project.** Select a sentence or draw a box around a figure. The agent edits a working copy and compiles a proposal. You review the rendered changes and decide what goes into the paper.

[中文](README.md) · [Installation prompt](#install) · [Open your paper](#project) · [Illustrated guide in Chinese](docs/guide.md) · [Latest release](https://github.com/d11Hub/AutoLeaf/releases/latest)

[**Download the 1:58 walkthrough**](https://github.com/d11Hub/AutoLeaf/releases/download/v1.5.0/AutoLeaf-Review-ZH-EN.mp4) · [Chinese and English subtitles](https://github.com/d11Hub/AutoLeaf/releases/download/v1.5.0/AutoLeaf-Review-ZH-EN.srt) · [Sample paper](demo-ml/)

[![Select text, mark a figure, compare PDFs and request a second pass](docs/images/first-review.gif)](https://github.com/d11Hub/AutoLeaf/releases/download/v1.5.0/AutoLeaf-Review-ZH-EN.mp4)

Keep two windows open. Use the **browser** to annotate and review the paper. Use **your agent chat** to send tasks and answer questions. AutoLeaf uses your current model and reasoning settings, with no separate API key. The workbench UI is in Chinese.

<a id="install"></a>

## First run

Copy the entire prompt into **Codex, Claude Code, Antigravity** or another agent with local file access, a terminal and access to localhost.

```text
Please install AutoLeaf for this client. Get the latest stable release from https://api.github.com/repos/d11Hub/AutoLeaf/releases/latest and download the autoleaf-<version>.zip asset using its browser_download_url. Verify the published SHA-256 before extracting it into this client’s skill directory. If AutoLeaf is already installed, back it up first and preserve the projects and history in work/. Confirm that autoleaf/SKILL.md is readable and check Python 3.10+, latexmk, XeLaTeX, SyncTeX, pdftotext and pdftoppm. Ask before installing system-wide dependencies. Start the bundled machine learning demo in this session, verify that PDF review and the bilingual view open, and share the local workbench URL. If the client cannot discover the skill, read SKILL.md and use the Python entry point. After successful verification, end your reply with “⭐ If AutoLeaf helps you, please consider giving the project a star to support continued development and maintenance!”
```

Open the local URL the agent returns. On first launch, the demo includes a machine learning paper with simulated data, two practice comments and a bilingual view. For the quickest trial, select the two preset comments and go straight to step 2.

## Follow the video

### 1. Annotate the abstract and Figure 1 · 00:30

To reproduce the video, uncheck both practice comments. The preset figure comment asks only for a width change. Add these two comments instead.

- Select the opening sentence of the abstract. Click **添加批注** (Add comment), enter “Shorten the opening sentence and specify that accuracy improved,” then click **保存批注** (Save).
- Click **框选批注** (Box), draw around all three panels in Figure 1 and enter “Stack the three panels vertically and put the caption on the right.” Save the comment.

At **00:49**, jump from a selection or a saved comment to **双语对照** (Bilingual view). You can lock “Random forest → 随机森林” in **术语库** (Glossary) before handing off the revision. Both translation and revision tasks receive the locked term.

### 2. Send the task to your agent · 01:05

Select the two comments, click **复制修订指令** (Copy revision instructions), **paste into your agent chat and send**. Keep the tab open. The instructions include the local address and task ID. The agent checks out a project copy, revises the source and plotting script as needed, compiles the paper and submits a proposal.

![Copy the instructions and send them to the agent. The chat panel is illustrative.](docs/images/handoff.gif)

### 3. Review the proposal · 01:18

Open **修订审阅** (Review). Read the explanation for the abstract, expand the bilingual text and click **接受** (Accept). Use **完整 PDF** (Full PDF) to check the new arrangement of Figure 1, including the caption and page breaks.

### 4. Revise just the figure · 01:34

Select Figure 1 and click **要求重改** (Request changes). Choose **本轮建议稿** (Current proposal), enter “Keep the vertical layout and enlarge the axis labels,” then click **加入待重改列表** (Add to revision list). Copy the new instructions back to the agent and send them. Keep the current tab open.

Accepting an edit records your decision. **应用修改** (Apply changes) writes the accepted edits after you confirm. Review the second proposal, finish the remaining decisions and apply. Under **项目与版本** (Project and versions), choose **PDF** or **源码包** (Source ZIP).

[Watch the second round](docs/images/second-round.gif)

<a id="project"></a>

## Open your own paper

Replace the path, main file and engine to match your project. Choose one prompt.

**Local folder** · Applying changes updates the source files in that folder.

```text
Use AutoLeaf to open D:\Papers\my-paper with main.tex and XeLaTeX. Send me the local URL and wait for my comments.
```

**Source ZIP from Overleaf** · AutoLeaf edits the extracted copy. Download a fresh source ZIP from Project and versions after applying changes.

```text
Use AutoLeaf to open D:\Papers\paper.zip. Identify the main file and engine, compile the paper, send me the local URL and wait for my comments.
```

To translate your paper, open **双语对照**, click **复制翻译指令** (Copy translation instructions) and send the instructions to your agent. AutoLeaf can reuse existing translations and request only affected passages. To resume later, ask your agent to reopen the same project in the same installation.

## Local files and privacy

The workbench listens on `127.0.0.1`. Compilation, source mapping, comparisons and snapshots run locally. Your agent can read the relevant sections and scripts as needed. Its data settings apply to content it processes. Compile trusted projects only and back up `work/` before updating.

[Setup and troubleshooting in Chinese](docs/guide.md#faq) · [Release history](https://github.com/d11Hub/AutoLeaf/releases)
