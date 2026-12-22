let leftId = "",
  rightId = "",
  mode = "text",
  focusIndex = 0,
  decisions = {},
  decisionVersion = "",
  onlyChanges = false;
let pixelDiff = false;
let changes = [],
  renderSequence = 0,
  watcher;
function historyPanel() {
  const list = [...data.versions]
    .reverse()
    .map(
      (r) =>
        '<div class="card"><div class="row"><strong>' +
        esc(r.label + " · " + r.title) +
        "</strong>" +
        (data.current === r.id ? '<b class="pill">当前</b>' : "") +
        '</div><p class="muted">' +
        esc(r.time.replace("T", " ")) +
        '</p><div class="row wrap"><a class="link" download="' +
        r.label +
        '.pdf" href="/tex/pdf/' +
        r.id +
        '/0">PDF</a><a class="link" download="AutoLeaf-' +
        r.label +
        '.zip" href="/tex/zip/' +
        r.id +
        '">源码包</a>' +
        (r.id !== data.current
          ? btn("对比", "compareTo('" + r.id + "')", "link") +
            (r.id !== data.proposal
              ? btn("恢复", "restoreVersion('" + r.id + "')", "link")
              : "")
          : "") +
        "</div></div>",
    )
    .join("");
  showModal(
    "项目与版本",
    '<p class="sub">' +
      esc(data.root) +
      "</p>" +
      list +
      (data.error ? "<pre>" + esc(data.error) + "</pre>" : ""),
    btn(
      "导出批注",
      "download('comments.json',JSON.stringify(state.comments,null,2))",
    ) + btn("重新编译", "buildProject()", "primary"),
    "drawer",
  );
}
function compareTo(id) {
  closeModal();
  leftId = id === data.proposal ? data.current : id;
  rightId = id === data.proposal ? id : data.current;
  showTab("review");
}
async function restoreVersion(id) {
  if (!confirm("按所选快照恢复项目文件（含图表与脚本），并保留当前版本？"))
    return;
  closeModal();
  draftNotice("正在校验依赖并编译…");
  await api("restore", { id, version: data.current });
  leftId = rightId = "";
  await refresh(true);
  showTab("pdf");
  draftNotice("已恢复到新版本");
}
let retries = {},
  partIndex = 0;
function loadChoices() {
  if (data.proposal === decisionVersion) return;
  decisionVersion = data.proposal;
  decisions = JSON.parse(
    sessionStorage.getItem("choices-" + data.proposal) || "null",
  ) || { ...data.inherited };
  retries = JSON.parse(
    sessionStorage.getItem("retries-" + data.proposal) || "{}",
  );
}
function reviewCurrent() {
  return (
    data.proposal &&
    rightId === data.proposal &&
    (leftId === data.current || data.rounds.some((r) => r.id === leftId))
  );
}
function gotoPart(i) {
  partIndex = i;
  drawReview().then(()=>tx("part-"+i)?.scrollIntoView({block:"start"}));
}
function usePart(e) {
  const part = e.parts[partIndex] || e.parts[0];
  e.anchors = part.anchors;
  return part;
}
function chooseVersions() {
  onlyChanges = false;
  leftId = tx("beforeId").value;
  rightId = tx("afterId").value;
  focusIndex = partIndex = 0;
  drawReview();
}

let requestedNote = "",
  syncPairs = [],
  cachedReview = null,
  writing = false;
