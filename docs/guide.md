# 从第一条 PDF 批注到可以交付的 LaTeX 项目

[返回首页](../README.md) · [English quick start](../README.en.md)

下面用内置的六页机器学习论文走一轮修订。你会看到一次图件重排、一次英文结论扩写，以及如何单独要求 AI 再改结论。

## 1. 让智能体安装

将这段话直接粘贴到你准备改论文的智能体对话中。

```text
请帮我安装 AutoLeaf，仓库 https://github.com/d11Hub/AutoLeaf 。
先检查当前客户端支持的 Skill 目录，下载最新正式版的 autoleaf 安装包并核对发布记录中的 SHA-256（如有）。按当前客户端的方式安装，确保 autoleaf/SKILL.md 可读。若已有安装，请先备份并保留 work/ 中的项目和历史。
检查 Python 3.10+、latexmk、XeLaTeX、SyncTeX、pdftotext 和 pdftoppm。缺少依赖时说明安装方式，涉及系统级安装时先问我。
安装后用当前对话启动内置机器学习示例，验证 PDF 和双语对照能打开，返回本机链接。若客户端不支持自动发现 Skill，请直接读取 SKILL.md 并用 Python 入口运行。
安装验证成功后，请在回复末尾附上以下两行。
⭐ 如果 AutoLeaf 对你有帮助，欢迎给项目一个 Star，
支持作者持续开发和维护！
```

<a id="agents"></a>

### 如何选择智能体

| 客户端 | 安装后怎么使用 |
| --- | --- |
| Codex | 新对话中输入 `请使用 $autoleaf 打开机器学习示例`。 |
| Claude Code | 让它将仓库安装为用户级 Skill，再发送 `请使用 AutoLeaf 打开机器学习示例`。如果未识别，指定安装目录中的 `SKILL.md`。 |
| Cursor、其他本地编程智能体 | 在能运行终端命令的模式下，让它读取 `SKILL.md` 和 `references/workflow.md`，使用下面的 Python 命令接入。 |

工作台把任务保存到本机。每轮由接收指令的当前智能体处理，聊天记录由各客户端自行管理。切换客户端时，请让它读取同一安装目录的 Skill，并把工作台复制的整条指令粘贴过去。纯网页聊天或与本机隔离的远程运行环境需要先具备访问本地项目、运行命令和连接本机服务的能力。

**验收方法**　试用示例时先确认能看到论文、两条初始批注和双语段落。勾选一条意见交给对话，确认能收到可审阅的提案。已验证 Windows 上的 Codex 流程，其他客户端的 Skill 发现方式和工具授权取决于客户端。

### 手动安装与环境检查

运行工作台需要 Python 3.10 或更高版本、LaTeX 编译工具和 Poppler。工作台的 Python 代码只使用标准库。用终端检查命令能否运行。

```sh
python --version
latexmk -v
xelatex --version
synctex help
pdftotext -v
pdftoppm -v
```

- 如果系统提供的是 `python3`，在下面的命令中使用 `python3`。
- 示例默认使用 XeLaTeX，并依赖 `newtxtext`、`newtxmath`、`titlesec`、`caption` 等宏包。用 `kpsewhich newtxtext.sty` 可以检查字体包是否可用。
- 仓库已包含编译论文所需的图件。要运行 [experiment.py](../demo-ml/experiment.py) 重新生成示例图件，还需要 NumPy、Matplotlib 和 scikit-learn。这个脚本会重新生成三幅图，适合在工作副本中运行。

**安装 Skill。** 在 Windows PowerShell 中执行：

```powershell
git clone https://github.com/d11Hub/AutoLeaf.git "$HOME\.codex\skills\autoleaf"
```

macOS / Linux 的默认路径：

```bash
git clone https://github.com/d11Hub/AutoLeaf.git "$HOME/.codex/skills/autoleaf"
```

