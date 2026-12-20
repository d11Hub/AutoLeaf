# AutoLeaf

**Vibe LaTeX Is All You Need.**

在 PDF 上圈出要改的地方，把批注交给当前 Codex 对话。AutoLeaf 让你在编译后的论文里检查结果，确认后再写回 LaTeX 项目。

[English](README.en.md) · [安装与使用](docs/guide.md) · [机器学习示例](demo-ml/) · [MIT 许可证](LICENSE)

> 在图 1 上画框，写下「三个子图改成竖排，保持数据和坐标范围，图注放右边」。

![图 1 修订实录。左侧是原来的横排三联图，右侧是重新绘制并编译后的竖排三联图。](docs/images/review.png)

这次修改涉及绘图脚本、生成的 PDF 图件和插图所在的 LaTeX 文件。你在目录中只看到一条「图片竖向排列」，可以一次接受整组修改。点开局部图可放大，切到「完整 PDF」可检查分页和相邻段落。

## 第一次使用

准备 Python 3.10+、带 `latexmk` 和 `synctex` 的 TeX 环境，以及 Poppler 的 `pdftotext` 和 `pdftoppm`。内置论文默认用 XeLaTeX。Windows 上可用下面的 PowerShell 命令安装 Skill。也可以下载 [1.3.0 安装包](https://github.com/d11Hub/AutoLeaf/releases/download/v1.3.0/autoleaf-1.3.0.zip)，解压后将 autoleaf 文件夹放进 Codex 的 skills 目录。

```powershell
git clone https://github.com/d11Hub/AutoLeaf.git "$HOME\.codex\skills\autoleaf"
```

在新的 Codex 对话里发送以下指令。

```text
请使用 $autoleaf 打开机器学习示例工作台，给我本地链接。
```

1. **批注。** 示例首页已有两条待处理意见。也可以在 PDF 上划选文字或框选图表，填写意见并保存。
2. **交给当前对话。** 勾选批注，点击「复制修订指令」，粘贴到 Codex 发送。保持工作台服务运行。遇到互相矛盾的要求，智能体会在对话中与你核对。
3. **审阅。** 打开「修订审阅」，查看修改前后的版面和文字。点「接受」或「拒绝」记录决定。需要调整时，点「要求重改」，汇总后复制重改指令。
4. **应用。** 审核完毕，点「应用修改」，核对涉及的文件并确认。可在「项目与版本」下载 PDF 和源码包，或恢复历史快照。

要打开自己的项目，把下面的路径换成论文目录或从 Overleaf 导出的源码 ZIP。

```text
请使用 $autoleaf 打开 D:\Papers\my-paper，入口 main.tex，使用 XeLaTeX。
```

[查看图文教程、其他系统的启动命令和常见问题](docs/guide.md)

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

<details>
<summary>查看中英文对照和术语入口</summary>

![论文中英文按段对齐，右上角提供术语库](docs/images/bilingual.png)

</details>

## 数据和模型

工作台使用本机回环地址。写作和翻译由你粘贴指令的当前对话执行，沿用该对话的模型与设置，工作台无需另配模型密钥。智能体读取的内容受你使用的客户端和模型服务的数据设置约束。

`work/` 保存项目副本、批注、翻译和历史版本，已加入 Git 忽略清单。只编译可信项目。使用 ZIP 时，应用修改会更新解包副本，可从版本菜单导出新 ZIP。

## 致谢

AutoLeaf 源自 [Scientific Project Viewer](https://github.com/deathcats4/scientific-project-viewer)，保留原作者的 MIT 许可与署名。工作台使用 [PDF.js](templates/pdfjs/LICENSE)、[KaTeX](templates/katex/LICENSE) 和 [Lucide](templates/ICONS-LICENSE.txt)。字体、字符映射及 WebAssembly 组件的许可随各自目录提供。示例论文使用模拟数据。
