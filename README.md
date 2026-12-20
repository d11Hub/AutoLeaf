# AutoLeaf

[![GitHub Stars](https://img.shields.io/github/stars/d11Hub/AutoLeaf?style=social)](https://github.com/d11Hub/AutoLeaf)

**Vibe LaTeX Is All You Need.**

在 PDF 上圈出要改的地方，把批注交给正在使用的 AI 智能体。AutoLeaf 让你在编译后的论文里检查结果，确认后再写回 LaTeX 项目。

[English](README.en.md) · [安装与使用](docs/guide.md) · [机器学习示例](demo-ml/) · [MIT 许可证](LICENSE)

**多智能体支持**　可配合 Codex、Claude Code，以及能读写本地文件、运行命令和访问本机工作台的其他智能体。沿用当前对话的模型和上下文，无需给 AutoLeaf 单独配置 API Key。界面为中文，支持中英双语论文。已在 Windows + Codex 上完成端到端测试，其他客户端可按[接入说明](docs/guide.md#agents)验证。

## 把这段话发给你的智能体即可安装

```text
请帮我安装 AutoLeaf，仓库 https://github.com/d11Hub/AutoLeaf 。
先检查当前客户端支持的 Skill 目录，下载最新正式版的 autoleaf 安装包并核对发布记录中的 SHA-256（如有）。按当前客户端的方式安装，确保 autoleaf/SKILL.md 可读。若已有安装，请先备份并保留 work/ 中的项目和历史。
检查 Python 3.10+、latexmk、XeLaTeX、SyncTeX、pdftotext 和 pdftoppm。缺少依赖时说明安装方式，涉及系统级安装时先问我。
安装后用当前对话启动内置机器学习示例，验证 PDF 和双语对照能打开，返回本机链接。若客户端不支持自动发现 Skill，请直接读取 SKILL.md 并用 Python 入口运行。
安装验证成功后，请在回复末尾附上以下两行。
⭐ 如果 AutoLeaf 对你有帮助，欢迎给项目一个 Star，
支持作者持续开发和维护！
```

## 实际效果

> 在图 1 上画框，写下「三个子图改成竖排，保持数据和坐标范围，图注放右边」。

![按批注对比横排和竖排图，放大检查细节，再切到结论查看中英文修订](docs/images/compare.gif)

这次修改涉及绘图脚本、生成的 PDF 图件和插图所在的 LaTeX 文件。你在目录中只看到一条「图片竖向排列」，可以一次接受整组修改。点开局部图可放大，切到「完整 PDF」可检查分页和相邻段落。

## 工作台打开后，试着改一篇论文

1. **批注。** 示例首页已有两条待处理意见。也可以在 PDF 上划选文字或框选图表，填写意见并保存。
2. **交给当前对话。** 勾选批注，点击「复制修订指令」，粘贴到当前智能体对话发送。保持工作台服务运行。遇到互相矛盾的要求，智能体会在对话中与你核对。
3. **审阅。** 打开「修订审阅」，查看修改前后的版面和文字。点「接受」或「拒绝」记录决定。需要调整时，点「要求重改」，汇总后复制重改指令。
4. **应用。** 审核完毕，点「应用修改」，核对涉及的文件并确认。可在「项目与版本」下载 PDF 和源码包，或恢复历史快照。

![在 PDF 上框选子图 A，输入字号调整要求并保存批注](docs/images/annotate.gif)

要打开自己的项目，把下面的路径换成论文目录或从 Overleaf 导出的源码 ZIP。

```text
请使用 AutoLeaf 打开 D:\Papers\my-paper，入口 main.tex，使用 XeLaTeX。
```

[查看图文教程、手动安装、启动命令和常见问题](docs/guide.md)

## 读懂每一轮修改

| 你在做什么 | AutoLeaf 如何配合 |
| --- | --- |
| 改图、改表、调版面 | 在 PDF 上选中区域，智能体可查找引用它的章节、绘图脚本和数据，在独立项目副本中修改并编译。 |
| 审核一段英文结论 | 上方看局部 PDF，下方对照修改前后的完整英文和中文。纯排版修改可直接看效果。 |
| 检查全文译法 | 在「双语对照」中按段阅读，双向定位 PDF，锁定专业术语。原文和相关术语相同时复用已有翻译。 |
| 第二轮只想改两处 | 每组可选本轮建议稿或原正式稿作为起点。未变的已接受组沿用审核决定。共用文件的批注会提示联动审核。 |
| 处理长论文 | 本地任务编号绑定版本和批注范围。智能体可以按需读取源码，查看变化页和局部图，只补译缺失段落。 |

<details>
<summary>查看文字修订示例 · 第七节结论</summary>

![结论修改前后的 PDF、英文段落和中文译文](docs/images/writing.png)

</details>

### 从 PDF 批注跳到双语对照

点击批注上的「双语对照」，核对对应段落和术语库中的译法，再点「返回 PDF 原文」回到批注位置。

![从 PDF 批注跳转到对应的双语段落，查看术语库，再返回原文](docs/images/translate.gif)

## 数据和模型

工作台使用本机回环地址。写作和翻译由你粘贴指令的当前对话执行，沿用该对话的模型与设置，工作台无需另配模型密钥。智能体读取的内容受你使用的客户端和模型服务的数据设置约束。

`work/` 保存项目副本、批注、翻译和历史版本，已加入 Git 忽略清单。只编译可信项目。使用 ZIP 时，应用修改会更新解包副本，可从版本菜单导出新 ZIP。

## 致谢

AutoLeaf 源自 [Scientific Project Viewer](https://github.com/deathcats4/scientific-project-viewer)，保留原作者的 MIT 许可与署名。工作台使用 [PDF.js](templates/pdfjs/LICENSE)、[KaTeX](templates/katex/LICENSE) 和 [Lucide](templates/ICONS-LICENSE.txt)。字体、字符映射及 WebAssembly 组件的许可随各自目录提供。示例论文使用模拟数据。
