# 从第一条 PDF 批注到可以交付的 LaTeX 项目

[返回首页](../README.md) · [English quick start](../README.en.md)

下面用内置机器学习示例试一次摘要改写和图件重排。首次打开时会看到两条预置批注。[视频](https://github.com/d11Hub/AutoLeaf/releases/download/v1.5.0/AutoLeaf-1.5-ZH-EN.mp4) 用同一篇论文演示六条自定义批注，下面也列出了复现方法。

## 1. 让智能体安装

将这段话直接粘贴到你准备改论文的智能体对话中。

```text
请帮我安装 AutoLeaf。访问 https://api.github.com/repos/d11Hub/AutoLeaf/releases/latest 获取最新正式版，通过附件 autoleaf-版本号.zip 的 browser_download_url 下载安装包，核对发布的 SHA-256 后解压到当前客户端的 Skill 目录。若已安装，请先备份旧版，保留 work/ 中的项目和历史记录。确认 autoleaf/SKILL.md 可读，检查 Python 3.10+、latexmk、XeLaTeX、SyncTeX、pdftotext 和 pdftoppm，安装系统级依赖前请先征得我的同意。在当前对话中启动内置机器学习示例，验证 PDF 审阅和双语对照能正常打开，并返回本机工作台链接。若客户端无法自动识别 Skill，请读取 SKILL.md 并通过 Python 入口运行。验证成功后，请在回复末尾附上“⭐ 如果 AutoLeaf 对你有帮助，欢迎给项目一个 Star，支持作者持续开发和维护！”
```

<a id="agents"></a>

### 如何选择智能体

| 客户端 | 安装后怎么使用 |
| --- | --- |
| Codex | 新对话中输入 `请使用 $autoleaf 打开机器学习示例`。 |
| Claude Code | 让它将仓库安装为用户级 Skill，再发送 `请使用 AutoLeaf 打开机器学习示例`。如果未识别，指定安装目录中的 `SKILL.md`。 |
| Antigravity、Cursor、其他本地编程智能体 | 在能运行终端命令的模式下，让它读取 `SKILL.md` 和 `references/workflow.md`，使用下面的 Python 命令接入。 |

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

也可以下载 [Skill ZIP](https://github.com/d11Hub/AutoLeaf/releases/download/v1.5.0/autoleaf-1.5.0.zip)。请检查解压后的路径为 `~/.codex/skills/autoleaf/SKILL.md`。自定义 Codex 主目录时，使用对应的 `skills` 目录。更新前先备份旧版的 `work/`，其中包含批注和项目历史。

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

初次启动的两条预置要求分别是明确摘要中的准确率，以及只把图 1 的宽度系数从 0.96 调到 1.0。想快速试用，可以直接勾选它们并前往第 4 步。

**复现视频时，先取消勾选两条预置批注。** 特别是“只改宽度”和重新排图会互相冲突。先选下面两条新意见就能完成一次练习。想得到视频中的六项审阅，再加上后四条。

| 位置 | 操作 | 可复制的意见 |
| --- | --- | --- |
| 摘要 | 划选第一句，点「添加批注」 | 精简首句，写明提高的是准确率。 |
| 图 1 | 点「框选批注」，拖出包含三个子图的矩形 | 三个子图改成竖排，图注放在右边。 |
| 表 2 | 框选表格 | 表 2 的准确率统一改成百分比，保留两位小数。 |
| Brier 分数 | 框选公式 | 把 Brier 分数改写成等价的平均形式，说明 n 的含义。 |
| Conclusion | 划选结论段 | 结合实验结果扩写结论，并说明研究局限。 |
| 全文 | 选中一处相关表述，注明全文范围 | 统一全文的训练、测试一致率术语。 |

![取消选文后重新添加，再给子图写排版意见](images/annotate.gif)

逐条确认选区并保存。误选时在右侧点「取消批注」。有篇幅限制时请写进批注。视频示例改排后从 6 页变成了 7 页。若想让术语约定参与本轮修订，请先完成第 6 步。不同智能体给出的措辞、分页和分组可能不同。

## 4. 把本轮批注交给当前智能体

在「待处理」里勾选本轮需要修改的意见，点「复制修订指令」，粘贴到正在使用的智能体对话并发送。工作台会生成真实的任务编号和本地地址。指令大致如下：

```text
请使用 $autoleaf 在当前对话执行修订任务 R…（6 条批注），提交建议稿供我审阅。
工作台 http://127.0.0.1:端口/
```

任务编号绑定本地项目、基准版本、所选批注和术语状态。智能体在独立副本中编辑，编译后提交建议稿，检查变化页并补译缺失段落。需要你判断时，直接在对话中回答。改稿期间可以继续新增其他批注，新增项留待下次处理。修改或删除本次选中的批注、切换版本后，请重新交接。短选文会结合上下文与段落指纹迁移。待定位项可查看旧稿选区，确认候选位置或重新选文。

## 5. 按批注意图验收

点左侧的摘要批注，先看理由，再看红色删除和绿色新增的词。展开中英对照检查语义。缺少译文时，复制补译指令发给当前智能体。

![摘要修改理由与双语对照](images/writing.gif)

图 1 的修改涉及排版、绘图脚本和图件。展开图件查看横排与竖排的差别，点开原图放大，再用完整 PDF 确认图注和分页。表格先看变化行，再看全表。公式可直接比较渲染结果。浮动体或公式的局部预览不完整时，请核对完整 PDF。

![图件、完整 PDF、表格和公式](images/visuals.gif)

| 按钮 | 点击后会发生什么 |
| --- | --- |
| 接受 | 记录这一组的审核决定。 |
| 拒绝 | 将本组排除在待应用内容之外，原意见可以继续处理。 |
| 要求重改 | 填写补充要求，选择「本轮建议稿」或「原正式稿」作为起点，加入列表。 |
| 应用修改 | 核对文件清单并确认后，写入选中内容，保存新版本。 |

对已核对建议保留、部分完成或需作者决定的意见，审阅卡会单列理由。接受纯答复只关闭批注。需要继续改时，可在具体修改处点「要求重改此处」，补充意见会带上建议稿位置和前轮反馈。

**示例第二轮**　接受摘要，给图 1 点「要求重改」，选择「本轮建议稿」，填写“保留竖排，坐标轴字号再放大一点”。加入列表后，点「复制重改指令」发给当前智能体。保留当前标签页以便带上本轮审核选择。新建议稿生成后，可选择上一轮作对照。

![接受摘要并要求重改图件](images/decisions.gif)

摘要和图 1 都涉及 `sections/overview.tex`，本次可以分别审批。遇到重叠或依赖关系时，按界面实际分组核对。

## 6. 统一专业术语

![按段阅读英文、中文译文和术语库入口](images/bilingual.gif)

从 PDF 选区或右侧批注跳到「双语对照」，也可从译文返回 PDF。打开「术语库」，例如将 `Random forest` 的译法锁定为「随机森林」。锁定术语后，下一次修订任务也会携带术语约定。点击「复制翻译指令」并发到当前对话，补齐缺失或因术语变化而需要更新的段落。日常补译时使用增量翻译，「复制全文重译指令」适合统一更换整篇译文风格。

## 7. 导出或继续

在「项目与版本」里选择已确认版本，下载 PDF 或源码包。若打开的是 ZIP，修改会应用到本机解包副本，需要下载新源码包才能带走修改。若使用本地文件夹，应用后可在原目录查看源文件。

**常见问题**

- **找不到 Skill。** 检查安装层级是否多套了一层目录，再重新打开 Codex 对话。
- **工作台打不开。** 请让智能体用 `$autoleaf` 重新打开同一工程，使用它返回的新链接。工作台和操作本地文件的智能体需要能访问同一台机器。
- **编译失败。** 先核对主文件、TeX 引擎和缺少的宏包。工作台禁用 shell escape，依赖外部命令生成的图表可先在可信环境中生成。
- **段落定位有偏移。** 复杂宏、浮动体和跨页内容可能影响定位。核对完整 PDF；标记为待定位的意见需在当前稿上重选区域。
- **准备分享。** 只导出需要分享的已审版本。源码包可能包含工程里的数据和脚本，分享前请核对文件清单。

命令行交接、批次格式和版本校验详见[交接协议](../references/workflow.md)。
