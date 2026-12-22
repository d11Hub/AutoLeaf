// Run with node scripts/tests/review_ui.js. Exercise the actual browser functions.
const vm = require("node:vm");
const fs = require("node:fs");
const path = require("node:path");
const assert = require("node:assert/strict");
const code = fs.readFileSync(path.join(__dirname, "../../templates/review.js"), "utf8");
const context = vm.createContext({
  document: { createElement: () => ({ style: {} }) },
  data: { proposal: null },
  esc: (s) => s.replaceAll("<", "&lt;"),
  btn: (s) => s, mathText: (s) => s,
});
const run = (s) => vm.runInContext(s, context);
run(code.replace(/\bboot\(\);\s*$/, ""));
assert.equal(run("pixelDiff"), false);
const marks = [];
const el = {
  dataset: { page: "1", side: "1" },
  append(node) { marks.push(node); },
  querySelectorAll() { marks.length = 0; return []; },
  insertAdjacentHTML(_, html) { marks.push(html); },
};
const clip = { page: 1, x: .2, y: .3, w: .4, h: .1 };
const part = {
  clips: [[clip], [clip]], paragraphs: [[], []], area: "章节",
  shared: { b: ["另一条规则"] }, patchWhy: "此处要点\n第二行",
};
const entry = { id: "a", ids: ["a"], parts: [part], topic: "原意见", why: "专属说明" };
context.el = el;
context.list = [entry, { ...entry, id: "b", topic: "匿名" }];
run("changes = list; cachedReview = {pageChanges:[1,2]}; markPage(el)");
assert.equal(marks.length, 1);
assert.match(marks[0].className, /primaryMark/);
assert.equal(marks[0].style.left, "20%");
assert.equal(marks[0].style.height, "10%");
el.dataset.page = "2";
run("markPage(el)");
assert.match(marks[0], /本页有变化/);
el.dataset.page = "3";
run("markPage(el)");
assert.equal(marks.length, 0);
const html = run("renderChange(list[0],list[0].parts[0])");
for (const phrase of ["共享补丁", "匿名", "另一条规则", "专属说明", "此处要点\n第二行"])
  assert.ok(html.includes(phrase));
part.originBox = clip;
part.clips = [[], []];
const lost = run("previewHTML(list[0].parts[0])");
assert.match(lost, /原批注框/);
assert.match(lost, /局部位置待确认/);
assert.ok(!lost.includes("clip1-0"));
console.log("PASS semantic highlights, page notice, shared notes, origin fallback");

const sample = process.argv.includes("--archive")
  ? JSON.parse(fs.readFileSync(0, "utf8"))
  : { ...entry,scope:"local", parts:[0,1].map(i=>{
    const b={...clip,y:.3+i*.1,w:.8};
    return {...part,clips:[[b],[b]],anchors:[b,b],source:{file:"main.tex",newLine:111+i,newEnd:111+i}};
  }) };
