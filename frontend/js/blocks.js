/* Notion uslubidagi blok muharriri (dars va materiallar uchun).
   Bloklar: matn, sarlavha 1-3, ro'yxat, raqamli ro'yxat, vazifa, iqtibos, izoh, yig'iladigan, ajratgich, kod, rasm/GIF, video, PDF.
   Funksiyalar: "/" menyu, markdown yorliqlari, Enter/Backspace mantiqi, strelkalar bilan bloklar orasida yurish, sudrab tartiblash,
   blok menyusi (turini almashtirish, nusxa, yuqoriga/pastga, o'chirish), belgilangan matn uchun suzuvchi format paneli,
   fayl paste/drop (rasm, GIF, video, PDF), ko'p qatorli matnni bloklarga bo'lish.
   Xavfsizlik: matn faqat inline teglar bilan; server uni yana tozalaydi. Rang/o'lcham — tayyor CSS sinflari (CSP inline-style'ni bloklaydi). */

const BK_TYPES = [
  { type: "paragraph", label: "Matn", hint: "Oddiy matn", icon: "¶", keys: "matn text paragraph p" },
  { type: "h1", label: "Sarlavha 1", hint: "Katta sarlavha", icon: "H1", keys: "sarlavha heading h1 #" },
  { type: "h2", label: "Sarlavha 2", hint: "O'rta sarlavha", icon: "H2", keys: "sarlavha heading h2 ##" },
  { type: "h3", label: "Sarlavha 3", hint: "Kichik sarlavha", icon: "H3", keys: "sarlavha heading h3 ###" },
  { type: "bullet", label: "Ro'yxat", hint: "Belgilangan ro'yxat", icon: "•", keys: "royxat list bullet -" },
  { type: "number", label: "Raqamli ro'yxat", hint: "1, 2, 3 …", icon: "1.", keys: "raqamli number ordered 1." },
  { type: "todo", label: "Vazifa", hint: "Belgilanadigan ro'yxat", icon: "☐", keys: "vazifa todo checkbox []" },
  { type: "quote", label: "Iqtibos", hint: "Ajratilgan fikr", icon: "❝", keys: "iqtibos quote >" },
  { type: "callout", label: "Izoh", hint: "Diqqat qutisi", icon: "💡", keys: "izoh callout eslatma muhim" },
  { type: "toggle", label: "Yig'iladigan", hint: "Sarlavha va yashirin matn", icon: "▸", keys: "yigiladigan toggle ochiladigan" },
  { type: "code", label: "Kod", hint: "Monospace matn", icon: "</>", keys: "kod code ```" },
  { type: "link", label: "Havola", hint: "Bosiladigan havola (sayt, Telegram)", icon: "🔗", keys: "havola link url telegram sayt" },
  { type: "divider", label: "Ajratgich", hint: "Gorizontal chiziq", icon: "—", keys: "ajratgich divider chiziq ---" },
  { type: "image", label: "Rasm / GIF", hint: "Fayl yuklash", icon: "🖼", keys: "rasm image gif surat rasm", media: true },
  { type: "video", label: "Video", hint: "MP4 yoki WebM", icon: "🎬", keys: "video mp4", media: true },
  { type: "file", label: "PDF fayl", hint: "Hujjat biriktirish", icon: "📄", keys: "pdf fayl file hujjat", media: true },
];
const BK_TEXT = new Set(["paragraph", "h1", "h2", "h3", "bullet", "number", "todo", "quote", "callout", "toggle"]);
const BK_LIST = new Set(["bullet", "number", "todo"]);
const BK_PH = { paragraph: "Yozing yoki «/» bosing…", h1: "Sarlavha 1", h2: "Sarlavha 2", h3: "Sarlavha 3", bullet: "Ro'yxat", number: "Ro'yxat", todo: "Vazifa", quote: "Iqtibos", callout: "Muhim eslatma…", toggle: "Yig'iladigan sarlavha" };
const BK_ACCEPT = { image: "image/jpeg,image/png,image/webp,image/gif", video: "video/mp4,video/webm", file: "application/pdf" };
const BK_MAX = 300;
const bkLabel = (t) => (BK_TYPES.find((x) => x.type === t) || {}).label || t;

