"use strict";
const tx = (id) => document.getElementById(id);
const esc = (value) =>
  String(value ?? "").replace(
    /[&<>"']/g,
    (c) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[
        c
      ],
  );
const icon = (k) =>
  '<svg aria-hidden="true" viewBox="0 0 24 24" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" fill="none">' +
  (glyphs[k] || "") +
  "</svg>";
document
  .querySelectorAll("[data-icon]")
  .forEach((n) => n.insertAdjacentHTML("afterbegin", icon(n.dataset.icon)));
const state = { view: "review", comments: [], draftTarget: null };
const texView = {
  page: 1,
  open: true,
  drawing: false,
  zoom: 1,
  number: 0,
  renderId: 0,
  focus: "",
};
const txButton = (label, f) => {
  const b = document.createElement("button");
  b.textContent = label;
  b.onclick = f;
  return b;
};
const currentMs = () => ({ curr_rel: data.main, content_hash: "" });
const current = () => data.versions.find((v) => v.id === data.current);
const texEditable = () =>
  active === "pdf" &&
  !data.stale &&
  !data.busy &&
  !!current() &&
  texView.record?.id === data.current;
let data,
  token,
  active = "pdf",
  revision,
  filter = 0,
  timer,
  dialogType = "",
  editing = -1;
let hiddenLeft = innerWidth <= 920,
  hiddenRight = innerWidth <= 920;
let relocating = -1;
let chosen = new Set(),
  readSize = 17,
  swapped = false;
const btn = (label, action, cls = "", glyph = "") =>
  '<button class="' +
  cls +
  '" onclick="' +
  action +
  '">' +
  (glyph ? icon(glyph) : "") +
  label +
  "</button>";
const opt = (key, title, selected) =>
  '<option value="' +
  esc(key) +
  '" ' +
  (key === selected ? "selected" : "") +
  ">" +
  esc(title) +
  "</option>";
const closeModal = () => {
  tx("modal").close();
  dialogType = "";
};
const showModal = (title, body, actions = "", cls = "", type = "") => {
  const modal = tx("modal");
  modal.className = cls;
  dialogType = type;
  tx("modalHead").innerHTML =
    esc(title) + '<div class="fill"></div>' + btn("", "closeModal()", "", "X");
  tx("content").innerHTML = body;
  tx("actions").innerHTML = actions;
  tx("content").scrollTop = 0;
  if (!modal.open) modal.showModal();
};
function draftNotice(message) {
  clearTimeout(timer);
  const el = tx("toast");
  if (tx("modal").open) tx("modal").append(el);
  else document.body.append(el);
  el.textContent = String(message).slice(0, 380);
  el.hidden = false;
  timer = setTimeout(() => (el.hidden = true), 4300);
}
window.addEventListener("unhandledrejection", (e) => {
  draftNotice(e.reason.message || e.reason);
  console.error(e.reason);
});
async function api(path, body) {
  const r = await fetch(
    path.startsWith("/") ? path : "/tex/" + path,
    body === undefined
      ? { cache: "no-store" }
      : {
          method: "POST",
          headers: { "X-SPV-Token": token, "Content-Type": "application/json" },
          body: JSON.stringify(body),
        },
  );
  const obj = await r.json();
  if (!r.ok)
    throw Error(
      obj.error === "revision_conflict"
        ? "批注已在其他窗口变化。请复制草稿并刷新。"
        : obj.error,
    );
  return obj;
}
function applyVisibility() {
  tx("left").hidden = active === "review" || hiddenLeft;
  tx("right").hidden = active !== "pdf" || hiddenRight;
  tx("rightTools").hidden = active !== "pdf";
  tx("toggleLeft").hidden = active === "review";
  for (const k of ["pdf", "dual", "review"]) {
    tx(k).hidden = active !== k;
    tx(k + "Tab").classList.toggle("selected", active === k);
  }
  tx("pageTools").hidden = active !== "pdf";
  tx("dualTools").hidden = active !== "dual";
  tx("compareTools").hidden = active !== "review";
}
function side(key) {
  if (key === "left") hiddenLeft = !hiddenLeft;
  else hiddenRight = !hiddenRight;
  applyVisibility();
  if (active === "pdf" && current()) texRender();
}
function immerse() {
  hiddenLeft = hiddenRight = !(hiddenLeft && hiddenRight);
  applyVisibility();
  texRender();
}
function warningHash(list) {
  return (list || []).join("\n");
}
function alertDismissKey(kind, text) {
  return "dismissed-alert-" + (data.current || "none") + "-" + kind + "-" + text.length + "-" + text.slice(0, 32);
}
function dismissAlert(key) {
  sessionStorage.setItem(key, "1");
  tx("alert").hidden = true;
}
function showDiagnostics() {
  const diags = data.diagnostics || [];
  const rawWarnings = current()?.documents[0]?.warnings || [];
  const wHash = warningHash(rawWarnings);
  const wKey = "ignored-warns-" + (data.current || "none") + "-" + wHash.length;
  const ignored = sessionStorage.getItem(wKey) === "1";
  const groups = { error: [], major: [], warning: [] };
  if (diags.length) {
    for (const d of diags) {
      const sev = d.severity === "error" ? "error" : d.severity === "major" ? "major" : "warning";
      groups[sev].push(d);
    }
  } else {
    for (const msg of rawWarnings) groups.warning.push({ severity: "warning", message: msg });
  }
  const labels = { error: "编译错误", major: "显著排版溢出 / 关键告警", warning: "轻微编译提示" };
  let body = "";
  for (const sev of ["error", "major", "warning"]) {
    if (!groups[sev].length) continue;
    body +=
      '<div class="diagGroup"><strong>' +
      labels[sev] +
      " (" +
      groups[sev].length +
      ")</strong><ul>" +
      groups[sev]
        .map(
          (d) =>
            "<li>" +
            (d.file ? "<code>" + esc(d.file + (d.line ? ":L" + d.line : "")) + "</code> " : "") +
            esc(d.message || d.raw || "") +
            "</li>",
        )
        .join("") +
      "</ul></div>";
  }
  if (!body) body = '<p class="muted">当前版本无编译警告。</p>';
  showModal(
    "编译诊断明细",
    body,
    btn(
      ignored ? "恢复显示提示计数" : "忽略当前版本提示",
      "toggleIgnoreWarnings('" + wKey + "')",
      "outline",
    ) + btn("关闭", "closeModal()", "primary"),
    "drawer",
  );
}
function toggleIgnoreWarnings(key) {
  if (sessionStorage.getItem(key) === "1") sessionStorage.removeItem(key);
  else sessionStorage.setItem(key, "1");
  closeModal();
  updateCompileAlerts();
}
function updateCompileAlerts() {
  const rawWarnings = current()?.documents[0]?.warnings || [];
  const wCount = (data.diagnostics || []).length || rawWarnings.length;
  const wKey = "ignored-warns-" + (data.current || "none") + "-" + warningHash(rawWarnings).length;
  const ignored = sessionStorage.getItem(wKey) === "1";
  const warnPill =
    !data.error && wCount && !ignored
      ? ' <button type="button" class="warnPill" onclick="showDiagnostics()" title="查看编译诊断详情">' +
        wCount +
        " 条提示</button>"
      : !data.error && wCount && ignored
        ? ' <button type="button" class="warnPill mutedPill" onclick="showDiagnostics()" title="已忽略，点击可查看">已忽略提示</button>'
        : "";
  tx("compile").innerHTML =
    icon(data.error ? "AlertTriangle" : "CircleCheck") +
    (data.error ? "编译失败" : "编译成功") +
    " · " +
    esc(data.engine) +
    warnPill;
  // Only show the top #alert bar for actual compile errors or external disk changes (never for ordinary warnings).
  const urgent = data.error
    ? { kind: "err", text: data.error, dismissible: false }
    : data.stale
      ? { kind: "stale", text: "检测到外部修改，请在项目菜单中重新编译。", dismissible: true }
      : null;
  if (!urgent) {
    tx("alert").hidden = true;
    tx("alert").innerHTML = "";
    return;
  }
  const dKey = alertDismissKey(urgent.kind, urgent.text);
  if (urgent.dismissible && sessionStorage.getItem(dKey) === "1") {
    tx("alert").hidden = true;
    return;
  }
  tx("alert").hidden = false;
  tx("alert").innerHTML =
    '<span class="alertText">' +
    esc(urgent.text) +
    "</span>" +
    (urgent.kind === "stale" ? btn("重新编译", "buildProject()", "link") : "") +
    (urgent.dismissible
      ? '<button type="button" class="alertClose" title="关闭提示" onclick="dismissAlert(\'' +
        dKey +
        "')\">×</button>"
      : "");
}
async function refresh(reset = false) {
  const [view, inbox] = await Promise.all([api("view"), api("/api/comments")]);
  const old = data?.current,
    previousProposal = data?.proposal;
  if (previousProposal && previousProposal!==view.proposal) {
    renderSequence++;
    releaseReview();
  }
  data = view;
  if (previousProposal && !data.proposal) filter = 0;
  revision = inbox.revision;
  state.comments = inbox.comments;
  if (reset || old !== data.current)
    chosen = new Set(
      data.selection ??
        state.comments.filter((c) => !done(c)).map((c) => c.comment_id),
    );
  tx("name").textContent =
    data.project === "review-example"
      ? "机器学习 · 修订示例"
      : data.project === "shortcut-study"
        ? "机器学习 · 相关性偏移"
        : data.project;
  tx("version").textContent = current()?.label || "未编译";
  tx("termCount").textContent = data.terms.length;
  tx("reviewTab").innerHTML =
    icon("GitCompareArrows") +
    "修订审阅" +
    (data.proposal ? "<b>" + data.included.length + "</b>" : "");
  tx("saved").innerHTML = icon("Check") + "已保存";
  updateCompileAlerts();
  if (!current()) {
    tx("tex-page").textContent = "打开项目菜单查看编译信息。";
    return;
  }
  if (old !== data.current) {
    pinned = originPoint = null;
    focusedPid = "";
    pdfOutline = [];
    texView.record = current();
    texView.page = 1;
    texView.focus = "";
    resetFind(!!old);
  }
  drawOutline();
  renderNotes();
  if (active === "dual") drawDual();
  if (active === "review") await drawReview();
  if (active === "pdf" && (old !== data.current || !texView.doc))
    await texRender();
  else texPaintMarks();
}
function showTab(tab) {
  if (!current()) return;
  if (
    state.draftTarget &&
    active !== tab &&
    !confirm("离开将取消当前批注草稿。继续吗？")
  )
    return;
  if (active !== tab) cancelDraft();
  active = tab;
  texView.open = tab === "pdf";
  texView.drawing = false;
  texDismissSelection();
  applyVisibility();
  drawOutline();
  if (tab === "pdf") texRender();
  if (tab === "dual") drawDual();
  if (tab === "review") drawReview();
}
let pdfOutline = [];
async function loadPdfOutline(doc) {
  pdfOutline = [];
  try {
    const raw = await doc.getOutline();
    if (!raw || !raw.length) {
      drawOutline();
      return;
    }
    const flat = [];
    const resolvePage = async (dest) => {
      try {
        const target = typeof dest === "string" ? await doc.getDestination(dest) : dest;
        if (Array.isArray(target) && target[0]) {
          const idx = await doc.getPageIndex(target[0]);
          return idx + 1;
        }
      } catch {}
      return null;
    };
    const walk = async (items, depth) => {
      for (const item of items) {
        const page = await resolvePage(item.dest);
        if (page && item.title) flat.push({ title: item.title.trim(), page, depth });
        if (item.items?.length && depth < 2) await walk(item.items, depth + 1);
      }
    };
    await walk(raw, 0);
    pdfOutline = flat;
    drawOutline();
  } catch {
    pdfOutline = [];
  }
}
function jumpOutlinePage(page, idx) {
  document
    .querySelectorAll("#outline button")
    .forEach((b) => b.classList.toggle("on", Number(b.dataset.outline) === idx));
  turn(0, page);
}
function highlightOutlinePage(page) {
  if (active !== "pdf" || !pdfOutline.length) return;
  let match = -1;
  for (let i = 0; i < pdfOutline.length; i++) {
    if (pdfOutline[i].page <= page) match = i;
  }
  if (match < 0) return;
  document
    .querySelectorAll("#outline button")
    .forEach((b) => b.classList.toggle("on", Number(b.dataset.outline) === match));
}
function drawOutline() {
  if (active === "pdf" && pdfOutline.length) {
    tx("outline").innerHTML = pdfOutline
      .map((item, i) => {
        const cls = item.depth >= 2 ? "subsection sub2" : item.depth === 1 ? "subsection" : "";
        return btn(
          esc(item.title),
          "jumpOutlinePage(" + item.page + "," + i + ")",
          cls,
        ).replace("<button", '<button data-outline="' + i + '" title="第 ' + item.page + ' 页"');
      })
      .join("");
    highlightOutlinePage(texView.page);
    return;
  }
  const label = data.direction === "中译英" ? "摘要" : "Abstract";
  tx("outline").innerHTML =
    data.rows
      .map((r, i) => {
        if (!r.heading) return "";
        const sub2 = /^\d+\.\d+\.\d+/.test(r.text);
        const sub1 = !sub2 && /^(?:\d+|[A-Z])\.\d+/.test(r.text);
        const cls = sub2 ? "subsection sub2" : sub1 ? "subsection" : i === 1 ? "on" : "";
        return btn(
          esc(r.text === "Abstract" ? label : r.text),
          "jump(" + i + ")",
          cls,
        ).replace("<button", '<button data-section="' + i + '"');
      })
      .join("") || btn("首页", "turn(0,1)");
}
function jump(i) {
  document
    .querySelectorAll("#outline button")
    .forEach((b) => b.classList.toggle("on", Number(b.dataset.section) === i));
  if (active === "dual") {
    tx("pair" + i)?.scrollIntoView({ block: "center" });
    return;
  }
  locateText(i);
}
function texPager() {
  tx("pageno").value = texView.page;
  tx("pages").textContent = texView.doc.numPages;
  tx("zoom").textContent = Math.round(texView.zoom * 100) + "%";
  tx("draw").classList.toggle("on", texView.drawing);
  tx("summary").textContent =
    "第 " + texView.page + " / " + texView.doc.numPages + " 页";
}
function turn(delta, n) {
  if (!current()) return;
  pinned = null;
  texView.page = n ? Number(n) || 1 : texView.page + delta;
  texView.focus = "";
  resetFind();
  texRender();
}
function zoom(step) {
  texView.zoom = step
    ? Math.min(3, Math.max(0.5, texView.zoom + step * 0.1))
    : 1;
  texRender();
}
function draw() {
  if (!texEditable()) return draftNotice("请先编译当前版本。");
  texView.drawing = !texView.drawing;
  tx("tex-page").classList.toggle("drawing", texView.drawing);
  texPager();
  if (texView.drawing) draftNotice("在 PDF 上拖动鼠标框选图、表或公式");
}
// Search PDF.js text, retaining a mapping to UTF-16 offsets only for the displayed page.
const pdfFind = { serial: 0, pages: new Map(), hits: [], index: -1, query: "" };
const field = tx("query");
field.placeholder = "搜索 PDF";
field.setAttribute("aria-label", "搜索 PDF 全文");
field.autocomplete = "off";
field.spellcheck = false;
field
  .closest(".find")
  .insertAdjacentHTML(
    "afterend",
    '<div id="findControls" hidden><output id="findCount" aria-live="polite"></output>' +
      '<button id="findPrev" title="上一处 (Shift+Enter)" aria-label="上一处">' +
      icon("ChevronLeft") +
      "</button>" +
      '<button id="findNext" title="下一处 (Enter)" aria-label="下一处">' +
      icon("ChevronRight") +
      "</button>" +
      '<button id="findClear" title="清空搜索 (Esc)" aria-label="清空搜索">' +
      icon("X") +
      "</button></div>",
  );

function foldPDF(text) {
  return text
    .normalize("NFKC")
    .toLowerCase()
    .replace(/[\s\u00ad\u200b\u2060\ufeff]/gu, "")
    .replace(/[\u2010\u2011]/g, "-");
}
function indexPDF(parts, map) {
  let text = "";
  for (const { str, hasEOL, node } of parts) {
    if (!str) continue;
    const content = hasEOL ? str.replace(/[-\u2010]\s*$/u, "") : str;
    if (!map) {
      text += foldPDF(content);
      continue;
    }
    let pos = 0;
    for (const ch of content) {
      const folded = foldPDF(ch);
      for (let i = 0; i < folded.length; i++)
        map.push({ node, start: pos, end: pos + ch.length });
      text += folded;
      pos += ch.length;
    }
  }
  return text;
}
function positions(text, needle) {
  const result = [];
  if (needle)
    for (
      let at = text.indexOf(needle);
      at >= 0;
      at = text.indexOf(needle, at + needle.length)
    )
      result.push(at);
  return result;
}
function clearMarks() {
  tx("tex-page")
    .querySelectorAll(".findMark")
    .forEach((el) => el.remove());
}
function resetFind(clear = true) {
  clearTimeout(pdfFind.timer);
  pdfFind.serial++;
  pdfFind.query = "";
  pdfFind.hits = [];
  pdfFind.index = -1;
  clearMarks();
  if (clear) field.value = "";
  tx("findControls").hidden = true;
}
function findStatus(label) {
  tx("findControls").hidden = false;
  tx("findCount").textContent = label;
  tx("findPrev").disabled = tx("findNext").disabled = pdfFind.hits.length < 2;
}
function scheduleFind() {
  resetFind(false);
  if (!foldPDF(field.value)) return;
  findStatus("查找中");
  pdfFind.timer = setTimeout(() => searchText(), 180);
}
field.oninput = (e) => {
  if (!e.isComposing) scheduleFind();
};
field.oncompositionend = scheduleFind;
field.onkeydown = (e) => {
  if (e.isComposing) return;
  if (e.key === "Enter" || e.key === "Escape") {
    e.preventDefault();
    e.stopPropagation();
    if (e.key === "Escape") resetFind();
    else searchText(undefined, e.shiftKey ? -1 : 1);
  }
};
tx("findPrev").onclick = () => searchText(undefined, -1);
tx("findNext").onclick = () => searchText();
tx("findClear").onclick = () => {
  resetFind();
  field.focus();
};
document.addEventListener("keydown", (e) => {
  if (active !== "pdf" || tx("modal").open || field.offsetWidth === 0) return;
  if ((e.ctrlKey || e.metaKey) && !e.altKey && e.key.toLowerCase() === "f") {
    e.preventDefault();
    field.focus();
    field.select();
  }
});

async function searchText(q, step = 1) {
  pinned = null;
  clearPins();
  clearTimeout(pdfFind.timer);
  const direct = q !== undefined;
  const needle = foldPDF(q ?? field.value);
  const doc = texView.doc;
  if (!needle) return resetFind();
  if (!doc) {
    if (!direct) findStatus(data?.error ? "无 PDF" : "加载中");
    return;
  }
  if (pdfFind.doc !== doc) {
    pdfFind.doc = doc;
    pdfFind.pages.clear();
  }
  if (!direct && needle === pdfFind.query && pdfFind.hits.length) {
    return showMatch(
      (pdfFind.index + step + pdfFind.hits.length) % pdfFind.hits.length,
    );
  }
  resetFind(direct);
  if (!direct) findStatus("查找中");
  const serial = pdfFind.serial,
    hits = [];
  try {
    for (let page = 1; page <= doc.numPages; page++) {
      if (!pdfFind.pages.has(page)) {
        const pg = await doc.getPage(page);
        const content = await pg.getTextContent();
        if (serial !== pdfFind.serial || doc !== texView.doc) return;
        pdfFind.pages.set(page, indexPDF(content.items));
      }
      const offsets = positions(pdfFind.pages.get(page), needle);
      offsets.forEach((offset, ordinal) => hits.push({ page, ordinal }));
      if (direct && hits.length) break;
    }
  } catch (e) {
    if (serial !== pdfFind.serial) return;
    if (!direct) findStatus("查找失败");
    return draftNotice("无法读取 PDF 文本。" + e.message);
  }
  if (!hits.length) {
    if (direct) return draftNotice("未找到对应文字，请尝试更短的关键词。");
    return findStatus(
      [...pdfFind.pages.values()].some(Boolean) ? "无匹配" : "无文本层",
    );
  }
  Object.assign(pdfFind, { hits, query: needle, direct });
  await showMatch(step < 0 ? hits.length - 1 : 0);
}
async function showMatch(index) {
  pdfFind.index = index;
  const hit = pdfFind.hits[index];
  if (!pdfFind.direct) findStatus(index + 1 + " / " + pdfFind.hits.length);
  const repaint = !!texView.focus;
  texView.focus = "";
  if (hit.page !== texView.page) {
    texView.page = hit.page;
    await texRender();
  } else {
    if (repaint) texPaintMarks();
    highlightSearch();
  }
}
function highlightSearch() {
  clearMarks();
  const hit = pdfFind.hits[pdfFind.index];
  if (!hit || hit.page !== texView.page) return;
  const page = tx("tex-page"),
    box = page.getBoundingClientRect();
  const parts = [
    ...page.querySelectorAll(".textLayer span:not(.markedContent)"),
  ]
    .map((el) => ({
      node: el.firstChild,
      str: el.textContent,
      hasEOL: el.nextElementSibling?.tagName === "BR",
    }))
    .filter((part) => part.node?.nodeType === Node.TEXT_NODE);
  const map = [],
    text = indexPDF(parts, map);
  const offsets = positions(text, pdfFind.query);
  const marks = document.createDocumentFragment();
  let target;
  offsets.forEach((start, i) => {
    if (pdfFind.direct && i !== hit.ordinal) return;
    const a = map[start],
      b = map[start + pdfFind.query.length - 1];
    const range = document.createRange();
    range.setStart(a.node, a.start);
    range.setEnd(b.node, b.end);
    for (const rect of range.getClientRects()) {
      if (!rect.width || !rect.height) continue;
      const mark = document.createElement("div");
      mark.className = "findMark";
      mark.setAttribute("aria-hidden", "true");
      if (i === hit.ordinal) {
        mark.classList.add("current");
        target ??= mark;
      }
      Object.assign(mark.style, {
        left: rect.left - box.left + "px",
        top: rect.top - box.top + "px",
        width: rect.width + "px",
        height: rect.height + "px",
      });
      marks.append(mark);
    }
  });
  page.append(marks);
  target?.scrollIntoView({ block: "center", inline: "nearest" });
}

const done = (c) =>
  ["applied", "closed"].includes(data.receipts[c.comment_id]?.resolution);
const noteGroup = (c) =>
  done(c) ? 2 : data.included.includes(c.comment_id) ? 1 : 0;
const needsPin = (c) => c.pdf && c.pdf.hash !== current()?.documents[0].hash;
async function archiveNote(i, reopen) {
  const c = state.comments[i];
  await api("archive", {
    id: c.comment_id,
    revision,
    current: data.current,
    reopen,
  });
  filter = reopen ? 0 : filter;
  texView.focus = "";
  await refresh(true);
  draftNotice(reopen ? "批注已重新打开" : "已移入历史，可重新打开");
}
function inspectNote(i) {
  const id = state.comments[i].comment_id;
  const j = data.versions.findLastIndex((r) => r.resolved?.includes(id));
  requestedNote = id;
  if (j > 0) {
    leftId = data.versions[j - 1].id;
    rightId = data.versions[j].id;
  } else {
    leftId = data.current;
    rightId = data.proposal;
  }
  mode = "text";
  onlyChanges = false;
  showTab("review");
}
const noteLabel = (c) =>
  c.pdf
    ? "第 " +
      c.pdf.page +
      " 页 · " +
      (c.pdf.mode === "region" ? "区域" : "选文")
    : "全文";
function beginScope(target, index = -1) {
  if (!texEditable()) return draftNotice("请先编译当前版本。");
  if (
    state.draftTarget &&
    tx("cmt-input")?.value &&
    !confirm("放弃未保存的批注草稿？")
  )
    return;
  if (index >= 0 && data.included.includes(target.comment_id))
    return draftNotice("该批注已有建议稿。请在修订页重改或放弃建议稿。");
  if (index < 0 && target.pdf && relocating >= 0) {
    index = relocating;
    target = { ...state.comments[index], ...target };
    relocating = -1;
  }
  editing = index;
  texView.drawing = false;
  tx("tex-page").classList.remove("drawing");
  texPager();
  state.draftTarget = target;
  if (hiddenRight) side("right");
  renderNotes();
  texPaintMarks();
  tx("cmt-input")?.focus({ preventScroll: true });
}
function cancelDraft() {
  relocating = -1;
  state.draftTarget = null;
  editing = -1;
  renderNotes();
  texPaintMarks();
}
function sameSpot(a, b) {
  if (!a.pdf || !b.pdf) return !a.pdf && !b.pdf;
  if (a.pdf.hash !== b.pdf.hash || a.pdf.page !== b.pdf.page) return false;
  return a.pdf.boxes.some(([x, y, w, h]) =>
    b.pdf.boxes.some(
      ([l, t, u, v]) => x < l + u && x + w > l && y < t + v && y + h > t,
    ),
  );
}
function renderNotes() {
  const draft = state.draftTarget,
    notes = state.comments;
  tx("right").innerHTML =
    '<div class="cap"><strong>批注　<b>' +
    notes.filter((c) => !done(c)).length +
    "</b></strong>" +
    btn("", "side('right')", "", "PanelRight") +
    "</div>";
  if (draft) {
    const overlap = notes.findIndex(
      (c, i) => i !== editing && !done(c) && sameSpot(c, draft),
    );
    const layout = draft.intent
      ? draft.intent === "排版"
      : draft.pdf?.mode === "region";
    tx("right").insertAdjacentHTML(
      "beforeend",
      '<div class="card active"><div class="row"><strong>' +
        noteLabel(draft) +
        '</strong><div class="fill"></div>' +
        btn("", "cancelDraft()", "", "X") +
        "</div>" +
        (draft.quote
          ? "<blockquote>" + esc(draft.quote) + "</blockquote>"
          : "") +
        (overlap >= 0
          ? '<p class="warn">此处已有批注 ' +
            (overlap + 1) +
            "，保存将新增一条。</p>" +
            btn(
              "编辑原批注",
              "beginScope(state.comments[" + overlap + "]," + overlap + ")",
              "link",
            )
          : "") +
        (draft.pdf
          ? '<label class="field">修改类型<select id="intent">' +
            opt("文字", "内容修改", layout ? "" : "文字") +
            opt("排版", "图表排版", layout ? "排版" : "") +
            "</select></label>"
          : "") +
        '<textarea id="cmt-input" rows="6" maxlength="16000" placeholder="写下你的修改意见…">' +
        esc(draft.body) +
        '</textarea><div class="row" style="justify-content:flex-end;margin-top:14px">' +
        btn("取消批注", "cancelDraft()", "outline") +
        btn("保存批注", "saveNote()", "primary") +
        "</div></div>",
    );
    return;
  }
  const tabs = ["待处理", "待审核", "历史"]
    .map((t, i) =>
      btn(
        t + " " + notes.filter((c) => noteGroup(c) === i).length,
        "setFilter(" + i + ")",
        Number(filter) === i ? "on" : "",
      ),
    )
    .join("");
  const list = notes
    .map((c, i) => {
      if (noteGroup(c) !== filter) return "";
      const stale =
        c.pdf && c.pdf.hash !== current()?.documents[0].hash && !done(c);
      return (
        '<div class="card ' +
        (texView.focus === c.comment_id ? "active" : "") +
        '"><div class="row">' +
        (data.included.includes(c.comment_id)
          ? icon("FileDiff")
          : done(c)
            ? icon("CircleCheck")
            : '<input type="checkbox" aria-label="选择批注 ' +
              (i + 1) +
              '" ' +
              (chosen.has(c.comment_id) ? "checked" : "") +
              ' onchange="checkNote(' +
              i +
              ',this.checked)">') +
        "<strong>" +
        String(i + 1).padStart(2, "0") +
        '</strong><span class="muted">' +
        noteLabel(c) +
        '</span><div class="fill"></div><b class="pill">' +
        (done(c)
          ? data.receipts[c.comment_id].resolution === "closed"
            ? "已关闭"
            : "已应用"
          : stale
            ? "待定位"
            : esc(c.intent || "文字")) +
        "</b></div>" +
        '<div onclick="focusNote(' +
        i +
        ')" style="cursor:pointer">' +
        (c.quote ? "<blockquote>" + esc(c.quote) + "</blockquote>" : "") +
        "<p>" +
        esc(c.body) +
        "</p></div>" +
        (!done(c) && c.pdf && !stale
          ? '<div class="row actions noteNav">' +
            btn("定位原文", "focusNote(" + i + ")", "link") +
            btn("双语对照", "fromNote(" + i + ")", "link", "Languages") +
            "</div>"
          : "") +
        (stale ? migrationHTML(c,i) : "") +
        (data.included.includes(c.comment_id)
          ? btn("查看修改", "inspectNote(" + i + ")", "link", "FileDiff")
          : !done(c)
            ? '<div class="row actions">' +
              (stale
                ? btn("重新定位", "relocate(" + i + ")", "link", "Scan")
                : "") +
              btn(
                "编辑",
                "beginScope(state.comments[" + i + "]," + i + ")",
                "",
                "Pencil",
              ) +
              btn("关闭批注", "archiveNote(" + i + ",false)") +
              btn("删除", "removeNote(" + i + ")", "", "Trash2") +
              "</div>"
            : '<p class="sub">' +
              esc(data.receipts[c.comment_id].why) +
              '</p><div class="row actions">' +
              (data.versions.some((v) => v.resolved?.includes(c.comment_id))
                ? btn("查看修改", "inspectNote(" + i + ")", "link")
                : "") +
              btn("重新打开", "archiveNote(" + i + ",true)", "link") +
              "</div>") +
        "</div>"
      );
    })
    .join("");
  const ids =
    filter === 0
      ? notes.filter(
          (c) =>
            !done(c) &&
            !data.included.includes(c.comment_id) &&
            chosen.has(c.comment_id) &&
            !needsPin(c),
        )
      : [];
  tx("right").insertAdjacentHTML(
    "beforeend",
    '<div class="row tabs">' +
      tabs +
      '</div><div class="stack">' +
      (list ||
        '<div class="empty">' +
          icon("MessageSquareText") +
          (filter === 2
            ? "暂无历史批注"
            : filter === 1
              ? "暂无待审核批注"
              : "暂无待处理批注<br>选文或框选图表来添加意见") +
          "</div>") +
      btn(
        "全文批注",
        "beginScope({target_type:'document',file:data.main})",
        "newnote",
        "Plus",
      ) +
      '</div><div class="bottom">' +
      (ids.length
        ? btn(
            "复制修订指令 · " + ids.length,
            "submitNotes()",
            "primary",
            "FileText",
          )
        : "") +
      (data.proposal
        ? btn("查看建议稿", "compareTo(data.proposal)", "outline", "FileDiff")
        : "") +
      '<div class="handoffTip">' +
      (ids.length
        ? "粘贴到当前对话，或直接说「按最新批注修改」"
        : filter === 2
          ? "已应用和已关闭的批注可重新打开"
          : filter === 1
            ? "接受并应用后自动归档"
            : "勾选待处理批注后即可复制指令") +
      "</div>" +
      "</div>",
  );
}
function setFilter(i) {
  filter = i;
  renderNotes();
}
function checkNote(i, checked) {
  const id = state.comments[i].comment_id;
  checked ? chosen.add(id) : chosen.delete(id);
  saveSelection();
  renderNotes();
}
async function commitNotes(notes) {
  const res = await api("/api/comments", {
    base_revision: revision,
    comments: notes,
  });
  state.comments = res.comments;
  revision = res.revision;
  cancelDraft();
  await saveSelection();
}
async function saveNote() {
  const body = tx("cmt-input").value.trim(),
    draft = state.draftTarget;
  if (!body) return draftNotice("请输入修改意见。");
  const c = {
    comment_id: crypto.randomUUID(),
    created_at: new Date().toISOString(),
    ...draft,
    body,
    intent: tx("intent")?.value || "全文",
  };
  const notes = [...state.comments];
  if (editing >= 0) notes[editing] = c;
  else notes.push(c);
  chosen.add(c.comment_id);
  filter = 0;
  texView.focus = c.comment_id;
  await commitNotes(notes);
  draftNotice("批注已保存");
}
function removeNote(i) {
  if (confirm("删除此批注？"))
    return commitNotes(state.comments.filter((_, j) => i !== j));
}
function migrationHTML(c,i) {
  const entry = data.candidates?.[c.comment_id];
  const options = entry?.version === data.current && entry.old.hash === c.pdf.hash ? entry.options : [];
  return '<details><summary>查看旧稿选区</summary><img loading="lazy" style="max-width:100%" alt="原 PDF 选区" src="/tex/origin/' +
    encodeURIComponent(c.comment_id) + '"></details>' +
    options.map((a,j) => '<p class="sub">' + esc(a.section+" · "+a.excerpt) + '</p>' +
      btn("确认第 "+a.pdf.page+" 页此处","confirmCandidate("+i+","+j+")","outline")).join("");
}
async function confirmCandidate(i,j) {
  const notes = [...state.comments], c = notes[i];
  const entry = data.candidates[c.comment_id];
  if (entry.version !== data.current || JSON.stringify(entry.old)!==JSON.stringify(c.pdf))
    return draftNotice("位置已变化，请刷新");
  notes[i] = {...c, pdf:entry.options[j].pdf, content_hash:"", paragraph_hash:""};
  await commitNotes(notes);
  focusNote(i);
}
function relocate(i) {
  relocating = i;
  draftNotice(
    "请在当前 PDF 重新选文或框选，保存后原意见将关联新位置。Esc 可取消。",
  );
}
function focusNote(i) {
  const c = state.comments[i];
  if (done(c))
    return data.versions.some((v) => v.resolved?.includes(c.comment_id))
      ? inspectNote(i)
      : draftNotice("已关闭的批注可重新打开。");
  if (c.pdf && c.pdf.hash !== current().documents[0].hash) {
    if (c.quote) return searchText(c.quote);
    return draftNotice("选区属于历史版本，请重新框选。");
  }
  pinned = null;
  texView.focus = c.comment_id;
  resetFind();
  if (c.pdf) {
    texView.page = c.pdf.page;
    texRender();
  }
  renderNotes();
}
document.addEventListener("keydown", (e) => {
  if (e.key !== "Escape" || tx("modal").open) return;
  if (state.draftTarget || relocating >= 0) cancelDraft();
  else if (texView.drawing) draw();
});

function splitTableRow(line) {
  let s = line.trim();
  if (s.startsWith("|")) s = s.slice(1);
  if (s.endsWith("|") && !s.endsWith("\\|")) s = s.slice(0, -1);
  const cells = [];
  let cur = "";
  for (let i = 0; i < s.length; i++) {
    if (s[i] === "\\" && s[i + 1] === "|") {
      cur += "|";
      i++;
    } else if (s[i] === "|") {
      cells.push(cur.trim());
      cur = "";
    } else {
      cur += s[i];
    }
  }
  cells.push(cur.trim());
  return cells;
}
function isTableSepRow(cells) {
  return cells.length > 0 && cells.every((c) => /^:?-{3,}:?$/.test(c));
}
function mathText(s) {
  const render = (t) =>
    t
      .split(/(\$\$[\s\S]+?\$\$|\$[^$\n]+\$|\\\(.+?\\\))/g)
      .map((part, i) => {
        if (i % 2 === 0) return esc(part).replaceAll("\n", " ");
        const display = part.startsWith("$$"),
          n = display || part.startsWith("\\") ? 2 : 1;
        return katex.renderToString(part.slice(n, -n), {
          throwOnError: false,
          displayMode: display,
          trust: false,
          maxExpand: 500,
        });
      })
      .join("");
  if (s.trim().startsWith("|")) {
    const parsed = s
      .trim()
      .split("\n")
      .map(splitTableRow)
      .filter((cells) => !isTableSepRow(cells));
    return (
      "<table>" +
      parsed
        .map(
          (cells, idx) =>
            "<tr>" +
            cells
              .map((item) => (idx === 0 ? "<th>" : "<td>") + render(item) + (idx === 0 ? "</th>" : "</td>"))
              .join("") +
            "</tr>",
        )
        .join("") +
      "</table>"
    );
  }
  return render(s);
}
function font(n) {
  readSize = Math.max(13, Math.min(26, readSize + n));
  tx("dual").style.setProperty("--read", readSize + "px");
}
function swap() {
  swapped = !swapped;
  drawDual();
}
function drawDual() {
  const column = (a, b) => (swapped ? b + a : a + b);
  const zh = data.direction === "中译英",
    n = data.rows.filter((r) => r.other).length;
  const original = zh ? "中文" : "English",
    target = zh ? "English" : "中文";
  tx("backSource").hidden = !originPoint;
  tx("dual").innerHTML =
    '<div class="pair title">' +
    column(
      "<div>" + original + " · 原文</div>",
      '<div class="row">' +
        target +
        ' · 译文<div class="fill"></div>' +
        btn("复制全文重译指令", "translateRows(-1,true)", "link", "RefreshCw") +
        "</div>",
    ) +
    "</div>" +
    data.rows
      .map((r, i) => {
        const box = (s, translated) =>
          "<div>" +
          (s ? mathText(s) : '<span class="muted">待翻译</span>') +
          '<div class="quick">' +
          btn("复制", "copyPart(" + i + "," + translated + ")") +
          btn("加入术语库", "addPart(" + i + "," + translated + ")") +
          (translated && !r.text.startsWith("$$")
            ? btn("复制重译指令", "translateRows(" + i + ")")
            : btn("定位 PDF", "locateText(" + i + ")")) +
          "</div></div>";
        return (
          '<div class="pair text ' +
          (r.heading || i === 0 ? "heading" : "") +
          '" id="pair' +
          i +
          '">' +
          column(box(r.text, false), box(r.other, true)) +
          "</div>"
        );
      })
      .join("");
  data.rows.forEach((r, i) => {
    const el = tx("pair" + i);
    el.dataset.pid = r.pid;
    el.classList.toggle("focused", focusedPid === r.pid);
  });
  tx("summary").textContent =
    "中英对照 · 已对齐 " + n + " / " + data.rows.length + " 段";
}
let dualSelection = "";
tx("dual").addEventListener("mouseup", () => {
  const s = getSelection().toString().trim();
  if (s) dualSelection = s;
});
tx("dual").addEventListener("mousedown", (e) => {
  if (!e.target.closest("button")) dualSelection = "";
});
function part(i, translated) {
  return dualSelection || data.rows[i][translated ? "other" : "text"];
}
async function copyPart(i, translated) {
  await navigator.clipboard.writeText(part(i, translated));
  draftNotice("已复制");
}
function addPart(i, translated) {
  const lang = (data.direction === "中译英") !== translated ? "zh" : "en";
  termForm(-1, { [lang]: part(i, translated).slice(0, 120) });
}
function translateRows(i = -1, all = false) {
  const scope =
    i >= 0
      ? "只重译段落 " + data.rows[i].pid
      : all
        ? "重新翻译全文"
        : "补齐缺少译文或原文已变化的段落";
  copyInstruction(
    scope +
      "，遵守锁定术语。使用 reading 获取原文及 key，通过 translations 回填译文，不改动论文源文件。",
  );
}
function download(name, content) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(
    new Blob([content], { type: "application/octet-stream" }),
  );
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 3000);
}
function glossary() {
  const text = data.rows.map((r) => r.text).join("\n"),
    full = text + " " + data.rows.map((r) => r.other).join("\n");
  const rows = data.terms
    .map((t, i) => {
      const hits = (s) =>
        s ? full.toLowerCase().split(s.toLowerCase()).length - 1 : 0;
      const conflict = data.terms.some(
        (o) => o !== t && (o.zh === t.zh || (t.short && o.short === t.short)),
      );
      const mismatch = data.rows.some(
        (r) =>
          r.other &&
          r.text
            .toLowerCase()
            .includes(
              t[data.direction === "中译英" ? "zh" : "en"].toLowerCase(),
            ) &&
          ![t[data.direction === "中译英" ? "en" : "zh"], t.short].some(
            (s) => s && r.other.toLowerCase().includes(s.toLowerCase()),
          ),
      );
      const early =
        t.short &&
        text.includes(t.short) &&
        (!text.toLowerCase().includes(t.en.toLowerCase()) ||
          text.indexOf(t.short) <
            text.toLowerCase().indexOf(t.en.toLowerCase()));
      const hint = conflict
        ? "同名或缩写冲突"
        : early
          ? "核对缩写首现"
          : mismatch
            ? "核对译法"
            : "";
      return (
        "<tr><td>" +
        esc(t.en) +
        "</td><td>" +
        esc(t.zh) +
        "</td><td>" +
        esc(t.short) +
        "</td><td>" +
        (hits(t.en) + hits(t.zh)) +
        "</td><td>" +
        esc(t.state) +
        (hint ? '<div class="warn">' + hint + "</div>" : "") +
        "</td><td>" +
        btn("编辑", "termForm(" + i + ")", "link") +
        "</td></tr>"
      );
    })
    .join("");
  showModal(
    "项目术语库 · " + data.terms.length,
    '<div class="row wrap"><input placeholder="搜索中英文或缩写" oninput="filterTerms(this.value)"><div class="fill"></div>' +
      btn("复制提取指令", "copyTerms()", "outline", "Sparkles") +
      btn("添加术语", "termForm(-1)", "primary", "Plus") +
      '</div><p class="muted">已确认和锁定的术语会用于翻译与修订。修改译法后，点击双语页的「复制翻译指令」。</p><table><thead><tr><th>英文</th><th>中文</th><th>缩写</th><th>出现</th><th>状态</th><th></th></tr></thead><tbody id="terms">' +
      rows +
      "</tbody></table>" +
      (rows
        ? ""
        : '<div class="empty">选中原文中的专业名词，或从论文中提取术语。</div>'),
    '<input id="importFile" type="file" accept=".json" hidden onchange="importTerms(this)">' +
      btn("导入 JSON", "tx('importFile').click()") +
      btn(
        "导出 JSON",
        "download('terms.json',JSON.stringify(data.terms,null,2))",
      ) +
      btn("完成", "closeModal()", "primary"),
    "wide",
  );
}
function filterTerms(q) {
  for (const tr of tx("terms").rows)
    tr.hidden = !tr.textContent.toLowerCase().includes(q.toLowerCase());
}
async function saveTerms(terms) {
  await api("terms", { base: data.terms, terms });
  await refresh();
  glossary();
}
async function importTerms(input) {
  const items = JSON.parse(await input.files[0].text());
  if (!Array.isArray(items))
    return draftNotice("请选择由术语库导出的 JSON 数组。");
  const names = new Set(data.terms.map((t) => t.en.toLowerCase()));
  await saveTerms(
    data.terms.concat(items.filter((t) => !names.has(t.en.toLowerCase()))),
  );
}
function termForm(i, initial = {}) {
  const t = data.terms[i] || initial;
  showModal(
    i < 0 ? "新增专业术语" : "编辑专业术语",
    ["英文全称", "中文译法", "缩写", "使用说明"]
      .map(
        (title, n) =>
          '<label class="field">' +
          title +
          '<input maxlength="300" id="field' +
          n +
          '" value="' +
          esc(t[["en", "zh", "short", "note"][n]]) +
          '"></label>',
      )
      .join("") +
      '<label class="field">状态<select id="termState">' +
      ["已确认", "锁定", "待确认"].map((s) => opt(s, s, t.state)).join("") +
      "</select></label>",
    (i >= 0 ? btn("删除", "deleteTerm(" + i + ")", "danger") : "") +
      '<div class="fill"></div>' +
      btn("返回术语库", "glossary()") +
      btn("保存术语", "storeTerm(" + i + ")", "primary"),
  );
}
function deleteTerm(i) {
  if (confirm("删除该术语？"))
    return saveTerms(data.terms.filter((_, j) => i !== j));
}
async function storeTerm(i) {
  const [en, zh, short, note] = [0, 1, 2, 3].map((n) =>
    tx("field" + n).value.trim(),
  );
  const list = [...data.terms];
  list[i < 0 ? list.length : i] = {
    en,
    zh,
    short,
    note,
    state: tx("termState").value,
  };
  await saveTerms(list);
}
async function buildProject() {
  closeModal();
  draftNotice("正在编译项目…");
  await api("build", {});
  await refresh();
  draftNotice("编译完成");
}
function submitNotes() {
  const ids = state.comments
    .filter(
      (c) =>
        !done(c) &&
        !data.included.includes(c.comment_id) &&
        !needsPin(c) &&
        chosen.has(c.comment_id),
    )
    .map((c) => c.comment_id);
  if (!ids.length) return draftNotice("请保存并勾选需要处理的批注。");
  copyRevision(ids);
}

