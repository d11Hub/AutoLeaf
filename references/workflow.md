# AutoLeaf 交接与回填

从技能目录运行，$url 为用户提供的本机地址，$task 为完整任务编号。使用 UTF-8 JSON，批处理文件放在 project 上一级的任务目录。跨平台可用 python -B -X utf8 scripts/viewer.py 代替 viewer.ps1。仅访问对应本地工作台。

## 任务编号

```powershell
& .\viewer.ps1 checkout --url $url --task $task
& .\viewer.ps1 files --url $url --id $job --brief
& .\viewer.ps1 submit --url $url --batch $batch
```

checkout 校验项目版本、术语、批注修订号、建议稿和选中范围。不要重复 pending。tasks 中 at 为原稿定位提示，retry 是本轮补充要求，last 是上次说明。重改副本已按选择保留建议或还原相应文件，已拒绝组已移出。pdf 是正式稿，previousPdf 是上一轮。只编辑返回的项目副本。以表述清晰的补充要求为准，存在冲突时问作者。按需读取 request.json 的单个字段，避免把全文、所有页面、日志或历史批注逐轮传入上下文。

批量文件示例

```json
{"job":"本次 job","title":"修订标题","groups":[
  {"ids":["批注 ID"],"files":["sections/results.tex"],"why":"简述改动和依据"},
  {"ids":["另一条 ID"],"files":["experiment.py","figures/example.pdf"],"why":"说明图件调整"}
]}
```

相对路径用 /。每个文件和已处理 ID 只出现一次。同文件或相互依赖的批注合组。未变化的既有组由系统自动保留。涉及已有组时从 priorGroups 获取需要合并的 ID 和文件。不得夹带已拒绝文件。未解决的新批注不加入。原稿、快照、版本库、请求和批注文件由系统维护。提交失败时继续修正副本，提交成功后需要修改则重新 checkout，过期任务重新确认范围。

## 校验和增量翻译

检查 submit 返回的 audit.pages、changedPages、newWarnings 与 warnings。用 viewer.ps1 proof --url $url --id $id 生成局部图，在当前对话查看 images 中的文件（0 开头为修改前，1 为修改后）。extraPages、checkManually、分页变化或定位不准时，用 pdftoppm 查看相应整页。验证图表、跨页、数据、交叉引用及每条批注意图。无法自动判定时检查完整相关页面。编译错误从首个相关报错开始定位。无需重复渲染相同快照。

missingTranslations 大于零或收到补译请求时，$id 为建议稿或对比右侧版本 ID。历史轮次对比有 --left 时两条命令都传相同值。

```powershell
& .\viewer.ps1 missing --url $url --id $id
& .\viewer.ps1 translations --url $url --id $id --batch $translations
```

只翻译 missing 字典中的段落，保留公式、表格和数字，使用相应术语。回填 {"version":"返回的正式稿 version","translations":{"返回的原文键":"译文"}}。每批小于 512 KiB，复查 missing 为空。纯排版跳过。旧工作台缺少 missing 接口时使用该版本协议，明确能力限制。

## 无编号或旧版入口

收到明确版本、修订号、建议稿、批注 ID 时原样传入 checkout 的 --version、--revision、--id、--ids（逗号分隔）。未指定时按勾选项。1.3 可加 --brief，范围不明时先 pending 核对。旧版交接需显式保留 priorGroups。重改已处理组需给出原 ID。兼容旧工作台的 apply、restore 仅在作者明确授权时使用。

## 双语与术语

```powershell
& .\viewer.ps1 reading --url $url
& .\viewer.ps1 terms --url $url --batch $termsFile
& .\viewer.ps1 translations --url $url --batch $translationFile
```

仅补齐缺失翻译时优先用 reading --brief。完整 reading 返回 version、direction、terms、rows。pid 用于定位段落，key 用于回填。若只翻译一段，按指令指定 pid 选择行。正文与译文分别为 text 与 other。未指定重译范围时处理 other 为空的内容。保留 Markdown 表格结构、公式、引文、数值和标题编号，保持学术语体。已锁定的术语优先。按需分批，每批 JSON 小于 512 KiB。

terms 输入 {"base":[原术语数组],"terms":[合并后的完整数组]}，每条包含 en、zh、short、note、state 字符串。新增设为“待确认”，保留已确认和锁定项。术语调整后重新 reading，避免使用旧 key。

translations 输入 {"version":"正式稿哈希","translations":{"原文key":"译文"}}。相同原文和术语条件下复用翻译。完成后再次 reading 核对缺失项。双语数据本地存储，不改变原稿。复杂宏、扫描图像和部分公式可能需要人工核对位置。

