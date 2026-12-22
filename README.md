<h1 align="center">AutoLeaf</h1>

<p align="center"><strong>Vibe LaTeX Is All You Need.</strong></p>

<!-- downloads:start -->
<h3 align="center">📦 累计下载 38 次　｜　📈 近 7 日新增 38 次</h3>
<!-- downloads:end -->

**在 PDF 上批注，让你正在用的智能体改 LaTeX。** 选中一句话让它写得更具体，或者框住三张子图让它改成竖排。改完回到工作台看前后效果，决定哪些写回论文。

[English](README.en.md) · [安装提示词](#install) · [图文教程](docs/guide.md) · [机器学习示例](demo-ml/) · [下载 1.5.0](https://github.com/d11Hub/AutoLeaf/releases/tag/v1.5.0)

[观看 1 分 57 秒中文讲解 · 1080p / 中英字幕](https://github.com/d11Hub/AutoLeaf/releases/download/v1.5.0/AutoLeaf-1.5-ZH-EN.mp4)

![从 PDF 划选、框选到逐条审阅建议稿](docs/images/overview.gif)

[下载这段操作 · MP4](https://github.com/d11Hub/AutoLeaf/releases/download/v1.5.0/overview.mp4)

<a id="install"></a>

## 先让智能体帮你安装

复制下面这段到 **Codex、Claude Code、Antigravity** 或能读写本机文件、执行命令并访问本地工作台的智能体。AutoLeaf 沿用当前对话的模型和思考设置，无需另外配置 API Key。

```text
请帮我安装 AutoLeaf，仓库 https://github.com/d11Hub/AutoLeaf 。
先检查当前客户端支持的 Skill 目录，下载最新正式版的 autoleaf 安装包并核对发布记录中的 SHA-256（如有）。按当前客户端的方式安装，确保 autoleaf/SKILL.md 可读。若已有安装，请先备份并保留 work/ 中的项目和历史。
检查 Python 3.10+、latexmk、XeLaTeX、SyncTeX、pdftotext 和 pdftoppm。缺少依赖时说明安装方式，涉及系统级安装时先问我。
安装后用当前对话启动内置机器学习示例，验证 PDF 和双语对照能打开，返回本机链接。若客户端不支持自动发现 Skill，请直接读取 SKILL.md 并用 Python 入口运行。
安装验证成功后，请在回复末尾附上以下两行。
⭐ 如果 AutoLeaf 对你有帮助，欢迎给项目一个 Star，
支持作者持续开发和维护！
```

打开自己的项目时，直接告诉智能体工程目录或源码 ZIP、主文件和编译引擎。

```text
请用 AutoLeaf 打开 D:\Papers\my-paper，入口 main.tex，用 XeLaTeX。给我本机链接，等我批注。
```

## 跟着一篇机器学习论文试一轮

### 1　文字和排版，都在 PDF 上批注

拖选摘要首句，点「添加批注」，写下“精简首句，写明提高的是准确率”。选错可以在右侧取消。要改布局，点「框选批注」，框住三幅子图，写下“三个子图改成竖排，图注放在右边”。保存后，两条要求分别出现在右侧。

![选文、取消、重新添加和框选图件](docs/images/annotate.gif)

[下载这段操作 · MP4](https://github.com/d11Hub/AutoLeaf/releases/download/v1.5.0/annotate.mp4)

### 2　从选文或批注跳到译文

点「双语对照」核对同一段的中英文，再点「返回 PDF 原文」。在术语库中锁定 **Random forest → 随机森林**，翻译和修订时智能体都能读到这条约定。批注统一留在 PDF 页。

![从 PDF 和批注双向定位，锁定术语](docs/images/bilingual.gif)

[下载这段操作 · MP4](https://github.com/d11Hub/AutoLeaf/releases/download/v1.5.0/bilingual.mp4)

### 3　把勾选的意见交给当前对话

点「复制修订指令」，粘贴到智能体对话并发送，保持工作台开启。智能体在完整工程副本里改正文、图件、脚本或排版，编译后提交建议稿。有歧义时直接在对话里确认。

回到「修订审阅」，点左侧批注看修改理由。红色表示删去的内容，绿色表示新增内容。展开「中英文对照」可以连着上下文读一遍。

![按批注看理由、改词和双语上下文](docs/images/writing.gif)

[下载这段操作 · MP4](https://github.com/d11Hub/AutoLeaf/releases/download/v1.5.0/writing.mp4)

### 4　看图的排法、表里的数和公式

点开原图放大检查坐标轴，切到「完整 PDF」看图注和分页。表格先看变化行，再展开全表检查百分比。公式左右对照，核对求和与分母。遇到局部截图裁偏或缺失，以完整 PDF 为准。

![横排改竖排、完整 PDF、表格和公式对比](docs/images/visuals.gif)

[下载这段操作 · MP4](https://github.com/d11Hub/AutoLeaf/releases/download/v1.5.0/visuals.mp4)

### 5　接受摘要，让图单独重改

这次示例有六条批注。摘要和图 1 都涉及 `sections/overview.tex`，修改能拆开，点「接受」摘要后，其余五条仍待审。选中图 1 点「要求重改」，补一句“保留竖排，坐标轴字号再放大一点”，再复制重改指令发回对话。

「接受」记录决定。点「应用修改」并确认后，才会写回已接受的修改。历史 PDF 和源码可从「项目与版本」取回。

![接受一条并对另一条提出补充要求](docs/images/decisions.gif)

[下载这段操作 · MP4](https://github.com/d11Hub/AutoLeaf/releases/download/v1.5.0/decisions.mp4)

## 文件与隐私

工作台监听本机 `127.0.0.1`。编译、批注与快照留在本地，交给智能体的内容遵循该客户端的数据设置。只编译可信项目，更新前备份 `work/`。导入 ZIP 后修改的是解包副本，完成后从「项目与版本」导出新源码包。

## 致谢

AutoLeaf 源自 [Scientific Project Viewer](https://github.com/deathcats4/scientific-project-viewer)，保留原作者的 MIT 许可与署名。工作台内置 [PDF.js](templates/pdfjs/LICENSE)、[KaTeX](templates/katex/LICENSE) 与 [Lucide](templates/ICONS-LICENSE.txt)，各组件许可随对应目录提供。内置示例论文使用模拟数据。