context.sample=sample;
run("changes=[sample]; rightId='proposal'; partIndex=0");
const multi=run("renderChange(sample,sample.parts[0])");
assert.equal((multi.match(/partGroup" open/g)||[]).length,2);
const ids=[...multi.matchAll(/id="(clip[^"]+)"/g)].map(m=>m[1]);
assert.equal(ids.length,4);
assert.equal(new Set(ids).size,4);
assert.equal((multi.match(/共享补丁/g)||[]).length,process.argv.includes("--archive")?0:1);
const target=run("targetAt(sample,1)");
assert.equal(target.version,"proposal");
assert.equal(target.page,1);
assert.equal(target.source.line,sample.parts[1].source.newLine);
assert.ok(target.region.w);
const visible={...sample.parts[1].clips[1][0],page:2,y:.2,end:.4};
context.scrollPart={...sample,parts:[sample.parts[0],{...sample.parts[1],clips:[[],[visible]]}]};
const children=[0,1000].map(offsetTop=>({offsetTop,offsetHeight:1000}));
context.tx=id=>({children,firstElementChild:children[0],scrollTop:1140,clientHeight:500});
const scrolled=run("mode='pdf'; targetAt(scrollPart,0)");
assert.equal(scrolled.page,2);
assert.equal(scrolled.source.line,sample.parts[1].source.newLine);
run("mode='text'");
context.sample={...sample,scope:"global",parts:Array.from({length:9},(_,i)=>({
  ...sample.parts[0],section:i<4?"Section A":"Section B",major:i===7?["数据表变化"]:[] }))};
const large=run("renderChange(sample,sample.parts[0])");
assert.match(large,/在完整 PDF 中连贯通读/);
assert.match(large,/Section A · 4 处/);
assert.match(large,/Section B · 5 处/);
assert.ok(large.indexOf("重点核对")<large.indexOf("Section A"));
assert.equal((large.match(/partGroup" open/g)||[]).length,1);
context.sample={...sample,response:{status:"keep",why:"已核对"},responseOnly:true};
assert.match(run("renderChange(sample,sample.parts[0])"),/建议保留/);
assert.doesNotMatch(run("renderChange(sample,sample.parts[0])"),/clipFrame/);
context.requestAnimationFrame=f=>f();
context.pane={children:[0,100,200,300].map(offsetTop=>({offsetTop})),firstElementChild:{offsetTop:0},
  scrollTop:112,clientHeight:100,previousElementSibling:{}};
run("pageLabel(pane,1)");
assert.match(context.pane.previousElementSibling.textContent,/修改后.*第 2 \/ 4 页/);
run("let cancelled=0; reviewTasks.add({cancel(){cancelled++}}); reviewDocs.set('v',Promise.resolve({destroy(){}})); releaseReview(['v'])");
assert.equal(run("cancelled"),1);
assert.ok(run("reviewDocument('v')===reviewDocs.get('v')"));
run("releaseReview()");
assert.equal(run("reviewDocs.size"),0);
console.log("PASS multi-part clips, sections, shared notice, answer, target, page labels and cache lifecycle");

const app=fs.readFileSync(path.join(__dirname,"../../templates/app.js"),"utf8");
const old={page:1,hash:"old"}, newPdf={page:2,hash:"next"};
const note={comment_id:"x",body:"keep this",pdf:old};
const migration=vm.createContext({
  data:{current:"new",candidates:{x:{version:"new",old,options:[{pdf:newPdf,section:"Section",excerpt:"test"}]}}},
  state:{comments:[note]},btn:(label,handler)=>label+handler,esc:s=>s,
  commitNotes:notes=>{migration.saved=notes[0]},focusNote:i=>{migration.focus=i}
});
vm.runInContext(app.slice(app.indexOf("function migrationHTML"),app.indexOf("function relocate(")),migration);
const migrationCard = migration.migrationHTML(note,0);
assert.match(migrationCard,/tex\/origin\/x/);
assert.match(migrationCard,/confirmCandidate\(0,0\)/);
migration.confirmCandidate(0,0).then(()=>{
  assert.equal(migration.saved.pdf,newPdf);
  assert.equal(migration.saved.body,note.body);
  assert.equal(migration.focus,0);
  console.log("PASS candidate confirmation and old region link");
});

// Layout & CSS anti-regression guards (prevent global `section { display: flex }` collision,
// sidebar horizontal overflow, uncollapsed long headings, and transparent sticky footers).
const css = fs.readFileSync(path.join(__dirname, "../../templates/latex.css"), "utf8");
assert.doesNotMatch(multi, /<section\b[^>]*reviewPart/, "reviewPart must not use <section> due to global section{display:flex}");
assert.match(css, /\.reviewPart\s*\{[^}]*display:\s*block\b/s, ".reviewPart must explicitly declare display: block");
assert.match(css, /#review\s+\.toc\s*\{[^}]*overflow-x:\s*hidden\b/s, "sidebar .toc must prevent horizontal overflow");
assert.match(css, /\.tocMeta\s*\{[^}]*min-width:\s*0\b/s, ".tocMeta must set min-width: 0");
assert.match(css, /#review\s+\.decisionRow\s*\{[^}]*position:\s*sticky\b[^}]*background:\s*#ffffff\b/s, "decisionRow must be sticky with opaque #ffffff background");
assert.ok(code.includes("compactTopic") && code.includes("fullTopic"), "long comment topics must collapse into compactTopic + fullTopic");
context.dupMajor = {
  ...sample,
  scope: "global",
  parts: [
    { ...sample.parts[0], area: "3.2 研究内容二", major: ["公式内容变化"], source: { file: "main.tex", line: 265, newLine: 265 } },
    { ...sample.parts[0], area: "3.2 研究内容二", major: ["公式内容变化"], source: { file: "main.tex", line: 268, newLine: 268 } },
  ],
};
const dupHtml = run("renderChange(dupMajor, dupMajor.parts[0])");
assert.match(dupHtml, /priorityChips/);
assert.match(dupHtml, /\(L265\)/);
assert.match(dupHtml, /\(L268\)/);
console.log("PASS layout & CSS anti-regression guards");

// Generalization UI guards: Markdown table escaping, op badges, pure delete/add, tableDiff,
// codeDiff, mediaPreview, responseOnly, round sidebar partitioning, and non-approvable statusOf.
const tableCtx = vm.createContext({
  esc: (s) => s.replaceAll("&", "&amp;").replaceAll("<", "&lt;"),
  katex: { renderToString: (expr) => "<katex>" + expr + "</katex>" },
});
vm.runInContext(
  app.slice(app.indexOf("function splitTableRow"), app.indexOf("function font(")),
  tableCtx,
);
const mdTable = "| Method | Value |\n| --- | --- |\n| Baseline---test | $\\|x\\|$ |";
const renderedTable = tableCtx.mathText(mdTable);
assert.match(renderedTable, /Baseline---test/, "rows containing --- inside cell must not be dropped");
assert.match(renderedTable, /<katex>\|x\|<\/katex>/, "escaped | inside math cell must not split columns");
assert.equal((renderedTable.match(/<tr>/g) || []).length, 2, "only separator row should be filtered");

// Pure delete preserves clips[0] and shows clean delete copy.
context.delPart = {
  op: "delete",
  clips: [[clip], []],
  paragraphs: [[], []],
  area: "方法",
  originBox: clip,
};
const delPreview = run("previewHTML(delPart, 0)");
assert.match(delPreview, /clip0-0-0/, "pure delete must render before-clip");
assert.match(delPreview, /该段已在本轮删除/);
assert.doesNotMatch(delPreview, /局部位置待确认/);

// Changed-rows-only tableDiff, codeDiff, preamble pages, mediaPreview, inline textDiff.
context.richEntry = {
  id: "rich",
  ids: ["rich"],
  scope: "local",
  topic: "多模态审阅测试",
  why: "主说明",
  parts: [
    {
      op: "modify",
      area: "实验表",
      clips: [[clip], [clip]],
      paragraphs: [[], []],
      tableDiff: {
        header: ["Item", "Score"],
        totalRows: 50,
        changedRows: [{ rowIndex: 3, kind: "mod", before: ["Row2", "82.0"], after: ["Row2", "88.5"], changedCols: [1] }],
      },
      source: { file: "main.tex", line: 40, newLine: 40 },
    },
    {
      op: "code",
      area: "plot.py",
      clips: [[], []],
      paragraphs: [[], []],
      codeDiff: [{ t: "del", line: 1, v: "lr = 0.01" }, { t: "ins", line: 1, v: "lr = 0.005" }],
      source: { file: "plot.py", line: 1, newLine: 1 },
    },
    {
      op: "preamble",
      area: "导言区与全局排版",
      clips: [[], []],
      paragraphs: [[], []],
      codeDiff: [{ t: "del", line: 3, v: "\\geometry{margin=2cm}" }, { t: "ins", line: 3, v: "\\geometry{margin=2.5cm}" }],
      changedPages: [1, 2],
      source: { file: "main.tex", line: 3, newLine: 3 },
    },
    {
      op: "media",
      area: "图 1",
      clips: [[], []],
      paragraphs: [[], []],
      mediaPreview: ["/tex/preview/v1/abc", "/tex/preview/v2/def"],
      source: { file: "figs/curve.png" },
    },
  ],
};
const richHtml = run("renderChange(richEntry, richEntry.parts[0])");
assert.match(richHtml, /表格变更（共 50 行，变动 1 行）/);
assert.match(richHtml, /82\.0.*88\.5/);
assert.match(richHtml, /code-del.*lr = 0\.01/);
assert.match(richHtml, /影响了第 1、2 页渲染/);
assert.match(richHtml, /\/tex\/preview\/v1\/abc/);

// Non-approvable ghost entries must never show "待审核"; round mode partitions sidebar cleanly.
assert.equal(run("statusOf({ id: 'file:x', ids: [] })"), "仅参照");
assert.equal(run("statusOf({ id: 'a', ids: ['a'], unchangedInRound: true })"), "本轮未变");
context.dummyPart = part;
run(
  "data.rounds=[{id:'r1'}]; leftId='r1'; rightId='r2'; data.proposal='r2'; focusIndex=0;" +
    "changes=[" +
    "{id:'a',ids:['a'],area:'S1',topic:'changed',parts:[dummyPart]}," +
    "{id:'w',ids:['w'],area:'S2',topic:'dropped',withdrawn:true,parts:[dummyPart]}," +
    "{id:'u',ids:['u'],area:'S3',topic:'same',unchangedInRound:true,parts:[dummyPart]}" +
    "];",
);
const roundNav = run("navHTML()");
assert.match(roundNav, /本轮变更 \(1\)/);
assert.match(roundNav, /本轮已撤回 \(1\)/);
assert.match(roundNav, /延续未变 \(1\)/);
console.log("PASS generalization UI & table/op/round guards");

// v1.5 large-thesis UX guards: hide parallelText when no translations, aggregate >6 risk chips,
// fold clips on large global prose rewrites, honest unmapped badge, and warning pill in app.js.
context.zhOnly = {
  id: "zh1",
  ids: ["zh1"],
  scope: "local",
  topic: "中文润色",
  why: "精炼表达",
  parts: [
    {
      op: "modify",
      kind: "paragraph",
      area: "1. 绪论",
      clips: [[clip], [clip]],
      textDiff: [{ t: "del", v: "通用" }, { t: "ins", v: "分过程" }],
      paragraphs: [[{ text: "原文中文", other: "" }], [{ text: "新文中文", other: "" }]],
      source: { file: "Main_Spine/c1.tex", line: 12, newLine: 12 },
    },
  ],
};
run("cachedReview = { direction: '中译英', hasTranslations: false, pageChanges: [] }");
const zhHtml = run("renderChange(zhOnly, zhOnly.parts[0])");
assert.doesNotMatch(zhHtml, /等待当前对话补译/, "pure-Chinese cards with no translations must hide bilingual empty noise");
assert.doesNotMatch(zhHtml, /中英文对照/);

// Aggregate >6 repeated risk chips into compact counts & fold clips on large global prose rewrites.
context.bigGlobal = {
  id: "gbig",
  ids: ["gbig"],
  scope: "global",
  topic: "统一术语",
  why: "全文统一",
  parts: Array.from({ length: 10 }, (_, idx) => ({
    op: "modify",
    kind: "paragraph",
    area: "第" + (idx + 1) + "节",
    section: "第1章",
    major: ["公式内容变化"],
    clips: [[clip], [clip]],
    textDiff: [{ t: "del", v: "旧词" }, { t: "ins", v: "新词" }],
    paragraphs: [[], []],
    source: { file: "Main_Spine/c1.tex", line: 10 + idx, newLine: 10 + idx },
  })),
};
const bigHtml = run("renderChange(bigGlobal, bigGlobal.parts[0])");
assert.match(bigHtml, /公式内容变化 ×10/, "repeated risk chips >6 must aggregate into counts");
assert.match(bigHtml, /clipFold/, "large global prose rewrites must fold PDF clips after first 3 parts");

// Unmapped body .tex renders honest warning & source diff.
context.unmappedEntry = {
  id: "u1",
  ids: ["u1"],
  scope: "local",
  topic: "正文修改",
  why: "测试",
  parts: [
    {
      op: "unmapped",
      area: "c1.tex (正文未索引)",
      clips: [[], []],
      paragraphs: [[], []],
      codeDiff: [{ t: "del", line: 5, v: "old" }, { t: "ins", line: 5, v: "new" }],
      source: { file: "c1.tex", line: 5, newLine: 5 },
    },
  ],
};
const unmappedHtml = run("renderChange(unmappedEntry, unmappedEntry.parts[0])");
assert.match(unmappedHtml, /正文待定位/);
assert.match(unmappedHtml, /暂未匹配到 PDF 页内坐标/);
assert.ok(app.includes("showDiagnostics") && app.includes("loadPdfOutline"), "app.js must provide dismissible diagnostics drawer and PDF outline navigation");
console.log("PASS v1.5 large-thesis UX, warning drawer & outline guards");
