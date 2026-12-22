# AutoLeaf 交接与回填

从技能目录运行，$url 为用户提供的本机地址，$task 为完整任务编号。使用 UTF-8 JSON，批处理文件放在 project 上一级的任务目录。跨平台可用 python -B -X utf8 scripts/viewer.py 代替 viewer.ps1。仅访问对应本地工作台。

## 任务编号

```powershell
& .\viewer.ps1 checkout --url $url --task $task
& .\viewer.ps1 files --url $url --id $job --brief
& .\viewer.ps1 check --url $url --id $job
& .\viewer.ps1 patches --url $url --id $job
& .\viewer.ps1 submit --url $url --batch $batch
```

checkout 校验项目版本、术语、批注修订号、建议稿和选中范围。不要重复 pending。tasks 中 intent 保留作者选择的修改类型，at 是单点线索，targets 列出选区覆盖的已映射源码块，含章节、相邻块、标签、引用位置及资源。related 提示可能交叉的同批批注。定位仅作导航，可以自由通读全文并联动修改。retry 是本轮要求，last 是上次说明。feedbackHistory 按轮次保留要求和前次说明，结合原批注核对已否定方向，最新明确要求优先。retry.target 给出建议稿版本、页码、区域、截图或 PDF 参考和源码范围，位置不确定时可能缺项。重改副本已按选择保留建议或还原相应补丁或文件，已拒绝组已移出。pdf 是正式稿，previousPdf 是上一轮。只编辑返回的项目副本。以表述清晰的补充要求为准，存在冲突时问作者。按需读取 request.json 的单个字段，避免把全文、所有页面、日志或历史批注逐轮传入上下文。

框选批注先打开 task.regionImage（jobs/<job>/regions/<cid>.png），核对红框、相邻文字和页码。渲染失败时该字段可缺省，用 region 的归一化矩形在 pdf 中核对。不要把参考图放进 project。

## 先校验工作副本

在 project 内充分改稿后运行 `viewer.py check --url $url --id $job`（POST /tex/check，传 job）。无需分组，不产生建议稿轮次。ok 为 false 时查看 diagnostics，修复后重试。成功时查看 audit 中的 diagnostics、newDiagnostics、resolvedDiagnostics、layoutRisks 和 impact。按类型、引用键、文件和严重度比较诊断。优先核查新增未定义引用、重复标签、明显溢出（至少 5 pt）、单汉字或极短末行、图表框内拥挤。扫描依据文字几何，图片内文字和复杂宏可能漏检。

修改影响摘要按提取的正文估算汉字和英文词数，列出页数、图表数、引用键增删、公式及表格内容变化。复核重要数据、实验定义和推理，不做全文数字守恒检查。查看 proof.folder 下的 proof.images，修正后再次 check。当前服务中同一任务的源码摘要与编译成果保持一致时，submit 复用编译结果。

## 拆分补丁与审批

执行 `viewer.py patches --url $url --id $job`（POST /tex/patches，传 job）。默认返回 blocks，按 file、line、newLine、preview 核对。密集改写可整块认领。`--raw`（接口传 raw 为 true）展开块内原子编号和 patches 明细。start..end 按 UTF-8 解码后的字符计数，从零起左闭右开，保留 BOM 和换行。需独立审批时可拆开同一块认领各 patchId。改动后重新枚举。wholeFiles 中的新增、删除、二进制文件可用 files 认领。

每个批注 ID 只属于一个审批单元。先按可独立接受、拒绝和重改的意图拆组，同一行的多处改动也能分组。保持公式、宏、数据与图件的必要依赖。只有确实不可独立审批才合并 ids。每个补丁至少被认领一次，整文件路径用 / 且只认领一次，同文件不可将 files 与 blocks 或 patches 重叠认领。图片、脚本或整文件替换可继续使用 files。

多个独立规则确实要求同一处改动时，在各组重复引用同一个 blockId 或 patchId，分别写清约束。任一组接受就应用一次，全部拒绝才移除。单组以正式稿重改时，其他保留组仍需要的共享补丁会留下。筛稿提示复核时先检查局部内容、警告和页数，交作者再次审批。

whyByComment（别名 notes）逐条写清改动、依据与联动即可。patchWhy 完全可选，仅在共享、公式或重大修改处按需以 patchId 提供说明。旧单个 why 仍支持。每个选中意见均须有修改组或答复。下例编号需替换为实际返回值。

~~~json
{"job":"本次 job","title":"匿名化与图件校正","groups":[
  {"ids":["header"],"blocks":["b1"],"whyByComment":{"header":"将导师栏换为培养单位，保留两列布局。"}},
  {"ids":["global"],"blocks":["b1"],"patches":["p2"],"whyByComment":{"global":"移除表头及正文中的导师指称，保持匿名。"}},
  {"ids":["figure"],"files":["experiment.py","figures/example.pdf"],"whyByComment":{"figure":"修正纵轴单位并同步导图。"}}
],"responses":[
  {"id":"figure","status":"partial","why":"已更新单位。缺少原始样本，暂未重算置信区间。"},
  {"id":"notation","status":"keep","why":"已核对式 2 和附录 A，两个符号分别指总体和样本，建议保留区别。"},
  {"id":"cohort","status":"needsDecision","why":"表 1 和补充材料采用不同入组日期，请确认以哪一份为准。"}
]}
~~~

纯答复可省略 groups，副本无需改动。keep 只用于无源码变化的意见，partial 与 needsDecision 可同时关联改动。答复需有核对依据或明确剩余事项。作者可接受解释关闭批注、补充意见重改或拒绝。纯答复获接受后只保存处理记录，正式稿版本保持不变。处理期间作者可以继续添加其他批注，新增项保持待处理。修改、删除、关闭本次选中项会使任务失效。

未变化的既有组自动保留。从 priorGroups 核对继承组及共享补丁，不得夹带已拒绝改动。未解决的新批注不加入。原稿、快照、版本库、请求和批注文件由系统维护。提交失败时继续修正副本，提交成功后需要修改则重新 checkout，过期任务重新确认范围。

## 校验和增量翻译

检查 submit 返回的 audit.pages、changedPages、newWarnings 与 warnings。用 viewer.ps1 proof --url $url --id $id 生成局部图，在当前对话查看 images 中的文件。overview 为变化页总览，每张最多六页。其余对比图左旧右新，同页相邻区域合并，默认优先展示最多六处图表、公式或风险区域。check 和 proof 均可加 --all 获取全部合并后的局部图。extraPages、checkManually、分页变化或定位不准时，用 pdftoppm 查看相应整页。验证图表、跨页、数据、交叉引用及每条批注意图。无法自动判定时检查完整相关页面。编译错误从首个相关报错开始定位。无需重复渲染相同快照。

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