function selectedIds() {
  return state.comments
    .filter(
      (c) =>
        !done(c) &&
        !data.included.includes(c.comment_id) &&
        !needsPin(c) &&
        chosen.has(c.comment_id),
    )
    .map((c) => c.comment_id);
}
let selectionQueue = Promise.resolve();
function saveSelection() {
  const selected = { version: current().version, revision, ids: selectedIds() };
  selectionQueue = selectionQueue
    .catch(() => {})
    .then(() => api("select", selected));
  return selectionQueue;
}
function copyTerms() {
  copyInstruction(
    "读取原文与已有术语，提取并合并新增的专业术语，以待确认状态通过 terms 回填。保留已有条目和锁定状态。",
  );
}
async function copyInstruction(task) {
  const text = [
    "请使用 AutoLeaf（autoleaf） 在当前对话执行任务。",
    "工作台 " + location.origin + "/",
    "项目 " + data.root + "　入口 " + data.main,
    "基准 " + current().label + "　" + current().version,
    task,
  ].join("\n");
  await copyText(text);
}
async function copyText(text) {
  try {
    await navigator.clipboard.writeText(text);
    draftNotice("指令已复制，粘贴至当前对话即可。");
  } catch {
    showModal(
      "复制指令",
      '<textarea readonly id="instruction" rows="8">' +
        esc(text) +
        "</textarea>",
      btn("完成", "closeModal()", "primary"),
    );
    tx("instruction").select();
  }
}
async function copyRevision(ids, feedback = {}) {
  if (data.stale) return draftNotice("项目已变化，请先重新编译。");
  const choices = {};
  if (data.proposal) {
    loadChoices();
    for (const [key, value] of Object.entries(decisions))
      if (typeof value === "boolean") choices[key] = value;
    if (!Object.keys(feedback).length && Object.keys(retries).length)
      return draftNotice("请先在修订审阅页处理待重改项。");
  }
  const ticket = await api("ticket", {
    version: current().version,
    current: data.current,
    proposal: data.proposal,
    revision,
    ids,
    choices,
    feedback,
  });
  await copyText(
    "请使用 AutoLeaf（autoleaf） 在当前对话执行修订任务 " +
      ticket.task +
      "（" +
      ticket.count +
      " 条批注），提交建议稿供我审阅。\n工作台 " +
      location.origin +
      "/",
  );
}