function statusOf(e) {
  if (e.withdrawn) return "本轮已移除";
  if (!e.ids?.length) return "仅参照";
  if (e.unchangedInRound) return "本轮未变";
  return decisions[e.id] === true
    ? "已接受"
    : decisions[e.id] === false
      ? "已拒绝"
      : decisions[e.id] === "redo"
        ? "待重改"
        : "待审核";
}
function indices() {
  return changes
    .map((_, i) => i)
    .filter(
      (i) =>
        !reviewCurrent() ||
        !onlyChanges ||
        (!changes[i].withdrawn &&
          changes[i].ids?.length &&
          decisions[changes[i].id] === undefined),
    );
}
function navItemHTML(i) {
  const e = changes[i],
    flag = reviewCurrent() ? statusOf(e) : "";
  const inheritedTag =
    reviewCurrent() && data.inherited?.[e.id] && decisions[e.id] === true && !e.withdrawn
      ? '<span class="inheritTag">继承</span>'
      : "";
  return btn(
    '<div class="tocMeta"><small>' +
      String(i + 1).padStart(2, "0") +
      " · " +
      esc(e.area) +
      "</small>" +
      inheritedTag +
      (flag ? '<span class="stateFlag">' + flag + "</span>" : "") +
      "</div><strong>" +
      esc(e.topic.length > 48 ? e.topic.slice(0, 48) + "…" : e.topic) +
      "</strong>",
    "moveEdit(" + i + ")",
    focusIndex === i ? "on" : "",
  );
}
function navHTML() {
  const list = indices();
  const roundMode = data.rounds?.some((r) => r.id === leftId);
  if (!roundMode) {
    return (
      '<aside class="toc"><div class="cap"><strong>修订目录</strong><b>' +
      list.length +
      "</b></div>" +
      list.map(navItemHTML).join("") +
      "</aside>"
    );
  }
  const active = list.filter((i) => !changes[i].withdrawn && !changes[i].unchangedInRound);
  const withdrawn = list.filter((i) => changes[i].withdrawn);
  const unchanged = list.filter((i) => !changes[i].withdrawn && changes[i].unchangedInRound);
  return (
    '<aside class="toc"><div class="cap"><strong>本轮对比</strong><b>' +
    active.length +
    "</b></div>" +
    (active.length
      ? '<div class="tocGroupLabel">本轮变更 (' + active.length + ")</div>" + active.map(navItemHTML).join("")
      : '<p class="tocEmpty">本轮无新增变更</p>') +
    (withdrawn.length
      ? '<div class="tocGroupLabel">本轮已撤回 (' + withdrawn.length + ")</div>" + withdrawn.map(navItemHTML).join("")
      : "") +
    (unchanged.length
      ? '<details class="tocFold"' +
        (unchanged.includes(focusIndex) ? " open" : "") +
        "><summary>延续未变 (" +
        unchanged.length +
        ")</summary>" +
        unchanged.map(navItemHTML).join("") +
        "</details>"
      : "") +
    "</aside>"
  );
}
function comparisonBar() {
  const menu = (id, value) =>
    '<select id="' +
    id +
    '" onchange="chooseVersions()">' +
    [
      ...data.versions,
      ...(id === "beforeId" && rightId === (data.proposal || data.current)
        ? data.rounds.map((r, i) => ({
            ...r,
            label: "第 " + (i + 1) + " 轮建议稿",
          }))
        : []),
    ]
      .map((r) =>
        opt(r.id, r.label + (r.id === data.current ? " · 当前" : ""), value),
      )
      .join("") +
    "</select>";
  tx("compareTools").innerHTML =
    btn(
      "批注审阅",
      "mode='text';drawReview()",
      mode === "text" ? "on" : "",
      "FileDiff",
    ) +
    btn(
      "完整 PDF",
      "mode='pdf';drawReview()",
      mode === "pdf" ? "on" : "",
      "Columns2",
    ) +
    "<i></i>" +
    menu("beforeId", leftId) +
    icon("ArrowRight") +
    menu("afterId", rightId) +
    (mode === "pdf"
      ? '<label class="inline"><input id="sync" type="checkbox" checked>联动</label><label class="inline"><input type="checkbox" checked onchange="tx(\'review\').classList.toggle(\'hideMarks\',!this.checked)">高亮</label><label class="inline"><input type="checkbox" ' +
        (pixelDiff ? "checked" : "") +
        ' onchange="pixelDiff=this.checked;drawReview()">像素差异对比</label>'
      : reviewCurrent()
        ? '<label class="inline"><input type="checkbox" ' +
          (onlyChanges ? "checked" : "") +
          ' onchange="onlyChanges=this.checked;drawReview()">仅待审核</label>'
        : "");
}
function previewRegions(part) {
  if (part.op === "delete") return [part.clips[0] || [], []];
  if (part.op === "add") return [[], part.clips[1] || []];
  return part.originBox && !part.clips[1].length ? [[part.originBox], []] : part.clips;
}
function previewHTML(part, index = partIndex) {
  const labels = ["修改前", "修改后"];
  const emptyText = (side) => {
    if (part.op === "delete" && side === 1) return "该段已在本轮删除";
    if (part.op === "add" && side === 0) return "原文中无此段（本轮新增）";
    return "局部位置待确认，请查看完整 PDF";
  };
  return (
    '<div class="localPreview">' +
    previewRegions(part)
      .map(
        (clips, side) =>
          "<div><small>" +
          (!side && part.originBox && !part.clips[1].length && part.op !== "delete"
            ? "原批注框"
            : labels[side]) +
          (clips.length
            ? "　·　第 " + clips.map((a) => a.page).join("、") + " 页"
            : "") +
          "</small>" +
          (clips.length
            ? clips
                .map(
                  (a, i) =>
                    '<button type="button" class="clipFrame" title="放大预览" onclick="zoomClip(this)" id="clip' +
                    index + "-" + side +
                    "-" +
                    i +
                    '">正在渲染…</button>',
                )
                .join("")
            : '<div class="noClip">' + emptyText(side) + "</div>") +
          "</div>",
      )
      .join("") +
    "</div>"
  );
}
function textDiffHTML(p) {
  if (!p.textDiff || !p.textDiff.length) return "";
  return (
    '<div class="diffStrip"><small>改动速览</small><div class="diffTokens">' +
    p.textDiff
      .map((tok) =>
        tok.t === "del"
          ? "<del>" + esc(tok.v) + "</del>"
          : tok.t === "ins"
            ? "<ins>" + esc(tok.v) + "</ins>"
            : esc(tok.v),
      )
      .join("") +
    "</div></div>"
  );
}
function formulaDiffHTML(p) {
  const f = p.formulas;
  if (!f || (!f[0]?.length && !f[1]?.length)) return "";
  return (
    '<div class="formulaDiff"><small>公式对照</small><div class="pairedText">' +
    [0, 1]
      .map(
        (side) =>
          "<div><small>" +
          (side ? "修改后" : "修改前") +
          "</small>" +
          (f[side]?.length
            ? f[side].map((expr) => '<div class="formulaBox">' + mathText(expr) + "</div>").join("")
            : '<p class="muted">—</p>') +
          "</div>",
      )
      .join("") +
    "</div></div>"
  );
}
function tableDiffHTML(p) {
  const td = p.tableDiff;
  if (!td || !td.changedRows?.length) return "";
  const cols = td.header?.length || 1;
  const head =
    "<tr><th>行</th>" +
    (td.header || []).map((h) => "<th>" + mathText(h) + "</th>").join("") +
    "</tr>";
  const body = td.changedRows
    .map((row) => {
      const tag = row.kind === "add" ? "新增" : row.kind === "del" ? "删除" : "第 " + row.rowIndex + " 行";
      const cells = Array.from({ length: cols }, (_, c) => {
        const b = row.before?.[c] ?? "";
        const a = row.after?.[c] ?? "";
        const changed = row.changedCols?.includes(c);
        if (row.kind === "add") return '<td class="cellAdd">' + mathText(a) + "</td>";
        if (row.kind === "del") return '<td class="cellDel"><del>' + mathText(b) + "</del></td>";
        if (!changed) return "<td>" + mathText(a || b) + "</td>";
        return (
          '<td class="cellMod">' +
          (b ? "<del>" + mathText(b) + "</del> → " : "") +
          "<ins>" +
          mathText(a) +
          "</ins></td>"
        );
      }).join("");
      return '<tr class="row-' + row.kind + '"><td class="rowIdx">' + esc(tag) + "</td>" + cells + "</tr>";
    })
    .join("");
  const full =
    td.totalRows > td.changedRows.length && td.allRows?.length
      ? '<details class="tableFull"><summary>展开完整表格（共 ' +
        td.totalRows +
        " 行）</summary><div class=\"tableWrap\"><table>" +
        td.allRows
          .map(
            (r, idx) =>
              "<tr>" +
              r.map((c) => (idx === 0 ? "<th>" : "<td>") + mathText(c) + (idx === 0 ? "</th>" : "</td>")).join("") +
              "</tr>",
          )
          .join("") +
        "</table></div></details>"
      : "";
  return (
    '<div class="tableDiff"><small>表格变更（共 ' +
    td.totalRows +
    " 行，变动 " +
    td.changedRows.length +
    " 行" +
    (td.truncated ? "，已截断前 40 处" : "") +
    '）</small><div class="tableWrap"><table>' +
    head +
    body +
    "</table></div>" +
    full +
    "</div>"
  );
}
function mediaPreviewHTML(p) {
  if (!p.mediaPreview) return "";
  return (
    '<div class="localPreview mediaPreview">' +
    p.mediaPreview
      .map(
        (url, side) =>
          "<div><small>" +
          (side ? "修改后图件" : "修改前图件") +
          "</small>" +
          (url
            ? '<a class="mediaFrame" href="' +
              esc(url) +
              '" target="_blank" rel="noopener"><img src="' +
              esc(url) +
              '" alt="' +
              esc(p.source?.file || "图件预览") +
              '" loading="lazy"></a>'
            : '<div class="noClip">' + (side ? "该图件已移除" : "原文无此图件（新增）") + "</div>") +
          "</div>",
      )
      .join("") +
    "</div>"
  );
}
function codeDiffHTML(p, i) {
  const rows = (p.codeDiff || [])
    .map(
      (ln) =>
        '<div class="codeLine code-' +
        ln.t +
        '"><span class="codeLn">' +
        (ln.line || "") +
        '</span><span class="codeSign">' +
        (ln.t === "del" ? "-" : ln.t === "ins" ? "+" : " ") +
        "</span><code>" +
        esc(ln.v) +
        "</code></div>",
    )
    .join("");
  const pages =
    p.op === "preamble" && p.changedPages?.length
      ? '<div class="preamblePages"><span>本次导言区/排版改动影响了第 ' +
        p.changedPages.join("、") +
        " 页渲染</span>" +
        btn("在完整 PDF 查看", "readPart(" + i + ")", "outline", "Columns2") +
        "</div>"
      : "";
  return (
    pages +
    (rows
      ? '<div class="codeDiff"><small>源码变更</small><div class="codeBox">' + rows + "</div></div>"
      : '<p class="sub">文件已修改，请在完整 PDF 或源码包中核对。</p>')
  );
}
function zoomClip(el) {
  const original = el.querySelector("canvas");
  if (!original) return;
  showModal(
    "局部预览",
    '<div class="zoomScroll"><canvas id="zoomCanvas"></canvas></div>',
    btn("缩小", "scaleClip(.8)") +
      btn("放大", "scaleClip(1.25)") +
      btn("关闭", "closeModal()"),
    "zoomDialog",
  );
  const copy = tx("zoomCanvas");
  copy.width = original.width;
  copy.height = original.height;
  copy.getContext("2d").drawImage(original, 0, 0);
  copy.style.width = "100%";
}
function scaleClip(factor) {
  const el = tx("zoomCanvas");
  el.style.width =
    Math.min(400, Math.max(50, parseFloat(el.style.width) * factor)) + "%";
}
function parallelText(part, expanded) {
  if (!part.paragraphs.some((rows) => rows.length)) return "";
  const hasAnyOther = part.paragraphs.some((rows) => rows.some((r) => r.other));
  // Hide bilingual translation block on pure-Chinese / pure-English manuscripts with no translations.
  if (!hasAnyOther && !cachedReview?.hasTranslations) return "";
  const names =
    cachedReview?.direction === "中译英"
      ? ["中文", "English"]
      : ["English", "中文"];
  const missing = part.paragraphs.some((rows) => rows.some((r) => !r.other));
  return (
    '<details class="parallel"' + (expanded && hasAnyOther ? " open" : "") + '><summary>中英文对照</summary>' +
    names
      .map(
        (name, k) =>
          '<div class="pairedText">' +
          part.paragraphs
            .map(
              (rows, side) =>
                "<div><small>" +
                (side ? "修改后" : "修改前") +
                " · " +
                name +
                "</small>" +
                (rows.length
                  ? rows
                      .map(
                        (r) =>
                          "<p>" +
                          (k && !r.other
                            ? '<span class="muted">等待当前对话补译</span>'
                            : mathText(k ? r.other : r.text)) +
                          "</p>",
                      )
                      .join("")
                  : '<p class="muted">—</p>') +
                "</div>",
            )
            .join("") +
          "</div>",
      )
      .join("") +
    (missing ? btn("复制补译指令", "requestMissing()", "outline") : "") +
    "</details>"
  );
}
function requestMissing() {
  copyText(
    "请使用 AutoLeaf（autoleaf），只补译以下修订对照中缺失的段落，按锁定术语回填。工作台 " +
      location.origin +
      "/\nmissing --id " +
      rightId +
      " --left " +
      leftId,
  );
}
function localWindow(e, index, height = globalThis.innerHeight || 900) {
  const list = [index];
  const box = p => p.clips[1][0] || p.clips[0][0];
  const first = box(e.parts[index]);
  if (!first) return list;
  let bottom = first.y, cost = 0;
  const width = Math.min(590, (globalThis.innerWidth || 1300) * .36);
  for (let i=index; i<Math.min(index+3,e.parts.length); i++) {
    const p=e.parts[i], a=box(p);
    if (!a || a.page!==first.page || a.y-bottom>.065 || p.clips.some(s=>s.length>1)) break;
    cost += 108 + width * 1.42 * a.h / Math.max(.4,a.w || 1);
    if (cost>height*.94) break;
    if (i!==index) list.push(i);
    bottom = a.end ?? a.y+a.h;
  }
  return list;
}

