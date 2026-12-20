let leftId = "",
  rightId = "",
  mode = "text",
  focusIndex = 0,
  decisions = {},
  decisionVersion = "",
  onlyChanges = false;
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
  drawReview();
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
        (!changes[i].withdrawn && decisions[changes[i].id] === undefined),
    );
}
function navHTML() {
  const list = indices();
  return (
    '<aside class="toc"><div class="cap"><strong>修订目录</strong><b>' +
    list.length +
    "</b></div>" +
    list
      .map((i) => {
        const e = changes[i],
          flag = reviewCurrent() ? statusOf(e) : "";
        return btn(
          "<small>" +
            String(i + 1).padStart(2, "0") +
            "　" +
            esc(e.area) +
            "</small><strong>" +
            esc(e.topic.length > 44 ? e.topic.slice(0, 44) + "…" : e.topic) +
            "</strong>" +
            (flag ? '<span class="stateFlag">' + flag + "</span>" : ""),
          "moveEdit(" + i + ")",
          focusIndex === i ? "on" : "",
        );
      })
      .join("") +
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
      ? '<label class="inline"><input id="sync" type="checkbox" checked>联动</label><label class="inline"><input type="checkbox" checked onchange="tx(\'review\').classList.toggle(\'hideMarks\',!this.checked)">高亮</label>'
      : reviewCurrent()
        ? '<label class="inline"><input type="checkbox" ' +
          (onlyChanges ? "checked" : "") +
          ' onchange="onlyChanges=this.checked;drawReview()">仅待审核</label>'
        : "");
}
function previewHTML(part) {
  const labels = ["修改前", "修改后"];
  return (
    '<div class="localPreview">' +
    part.clips
      .map(
        (clips, side) =>
          "<div><small>" +
          labels[side] +
          (clips.length
            ? "　·　第 " + clips.map((a) => a.page).join("、") + " 页"
            : "") +
          "</small>" +
          (clips.length
            ? clips
                .map(
                  (a, i) =>
                    '<button type="button" class="clipFrame" title="放大预览" onclick="zoomClip(this)" id="clip' +
                    side +
                    "-" +
                    i +
                    '">正在渲染…</button>',
                )
                .join("")
            : '<div class="noClip">暂无局部定位，请查看完整 PDF</div>') +
          "</div>",
      )
      .join("") +
    "</div>"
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
function parallelText(part) {
  if (!part.paragraphs.some((rows) => rows.length)) return "";
  const names =
    cachedReview.direction === "中译英"
      ? ["中文", "English"]
      : ["English", "中文"];
  const missing = part.paragraphs.some((rows) => rows.some((r) => !r.other));
  return (
    '<details class="parallel" open><summary>中英文对照</summary>' +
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
function renderChange(e, part) {
  let html = "";
  if (e.parts.length > 1)
    html +=
      '<div class="row partNav">' +
      btn(
        "上一处",
        "gotoPart(" + ((partIndex + e.parts.length - 1) % e.parts.length) + ")",
        "link",
      ) +
      "<span>" +
      esc(part.area) +
      "　" +
      (partIndex + 1) +
      " / " +
      e.parts.length +
      "</span>" +
      btn(
        "下一处",
        "gotoPart(" + ((partIndex + 1) % e.parts.length) + ")",
        "link",
      ) +
      "</div>";
  if (e.instruction)
    html += '<p class="sub">补充意见　' + esc(e.instruction) + "</p>";
  if (e.ids.length > 1)
    html +=
      '<p class="linked">与其他批注共用文件，共 ' +
      e.ids.length +
      " 条，接受、拒绝及重改将对整组生效。</p>";
  if (part.area === "本轮无变化")
    html += '<p class="sub">与所选轮次相同，可切换至正式稿查看累计效果。</p>';
  else html += previewHTML(part) + parallelText(part);
  if (e.why)
    html +=
      '<div class="explain"><b>修改说明</b><p>' + esc(e.why) + "</p></div>";
  if (reviewCurrent() && retries[e.id])
    html +=
      '<p class="linked">待重改　' +
      esc(retries[e.id].text || "在当前对话补充说明") +
      "</p>";
  return html;
}
async function renderClip(id, a, el, seq) {
  if (!a || !el) return;
  const pdf = await import("/tex/pdfjs/pdf.min.mjs");
  pdf.GlobalWorkerOptions.workerSrc = "/tex/pdfjs/pdf.worker.min.mjs";
  const doc = await pdf.getDocument({
    url: "/tex/pdf/" + id + "/0",
    isEvalSupported: false,
    cMapUrl: "/tex/pdfjs/cmaps/",
    cMapPacked: true,
    standardFontDataUrl: "/tex/pdfjs/standard_fonts/",
    wasmUrl: "/tex/pdfjs/wasm/",
  }).promise;
  try {
    const page = await doc.getPage(a.page);
    const v = page.getViewport({
      scale: 1050 / page.getViewport({ scale: 1 }).width,
    });
    const c = document.createElement("canvas");
    c.width = Math.ceil(v.width);
    c.height = Math.ceil(v.height * (a.end - a.y));
    await page.render({
      viewport: v,
      canvasContext: c.getContext("2d"),
      transform: [1, 0, 0, 1, 0, -v.height * a.y],
    }).promise;
    if (seq === renderSequence) el.replaceChildren(c);
  } finally {
    doc.destroy();
  }
}
async function drawReview() {
  const seq = ++renderSequence;
  watcher?.disconnect();
  const panel = tx("review");
  panel.className = "";
  if (data.versions.length < 2) {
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
    await renderPair(seq);
    return;
  }
  const card = visible.length
    ? '<div class="card revisionCard"><div class="row"><b class="pill">' +
      esc(e.area) +
      '</b><div class="fill"></div><span class="stateFlag">' +
      (reviewCurrent() ? statusOf(e) : "历史对比") +
      "</span></div>" +
      "<h2>" +
      esc(e.topic) +
      "</h2>" +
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
  if (visible.length)
    part.clips.forEach((clips, side) =>
      clips.forEach((a, i) => {
        const el = tx("clip" + side + "-" + i);
        renderClip(side ? rightId : leftId, a, el, seq).catch(() => {
          if (el) el.textContent = "局部预览不可用，请查看完整 PDF";
        });
      }),
    );
}
function decisionButtons(e) {
  if (e.withdrawn || !e.ids.length) return "";
  return (
    btn(
      "接受",
      "decide(true)",
      decisions[e.id] === true ? "on" : "outline",
      "Check",
    ) +
    btn("要求重改", "redo()", "link", "RefreshCw") +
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
function redo() {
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
    text: tx("redoText").value.trim(),
    base: tx("redoBase").value,
  };
  closeModal();
  decisions[e.id] = "redo";
  drawReview();
}
function groupIds() {
  return [...new Set(data.patches.map((e) => e.id))];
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
    '<span class="muted">已审 ' +
    count +
    " / " +
    ids.length +
    " 组</span>" +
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
      data.patches.filter((e) => yes.includes(e.id)).map((e) => e.file),
    ),
  ];
  if (
    !confirm(
      "将 " +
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
  muteScroll = 0;
function alignPanes() {
  const e = changes[focusIndex];
  if (!e) return;
  muteScroll = performance.now() + 140;
  for (let i = 0; i < 2; i++) {
    const pane = tx("scroll" + i),
      a = e.anchors[i];
    if (!pane || !a) continue;
    pane.previousElementSibling.textContent =
      (i ? "修改后" : "修改前") + "　·　第 " + a.page + " 页";
    const top = pointY(pane, a);
    if (top !== null) pane.scrollTop = top - 20;
  }
}
function pairedTop(side, pane, other) {
  const position = pane.scrollTop + pane.clientHeight * 0.25;
  const points = scrollRefs
    .map((a) => [pointY(pane, a[side]), pointY(other, a[1 - side])])
    .filter((a) => a.every(Number.isFinite))
    .sort((a, b) => a[0] - b[0]);
  const k = points.findIndex((x) => x[0] >= position);
  if (k > 0) {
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

async function renderPair(seq) {
  const pdf = await import("/tex/pdfjs/pdf.min.mjs");
  pdf.GlobalWorkerOptions.workerSrc = "/tex/pdfjs/pdf.worker.min.mjs";
  const docs = await Promise.all(
    [leftId, rightId].map(
      (id) =>
        pdf.getDocument({
          url: "/tex/pdf/" + id + "/0",
          cMapUrl: "/tex/pdfjs/cmaps/",
          cMapPacked: true,
          standardFontDataUrl: "/tex/pdfjs/standard_fonts/",
          wasmUrl: "/tex/pdfjs/wasm/",
          isEvalSupported: false,
        }).promise,
    ),
  );
  if (seq !== renderSequence) return;
  const panes = [tx("scroll0"), tx("scroll1")];
  let last = -1;
  watcher = new IntersectionObserver(
    (entries) => {
      for (const { target, isIntersecting } of entries)
        if (isIntersecting) {
          watcher.unobserve(target);
          paintPage(target, docs[Number(target.dataset.side)], seq);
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
    pane.onscroll = () => {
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
    };
  }
  scrollRefs = [
    ...syncPairs,
    ...changes.map((e) => e.anchors).filter((pair) => pair.every(Boolean)),
  ];
  alignPanes();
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
  await p.render({ canvasContext: canvas.getContext("2d"), viewport: v })
    .promise;
  if (seq !== renderSequence) return;
  el.append(canvas);
  const side = Number(el.dataset.side);
  if (
    changes.some(
      (e) =>
        e.anchors.every(Boolean) && e.anchors[0].page !== e.anchors[1].page,
    )
  ) {
    for (const e of changes) {
      const a = e.anchors[side];
      if (a?.page === n)
        el.insertAdjacentHTML(
          "beforeend",
          '<div class="highlight" style="left:6%;width:88%;top:' +
            a.y * 100 +
            "%;height:" +
            (a.end - a.y) * 100 +
            '%"></div>',
        );
    }
    return;
  }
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
