"use strict";
/* Boy matn muharriri (Word'ga o'xshash): qalin, kursiv, tagiga chizish, rang, o'lcham, H1/H2, ro'yxat.
   Rang va o'lcham tayyor CSS sinflari (rt-c-*, rt-s-*) bilan saqlanadi: qat'iy CSP inline-style'ni bloklaydi. Server matnni yana tozalaydi. */
const RT_MARK = "<!--rt-->";
const RT_COLORS = [["Qora", "", "#18212d"], ["Qizil", "red", "#c62828"], ["To'q sariq", "orange", "#e65100"], ["Yashil", "green", "#2e7d32"], ["Ko'k", "blue", "#1565c0"], ["Binafsha", "purple", "#6a1b9a"], ["Kulrang", "gray", "#6b7280"]];
const RT_SIZES = [["Kichik", "sm", 2], ["Oddiy", "", 3], ["Katta", "lg", 5], ["Juda katta", "xl", 6]];

const hex2rgb = (x) => { const m = /^#?([0-9a-f]{6})$/i.exec(x); if (!m) return null; const n = parseInt(m[1], 16); return [n >> 16, (n >> 8) & 255, n & 255]; };
function rgbOf(v) {
  if (!v) return null;
  const m = /rgba?\((\d+),\s*(\d+),\s*(\d+)/.exec(v);
  return m ? [+m[1], +m[2], +m[3]] : hex2rgb(v);
}
function nearestColor(v) {
  const c = rgbOf(v); if (!c) return "";
  let best = "", d0 = 1e9;
  for (const [, cls, hx] of RT_COLORS) { const p = hex2rgb(hx), d = (p[0] - c[0]) ** 2 + (p[1] - c[1]) ** 2 + (p[2] - c[2]) ** 2; if (d < d0) { d0 = d; best = cls; } }
  return best;
}

/* brauzer hosil qilgan <font>/style belgilarini ruxsat etilgan sinflarga aylantiradi */
function rtNormalize(root) {
  const doc = root.ownerDocument;
  root.querySelectorAll("font, span").forEach((el) => {
    const cls = [];
    const color = el.tagName === "FONT" ? el.getAttribute("color") : el.style.color;
    const size = el.tagName === "FONT" ? el.getAttribute("size") : null;
    const c = nearestColor(color); if (c) cls.push("rt-c-" + c);
    const s = size ? (RT_SIZES.find((x) => String(x[2]) === size) || [])[1] : ""; if (s) cls.push("rt-s-" + s);
    if (!cls.length && el.tagName === "SPAN") for (const k of el.classList) if (/^rt-[cs]-/.test(k)) cls.push(k);
    const span = doc.createElement("span");
    if (cls.length) span.className = cls.join(" ");
    while (el.firstChild) span.appendChild(el.firstChild);
    el.replaceWith(cls.length ? span : (() => { const f = doc.createDocumentFragment(); while (span.firstChild) f.appendChild(span.firstChild); return f; })());
  });
  root.querySelectorAll("*").forEach((el) => { if (el.hasAttribute("style")) el.removeAttribute("style"); });
}

function richEditor(initial, isHtml, { minHeight = 220 } = {}) {
  const ed = h("div", { class: "rt rt-editor", contenteditable: "true", role: "textbox", "aria-multiline": "true", "aria-label": "Matn muharriri", spellcheck: "true" });
  ed.style.minHeight = minHeight + "px";
  if (isHtml) ed.innerHTML = initial || "";
  else (initial || "").split("\n").forEach((line) => ed.append(h("p", null, line || h("br"))));
  if (!ed.firstChild) ed.append(h("p", null, h("br")));
  const exec = (cmd, val) => { ed.focus(); document.execCommand("styleWithCSS", false, false); document.execCommand(cmd, false, val); };
  const btn = (label, title, fn, cls = "") => h("button", { class: "rt-btn " + cls, type: "button", title, "aria-label": title, text: label, onmousedown: (e) => e.preventDefault(), onclick: fn });
  const colors = h("span", { class: "rt-group", role: "group", "aria-label": "Matn rangi" }, RT_COLORS.map(([name, cls, hx]) => {
    const b = h("button", { class: "rt-swatch", type: "button", title: name, "aria-label": "Rang: " + name, onmousedown: (e) => e.preventDefault(), onclick: () => exec("foreColor", hx) });
    b.dataset.c = cls || "base";
    return b;
  }));
  const size = h("select", { class: "rt-select", "aria-label": "Matn o'lchami", onchange: () => { exec("fontSize", size.value); size.value = ""; } },
    h("option", { value: "", text: "O'lcham" }), RT_SIZES.map(([n, , v]) => h("option", { value: v, text: n })));
  const block = h("select", { class: "rt-select", "aria-label": "Sarlavha", onchange: () => { exec("formatBlock", block.value); block.value = ""; } },
    h("option", { value: "", text: "Uslub" }), h("option", { value: "<p>", text: "Oddiy matn" }), h("option", { value: "<h1>", text: "Sarlavha 1" }), h("option", { value: "<h2>", text: "Sarlavha 2" }), h("option", { value: "<h3>", text: "Sarlavha 3" }));
  const bar = h("div", { class: "rt-bar", role: "toolbar", "aria-label": "Formatlash" },
    block, size,
    btn("B", "Qalin (Ctrl+B)", () => exec("bold"), "b"), btn("I", "Kursiv (Ctrl+I)", () => exec("italic"), "i"), btn("U", "Tagiga chizilgan (Ctrl+U)", () => exec("underline"), "u"),
    colors,
    btn("• Ro'yxat", "Markerli ro'yxat", () => exec("insertUnorderedList")), btn("1. Ro'yxat", "Raqamli ro'yxat", () => exec("insertOrderedList")),
    btn("✕ Format", "Formatni tozalash", () => { exec("removeFormat"); exec("formatBlock", "<p>"); }));
  // matn qo'yilganda faqat oddiy matn qabul qilinadi (begona format/skript kirmasin); fayllarni media tanlagich oladi
  ed.addEventListener("paste", (e) => {
    const cd = e.clipboardData; if (!cd) return;
    if ([...cd.files].length) return;   // rasm/fayl: mediaPicker hujjat darajasida tutadi
    e.preventDefault();
    document.execCommand("insertText", false, cd.getData("text/plain"));
  });
  const el = h("div", { class: "rt-wrap" }, bar, ed);
  const value = () => {
    const c = ed.cloneNode(true);
    rtNormalize(c);
    c.querySelectorAll("div").forEach((d) => { const p = document.createElement("p"); while (d.firstChild) p.appendChild(d.firstChild); d.replaceWith(p); });
    return RT_MARK + c.innerHTML;
  };
  const text = () => ed.textContent.trim();
  return { el, value, text };
}

/* o'qish uchun: server tozalagan HTML yoki oddiy matn */
function richView(body, format) {
  if (!body) return null;
  if (format === "html") { const d = h("div", { class: "rt" }); d.innerHTML = body; return d; }
  return h("div", { class: "pre", text: body });
}