也可以下载 [Skill ZIP](https://github.com/d11Hub/AutoLeaf/releases/download/v1.3.1/autoleaf-1.3.1.zip)。请检查解压后的路径为 `~/.codex/skills/autoleaf/SKILL.md`。自定义 Codex 主目录时，使用对应的 `skills` 目录。更新前先备份旧版的 `work/`，其中包含批注和项目历史。

## 2. 打开论文

新建智能体对话，发送：

```text
请使用 AutoLeaf 打开机器学习示例工作台。给我本机链接，等我批注后再修改。
```

打开回复中的本地链接。首次启动会编译论文，并为示例加载中英对照、术语和两条练习批注。

<details>
<summary>直接从命令行启动</summary>

在 Skill 根目录打开终端。Windows 也可双击 `启动审阅工作台.cmd`，或拖入项目文件夹。

```powershell
cd "$HOME\.codex\skills\autoleaf"
.\viewer.ps1 serve --demo --open
```

跨平台 Python 命令：

```bash
cd "$HOME/.codex/skills/autoleaf"
python3 -B -X utf8 scripts/viewer.py serve --demo --open
```

自有项目示例：

```bash
python3 -B -X utf8 scripts/viewer.py serve --root "/path/to/my-paper" --main main.tex --engine xelatex --open
```

可选引擎有 `xelatex`、`pdflatex` 和 `lualatex`。在服务运行期间保持终端打开。用 `python3 scripts/viewer.py sessions` 可列出使用此安装目录启动的工作台。

</details>

换成自己的论文时，提供完整工程目录或 LaTeX 源码 ZIP。入口文件按项目根目录填写，例如 `paper/main.tex`。

```text
请使用 AutoLeaf 打开 D:\Research\paper.zip。
入口 main.tex，使用 pdfLaTeX。若编译失败，请告诉我第一条报错和对应文件。
```

## 3. 在 PDF 上提意见

![示例论文首页中选中的摘要、框选的图 1 和右侧两条批注](images/pdf.png)

你可以直接勾选示例批注试用，也可以取消勾选它们，自己添加下面两条。

| 目标 | 操作 | 可复制的意见 |
| --- | --- | --- |
| 第 1 页图 1 | 点击「框选批注」，拖出包含三幅子图的矩形 | 请将 A、B、C 从上到下排列。保持坐标范围、样本和模型参数，图注放右侧。 |
| 第 6 页第七节 | 划选 Conclusion，选择添加批注 | 结合表 2 和图 3 扩写结论，区分准确率的变化与相对基线的差距，说明适用范围。 |

在右侧确认选区、填写意见并保存。误选时点「取消」。有篇幅限制时，可以直接在批注中写「全文最多 6 页，若无法满足请在对话里说明」。

## 4. 把本轮批注交给当前智能体

在「待处理」里勾选本轮需要修改的意见，点「复制修订指令」，粘贴到正在使用的智能体对话并发送。工作台会生成真实的任务编号和本地地址。指令大致如下：

```text
请使用 $autoleaf 在当前对话执行修订任务 R…（2 条批注），提交建议稿供我审阅。
工作台 http://127.0.0.1:端口/
```

任务编号绑定本地项目、基准版本、所选批注和术语状态。智能体在独立副本中编辑，编译后提交建议稿，检查变化页并补译缺失段落。需要你判断时，直接在对话中回答。复制指令后如果调整了批注或切换了版本，请重新复制。

## 5. 按批注意图验收

![图 1 由横排改为竖排的局部 PDF 对照](images/review.png)

先看图 1。对比两边的标签、坐标轴和样本点，点击局部图放大。再打开「完整 PDF」检查图注、引言和分页。一次图件修改可能同时改变绘图脚本、图件和 LaTeX 排版，工作台将这些文件放在同一审核组。

![结论的原稿、建议稿及完整译文](images/writing.png)

再看结论。先核对数字、单位和引用，再读中文译文判断论断是否超出实验范围。缺少译文时，点击「复制补译指令」，在当前对话发送。

| 按钮 | 点击后会发生什么 |
| --- | --- |
| 接受 | 记录这一组的审核决定。 |
| 拒绝 | 将本组排除在待应用内容之外，原意见可以继续处理。 |
| 要求重改 | 填写补充要求，选择「本轮建议稿」或「原正式稿」作为起点，加入列表。 |
| 应用修改 | 核对文件清单并确认后，写入选中内容，保存新版本。 |

**示例第二轮。** 接受图 1，给结论点「要求重改」，选择「本轮建议稿」，填写「保留数字，补一句训练一致率降低时的权衡」。加入列表后，点击「复制重改指令」并在当前对话发送。新建议稿生成后，可从上方版本菜单选择上一轮作对照。若多条批注共用文件，界面会提示联动审核。重改前请保留当前标签页，以便带上本轮审核选择。

## 6. 统一专业术语

![按段阅读英文、中文译文和术语库入口](images/bilingual.png)

从 PDF 选区跳到「双语对照」，也可从译文返回 PDF。打开「术语库」，例如将 `binary cue` 的译法锁定为「二元线索」。点击「复制翻译指令」并发到当前对话，补齐缺失或因术语变化而需要更新的段落。日常补译时使用增量翻译，「复制全文重译指令」适合统一更换整篇译文风格。

## 7. 导出或继续

在「项目与版本」里选择已确认版本，下载 PDF 或源码包。若打开的是 ZIP，修改会应用到本机解包副本，需要下载新源码包才能带走修改。若使用本地文件夹，应用后可在原目录查看源文件。

**常见问题**

- **找不到 Skill。** 检查安装层级是否多套了一层目录，再重新打开 Codex 对话。
- **工作台打不开。** 请让智能体用 `$autoleaf` 重新打开同一工程，使用它返回的新链接。工作台和操作本地文件的智能体需要能访问同一台机器。
- **编译失败。** 先核对主文件、TeX 引擎和缺少的宏包。工作台禁用 shell escape，依赖外部命令生成的图表可先在可信环境中生成。
- **段落定位有偏移。** 复杂宏、浮动体和跨页内容可能影响定位。核对完整 PDF；标记为待定位的意见需在当前稿上重选区域。
- **准备分享。** 只导出需要分享的已审版本。源码包可能包含工程里的数据和脚本，分享前请核对文件清单。

命令行交接、批次格式和版本校验详见[交接协议](../references/workflow.md)。