function impactHTML(impact, e) {
  if (!impact) return "";
  const counts = {characters:"汉字",words:"英文词",pages:"页数",figures:"图",tables:"表"};
  const items = Object.entries(counts).map(([k,label])=>label+" "+impact[k].join("→"));
  for (const [key,label] of [["referencesAdded","新增引用"],["referencesRemoved","移除引用"]])
    if (impact[key].length) items.push(label+" "+impact[key].join("、"));
  if (impact.formulaChanged) items.push("公式变动");
  if (impact.tableChanged) items.push("数据表变动");
  const fullRead = e && e.scope==="global" && (e.parts.length>=8 || e.parts.some(p=>p.major?.includes("大段删改")))
    ? btn("在完整 PDF 中连贯通读","readPart("+partIndex+")","outline","Columns2") : "";
  return '<div class="impact"><span class="impactText"><b>整稿修改影响摘要</b>'+esc(items.join(" · "))+'</span>'+fullRead+'</div>';
}

function opBadgeHTML(op) {
  const map = {
    add: ["opAdd", "新增内容"],
    delete: ["opDel", "已删除"],
    move: ["opMove", "跨处移动"],
    media: ["opMedia", "图件替换"],
    code: ["opCode", "脚本/配置"],
    preamble: ["opPreamble", "导言区/排版"],
    unmapped: ["opUnmapped", "正文待定位"],
  };
  if (!op || !map[op]) return "";
  return '<span class="opTag ' + map[op][0] + '">' + map[op][1] + "</span>";
}

