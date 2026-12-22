async function texRender() {
  texDismissSelection();
  const generation = ++texView.renderId;
  const frame = tx("tex-frame"),
    pageEl = tx("tex-page");
  const url = "/tex/pdf/" + texView.record.id + "/" + texView.number;

  pageEl.replaceChildren();
  try {
    const pdf = await import("/tex/pdfjs/pdf.min.mjs");
    pdf.GlobalWorkerOptions.workerSrc = "/tex/pdfjs/pdf.worker.min.mjs";
    if (texView.url !== url) {
      const doc = await pdf.getDocument({
        url,
        cMapUrl: "/tex/pdfjs/cmaps/",
        cMapPacked: true,
        standardFontDataUrl: "/tex/pdfjs/standard_fonts/",
        wasmUrl: "/tex/pdfjs/wasm/",
        isEvalSupported: false,
      }).promise;
      if (generation !== texView.renderId) {
        doc.destroy();
        return;
      }
      texView.doc?.destroy();
      texView.doc = doc;
      texView.url = url;
      if (typeof loadPdfOutline === "function") loadPdfOutline(doc);
      if (field.value) scheduleFind();
    }
    texView.page = Math.max(1, Math.min(texView.doc.numPages, texView.page));
    const page = await texView.doc.getPage(texView.page);
    if (generation !== texView.renderId) return;
    const natural = page.getViewport({ scale: 1 });
    const scale =
      (texView.zoom * Math.max(300, Math.min(858, frame.clientWidth - 42))) /
      natural.width;
    const viewport = page.getViewport({ scale });
    const canvas = document.createElement("canvas"),
      layer = document.createElement("div");
    const density = Math.min(2, window.devicePixelRatio || 1.5);
    canvas.width = Math.floor(viewport.width * density);
    canvas.height = Math.floor(viewport.height * density);
    layer.className = "textLayer";
    // Match PDF.js canvas metrics instead of inheriting the Chinese UI's Latin fallback font.
    layer.lang = data.direction === "中译英" ? "zh-CN" : "en";
    pageEl.replaceChildren(canvas, layer);
    pageEl.style.width = viewport.width + "px";
    pageEl.style.height = viewport.height + "px";
    pageEl.style.setProperty("--total-scale-factor", scale);
    pageEl.style.setProperty("--scale-factor", scale);
    pageEl.classList.toggle("drawing", texView.drawing);
    texView.natural = natural;
    texPager();
    if (typeof highlightOutlinePage === "function") highlightOutlinePage(texView.page);
    frame.scrollTop = 0;
    const text = new pdf.TextLayer({
      textContentSource: page.streamTextContent(),
      container: layer,
      viewport,
    });
    await Promise.all([
      page.render({
        canvasContext: canvas.getContext("2d"),
        viewport,
        transform: [density, 0, 0, density, 0, 0],
      }).promise,
      text.render(),
    ]);
    if (generation !== texView.renderId) return;
    texPaintMarks();
    highlightSearch();
    paintPins();
    const focus = pageEl.querySelector(".active");
    if (focus) focus.scrollIntoView({ block: "center" });
  } catch (err) {
    if (generation !== texView.renderId) return;
    draftNotice(err.message);
    const link = document.createElement("a");
    link.href = url;
    link.target = "_blank";
    link.textContent = "打开原始 PDF";
    pageEl.replaceChildren(link);
  }
}
function texRect(box, cls) {
  const mark = document.createElement("i");
  mark.className = "tex-rect " + cls;
  ["left", "top", "width", "height"].forEach(
    (name, i) => (mark.style[name] = box[i] * 100 + "%"),
  );
  tx("tex-page").append(mark);
  return mark;
}
function texPaintMarks() {
  if (!texView.open || !texView.record) return;
  tx("tex-page")
    .querySelectorAll(".tex-rect")
    .forEach((el) => el.remove());
  const pdf = texView.record.documents[texView.number];
  for (const c of state.comments.concat(state.draftTarget || [])) {
    if (done(c) && c !== state.draftTarget) continue;
    if (c.pdf?.hash !== pdf.hash || c.pdf.page !== texView.page) continue;
    for (const box of c.pdf.boxes)
      texRect(
        box,
        c.pdf.mode + (texView.focus === c.comment_id ? " active" : ""),
      );
  }
}
const clampPoint = (x) => Math.min(1, Math.max(0, x));
function texAnnotate(boxes, quote, mode) {
  if (!boxes.length || !texEditable()) return;
  if (boxes.length > 150 || quote.length > 512)
    return draftNotice("选区较长，请分段批注。");
  const [left, top, w, h] = boxes[0];
  const natural = texView.natural;
  const point = [
    (left + w / 2) * natural.width,
    (top + h / 2) * natural.height,
  ];
  pinned = null;
  clearPins();
  texView.focus = "";
  const row = data.rows.find(r => (!quote || r.text.includes(quote)) &&
    r.location.some(p => p.page === texView.page && p.boxes.some(([x,y,u,v]) =>
      left < x+u && left+w > x && top < y+v && top+h > y)));
  const at = quote && row ? row.text.indexOf(quote) : -1;
  beginScope({
    prefix: at < 0 ? "" : row.text.slice(Math.max(0,at-32),at),
    suffix: at < 0 ? "" : row.text.slice(at+quote.length,at+quote.length+32),
    section_heading: row?.section || "",
    target_type: "pdf",
    file: currentMs().curr_rel,
    content_hash: currentMs().content_hash,
    quote,
    pdf: {
      page: texView.page,
      hash: texView.record.documents[texView.number].hash,
      mode,
      boxes,
      point,
    },
  });
  texPaintMarks();
  tx("cmt-input")?.focus({ preventScroll: true });
}
const texPage = tx("tex-page");
// Keep the native PDF selection available for copying until the author opts in.
const texMenu = document.createElement("div");
texMenu.className = "sel-pill";
texMenu.setAttribute("role", "group");
texMenu.setAttribute("aria-label", "PDF 选文操作");
texMenu.append(
  txButton("添加批注", texConfirmSelection),
  txButton("双语对照", fromSelection),
  txButton("取消", () => texDismissSelection()),
);
texMenu.addEventListener("mousedown", (event) => event.preventDefault());
document.body.append(texMenu);
let texSelection = null;
function texDismissSelection(clear = true) {
  if (!texSelection) return;
  texSelection = null;
  texMenu.style.display = "none";
  const sel = window.getSelection();
  if (clear && texPage.contains(sel?.anchorNode)) sel.removeAllRanges();
}
function texConfirmSelection() {
  const pending = texSelection;
  if (!pending) return;
  if (pending.boxes.length > 150 || pending.quote.length > 512)
    return draftNotice("选区较长，请分段批注。");
  texDismissSelection();
  if (texView.open && state.view === "review" && !texView.drawing)
    texAnnotate(pending.boxes, pending.quote, "text");
}
function texShowSelection(selection, boxes, quote) {
  if (!boxes.length) return;
  const range = selection.getRangeAt(0);
  texSelection = { boxes, quote, range: range.cloneRange() };
  const rect = range.getBoundingClientRect();
  texMenu.style.display = "flex";
  const w = texMenu.offsetWidth,
    h = texMenu.offsetHeight;
  const x = (rect.left + rect.right - w) / 2;
  const y = rect.top >= h + 12 ? rect.top - h - 6 : rect.bottom + 6;
  texMenu.style.left = Math.max(6, Math.min(x, innerWidth - w - 6)) + "px";
  texMenu.style.top = Math.max(6, Math.min(y, innerHeight - h - 6)) + "px";
}
document.addEventListener("selectionchange", () => {
  if (!texSelection) return;
  const sel = window.getSelection(),
    range = texSelection.range;
  const current = sel?.rangeCount && sel.getRangeAt(0);
  if (
    !current ||
    current.startContainer !== range.startContainer ||
    current.startOffset !== range.startOffset ||
    current.endContainer !== range.endContainer ||
    current.endOffset !== range.endOffset
  )
    texDismissSelection(false);
});
document.addEventListener(
  "pointerdown",
  (event) => {
    if (event.button === 0 && !texMenu.contains(event.target))
      texDismissSelection();
  },
  true,
);
document.addEventListener(
  "keydown",
  (event) => {
    if (!texSelection || event.key !== "Escape") return;
    event.preventDefault();
    event.stopImmediatePropagation();
    texDismissSelection();
  },
  true,
);
tx("tex-frame").addEventListener("scroll", () => texDismissSelection(false));
window.addEventListener("resize", () => texDismissSelection(false));
let texOrigin = null;
function texPoint(event) {
  const rect = texPage.getBoundingClientRect();
  return [
    clampPoint((event.clientX - rect.left) / rect.width),
    clampPoint((event.clientY - rect.top) / rect.height),
  ];
}
function dragBox(event) {
  const [x, y] = texPoint(event),
    [a, b] = texOrigin;
  return [Math.min(a, x), Math.min(b, y), Math.abs(a - x), Math.abs(b - y)];
}
texPage.addEventListener("pointerdown", (event) => {
  if (!texView.drawing || !texEditable() || event.button !== 0) return;
  event.preventDefault();
  texOrigin = texPoint(event);
  texPage.setPointerCapture(event.pointerId);
});
texPage.addEventListener("pointermove", (event) => {
  if (!texOrigin) return;
  texPage.querySelector(".draftBox")?.remove();
  texRect(dragBox(event), "region draftBox");
});
texPage.addEventListener("pointercancel", () => {
  texOrigin = null;
  texPaintMarks();
});
texPage.addEventListener("pointerup", (event) => {
  if (!texEditable()) return;
  if (texOrigin) {
    const box = dragBox(event);
    texOrigin = null;
    texPaintMarks();
    if (box[2] > 0.004 && box[3] > 0.004) texAnnotate([box], "", "region");
    return;
  }
  if (texView.drawing || event.button !== 0) return;
  const selection = window.getSelection();
  if (
    !selection.rangeCount ||
    selection.isCollapsed ||
    !texPage.contains(selection.anchorNode) ||
    !texPage.contains(selection.focusNode)
  )
    return;
  const quote = selection.toString().trim();
  if (!quote) return;
  const rect = texPage.getBoundingClientRect();
  const boxes = Array.from(selection.getRangeAt(0).getClientRects())
    .filter((r) => r.width > 1 && r.height > 1)
    .map((r) => [
      clampPoint((r.left - rect.left) / rect.width),
      clampPoint((r.top - rect.top) / rect.height),
      clampPoint(r.width / rect.width),
      clampPoint(r.height / rect.height),
    ]);
  texShowSelection(selection, boxes, quote);
});
