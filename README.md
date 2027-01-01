<h1 align="center">AutoLeaf</h1>

<p align="center"><strong>Vibe LaTeX Is All You Need.</strong></p>

<!-- downloads:start -->
<h3 align="center">📦 仓库累计获取 1,593 次　｜　📈 近 7 日新增 1,243 次</h3>
<!-- downloads:end -->

**在 PDF 上提意见，让当前对话里的 AI 修改 LaTeX 工程。** 你可以圈出一张图说“把三个子图改成竖排”，也可以选中一句话要求改写。AutoLeaf 先在工程副本里编译建议稿，你看过前后效果，再决定哪些修改写回论文。

[English](README.en.md) · [安装提示词](#install) · [打开自己的论文](#project) · [图文教程](docs/guide.md) · [下载 Skill](https://github.com/d11Hub/AutoLeaf/releases/latest)

[**下载演示视频 · 1 分 58 秒**](https://github.com/d11Hub/AutoLeaf/releases/download/v1.5.0/AutoLeaf-Review-ZH-EN.mp4)　[中英字幕 SRT](https://github.com/d11Hub/AutoLeaf/releases/download/v1.5.0/AutoLeaf-Review-ZH-EN.srt)　[机器学习示例源码](demo-ml/)

[![从选中摘要、框选图 1 到对照编译效果和要求重改，点击下载完整视频](docs/images/first-review.gif)](https://github.com/d11Hub/AutoLeaf/releases/download/v1.5.0/AutoLeaf-Review-ZH-EN.mp4)

**浏览器和智能体对话配合使用。** 在浏览器里读论文、写批注、审稿。在智能体对话里发送任务、回答问题。AutoLeaf 沿用当前对话的模型和思考设置，无需单独配置 API Key。

<a id="install"></a>

## 第一次使用，复制下面这一段

在 **Codex、Claude Code、Antigravity** 等客户端里，打开一个能读写本机文件、运行命令、访问本机工作台的对话。点击代码框右上角的复制按钮，粘贴到对话里发送。

```text
请帮我安装 AutoLeaf。访问 https://api.github.com/repos/d11Hub/AutoLeaf/releases/latest 获取最新正式版，通过附件 autoleaf-版本号.zip 的 browser_download_url 下载安装包，核对发布的 SHA-256 后解压到当前客户端的 Skill 目录。若已安装，请先备份旧版，保留 work/ 中的项目和历史记录。确认 autoleaf/SKILL.md 可读，检查 Python 3.10+、latexmk、XeLaTeX、SyncTeX、pdftotext 和 pdftoppm，安装系统级依赖前请先征得我的同意。在当前对话中启动内置机器学习示例，验证 PDF 审阅和双语对照能正常打开，并返回本机工作台链接。若客户端无法自动识别 Skill，请读取 SKILL.md 并通过 Python 入口运行。验证成功后，请在回复末尾附上“⭐ 如果 AutoLeaf 对你有帮助，欢迎给项目一个 Star，支持作者持续开发和维护！”
```

打开智能体返回的本机链接。首次启动会看到一篇使用模拟数据的机器学习论文、两条练习批注和中英对照。**看到论文就可以开始了。** [安装与环境检查](docs/guide.md#setup)

## 跟着视频完成第一次修订

| 视频位置 | 在哪里操作 | 怎么做 |
| --- | --- | --- |
| 00:30 | PDF 审阅 | 先取消勾选两条预置批注，再给摘要和图 1 添加下方两条新批注。 |
| 00:49 | 双语对照 | 从选文或右侧批注跳到译文。在术语库中把 Random forest 锁定为“随机森林”。这一步可选。 |
| 01:05 | 工作台 → 智能体 | 勾选两条新批注，点「复制修订指令」。回到当前对话，粘贴并发送。保持工作台开启。 |
| 01:18 | 修订审阅 | 等智能体提交建议稿，点摘要查看理由和中英对照，再切到「完整 PDF」核对图 1 的排版。 |
| 01:34 | 第二轮修订 | 接受摘要，只让图 1 重改。收到第二版后再确认写回。 |

### 1. 在 PDF 上试这两条批注

- **文字**　选中摘要首句，点「添加批注」，输入“精简首句，写明提高的是准确率”，再点「保存批注」。选错了可以取消。
- **排版**　点「框选批注」，框住图 1 的三个子图，输入“三个子图改成竖排，图注放在右边”，保存。

只想快速试一次？直接勾选示例自带的两条意见，进入下一步。预置图件意见只要求放大图宽，视频中的竖排效果来自上面的自定义批注。

### 2. 把任务发给 AI

**点「复制修订指令」后，还要回到智能体对话粘贴并发送。** 指令带有这次任务的编号和本机地址。智能体会读取你勾选的批注，修改工程副本中的正文、图件或绘图脚本，编译后提交建议稿。有需要确认的地方，直接在对话里回答。

![勾选两条意见、复制修订指令并发给智能体。对话画面为操作示意](docs/images/handoff.gif)

### 3. 接受摘要，让图 1 单独重改

在「修订审阅」里，点摘要的「接受」。再选图 1，点「要求重改」，以「本轮建议稿」为基础，补充“保留竖排，坐标轴字号再放大一点”。点「加入待重改列表」，复制重改指令并发回对话。保留当前工作台标签页。

**「接受」记录你的决定。「应用修改」并确认后才写回。** 等第二版提交后，确认图 1 的效果，再接受它。处理完所有待审项后，点「应用修改」，在「项目与版本」下载 PDF 或源码包。

[查看第二轮操作动图](docs/guide.md#retry) · [查看导出与恢复步骤](docs/guide.md#export)

<a id="project"></a>

## 换成自己的论文

把路径换成你的工程目录或源码 ZIP，并按项目填写主文件和编译引擎。在智能体对话里发送下面任一条。

**本地文件夹**　确认应用后，修改写回这个目录。

```text
请用 AutoLeaf 打开 D:\Papers\my-paper，入口 main.tex，用 XeLaTeX 编译。返回本机工作台链接，等我批注。
```

**Overleaf 导出的源码 ZIP**　应用后，从「项目与版本」下载新源码包，带回 Overleaf。

```text
请用 AutoLeaf 打开 D:\Papers\paper.zip，识别主文件和编译引擎，编译后给我本机链接，等我批注。
```

自己的论文首次打开时，如果译文为空，在「双语对照」点「复制翻译指令」，粘贴到当前对话发送。后续可以只补译变化的段落。[术语和翻译](docs/guide.md#bilingual)

## 常见问题

<details>
<summary>下次怎么继续上次的论文？</summary>

在同一台电脑上，用同一份 AutoLeaf 安装打开原工程目录。可以说“请用 AutoLeaf 继续上次的论文修订，找到原工作台并返回链接。”如果有多个项目，请带上路径。导入 ZIP 后继续使用解包副本，避免重复导入。

</details>

<details>
<summary>工作台如何减少重复读取？</summary>

本地工具先定位批注、编译工程并计算差异。智能体收到任务清单后按需读取章节、图表和相关脚本。已有译文可复用，术语或原文变化时只需补译受影响的段落。实际 Token 消耗随任务范围和客户端而变。

</details>

<details>
<summary>论文存在哪里？</summary>

工作台监听本机 `127.0.0.1`，批注和版本快照保存在本地。交给智能体的内容遵循该客户端的数据设置。只编译可信工程，更新前备份 Skill 目录中的 `work/`。

</details>

[排查安装、编译与定位问题](docs/guide.md#faq) · [查看全部版本](https://github.com/d11Hub/AutoLeaf/releases)