function partBody(e, p, i) {
  const source = p.source || {};
  const lineStr = source.line
    ? (source.newLine && source.newLine !== source.line ? "L" + source.line + "→L" + source.newLine : "L" + source.line)
    : "";
  const where = source.file ? source.file + (lineStr ? ":" + lineStr : "") : "";
  const relation = p.relation==="linked" ? '<span class="relTag linkedTag">一致性关联</span>' : p.relation==="direct" ? '<span class="relTag">原批注范围</span>' : "";
  const isUnchanged = e.unchangedInRound || p.op === "unchanged" || p.area === "本轮无变化";
  let actions = "";
  if (isUnchanged) {
    actions += btn("切回正式稿查看", "leftId=data.current;drawReview()", "link");
  } else {
    if (reviewCurrent() && !e.withdrawn && e.ids?.length)
      actions += btn("要求重改此处","redo("+i+")","link");
    actions += btn("完整 PDF","readPart("+i+")","link");
  }
  let html = '<div class="partHead"><div class="partMeta">' + opBadgeHTML(p.op) + relation +
    (where ? '<span class="partWhere">' + esc(where) + "</span>" : '<span>' + esc(p.area) + "</span>") +
    '</div><div class="partActions">' + actions + "</div></div>";
  if (p.patchWhy && p.patchWhy!==e.why)
    html += '<div class="explain partExplain"><b>当前位置改动要点</b><p>'+esc(p.patchWhy)+'</p></div>';
  if (isUnchanged) return html+'<p class="sub">与所选历史轮次一致，可切回正式稿查看累计修改效果或发起重改。</p>';
  if (p.op === "code" || p.op === "preamble" || p.op === "unmapped") {
    const warn = p.op === "unmapped" ? '<p class="unmappedNote">暂未匹配到 PDF 页内坐标，已展示精确源码变更；建议点击「完整 PDF」核对排版。</p>' : "";
    return html + warn + codeDiffHTML(p, i);
  }
  if (p.op === "media") {
    const hasClips = (p.clips?.[0]?.length || p.clips?.[1]?.length);
    return html + mediaPreviewHTML(p) + (hasClips ? previewHTML(p, i) : "");
  }
  const fastDiff = tableDiffHTML(p) || formulaDiffHTML(p) || textDiffHTML(p);
  // Fold PDF clips by default on large global prose rewrites (>6 parts) that already have inline textDiff.
  const foldClip =
    e.scope === "global" &&
    e.parts.length > 6 &&
    i >= 3 &&
    p.op === "modify" &&
    p.kind === "paragraph" &&
    p.textDiff?.length;
  const visual = foldClip
    ? '<details class="clipFold" data-part="' + i + '"><summary>查看前后 PDF 局部对比</summary>' + previewHTML(p, i) + "</details>"
    : previewHTML(p, i);
  return html + fastDiff + visual + parallelText(p, false);
}
function readPart(i) {
  partIndex = i;
  mode = "pdf";
  drawReview();
}
const openGroups = new WeakMap();
function renderChange(e, part) {
  const global = e.scope==="global", many = e.parts.length>4;
  let html = "";
  if (e.instruction) html += '<p class="sub">补充意见　'+esc(e.instruction)+'</p>';
  if (e.ids.length>1) html += '<p class="linked">关联批注共 '+e.ids.length+' 条，审批和重改对整组生效。</p>';
  if (e.response) {
    const labels = {keep:"已核对 · 建议保留",partial:"部分完成",needsDecision:"待作者确认"};
    html += '<div class="answer"><b>'+labels[e.response.status]+'</b><p>'+esc(e.response.why)+'</p></div>';
  }
  if (e.groupWhy) html += '<details class="explain"><summary>旧版整组说明</summary><p>'+esc(e.groupWhy)+'</p></details>';
  if (e.why && e.why!==e.response?.why)
    html += '<div class="explain mainExplain"><b>修改说明</b><p>'+esc(e.why)+'</p></div>';
  if (reviewCurrent() && retries[e.id])
    html += '<p class="linked">待重改　'+esc(retries[e.id].text || "在当前对话补充说明")+'</p>';
  if (e.responseOnly) return html;
  const shared = new Map(), printed = new Set([e.why,...e.parts.flatMap(p=>(p.patchWhy||"").split("\n"))]);
  for (const p of e.parts) for (const [key,reasons] of Object.entries(p.shared||{})) {
    if (!shared.has(key)) shared.set(key, new Set());
    for (const r of reasons) if (!printed.has(r)) shared.get(key).add(r);
  }
  if (shared.size) {
    const peers = [...shared.keys()].map(k=> {
      const peer = changes.find(c=>c.id===k);
      return "批注 "+(peer ? changes.indexOf(peer)+1+"「"+peer.topic+"」" : k);
    });
    const reasons = [...new Set([...shared.values()].flatMap(s=>[...s]))];
    html += '<div class="linked"><b>共享补丁</b><span>与'+esc(peers.join("、"))+'共享，任一组接受即保留一次。</span>'+
      (reasons.length ? '<details><summary>关联说明</summary><p>'+esc(reasons.join("\n"))+'</p></details>' : "")+'</div>';
  }
  if (global && (e.parts.length>=8 || e.parts.some(p=>p.major?.includes("大段删改"))))
    html += '<div class="globalBar">' + btn("在完整 PDF 中连贯通读","readPart("+partIndex+")","outline","Columns2") + "</div>";
  const open = global ? [] : localWindow(e,partIndex);
  const sections = new Map();
  const importantItems = [];
  const areaCount = {};
  const areaFiles = {};
  e.parts.forEach(p=>{
    if (p.major?.length) {
      areaCount[p.area] = (areaCount[p.area]||0)+1;
      if (p.source?.file) (areaFiles[p.area] ||= new Set()).add(p.source.file);
    }
  });
  const seenChips = new Set();
  e.parts.forEach((p,i)=>{
    if (p.major?.length) {
      const multiFile = (areaFiles[p.area]?.size || 0) > 1;
      const disambig = areaCount[p.area] > 1 && p.source?.line
        ? (multiFile && p.source?.file ? " (" + p.source.file + ":L" + p.source.line + ")" : " (L" + p.source.line + ")")
        : "";
      const label = p.major.join(" · ") + " · " + p.area + disambig;
      if (!seenChips.has(label)) {
        seenChips.add(label);
        importantItems.push({ i, label, tags: p.major });
      }
    }
    const key = global ? p.section || p.area : i;
    if (!sections.has(key)) sections.set(key,[]);
    sections.get(key).push(i);
  });
  let important = [];
  if (importantItems.length > 6) {
    // Aggregate repeated risk chips on large multi-chapter rewrites to prevent chip storms.
    const grouped = new Map();
    for (const item of importantItems) {
      for (const tag of item.tags) {
        if (!grouped.has(tag)) grouped.set(tag, { first: item.i, count: 0 });
        grouped.get(tag).count++;
      }
    }
    important = [...grouped.entries()].map(([tag, info]) =>
      btn(esc(tag + (info.count > 1 ? " ×" + info.count : "")), "gotoPart(" + info.first + ")", "chip"),
    );
  } else {
    important = importantItems.map((item) => btn(esc(item.label), "gotoPart(" + item.i + ")", "chip"));
  }
  if (important.length) html += '<div class="priorities"><b>重点核对</b><div class="priorityChips">'+important.join("")+'</div></div>';
  if (global && sections.size > 2) {
    html += '<div class="secJump"><b>章节跳转</b><div class="priorityChips">' +
      [...sections.entries()].map(([secKey, ids]) =>
        btn(esc(secKey + " (" + ids.length + ")"), "gotoPart(" + ids[0] + ")", "chip")
      ).join("") + "</div></div>";
  }
  for (const [key,ids] of sections) {
    const expanded = ids.includes(partIndex) || (openGroups.get(e)?.get(ids[0]) ??
      (global ? !many : open.includes(key)));
    const title = global ? key+" · "+ids.length+" 处" :
      (e.parts[key].relation==="linked" ? "一致性关联修改 · " : "") + (key+1)+" · "+e.parts[key].area;
    const body = ids.map(i=>'<div id="part-'+i+'" data-part="'+i+'" class="reviewPart'+
      (partIndex===i?" focused":"")+'" onpointerdown="focusPart('+i+')">'+partBody(e,e.parts[i],i)+'</div>').join("");
    html += '<details class="partGroup" '+(expanded?"open":"")+'><summary>'+esc(title)+'</summary><div class="partList">'+body+'</div></details>';
  }
  return html;
}
function focusPart(i) {
  partIndex=i;
  usePart(changes[focusIndex]);
  document.querySelectorAll(".reviewPart").forEach(el=>el.classList.toggle("focused",+el.dataset.part===i));
}