let focusedPid = "",
  originPoint = null,
  pinned = null;
function clearPins() {
  tx("tex-page")
    .querySelectorAll(".sourcePin")
    .forEach((el) => el.remove());
}
function paintPins() {
  clearPins();
  if (!pinned || texView.page !== pinned.page) return;
  for (const b of pinned.boxes) {
    const mark = document.createElement("div");
    mark.className = "sourcePin";
    ["left", "top", "width", "height"].forEach(
      (name, i) => (mark.style[name] = b[i] * 100 + "%"),
    );
    tx("tex-page").append(mark);
  }
  tx("tex-page")
    .querySelector(".sourcePin")
    ?.scrollIntoView({ block: "center", inline: "center" });
}
function goPDF(point) {
  resetFind();
  texView.focus = "";
  pinned = point;
  texView.page = point.page;
  if (active !== "pdf") showTab("pdf");
  else texRender();
  if (point.approx) draftNotice("已通过 SyncTeX 近似定位至此位置。");
}
function returnSource() {
  if (originPoint) goPDF(originPoint);
}
async function locateText(i) {
  const r = data.rows[i];
  if (!r) return;
  if (originPoint && focusedPid === r.pid) return returnSource();
  if (r.location.length) return goPDF(r.location[0]);
  const q = r.text
    .replace(/^(?:\d+\.)+\s*/, "")
    .replace(/^Table \d+\. /, "")
    .replaceAll("|", " ")
    .trim();
  if (!q || q.startsWith("$$"))
    return draftNotice("公式位置不确定，请通过相邻正文定位。");
  if (active !== "pdf") showTab("pdf");
  field.value = q;
  await searchText();
  if (pdfFind.hits.length > 1)
    draftNotice("有多处相同原文，请使用搜索箭头选择。");
}
function fromNote(i) {
  const c = state.comments[i];
  matchDual(c.pdf, c.quote);
}
function fromSelection() {
  const s = texSelection;
  if (!s) return;
  const [x, y, w, h] = s.boxes[0],
    n = texView.natural;
  const pdf = {
    page: texView.page,
    hash: current().documents[0].hash,
    mode: "text",
    boxes: s.boxes.slice(0, 150),
    point: [(x + w / 2) * n.width, (y + h / 2) * n.height],
  };
  texDismissSelection();
  matchDual(pdf, s.quote);
}
let candidatesPoint;
async function matchDual(pdf, quote) {
  const id = data.current;
  const result = await api("locate", { current: id, pdf, quote });
  if (id !== data.current || active !== "pdf") return;
  candidatesPoint = pdf;
  if (result.certain) return focusPair(result.indices[0]);
  const options = result.indices.length
    ? result.indices
    : data.rows.map((_, i) => i);
  showModal(
    "选择对应段落",
    '<p class="sub">位置不够明确，请核对原文后跳转。</p>' +
      options
        .map((i) =>
          btn(
            esc(data.rows[i].section + " · " + data.rows[i].text.slice(0, 120)),
            "focusPair(" + i + ")",
            "candidate",
          ),
        )
        .join(""),
    btn("取消", "closeModal()"),
  );
}
function focusPair(i) {
  if (tx("modal").open) closeModal();
  focusedPid = data.rows[i].pid;
  originPoint = candidatesPoint;
  showTab("dual");
  if (active === "dual") tx("pair" + i).scrollIntoView({ block: "center" });
}
let polling = false;
async function poll() {
  if (
    !data ||
    polling ||
    document.hidden ||
    state.draftTarget ||
    tx("modal").open
  )
    return;
  polling = true;
  try {
    const info = await api("info");
    if (
      info.updates !== data.updates ||
      info.versions.at(-1)?.id !== data.versions.at(-1)?.id
    ) {
      await refresh(true);
      draftNotice(
        data.proposal ? "建议稿已更新，请前往修订审阅" : "工作台已同步",
      );
    }
  } catch {
    tx("saved").textContent = "连接中断 · 正在重试";
  } finally {
    polling = false;
  }
}

function dismissLocator() {
  if (active === "pdf") {
    pinned = null;
    clearPins();
    if (pdfFind.direct && pdfFind.hits.length) resetFind();
  }
  if (active === "dual") {
    focusedPid = "";
    document
      .querySelectorAll("#dual .focused")
      .forEach((el) => el.classList.remove("focused"));
  }
}
document.addEventListener(
  "pointerdown",
  (e) => {
    if (e.button !== 0 || tx("modal").open) return;
    if (active === "dual" && e.target.closest(".pair.focused")) return;
    if (
      active === "pdf" &&
      pinned &&
      [...document.querySelectorAll(".sourcePin")].some((node) => {
        const r = node.getBoundingClientRect();
        return (
          e.clientX >= r.left &&
          e.clientX <= r.right &&
          e.clientY >= r.top &&
          e.clientY <= r.bottom
        );
      })
    )
      return;
    dismissLocator();
  },
  true,
);
document.addEventListener(
  "keydown",
  (e) => {
    if (e.key === "Escape" && !tx("modal").open) dismissLocator();
  },
  true,
);