/* ---------- eski (html/matn) kontentni bloklarga aylantirish ---------- */
function legacyToBlocks(item) {
  const out = [];
  const body = item.body || "";
  if (item.body_format === "html" && body) {
    const root = document.createElement("div"); root.innerHTML = body;
    const inl = (el) => el.innerHTML.replace(/<\/?(p|div|h[1-3]|li|blockquote|ul|ol)\b[^>]*>/gi, "");
    for (const n of root.childNodes) {
      if (n.nodeType === 3) { if (n.textContent.trim()) out.push({ type: "paragraph", text: n.textContent.replace(/[&<>]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;" })[c]) }); continue; }
      const t = n.tagName;
      if (t === "UL" || t === "OL") n.querySelectorAll(":scope > li").forEach((li, i) => out.push({ type: t === "UL" ? "bullet" : "number", text: inl(li), ...(t === "OL" && i === 0 && +n.getAttribute("start") > 1 ? { start: +n.getAttribute("start") } : {}) }));
      else if (/^H[1-3]$/.test(t)) out.push({ type: t.toLowerCase(), text: inl(n) });
      else if (t === "BLOCKQUOTE") out.push({ type: "quote", text: inl(n) });
      else out.push({ type: "paragraph", text: inl(n) });
    }
  } else if (body) {
    body.split("\n").forEach((line) => out.push({ type: "paragraph", text: line.replace(/[&<>]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;" })[c]) }));
  }
  for (const m of item.media || []) out.push({ type: m.kind === "video" ? "video" : m.kind === "pdf" ? "file" : "image", media_id: m.id, media: m, caption: m.alt || "" });
  return out;
}

/* ---------- o'qish ko'rinishi (o'quvchi uchun) ---------- */
function blockView(blocks) {
  const root = h("div", { class: "bkv" });
  let list = null;
  const inline = (tag, cls, html) => { const e = h(tag, { class: cls }); e.innerHTML = html || ""; return e; };
  for (const b of blocks || []) {
    const t = b.type;
    if (t === "bullet" || t === "number") {
      const tag = t === "bullet" ? "ul" : "ol";
      if (!list || list.tagName.toLowerCase() !== tag || (t === "number" && b.start)) { list = h(tag, { class: "bkv-list" }); if (t === "number" && b.start) list.start = b.start; root.append(list); }
      list.append(inline("li", "", b.text)); continue;
    }
    list = null;
    if (t === "paragraph") root.append(inline("p", "bkv-p", b.text));
    else if (t === "h1" || t === "h2" || t === "h3") root.append(inline(t, "bkv-" + t, b.text));
    else if (t === "todo") root.append(h("label", { class: "bkv-todo" }, h("input", { type: "checkbox", checked: !!b.checked, disabled: true }), inline("span", b.checked ? "done" : "", b.text)));
    else if (t === "quote") root.append(inline("blockquote", "bkv-quote", b.text));
    else if (t === "callout") root.append(h("div", { class: "bkv-callout" }, h("span", { class: "bkv-ico", "aria-hidden": "true", text: "💡" }), inline("div", "", b.text)));
    else if (t === "toggle") root.append(h("details", { class: "bkv-toggle" }, inline("summary", "", b.text), inline("div", "bkv-tbody", b.body)));
    else if (t === "divider") root.append(h("hr", { class: "bkv-hr" }));
    else if (t === "link") root.append(h("p", { class: "bkv-p" }, h("a", { class: "btn ghost bkv-link", href: b.url, target: "_blank", rel: "noopener noreferrer", text: "🔗 " + (b.text || b.url) })));
    else if (t === "code") root.append(h("pre", { class: "bkv-code" }, h("code", { text: b.text || "" })));
    else if (b.media) {
      const fig = h("figure", { class: "bkv-fig" }, mediaView(b.media));
      if (b.caption) fig.append(h("figcaption", { text: b.caption }));
      root.append(fig);
    }
  }
  return root;
}

/* ---------- muharrir ---------- */
function blockEditor(initial) {
  const list = h("div", { class: "bk-list" });
  const el = h("div", { class: "bke" });
  let menu = null, tb = null, dragRow = null, curRow = null;

  const rows = () => [...list.children];
  const textEl = (row) => row.querySelector(".bk-text");
  const isTextRow = (row) => row && BK_TEXT.has(row._b.type);
  const caretEl = () => { const s = getSelection(); if (!s.rangeCount) return null; const n = s.anchorNode; const e = n && (n.nodeType === 1 ? n : n.parentElement); return e ? e.closest(".bk-text, .bk-code, .bk-cap") : null; };
  const rowOf = (n) => (n && n.closest ? n.closest(".bk") : null);

  function place(node, end) {
    if (!node) return;
    node.focus();
    if (node.tagName === "TEXTAREA" || node.tagName === "INPUT") { const p = end ? node.value.length : 0; node.setSelectionRange(p, p); return; }
    const r = document.createRange(); r.selectNodeContents(node); r.collapse(!end);
    const s = getSelection(); s.removeAllRanges(); s.addRange(r);
  }
  const focusRow = (row, end = true) => {
    if (!row) return;
    const t = row.querySelector(".bk-text, .bk-code, .bk-link-in");
    if (t) place(t, end); else { row.focus(); }
  };
  const atStart = (node) => {
    const s = getSelection(); if (!s.rangeCount || !s.isCollapsed) return false;
    const r = s.getRangeAt(0).cloneRange(); r.setStart(node, 0);
    return r.toString() === "" && !r.cloneContents().querySelector("img,br:not(:last-child)");
  };
  const atEdge = (node, up) => {
    const s = getSelection(); if (!s.rangeCount) return true;
    const r = s.getRangeAt(0).cloneRange(); const nr = node.getBoundingClientRect();
    const rect = r.getClientRects()[0] || r.getBoundingClientRect();
    if (!rect || (!rect.height && !rect.top)) return true;
    const lh = parseFloat(getComputedStyle(node).lineHeight) || 24;
    return up ? rect.top - nr.top < lh * 0.9 : nr.bottom - rect.bottom < lh * 0.9;
  };
  const cleanEmpty = (t) => { if (t.textContent === "" && !t.querySelector("img")) t.innerHTML = ""; };

  /* ----- qator yaratish ----- */
  function makeRow(b) {
    const row = h("div", { class: "bk", "data-type": b.type, tabindex: "-1" });
    row._b = { ...b };
    const add = h("button", { class: "bk-ico-btn bk-add", type: "button", "aria-label": "Pastga blok qo'shish", title: "Pastga blok qo'shish", text: "+" });
    const grip = h("button", { class: "bk-ico-btn bk-grip", type: "button", draggable: "true", "aria-label": "Blok menyusi (sudrab ko'chirish mumkin)", title: "Menyu / sudrab ko'chirish", text: "⋮⋮" });
    add.addEventListener("click", () => { const nr = insertAfter(row, { type: "paragraph", text: "" }); focusRow(nr); openMenu(textEl(nr), ""); });
    grip.addEventListener("click", () => openBlockMenu(row, grip));
    grip.addEventListener("dragstart", (e) => { dragRow = row; row.classList.add("dragging"); e.dataTransfer.effectAllowed = "move"; e.dataTransfer.setData("text/x-bk", "1"); });
    grip.addEventListener("dragend", () => { row.classList.remove("dragging"); clearDrop(); dragRow = null; });
    row.append(h("div", { class: "bk-side" }, add, grip), buildBody(row));
    return row;
  }

  function buildBody(row) {
    const b = row._b, t = b.type;
    const body = h("div", { class: "bk-body" });
    const mkText = (html, ph, cls = "") => {
      const x = h("div", { class: "bk-text " + cls, contenteditable: "true", role: "textbox", "aria-multiline": "true", "data-ph": ph, spellcheck: "true" });
      x.innerHTML = html || ""; return x;
    };
    if (BK_TEXT.has(t)) {
      const x = mkText(b.text, BK_PH[t]);
      x.setAttribute("aria-label", bkLabel(t));
      if (t === "todo") body.append(h("input", { type: "checkbox", class: "bk-check", checked: !!b.checked, "aria-label": "Bajarildi", onchange: (e) => { row._b.checked = e.target.checked; row.classList.toggle("done", e.target.checked); } }));
      if (t === "number") body.append(h("button", { class: "bk-num", type: "button", title: "Raqamni o'zgartirish", "aria-label": "Ro'yxat raqamini o'zgartirish", onclick: () => askStart(row) }));
      if (t === "bullet") body.append(h("span", { class: "bk-dot", "aria-hidden": "true", text: "•" }));
      if (t === "callout") body.append(h("span", { class: "bk-callico", "aria-hidden": "true", text: "💡" }));
      if (t === "toggle") {
        const tbody = mkText(b.body, "Yashirin matn…", "bk-tbody");
        body.append(h("button", { class: "bk-arrow", type: "button", "aria-label": "Yig'ish / ochish", text: "▾", onclick: (e) => { const c = row.classList.toggle("collapsed"); e.currentTarget.textContent = c ? "▸" : "▾"; } }));
        body.append(h("div", { class: "bk-tcol" }, x, tbody));
        bindText(row, tbody, true);
      } else body.append(x);
      if (t === "todo") row.classList.toggle("done", !!b.checked);
      bindText(row, x, false);
    } else if (t === "divider") {
      body.append(h("hr", { class: "bk-hr" }));
      row.setAttribute("tabindex", "0");
      row.addEventListener("keydown", (e) => { if (e.target !== row) return; if (e.key === "Backspace" || e.key === "Delete") { e.preventDefault(); removeRow(row, true); } else if (e.key === "Enter") { e.preventDefault(); focusRow(insertAfter(row, { type: "paragraph", text: "" })); } else if (e.key === "ArrowUp") { e.preventDefault(); focusRow(row.previousElementSibling); } else if (e.key === "ArrowDown") { e.preventDefault(); focusRow(row.nextElementSibling, false); } });
    } else if (t === "link") {
      const lt = h("input", { type: "text", class: "bk-link-in", maxlength: "200", placeholder: "Havola yozuvi (masalan: Telegram kanalimiz)", "aria-label": "Havola yozuvi", value: b.text || "" });
      const lu = h("input", { type: "url", class: "bk-link-in", maxlength: "500", placeholder: "https://…", "aria-label": "Havola manzili", value: b.url || "" });
      row._get = () => ({ type: "link", text: lt.value.trim(), url: lu.value.trim() });
      body.append(h("div", { class: "bk-link" }, h("span", { "aria-hidden": "true", text: "🔗" }), lt, lu));
    } else if (t === "code") {
      const ta = h("textarea", { class: "bk-code", spellcheck: "false", rows: "3", "aria-label": "Kod", placeholder: "Kod…" });
      ta.value = b.text || "";
      const fit = () => { ta.style.height = "auto"; ta.style.height = ta.scrollHeight + 2 + "px"; };
      ta.addEventListener("input", fit); setTimeout(fit, 0);
      ta.addEventListener("keydown", (e) => {
        if (e.key === "Backspace" && !ta.value) { e.preventDefault(); const p = row.previousElementSibling; removeRow(row, true); if (!p) ensureOne(); }
        else if (e.key === "ArrowUp" && ta.selectionStart === 0) { e.preventDefault(); focusRow(row.previousElementSibling); }
        else if (e.key === "ArrowDown" && ta.selectionEnd === ta.value.length) { e.preventDefault(); const n = row.nextElementSibling || insertAfter(row, { type: "paragraph", text: "" }); focusRow(n, false); }
        else if (e.key === "Tab") { e.preventDefault(); document.execCommand("insertText", false, "  "); }
      });
      row._get = () => ({ type: "code", text: ta.value });
      body.append(ta);
    } else {   // image, video, file
      const fig = h("figure", { class: "bk-fig" });
      const cap = h("div", { class: "bk-cap", contenteditable: "plaintext-only", role: "textbox", "data-ph": "Izoh (ixtiyoriy)", "aria-label": "Izoh" });
      cap.textContent = b.caption || "";
      cap.addEventListener("keydown", (e) => {
        if (e.key === "Enter") { e.preventDefault(); focusRow(insertAfter(row, { type: "paragraph", text: "" })); }
        else if (e.key === "Backspace" && !cap.textContent) { e.preventDefault(); row.focus(); }
      });
      cap.addEventListener("paste", (e) => { e.preventDefault(); document.execCommand("insertText", false, (e.clipboardData.getData("text/plain") || "").replace(/\n/g, " ")); });
      row._cap = cap;
      const show = () => { fig.replaceChildren(); if (row._b.media) fig.append(mediaView(row._b.media)); else fig.append(h("div", { class: "bk-loading", text: "Yuklanmoqda…" })); fig.append(cap); };
      row._show = show; show();
      row.setAttribute("tabindex", "0");
      row.addEventListener("keydown", (e) => { if (e.target !== row) return; if (e.key === "Backspace" || e.key === "Delete") { e.preventDefault(); removeRow(row, true); } else if (e.key === "Enter") { e.preventDefault(); focusRow(insertAfter(row, { type: "paragraph", text: "" })); } else if (e.key === "ArrowUp") { e.preventDefault(); focusRow(row.previousElementSibling); } else if (e.key === "ArrowDown") { e.preventDefault(); focusRow(row.nextElementSibling, false); } });
      body.append(fig);
    }
    return body;
  }

  /* ----- matn hodisalari ----- */
  function bindText(row, x, isBody) {
    x.addEventListener("input", () => { cleanEmpty(x); if (!isBody) { slashCheck(x); } });
    x.addEventListener("focus", () => { curRow = row; });
    x.addEventListener("keydown", (e) => onKey(e, row, x, isBody));
    x.addEventListener("paste", (e) => onPaste(e, row, x));
  }

  function onKey(e, row, x, isBody) {
    const b = row._b;
    if (menu) {
      if (["ArrowDown", "ArrowUp"].includes(e.key)) { e.preventDefault(); menu.move(e.key === "ArrowDown" ? 1 : -1); return; }
      if (e.key === "Enter" || e.key === "Tab") { e.preventDefault(); e.stopPropagation(); menu.choose(); return; }
      if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); closeMenu(); return; }
    }
    if (isBody) {   // toggle ichki matni: faqat Shift+Enter emas, Enter ham qator tashlaydi; Backspace bo'sh bo'lsa sarlavhaga qaytadi
      if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); document.execCommand("insertLineBreak"); }
      else if (e.key === "Backspace" && atStart(x) && !x.textContent) { e.preventDefault(); place(textEl(row), true); }
      return;
    }
    if (e.key === "Enter" && !e.shiftKey && !e.isComposing) {
      e.preventDefault();
      const txt = x.textContent;
      if (b.type === "paragraph" && txt === "---") { x.innerHTML = ""; return convert(row, "divider"); }
      if (b.type === "paragraph" && txt === "```") { x.innerHTML = ""; return convert(row, "code"); }
      if (!txt && b.type !== "paragraph" && b.type !== "toggle") { convert(row, "paragraph"); return; }   // bo'sh ro'yxat -> oddiy matn
      if (b.type === "toggle") { place(row.querySelector(".bk-tbody"), false); row.classList.remove("collapsed"); return; }
      const rest = splitTail(x);
      const nt = BK_LIST.has(b.type) ? b.type : "paragraph";
      const nr = insertAfter(row, { type: nt, text: rest, checked: false });
      focusRow(nr, false); return;
    }
    if (e.key === "Enter" && e.shiftKey) { e.preventDefault(); document.execCommand("insertLineBreak"); return; }
    if (e.key === " " && !e.ctrlKey && !e.metaKey) {
      const m = mdShortcut(x.textContent, b.type);
      if (m && atEndOf(x)) { e.preventDefault(); x.innerHTML = ""; convert(row, m.type, m.checked, m.start); return; }
    }
    if (e.key === "Backspace" && atStart(x)) {
      if (b.type !== "paragraph") { e.preventDefault(); convert(row, "paragraph"); return; }
      const prev = row.previousElementSibling;
      if (!prev) return;
      e.preventDefault();
      if (!x.textContent) { removeRow(row, false); focusRow(prev, true); if (!isTextRow(prev) && !prev.querySelector(".bk-code")) prev.focus(); return; }
      if (isTextRow(prev) && prev._b.type !== "toggle") { const px = textEl(prev); const mark = px.childNodes.length; px.insertAdjacentHTML("beforeend", x.innerHTML); removeRow(row, false); placeAt(px, mark); }
      return;
    }
    if (e.key === "Delete" && atEndOf(x) && !x.textContent) { const nx = row.nextElementSibling; if (nx && isTextRow(nx)) { e.preventDefault(); removeRow(row, false); focusRow(nx, false); } return; }
    if (e.key === "ArrowUp" && !e.shiftKey && atEdge(x, true)) { const p = row.previousElementSibling; if (p) { e.preventDefault(); focusRow(p, true); } return; }
    if (e.key === "ArrowDown" && !e.shiftKey && atEdge(x, false)) { const n = row.nextElementSibling; if (n) { e.preventDefault(); focusRow(n, false); } return; }
    if (e.key === "Tab" && !e.shiftKey && BK_LIST.has(b.type)) { e.preventDefault(); return; }
  }

  const atEndOf = (node) => { const s = getSelection(); if (!s.rangeCount || !s.isCollapsed) return false; const r = s.getRangeAt(0).cloneRange(); r.setEndAfter(node.lastChild || node); r.setStart(s.getRangeAt(0).endContainer, s.getRangeAt(0).endOffset); return r.toString() === "" || !node.lastChild; };
  function placeAt(node, childIndex) {
    const r = document.createRange(); const kid = node.childNodes[childIndex];
    if (kid) r.setStartBefore(kid); else r.selectNodeContents(node), r.collapse(false);
    r.collapse(true); node.focus(); const s = getSelection(); s.removeAllRanges(); s.addRange(r);
  }
  function splitTail(x) {
    const s = getSelection(); if (!s.rangeCount) return "";
    const r = s.getRangeAt(0); const tail = document.createRange();
    tail.setStart(r.endContainer, r.endOffset); tail.setEndAfter(x.lastChild || x);
    if (!x.lastChild) return "";
    const frag = tail.extractContents(); const d = document.createElement("div"); d.append(frag);
    cleanEmpty(x);
    const html = d.innerHTML; return d.textContent === "" ? "" : html;
  }
  function mdShortcut(txt, cur) {
    if (cur !== "paragraph") return null;
    if (txt === "#") return { type: "h1" }; if (txt === "##") return { type: "h2" }; if (txt === "###") return { type: "h3" };
    if (txt === "-" || txt === "*" || txt === "+") return { type: "bullet" };
    if (/^\d+\.$/.test(txt)) { const k = parseInt(txt, 10); return { type: "number", start: k > 1 ? k : undefined }; }
    if (txt === "[]" || txt === "[ ]") return { type: "todo", checked: false };
    if (txt === "[x]") return { type: "todo", checked: true };
    if (txt === ">" || txt === "\"") return { type: "quote" };
    if (txt === "!") return { type: "callout" };
    return null;
  }

  /* ----- qo'shish / o'chirish / almashtirish ----- */
  function insertAfter(row, b) {
    if (rows().length >= BK_MAX) { toast(`Ko'pi bilan ${BK_MAX} ta blok bo'lishi mumkin.`, "bad"); return row; }
    const nr = makeRow(b);
    if (row) row.after(nr); else list.append(nr);
    renumber(); return nr;
  }
  function removeRow(row, focusNeighbour) {
    const nb = row.previousElementSibling || row.nextElementSibling;
    row.remove(); ensureOne(); renumber();
    if (focusNeighbour && nb && nb.isConnected) focusRow(nb, true);
  }
  function ensureOne() { if (!list.children.length) list.append(makeRow({ type: "paragraph", text: "" })); }
  function convert(row, type, checked, start) {
    const old = row._b; let html = "";
    const x = textEl(row);
    if (x) html = x.innerHTML;
    if (type === "divider" || type === "code" || type === "link") {
      const nr = makeRow({ type, text: type === "code" ? textOfHtml(html) : type === "link" ? textOfHtml(html) : "", url: "" });
      row.replaceWith(nr);
      if (type === "divider") { const after = insertAfter(nr, { type: "paragraph", text: "" }); focusRow(after); } else focusRow(nr);
      renumber(); return nr;
    }
    const nb = { type, text: html, checked: !!checked, body: old.body || "", start: type === "number" ? start : undefined };
    const nr = makeRow(nb);
    row.replaceWith(nr); renumber();
    const t = textEl(nr); if (t) place(t, true);
    return nr;
  }
  const textOfHtml = (html) => { const d = document.createElement("div"); d.innerHTML = html; return d.textContent; };
  function askStart(row) {
    const v = window.prompt("Ro'yxat qaysi raqamdan davom etsin? (masalan, 83). Bo'sh qoldirsangiz — oldingi element ortidan davom etadi.", row._n || 1);
    if (v === null) return;
    const k = parseInt(v, 10);
    row._b.start = Number.isFinite(k) && k > 0 && k < 100000 ? k : undefined;
    renumber();
  }
  function renumber() {
    let n = 0;
    for (const r of rows()) {
      if (r._b.type === "number") { n = r._b.start ? r._b.start : n + 1; r._n = n; const s = r.querySelector(".bk-num"); if (s) s.textContent = n + "."; } else n = 0;
    }
    el.classList.toggle("bk-empty", rows().length === 1 && isRowEmpty(rows()[0]));
  }
  function isRowEmpty(r) {
    if (!isTextRow(r)) return false;
    const x = textEl(r); return !x.textContent && r._b.type === "paragraph";
  }

  /* ----- slash menyu ----- */
  function slashCheck(x) {
    const s = getSelection(); if (!s.rangeCount || !s.isCollapsed) return closeMenu();
    const r = s.getRangeAt(0); const pre = document.createRange(); pre.selectNodeContents(x); pre.setEnd(r.endContainer, r.endOffset);
    const m = /(^|\s)\/([^\s/]{0,20})$/.exec(pre.toString());
    if (!m) return closeMenu();
    openMenu(x, m[2]);
  }
  function removeSlashText(x) {
    const s = getSelection(); if (!s.rangeCount) return;
    const r = s.getRangeAt(0); const pre = document.createRange(); pre.selectNodeContents(x); pre.setEnd(r.endContainer, r.endOffset);
    const m = /\/[^\s/]{0,20}$/.exec(pre.toString()); if (!m) return;
    let n = m[0].length; const rng = r.cloneRange();
    // diapazonni orqaga n belgi surish
    let node = r.endContainer, off = r.endOffset;
    while (n > 0 && node) {
      if (node.nodeType === 3) { const take = Math.min(off, n); off -= take; n -= take; if (n > 0) { node = prevText(node, x); off = node ? node.length : 0; } } else break;
    }
    if (node) { rng.setStart(node, off); rng.deleteContents(); s.removeAllRanges(); s.addRange(rng); }
  }
  function prevText(node, root) {
    const w = document.createTreeWalker(root, NodeFilter.SHOW_TEXT); let last = null;
    while (w.nextNode()) { if (w.currentNode === node) return last; last = w.currentNode; }
    return null;
  }
  function closeMenu() { if (menu) { menu.el.remove(); menu = null; } }
  function openMenu(anchor, query) {
    const row = rowOf(anchor); if (!row) return;
    const q = (query || "").toLowerCase();
    const items = BK_TYPES.filter((t) => !q || (t.label + " " + t.keys).toLowerCase().includes(q));
    if (!items.length) return closeMenu();
    let idx = 0;
    const box = menu ? menu.el : h("div", { class: "bk-menu", role: "listbox", "aria-label": "Blok turlari" });
    box.replaceChildren();
    const draw = () => [...box.children].forEach((c, i) => c.classList.toggle("on", i === idx));
    items.forEach((t, i) => box.append(h("button", { class: "bk-mi", type: "button", role: "option", onmousedown: (e) => e.preventDefault(), onclick: () => { idx = i; choose(); } },
      h("span", { class: "bk-mi-ic", text: t.icon }), h("span", { class: "bk-mi-tx" }, h("b", { text: t.label }), h("small", { text: t.hint })))));
    const choose = () => applyChoice(row, anchor, items[idx]);
    menu = { el: box, move: (d) => { idx = (idx + d + items.length) % items.length; draw(); const on = box.children[idx]; if (on && on.scrollIntoView) on.scrollIntoView({ block: "nearest" }); }, choose };
    draw();
    if (!box.isConnected) document.body.append(box);
    positionAt(box, anchor);
  }
  function applyChoice(row, anchor, item) {
    if (anchor && anchor.classList && anchor.classList.contains("bk-text")) removeSlashText(anchor);
    closeMenu();
    if (item.media) { pickFile(item.type, (files) => addFiles(files, row, item.type)); return; }
    convert(row, item.type);
  }
  function positionAt(box, anchor) {
    const s = getSelection(); let rect = null;
    if (s.rangeCount) rect = s.getRangeAt(0).getBoundingClientRect();
    if (!rect || (!rect.width && !rect.height && !rect.top)) rect = anchor.getBoundingClientRect();
    const vh = window.innerHeight, vw = window.innerWidth, bh = Math.min(box.offsetHeight || 320, 320);
    let top = rect.bottom + 6; if (top + bh > vh - 8) top = Math.max(8, rect.top - bh - 6);
    box.style.top = top + "px"; box.style.left = Math.max(8, Math.min(rect.left, vw - (box.offsetWidth || 260) - 8)) + "px";
  }

  /* ----- blok menyusi (grip) ----- */
  function openBlockMenu(row, grip) {
    closeMenu();
    const items = [];
    items.push({ label: "🗑 O'chirish", danger: true, run: () => removeRow(row, true) });
    if (row._b.type === "number") items.push({ label: "# Raqamdan boshlash…", run: () => askStart(row) });
    items.push({ label: "⧉ Nusxa", run: () => { const c = serialize(row); insertAfter(row, c); } });
    items.push({ label: "↑ Yuqoriga", run: () => { const p = row.previousElementSibling; if (p) { p.before(row); renumber(); } } });
    items.push({ label: "↓ Pastga", run: () => { const n = row.nextElementSibling; if (n) { n.after(row); renumber(); } } });
    const turn = BK_TYPES.filter((t) => !t.media && t.type !== "divider" && t.type !== "code" && t.type !== "link");
    if (isTextRow(row)) for (const t of turn) if (t.type !== row._b.type) items.push({ label: "→ " + t.label, run: () => convert(row, t.type) });
    const box = h("div", { class: "bk-menu bk-bmenu", role: "menu" });
    const close = () => { box.remove(); document.removeEventListener("mousedown", away, true); document.removeEventListener("keydown", esc, true); };
    const away = (e) => { if (!box.contains(e.target) && e.target !== grip) close(); };
    const esc = (e) => { if (e.key === "Escape") { e.stopPropagation(); close(); grip.focus(); } };
    for (const it of items) box.append(h("button", { class: "bk-mi" + (it.danger ? " danger" : ""), type: "button", role: "menuitem", text: it.label, onclick: () => { close(); it.run(); } }));
    document.body.append(box);
    const rc = grip.getBoundingClientRect();
    box.style.top = Math.min(rc.bottom + 4, window.innerHeight - box.offsetHeight - 8) + "px";
    box.style.left = Math.max(8, Math.min(rc.left, window.innerWidth - box.offsetWidth - 8)) + "px";
    document.addEventListener("mousedown", away, true); document.addEventListener("keydown", esc, true);
    const f = box.querySelector("button"); if (f) f.focus();
  }

  /* ----- fayllar ----- */
  function pickFile(type, cb) {
    const inp = h("input", { type: "file", accept: BK_ACCEPT[type], multiple: true, hidden: true });
    inp.addEventListener("change", () => { const fs = [...inp.files]; inp.remove(); if (fs.length) cb(fs); });
    el.append(inp); inp.click();
  }
  function typeOfFile(f) {
    const t = (f.type || "").toLowerCase(), n = (f.name || "").toLowerCase();
    if (t.startsWith("image/") || /\.(png|jpe?g|gif|webp)$/.test(n)) return "image";
    if (t.startsWith("video/") || /\.(mp4|webm)$/.test(n)) return "video";
    if (t === "application/pdf" || n.endsWith(".pdf")) return "file";
    return null;
  }
  async function addFiles(files, afterRow, forceType) {
    let anchor = afterRow;
    // bo'sh matn blokiga tushsa, o'sha blok o'rnini egallaydi
    const replaceFirst = afterRow && isTextRow(afterRow) && afterRow._b.type === "paragraph" && !textEl(afterRow).textContent;
    for (const f of files) {
      const type = forceType && typeOfFile(f) === forceType ? forceType : typeOfFile(f);
      if (!type) { toast(`«${f.name || "fayl"}» turi qo'llab-quvvatlanmaydi (JPG, PNG, WebP, GIF, MP4, WebM, PDF).`, "bad"); continue; }
      const nr = makeRow({ type, media_id: null, caption: "" });
      if (anchor) anchor.after(nr); else list.append(nr);
      if (replaceFirst && anchor === afterRow) { afterRow.remove(); }
      anchor = nr; renumber();
      nr.classList.add("uploading");
      try {
        const m = await uploadMedia(f);
        nr._b.media_id = m.id; nr._b.media = m; nr.classList.remove("uploading"); nr._show();
      } catch (e) { nr.remove(); ensureOne(); fail(e); }
    }
    if (anchor && anchor.isConnected && !anchor.nextElementSibling) { const t = insertAfter(anchor, { type: "paragraph", text: "" }); void t; }
  }
  const hasFiles = (dt) => dt && [...(dt.types || [])].includes("Files");

  function onPaste(e, row, x) {
    const cd = e.clipboardData; if (!cd) return;
    if (cd.files && cd.files.length) { e.preventDefault(); addFiles([...cd.files], row); return; }
    const text = cd.getData("text/plain");
    e.preventDefault();
    if (!text) return;
    let lines = text.replace(/\r/g, "").split("\n");
    while (lines.length && !lines[0].trim()) lines.shift();
    while (lines.length && !lines[lines.length - 1].trim()) lines.pop();
    if (lines.length <= 1 || row._b.type === "toggle" && x.classList.contains("bk-tbody")) { document.execCommand("insertText", false, lines.length === 1 ? lines[0] : text); return; }
    // ko'p qator: birinchisi joriy blokka, qolganlari yangi bloklar (markdown belgilari va raqamli ro'yxat boshlang'ich raqami tanib olinadi)
    const parsed = lines.filter((l) => l.trim()).map(parseLine);
    const startFor = (prev, p) => (p.type !== "number" ? undefined : prev && prev._b.type === "number" && prev._n + 1 === p.num ? undefined : p.num > 1 ? p.num : undefined);
    document.execCommand("insertText", false, parsed[0].plain);
    let cur = row;
    if (parsed[0].type !== "paragraph" && !x.textContent.replace(parsed[0].plain, "")) cur = convertKeep(row, parsed[0], startFor(row.previousElementSibling, parsed[0]));
    for (const p of parsed.slice(1)) cur = insertAfter(cur, { type: p.type, text: esc(p.plain), checked: p.checked, start: startFor(cur, p) });
    focusRow(cur, true);
  }
  const esc = (s) => s.replace(/[&<>]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;" })[c]);
  function convertKeep(row, p, start) { const x = textEl(row); const html = x.innerHTML; const nr = makeRow({ type: p.type, text: html, checked: p.checked, start }); row.replaceWith(nr); renumber(); return nr; }
  function parseLine(l) {
    let m;
    if ((m = /^(#{1,3})\s+(.*)$/.exec(l))) return { type: "h" + m[1].length, plain: m[2] };
    if ((m = /^\s*[-*+]\s+\[( |x)\]\s+(.*)$/i.exec(l))) return { type: "todo", plain: m[2], checked: m[1].toLowerCase() === "x" };
    if ((m = /^\s*[-*+•]\s+(.*)$/.exec(l))) return { type: "bullet", plain: m[1] };
    if ((m = /^\s*(\d+)[.)]\s+(.*)$/.exec(l))) return { type: "number", plain: m[2], num: parseInt(m[1], 10) };
    if ((m = /^>\s?(.*)$/.exec(l))) return { type: "quote", plain: m[1] };
    return { type: "paragraph", plain: l };
  }

  /* ----- sudrab tartiblash ----- */
  function clearDrop() { rows().forEach((r) => r.classList.remove("drop-before", "drop-after")); }
  list.addEventListener("dragover", (e) => {
    if (hasFiles(e.dataTransfer)) { e.preventDefault(); list.classList.add("filedrop"); return; }
    if (!dragRow) return;
    e.preventDefault(); clearDrop();
    const t = rows().find((r) => { const b = r.getBoundingClientRect(); return e.clientY >= b.top && e.clientY <= b.bottom; });
    if (t && t !== dragRow) { const b = t.getBoundingClientRect(); t.classList.add(e.clientY < b.top + b.height / 2 ? "drop-before" : "drop-after"); }
  });
  list.addEventListener("dragleave", (e) => { if (!list.contains(e.relatedTarget)) { list.classList.remove("filedrop"); clearDrop(); } });
  list.addEventListener("drop", (e) => {
    list.classList.remove("filedrop");
    if (hasFiles(e.dataTransfer)) { e.preventDefault(); const t = rows().find((r) => { const b = r.getBoundingClientRect(); return e.clientY >= b.top && e.clientY <= b.bottom; }) || rows()[rows().length - 1]; addFiles([...e.dataTransfer.files], t); return; }
    if (!dragRow) return;
    e.preventDefault();
    const before = rows().find((r) => r.classList.contains("drop-before")), after = rows().find((r) => r.classList.contains("drop-after"));
    clearDrop();
    if (before) before.before(dragRow); else if (after) after.after(dragRow);
    renumber();
  });

  /* ----- suzuvchi format paneli ----- */
  function buildToolbar() {
    const exec = (cmd, val) => { document.execCommand("styleWithCSS", false, false); document.execCommand(cmd, false, val); const x = caretEl(); if (x && x.classList.contains("bk-text")) { rtNormalize(x); } showTb(); };
    const mk = (cls, label, title, fn) => h("button", { class: "rt-btn " + cls, type: "button", title, "aria-label": title, text: label, onmousedown: (e) => e.preventDefault(), onclick: fn });
    const el2 = h("div", { class: "bk-tb", role: "toolbar", "aria-label": "Matn formati", hidden: true },
      mk("b", "B", "Qalin (Ctrl+B)", () => exec("bold")), mk("i", "I", "Kursiv (Ctrl+I)", () => exec("italic")), mk("u", "U", "Tagiga chizish (Ctrl+U)", () => exec("underline")),
      h("span", { class: "rt-group" }, RT_COLORS.map(([name, cls, hx]) => h("button", { class: "rt-swatch", type: "button", "data-c": cls, title: name, "aria-label": "Rang: " + name, onmousedown: (e) => e.preventDefault(), onclick: () => exec("foreColor", hx) }))),
      h("span", { class: "rt-group" }, RT_SIZES.map(([name, cls, sz]) => mk("sz", cls === "sm" ? "a" : cls === "" ? "A" : cls === "lg" ? "A+" : "A++", "O'lcham: " + name, () => exec("fontSize", String(sz))))),
      mk("", "⌫", "Formatni tozalash", () => exec("removeFormat")));
    document.body.append(el2); return el2;
  }
  function showTb() {
    const s = getSelection();
    const x = s && s.rangeCount && !s.isCollapsed ? caretEl() : null;
    if (!x || !x.classList.contains("bk-text") || !el.contains(x)) { if (tb) tb.hidden = true; return; }
    if (!tb) tb = buildToolbar();
    const r = s.getRangeAt(0).getBoundingClientRect(); if (!r.width && !r.height) { tb.hidden = true; return; }
    tb.hidden = false;
    const w = tb.offsetWidth, hgt = tb.offsetHeight;
    let top = r.top - hgt - 8; if (top < 8) top = r.bottom + 8;
    tb.style.top = top + "px"; tb.style.left = Math.max(8, Math.min(r.left + r.width / 2 - w / 2, window.innerWidth - w - 8)) + "px";
  }
  const onSel = () => { if (!el.isConnected) { document.removeEventListener("selectionchange", onSel); if (tb) tb.remove(); closeMenu(); return; } showTb(); };
  document.addEventListener("selectionchange", onSel);
  document.addEventListener("mousedown", (e) => { if (menu && !menu.el.contains(e.target)) closeMenu(); });

  /* ----- yig'ish ----- */
  function serialize(row) {
    const b = row._b, t = b.type;
    if (BK_TEXT.has(t)) {
      const x = textEl(row); rtNormalize(x);
      const o = { type: t, text: x.innerHTML };
      if (t === "todo") o.checked = !!b.checked;
      if (t === "number" && b.start) o.start = b.start;
      if (t === "toggle") { const tx = row.querySelector(".bk-tbody"); rtNormalize(tx); o.body = tx.innerHTML; }
      return o;
    }
    if (t === "divider") return { type: t };
    if (t === "code" || t === "link") return row._get();
    return { type: t, media_id: b.media_id, media: b.media, caption: row._cap ? row._cap.textContent.trim() : "" };
  }
  const isBlank = (b) => (BK_TEXT.has(b.type) && b.type === "paragraph" && !textOfHtml(b.text).trim());
  function value() {
    const out = rows().filter((r) => !r.classList.contains("uploading")).map(serialize).filter((b) => (b.type !== "image" && b.type !== "video" && b.type !== "file" || b.media_id) && (b.type !== "link" || b.url));
    while (out.length && isBlank(out[out.length - 1])) out.pop();
    return out.map(({ media, ...rest }) => rest);
  }
  const isEmpty = () => value().length === 0;
  const busy = () => rows().some((r) => r.classList.contains("uploading"));

  /* ----- pastki tezkor panel (telefon uchun qulay) ----- */
  const quick = h("div", { class: "bk-quick", role: "toolbar", "aria-label": "Blok qo'shish" });
  const addEnd = (b) => { const last = rows()[rows().length - 1]; const base = last && isRowEmpty(last) ? last : null; if (base && b.type !== "image") { return convert(base, b.type); } const nr = insertAfter(last, b); focusRow(nr); return nr; };
  const qbtn = (label, title, fn) => h("button", { class: "btn ghost sm", type: "button", title, text: label, onclick: fn });
  quick.append(
    qbtn("+ Matn", "Matn bloki", () => { const nr = insertAfter(rows()[rows().length - 1], { type: "paragraph", text: "" }); focusRow(nr); }),
    qbtn("H", "Sarlavha", () => addEnd({ type: "h2", text: "" })),
    qbtn("• Ro'yxat", "Ro'yxat", () => addEnd({ type: "bullet", text: "" })),
    qbtn("☐ Vazifa", "Vazifa", () => addEnd({ type: "todo", text: "" })),
    qbtn("💡 Izoh", "Izoh qutisi", () => addEnd({ type: "callout", text: "" })),
    qbtn("🖼 Rasm", "Rasm yoki GIF", () => pickFile("image", (f) => addFiles(f, rows()[rows().length - 1], "image"))),
    qbtn("🎬 Video", "Video", () => pickFile("video", (f) => addFiles(f, rows()[rows().length - 1], "video"))),
    qbtn("📄 PDF", "PDF fayl", () => pickFile("file", (f) => addFiles(f, rows()[rows().length - 1], "file"))));
  const tail = h("div", { class: "bk-tail", "aria-hidden": "true", onclick: () => { const last = rows()[rows().length - 1]; if (last && isRowEmpty(last)) focusRow(last); else focusRow(insertAfter(last, { type: "paragraph", text: "" })); } });

  (initial && initial.length ? initial : [{ type: "paragraph", text: "" }]).forEach((b) => list.append(makeRow(b)));
  renumber();
  el.append(quick, list, tail, h("small", { class: "muted bk-help", text: "«/» — blok turlari · Enter — yangi blok · matnni belgilab formatlash · ⋮⋮ — menyu va sudrab ko'chirish · rasm/videoni Ctrl+V yoki sudrab tashlang" }));
  return { el, value, isEmpty, busy, focus: () => focusRow(rows()[0], false) };
}