const reviewDocs = new Map(), reviewTasks = new Set();
function releaseReview(keep=[]) {
  watcher?.disconnect();
  for (const task of reviewTasks) task.cancel();
  reviewTasks.clear();
  for (const [id,promise] of reviewDocs) if (!keep.includes(id)) {
    reviewDocs.delete(id);
    promise.then(doc=>doc.destroy()).catch(()=>{});
  }
}
function reviewDocument(id) {
  if (!reviewDocs.has(id)) {
    const pending = import("/tex/pdfjs/pdf.min.mjs").then(pdf=>{
      pdf.GlobalWorkerOptions.workerSrc="/tex/pdfjs/pdf.worker.min.mjs";
      return pdf.getDocument({url:"/tex/pdf/"+id+"/0",isEvalSupported:false,
        cMapUrl:"/tex/pdfjs/cmaps/",cMapPacked:true,
        standardFontDataUrl:"/tex/pdfjs/standard_fonts/",wasmUrl:"/tex/pdfjs/wasm/"}).promise;
    });
    reviewDocs.set(id,pending);
    pending.catch(()=>{ if (reviewDocs.get(id)===pending) reviewDocs.delete(id); });
  }
  return reviewDocs.get(id);
}
async function reviewRender(page, config) {
  const task=page.render(config);
  reviewTasks.add(task);
  try { await task.promise; }
  catch(error) { if (error.name!=="RenderingCancelledException") throw error; }
  finally { reviewTasks.delete(task); }
}
async function renderClip(id, a, el, seq) {
  if (!a || !el) return;
  const doc = await reviewDocument(id);
  if (seq !== renderSequence) return;
  const page = await doc.getPage(a.page);
  if (seq !== renderSequence) return;
  const v = page.getViewport({
    scale: 1050 / page.getViewport({ scale: 1 }).width,
  });
  const c = document.createElement("canvas");
  c.width = Math.ceil(v.width * (a.w ?? 1));
  c.height = Math.ceil(v.height * (a.h ?? (a.end - a.y)));
  await reviewRender(page, {
    viewport: v,
    canvasContext: c.getContext("2d"),
    transform: [1, 0, 0, 1, -v.width * (a.x ?? 0), -v.height * a.y],
  });
  if (seq === renderSequence) el.replaceChildren(c);
}
async function drawReview() {
  const seq = ++renderSequence;
  watcher?.disconnect();
  const panel = tx("review");
  panel.className = "";
  if (data.versions.length < 2) {
    releaseReview();
    tx("summary").textContent = "暂无修订";
    tx("compareTools").innerHTML = "";
    panel.innerHTML =
      '<div class="empty" style="margin:auto">建议稿生成后，可在这里审核修改。<br><br>' +
      btn("前往 PDF 审阅", "showTab('pdf')", "primary") +
      "</div>";
    return;
  }
  if (data.proposal !== decisionVersion) {
    loadChoices();
    focusIndex = partIndex = 0;
    onlyChanges = false;
    if (
      data.proposal &&
      !requestedNote &&
      !(leftId && rightId === data.current)
    ) {
      leftId = data.current;
      rightId = data.proposal;
    }
  }
  if (!data.versions.some((r) => r.id === rightId))
    rightId = data.versions.at(-1).id;
  if (
    (!data.versions.some((r) => r.id === leftId) &&
      !(
        rightId === (data.proposal || data.current) &&
        data.rounds.some((r) => r.id === leftId)
      )) ||
    (leftId === rightId && !tx("beforeId"))
  )
    leftId = data.versions.at(-2).id;
  tx("summary").textContent = reviewCurrent()
    ? "第 " + (data.rounds.length + 1) + " 轮建议稿 · 尚未写回原稿"
    : "历史版本对比";
  releaseReview([leftId,rightId]);
  comparisonBar();
  if (leftId === rightId) {
    panel.innerHTML = '<div class="empty">请选择两个不同版本。</div>';
    return;
  }
  const key = leftId + rightId + data.updates;
  if (cachedReview?.key !== key) {
    panel.innerHTML =
      '<div class="empty" style="margin:auto">正在对齐新旧稿件…</div>';
    const res = await api("review", { left: leftId, right: rightId });
    if (seq !== renderSequence) return;
    cachedReview = { key, ...res };
  }
  changes = cachedReview.changes;
  syncPairs = cachedReview.sync;
  if (requestedNote) {
    partIndex = 0;
    focusIndex = Math.max(
      0,
      changes.findIndex((c) => c.cid === requestedNote),
    );
    requestedNote = "";
  }
  const visible = indices();
  if (!visible.includes(focusIndex)) {
    focusIndex = visible[0] ?? 0;
    partIndex = 0;
  }
  const e = changes[focusIndex];
  if (e && !e.parts[partIndex]) partIndex = 0;
  const part = e && usePart(e);
  if (mode === "pdf") {
    panel.innerHTML =
      '<div class="diffArea">' +
      ["修改前", "修改后"]
        .map(
          (s, i) =>
            '<div class="column"><strong>' +
            s +
            (e?.anchors[i] ? "　·　第 " + e.anchors[i].page + " 页" : "") +
            '</strong><div class="scroller" id="scroll' +
            i +
            '"></div></div>',
        )
        .join("") +
      '</div><div id="reviewBar" class="reviewBar"></div>';
    reviewFooter();
    try { await renderPair(seq); } catch(error) { if (seq===renderSequence) throw error; }
    return;
  }
  const longTopic = e && e.topic.length > 68;
  const topicHTML = e
    ? (longTopic
      ? '<h2 class="compactTopic">' + esc(e.topic.slice(0, 68) + "…") + '</h2><details class="fullTopic"><summary>展开完整批注</summary><p>' + esc(e.topic) + "</p></details>"
      : "<h2>" + esc(e.topic) + "</h2>")
    : "";
  const cardBadge = e
    ? e.responseOnly
      ? "AI 核对答复"
      : e.scope === "global"
        ? "全文修改 · " + e.parts.length + " 处"
        : e.area
    : "";
  const sheetImpact = cachedReview?.impact ? impactHTML(cachedReview.impact) : "";
  const card = visible.length
    ? sheetImpact +
      '<div class="card revisionCard"><div class="row cardTop"><b class="pill">' +
      esc(cardBadge) +
      '</b><div class="fill"></div><span class="stateFlag">' +
      (reviewCurrent() ? statusOf(e) : "历史对比") +
      "</span></div>" +
      topicHTML +
      renderChange(e, part) +
      '<div class="row wrap decisionRow">' +
      btn("查看完整 PDF", "mode='pdf';drawReview()", "outline", "Columns2") +
      '<div class="fill"></div>' +
      (reviewCurrent() ? decisionButtons(e) : "") +
      "</div></div>"
    : '<div class="empty">' +
      (changes.length
        ? "已处理全部待审核项。" +
          btn("显示全部", "onlyChanges=false;drawReview()", "link")
        : "两个版本的源文件内容一致。") +
      "</div>";
  panel.innerHTML =
    '<div class="diffArea">' +
    navHTML() +
    '<div class="sheet">' +
    card +
    '</div></div><div id="reviewBar" class="reviewBar"></div>';
  tx("review").querySelector(".toc .on")?.scrollIntoView({ block: "nearest" });
  reviewFooter();
  if (visible.length && !e.responseOnly) {
    const loadPartClips = (j) => {
      previewRegions(e.parts[j]).forEach((clips, side) =>
        clips.forEach((a, i) => {
          const el = tx("clip" + j + "-" + side + "-" + i);
          if (!el || el.dataset.drawn) return;
          el.dataset.drawn = "1";
          renderClip(side ? rightId : leftId, a, el, seq).catch(() => {
            if (el && seq === renderSequence) el.textContent = "局部预览不可用，请查看完整 PDF";
          });
        }),
      );
    };
    panel.querySelectorAll(".partGroup").forEach(group=>{
      const show = () => {
        if (!group.open || group.dataset.loaded || seq!==renderSequence) return;
        group.dataset.loaded="1";
        group.querySelectorAll(".reviewPart").forEach(item=>{
          const j=+item.dataset.part;
          const fold = item.querySelector(".clipFold");
          if (fold && !fold.open) {
            fold.ontoggle = () => { if (fold.open && seq === renderSequence) loadPartClips(j); };
          } else {
            loadPartClips(j);
          }
        });
      };
      const index = +group.querySelector(".reviewPart").dataset.part;
      group.querySelector("summary").onclick = () => {
        if (!openGroups.has(e)) openGroups.set(e,new Map());
        openGroups.get(e).set(index,!group.open);
        if (!group.open) focusPart(index);
      };
      group.ontoggle=show;
      show();
    });
  }
}
function decisionButtons(e) {
  if (e.withdrawn || !e.ids.length) return "";
  return (
    btn(
      e.responseOnly ? "接受解释并关闭" : "接受",
      "decide(true)",
      decisions[e.id] === true ? "on" : "outline",
      "Check",
    ) +
    btn(e.response ? "补充意见 / 要求重改" : "要求重改", "redo()", "link", "RefreshCw") +
    btn(
      "拒绝",
      "decide(false)",
      decisions[e.id] === false ? "on" : "outline",
      "X",
    )
  );
}
function decide(value) {
  const e = changes[focusIndex];
  delete retries[e.id];
  decisions[e.id] = value;
  partIndex = 0;
  const next = changes.findIndex(
    (r, i) => i > focusIndex && !r.withdrawn && decisions[r.id] === undefined,
  );
  if (next >= 0) focusIndex = next;
  else if (onlyChanges) focusIndex = indices()[0] ?? 0;
  drawReview();
}
let retryTarget;
function targetAt(e,index) {
  const pane = mode==="pdf" && tx("scroll1");
  const p = e.parts[index];
  const page = pane ? visiblePage(pane) : p.clips[1][0]?.page;
  let region = p.clips[1].find(a=>a.page===page);
  let source = p.source;
  if (pane && pane.children.length) {
    const node = pane.children[page-1];
    const top = pointY(pane,{page,y:0});
    const y = Math.max(0,(pane.scrollTop-top)/node.offsetHeight);
    const end = Math.min(1,(pane.scrollTop+pane.clientHeight-top)/node.offsetHeight);
    const candidates = e.parts.flatMap(part=>part.clips[1]
      .filter(a=>a.page===page && a.end>y && a.y<end)
      .map(a=>({part,a,distance:Math.abs(a.y-y)})));
    const closest = candidates.sort((a,b)=>a.distance-b.distance)[0];
    region = closest?.a || {page,x:0,y,w:1,h:end-y,end};
    source = closest?.part.source;
  }
  return {version:rightId,page,region,source:source && {file:source.file,line:source.newLine,end:source.newEnd,block:source.block},
    pdf:"/tex/pdf/"+rightId+"/0"+(page?"#page="+page:"")};
}
function redo(index=partIndex) {
  retryTarget=targetAt(changes[focusIndex],index);
  const e = changes[focusIndex],
    prior = retries[e.id];
  showModal(
    "重新修改",
    "<p><b>原始批注</b></p>" +
      changes
        .filter((c) => c.id === e.id)
        .map((c) => "<p>" + esc(c.topic) + "</p>")
        .join("") +
      '<p><b>上一轮修改说明</b></p><p class="sub">' +
      esc(e.why) +
      "</p>" +
      '<label>补充意见<textarea id="redoText" rows="4" maxlength="3000" placeholder="描述需要继续调整的地方">' +
      esc(prior?.text || "") +
      '</textarea></label><label>修改基础　<select id="redoBase">' +
      opt("previous", "本轮建议稿", prior?.base || "previous") +
      opt("current", "原正式稿", prior?.base) +
      "</select></label>",
    btn("取消", "closeModal()") +
      (prior ? btn("移出列表", "cancelRetry()", "link") : "") +
      btn(prior ? "更新要求" : "加入待重改列表", "confirmRedo()", "primary"),
  );
}
function cancelRetry() {
  const id = changes[focusIndex].id;
  delete retries[id];
  delete decisions[id];
  closeModal();
  drawReview();
}
function confirmRedo() {
  const e = changes[focusIndex];
  retries[e.id] = {
    target: retryTarget,
    text: tx("redoText").value.trim(),
    base: tx("redoBase").value,
  };
  closeModal();
  decisions[e.id] = "redo";
  drawReview();
}
function groupIds() {
  return data.approvalIds ?? [...new Set(data.patches.flatMap((e) => e.groupIds || [e.id]))];
}
function reviewFooter() {
  if (data.proposal)
    sessionStorage.setItem(
      "choices-" + data.proposal,
      JSON.stringify(decisions),
    );
  if (data.proposal)
    sessionStorage.setItem("retries-" + data.proposal, JSON.stringify(retries));
  const bar = tx("reviewBar"),
    visible = indices(),
    e = changes[focusIndex],
    ids = groupIds();
  const count = ids.filter((id) => typeof decisions[id] === "boolean").length;
  bar.innerHTML =
    (visible.length
      ? btn("上一条", "stepEdit(-1)", "outline", "ChevronLeft") +
        (visible.indexOf(focusIndex) + 1) +
        " / " +
        visible.length +
        btn("下一条", "stepEdit(1)", "outline", "ChevronRight")
      : "") + '<div class="fill"></div>';
  if (!reviewCurrent()) {
    if (data.proposal)
      bar.innerHTML += btn(
        "返回建议稿",
        "onlyChanges=false;compareTo(data.proposal)",
        "primary",
      );
    return;
  }
  if (mode === "pdf" && e && visible.length)
    bar.innerHTML +=
      '<span class="stateFlag">' + statusOf(e) + "</span>" + decisionButtons(e);
  bar.innerHTML +=
    '<span class="muted">' + data.included.length + " 条批注 · 已审 " +
    count +
    " / " +
    ids.length +
    " 个独立审批单元</span>" +
    btn("放弃建议稿", "discard()", "danger") +
    btn("全部接受", "acceptAll()", "outline") +
    (Object.keys(retries).length
      ? btn(
          "复制重改指令（" + Object.keys(retries).length + "）",
          "copyRevision([],retries)",
          "primary",
        )
      : btn("应用修改", "publish()", "primary"));
}
function stepEdit(step) {
  const list = indices();
  if (list.length)
    moveEdit(
      list[(list.indexOf(focusIndex) + step + list.length) % list.length],
    );
}
function acceptAll() {
  if (
    groupIds().some((k) => decisions[k] === false || decisions[k] === "redo") &&
    !confirm("全部接受会覆盖已拒绝或要求重改的决定。继续吗？")
  )
    return;
  retries = {};
  for (const id of groupIds()) decisions[id] = true;
  onlyChanges = false;
  drawReview();
}
async function discard() {
  if (!confirm("放弃建议稿？原批注将返回待处理。")) return;
  await api("discard", { id: data.proposal });
  await refresh(true);
  showTab("pdf");
}
async function publish() {
  if (writing) return;
  const ids = groupIds();
  if (ids.some((k) => typeof decisions[k] !== "boolean"))
    return draftNotice("仍有待审核或待重改项，请先完成审核。");
  const yes = ids.filter((k) => decisions[k]);
  if (!yes.length) return discard();
  const files = [
    ...new Set(
      data.patches.filter((e) => (e.groupIds || [e.id]).some((id) => yes.includes(id))).map((e) => e.file),
    ),
  ];
  if (
    !confirm(
      !files.length ? "接受答复并关闭相应批注？源码和版本保持不变。" : "将 " +
        yes.length +
        " 组修改应用到项目并保存新版本。拒绝项返回待处理。涉及新增、修改或删除以下文件：\n" +
        files.join("\n"),
    )
  )
    return;
  writing = true;
  try {
    tx("review").inert = true;
    draftNotice("正在校验并应用修改…");
    const res = await api("resolve", { id: data.proposal, ids: yes });
    leftId = rightId = "";
    mode = "text";
    onlyChanges = false;
    await refresh(true);
    if (res.recheck) {
      return draftNotice(res.reason);
    }
    filter = 0;
    showTab("pdf");
    draftNotice(
      "已应用并归档。自动迁移 " +
        Object.keys(res.migrated || {}).length +
        " 条批注。",
    );
  } finally {
    writing = false;
    tx("review").inert = false;
  }
}
function moveEdit(i) {
  focusIndex = i;
  partIndex = 0;
  usePart(changes[i]);
  if (mode === "text") return drawReview();
  reviewFooter();
  document.querySelectorAll(".comparePage").forEach(markPage);
  alignPanes();
}
function pointY(pane, a) {
  const node = pane.children[a.page - 1];
  return node
    ? node.offsetTop -
        pane.firstElementChild.offsetTop +
        node.offsetHeight * a.y
    : null;
}
let scrollRefs = [],
  cachedSyncPts = [null, null],
  muteScroll = 0;
function buildSyncPoints(side, pane, other) {
  const pts = scrollRefs
    .map((a) => [pointY(pane, a[side]), pointY(other, a[1 - side])])
    .filter((a) => a.every(Number.isFinite))
    .sort((a, b) => a[0] - b[0]);
  cachedSyncPts[side] = pts;
  return pts;
}
function pairedTop(side, pane, other) {
  const position = pane.scrollTop + pane.clientHeight * 0.25;
  const points = cachedSyncPts[side] || buildSyncPoints(side, pane, other);
  let lo = 0, hi = points.length;
  while (lo < hi) {
    const mid = (lo + hi) >> 1;
    if (points[mid][0] < position) lo = mid + 1;
    else hi = mid;
  }
  const k = lo;
  if (k > 0 && k < points.length) {
    const [x, y] = points[k - 1],
      [u, v] = points[k];
    if (u > x && v > y)
      return (
        y + ((v - y) * (position - x)) / (u - x) - other.clientHeight * 0.25
      );
  }
  return (
    (pane.scrollTop / Math.max(1, pane.scrollHeight - pane.clientHeight)) *
    (other.scrollHeight - other.clientHeight)
  );
}

function visiblePage(pane) {
  const y = pane.scrollTop + pane.clientHeight*.35;
  let i=0, j=pane.children.length;
  while(i+1<j) {
    const mid=(i+j)>>1;
    if(pane.children[mid].offsetTop-pane.firstElementChild.offsetTop<=y) i=mid;
    else j=mid;
  }
  return i+1;
}
function pageLabel(pane,side) {
  if (pane.labelFrame) return;
  pane.labelFrame=requestAnimationFrame(()=>{
    pane.labelFrame=0;
    pane.previousElementSibling.textContent=(side?"修改后":"修改前")+"　·　第 "+
      visiblePage(pane)+" / "+pane.children.length+" 页";
  });
}
function alignPanes() {
  const e = changes[focusIndex];
  if (!e) return;
  muteScroll = performance.now() + 140;
  for (let i = 0; i < 2; i++) {
    const pane = tx("scroll" + i),
      a = e.anchors[i];
    if (!pane || !a) continue;
    pageLabel(pane, i);
    const top = pointY(pane, a);
    if (top !== null) pane.scrollTop = top - 20;
  }
}
async function renderPair(seq) {
  const docs = await Promise.all([leftId,rightId].map(reviewDocument));
  if (seq !== renderSequence) return;
  const panes = [tx("scroll0"), tx("scroll1")];
  cachedSyncPts = [null, null];
  let last = -1;
  // Virtualized canvas window: keep visible pages +/- 3 rendered, recycle distant canvases on large PDFs.
  const recycleFar = (pane, center) => {
    if (pane.children.length <= 12) return;
    for (const node of pane.children) {
      const pno = Number(node.dataset.page);
      if (Math.abs(pno - center) > 4 && node.dataset.painted === "1") {
        node.querySelector("canvas")?.remove();
        node.dataset.painted = "";
        watcher?.observe(node);
      }
    }
  };
  watcher = new IntersectionObserver(
    (entries) => {
      for (const { target, isIntersecting } of entries)
        if (isIntersecting && target.dataset.painted !== "1") {
          target.dataset.painted = "1";
          watcher.unobserve(target);
          paintPage(target, docs[Number(target.dataset.side)], seq).catch(error=>{
            if(seq===renderSequence) {
              target.dataset.painted = "";
              target.textContent="PDF 渲染失败 "+error.message;
            }
          });
        }
    },
    { rootMargin: "450px" },
  );
  for (const [side, pane] of panes.entries()) {
    const first = await docs[side].getPage(1);
    if (seq !== renderSequence) return;
    const v = first.getViewport({ scale: 1 });
    for (let i = 1; i <= docs[side].numPages; i++) {
      const page = document.createElement("div");
      page.className = "comparePage";
      page.dataset.page = i;
      page.dataset.side = side;
      page.style.aspectRatio = v.width + "/" + v.height;
      pane.append(page);
      watcher.observe(page);
    }
    pageLabel(pane,side);
    let scrollFrame = 0;
    pane.onscroll = () => {
      pageLabel(pane,side);
      if (scrollFrame) return;
      scrollFrame = requestAnimationFrame(() => {
        scrollFrame = 0;
        recycleFar(pane, visiblePage(pane));
        if (performance.now() < muteScroll) return;
        if (!tx("sync")?.checked || last === side) {
          last = -1;
          return;
        }
        const other = panes[1 - side];
        const top = pairedTop(side, pane, other);
        if (Math.abs(other.scrollTop - top) > 1) {
          last = 1 - side;
          other.scrollTop = top;
        }
      });
    };
  }
  scrollRefs = [
    ...syncPairs,
    ...changes.flatMap((e) => e.parts.map((p) => p.anchors)).filter((pair) => pair.every(Boolean)),
  ];
  alignPanes();
}
function markPage(el) {
  const n = Number(el.dataset.page), side = Number(el.dataset.side);
  el.querySelectorAll(".semantic").forEach((node) => node.remove());
  const marks = new Map();
  changes.forEach((e, i) => e.parts.forEach((part, j) => {
    for (const a of part.clips[side]) {
      if (a.page !== n) continue;
      const key = [a.x, a.y, a.w, a.h].join(",");
      const active = i === focusIndex && j === partIndex;
      if (!marks.has(key) || active) marks.set(key, { a, active });
    }
  }));
  for (const {a, active} of marks.values()) {
    const node = document.createElement("div");
    node.className = "highlight semantic" + (active ? " primaryMark" : "");
    Object.assign(node.style, {
      left: (a.x ?? 0) * 100 + "%", top: a.y * 100 + "%",
      width: (a.w ?? 1) * 100 + "%", height: (a.h ?? a.end - a.y) * 100 + "%",
    });
    el.append(node);
  }
  if (!marks.size && cachedReview.pageChanges?.includes(n))
    el.insertAdjacentHTML("beforeend", '<small class="semantic pageNotice">本页有变化 · 暂无局部定位</small>');
}
async function paintPage(el, doc, seq) {
  const n = Number(el.dataset.page),
    p = await doc.getPage(n);
  if (seq !== renderSequence) return;
  const v = p.getViewport({ scale: 1.65 }),
    canvas = document.createElement("canvas");
  canvas.width = v.width;
  canvas.height = v.height;
  el.style.aspectRatio = v.width + "/" + v.height;
  await reviewRender(p,{canvasContext:canvas.getContext("2d"),viewport:v});
  if (seq !== renderSequence) return;
  el.append(canvas);
  const side = Number(el.dataset.side);
  markPage(el);
  if (!pixelDiff) return;
  const pair = tx("scroll" + (1 - side)).children[n - 1];
  if (!pair || !pair.querySelector("canvas")) return;
  const pixels = (node) => {
    const thumb = document.createElement("canvas");
    thumb.width = 320;
    thumb.height = 440;
    const ctx = thumb.getContext("2d");
    ctx.drawImage(node.querySelector("canvas"), 0, 0, 320, 440);
    return ctx.getImageData(0, 0, 320, 440).data;
  };
  const a = pixels(el),
    b = pixels(pair);
  let top = -1,
    end = -1;
  for (let y = 0; y < 450; y += 5) {
    let diff = 0;
    for (let j = y * 320 * 4; j < Math.min(a.length, (y + 5) * 320 * 4); j += 4)
      if (Math.abs(a[j] - b[j]) > 35) diff++;
    if (diff > 3) {
      if (top < 0) top = y;
      end = y + 5;
    } else if (top >= 0 && y >= end + 5) {
      for (const node of [pair, el])
        node.insertAdjacentHTML(
          "beforeend",
          '<div class="highlight" style="left:6%;width:88%;top:' +
            top / 4.4 +
            "%;height:" +
            (end - top) / 4.4 +
            '%"></div>',
        );
      top = -1;
    }
  }
}
async function boot() {
  applyVisibility();
  const payload = await api("/api/state");
  token = payload.live.csrf_token;
  await refresh(true);
  if (location.hash === "#review" && current()) showTab("review");
  setInterval(poll, 3000);
  window.addEventListener("focus", poll);
}
boot();
