"use strict";
/* Umumiy yadro: DOM yordamchilari (XSS-xavfsiz: faqat textContent), API, router, toast, modal, formatlash. */

const state = { user: null, csrf: null, unread: 0 };
const trunc = (s, n = 90) => (s && s.length > n ? s.slice(0, n - 1) + "…" : s || "");

/* Yengil rejim va sifat darajasi: js/quality.js (html.q-low/q-mid/q-high, q-low = lite) */

/* Kam o'zgaradigan GET javoblar 30 soniya xotirada saqlanadi; har qanday yozuv (POST/PUT/DELETE) keshni tozalaydi */
const GET_CACHE = new Map();
const CACHEABLE = ["/content/categories", "/student/categories", "/exam/profiles", "/student/tickets", "/student/signs"];
const CACHE_TTL = 30000;

/* ---------- DOM ---------- */
/* DOM append/prepend: null/undefined/false endi "null" matni bo'lib chiqmaydi, massivlar yoyiladi; matndagi emoji'lar ikonkaga aylanadi */
const _flatNodes = (nodes) => nodes.flat(Infinity).filter((n) => n != null && n !== false).flatMap((n) => (typeof n === "string" || typeof n === "number" ? richText(n) : [n])).flat();
for (const m of ["append", "prepend"]) {
  const native = Element.prototype[m];
  Element.prototype[m] = function (...nodes) { return native.apply(this, _flatNodes(nodes)); };
}
const PLAIN_ATTRS = new Set(["title", "aria-label", "placeholder", "alt", "label"]);
function h(tag, attrs, ...kids) {
  const e = document.createElement(tag);
  let value, text;
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v == null || v === false) continue;
    if (k === "class") e.className = v;
    else if (k === "text") text = v;
    else if (k === "style") e.style.cssText = v;   // setAttribute("style") qat'iy CSP (style-src 'self') ostida bloklanadi, CSSOM esa ruxsat etiladi
    else if (k === "value") value = v;
    else if ((k === "href" || k === "src") && /^[\s\u0000-\u001f]*(javascript|vbscript|data):/i.test(String(v)) && !(k === "src" && /^data:image\/(png|jpe?g|gif|webp);/i.test(String(v)))) continue;   // XSS: xavfli sxemali havola/manba hech qachon qo'yilmaydi
    else if (k.startsWith("on") && typeof v === "function") e.addEventListener(k.slice(2), v);
    else if (["checked", "disabled", "selected", "hidden", "required", "multiple"].includes(k)) e[k] = true;
    else e.setAttribute(k, v === true ? "" : PLAIN_ATTRS.has(k) ? plainText(v) : String(v));
  }
  if (text != null) {
    if (tag === "option" || tag === "title") e.textContent = plainText(text);
    else {
      const btn = (tag === "button" || tag === "a") && /\bbtn\b/.test(e.className) && !/\bno-ic\b/.test(e.className);
      const ic = btn ? labelIcon(text) : null;
      if (ic) e.append(icon(ic), h("span", { class: "lbl-t" }, String(text).replace(/^[+＋−]\s*/, "")));
      else e.append(richText(text));
    }
  }
  for (const c of kids.flat(Infinity)) {
    if (c == null || c === false) continue;
    if (c.nodeType) e.append(c); else e.append(c);
  }
  if (value !== undefined) e.value = value;   // select uchun: option'lar qo'shilgandan keyin
  return e;
}
const $ = (s, r = document) => r.querySelector(s);
const clear = (n) => { n.replaceChildren(); return n; };

/* ---------- API ---------- */
class ApiError extends Error {
  constructor(status, code, message) { super(message); this.status = status; this.code = code; }
}

/* Bir brauzerning boshqa oynasida qayta kirilsa, cookie yangi sessiyaga o'tadi, bu oynadagi CSRF token esa eskirib qoladi.
   Token serverdan qayta olinadi (xuddi shu foydalanuvchi bo'lsa): "ok" | "other" (boshqa akkaunt) | "lost" (sessiya yo'q) | "error". */
let _resync = null;
function resyncSession() {
  if (!_resync) {
    _resync = (async () => {
      try {
        const res = await fetch("/api/v1/auth/me", { credentials: "same-origin", headers: { Accept: "application/json" } });
        if (!res.ok) return "lost";
        const me = await res.json();
        if (!state.user || me.user.id !== state.user.id) return "other";
        state.csrf = me.csrf_token;
        return "ok";
      } catch (_) { return "error"; }
    })().finally(() => { setTimeout(() => { _resync = null; }, 0); });
  }
  return _resync;
}
async function csrfRecovery(outcome) {   // "ok" bo'lmasa: foydalanuvchiga tushunarli yo'l
  if (outcome === "other") { toast("Boshqa oynada boshqa akkaunt bilan kirilgan. Sahifa yangilanmoqda…", "bad"); setTimeout(() => location.reload(), 1200); }
  else if (outcome === "lost") window.dispatchEvent(new CustomEvent("session-lost", { detail: { code: "expired", message: "Sessiya tugadi. Qayta kiring." } }));
}

async function api(method, path, body, opts = {}) {
  const cacheKey = method === "GET" && CACHEABLE.some((p) => path === p || path.startsWith(p + "?")) ? path : null;
  if (cacheKey) { const hit = GET_CACHE.get(cacheKey); if (hit && Date.now() - hit.t < CACHE_TTL) return hit.v; }
  else if (method !== "GET") GET_CACHE.clear();
  const headers = { Accept: "application/json" };
  if (body !== undefined) headers["Content-Type"] = "application/json";
  if (state.csrf && method !== "GET") headers["X-CSRF-Token"] = state.csrf;
  let res;
  try {
    res = await fetch("/api/v1" + path, {
      method, headers, credentials: "same-origin", body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch (_) {
    throw new ApiError(0, "network", "Server bilan aloqa yo'q. Internetni tekshirib, qayta urinib ko'ring.");
  }
  const isJson = (res.headers.get("content-type") || "").includes("json");
  const data = isJson ? await res.json().catch(() => ({})) : null;
  if (!res.ok) {
    const err = new ApiError(res.status, (data && data.error && data.error.code) || "error",
      (data && data.error && data.error.message) || "Xatolik yuz berdi.");
    if (res.status === 403 && err.code === "csrf_failed" && !opts._retried) {   // eskirgan token: yangilab, bir marta qayta urinamiz
      const out = await resyncSession();
      if (out === "ok") return api(method, path, body, { ...opts, _retried: true });
      csrfRecovery(out);
    }
    if (res.status === 401 && !opts.quiet401) window.dispatchEvent(new CustomEvent("session-lost", { detail: { code: err.code, message: err.message } }));
    throw err;
  }
  if (cacheKey) GET_CACHE.set(cacheKey, { t: Date.now(), v: data });
  return data;
}
/* ---------- media: yuklash, ko'rsatish, tanlagich ---------- */
/* Profil rasmi / bosh harflar bilan avatar */
function initials(name) {
  const p = String(name || "?").trim().split(/\s+/).filter(Boolean);
  return ((p[0] || "?")[0] + (p[1] ? p[1][0] : "")).toUpperCase();
}
function avatarEl(url, name, size = "md", pres) {
  const box = h("span", { class: `ava ava-${size}`, "aria-hidden": "true" });
  if (url) {
    const img = h("img", { src: url, alt: "", loading: "lazy" });
    img.addEventListener("error", () => { img.remove(); box.textContent = initials(name); });
    box.append(img);
  } else box.textContent = initials(name);
  if (pres && pres.online && !pres.presence_hidden) return h("span", { class: "ava-wrap" }, box, h("i", { class: "pdot", title: "Onlayn" }));
  return box;
}
async function _postFile(url, file, fallback) {
  for (let attempt = 0; ; attempt++) {
    let res;
    try {
      res = await fetch(url, { method: "POST", credentials: "same-origin", body: file,
        headers: { "X-CSRF-Token": state.csrf || "", "Content-Type": "application/octet-stream" } });
    } catch (_) { throw new ApiError(0, "network", "Server bilan aloqa yo'q."); }
    const data = await res.json().catch(() => ({}));
    if (res.ok) return data;
    const code = (data.error && data.error.code) || "error";
    if (res.status === 403 && code === "csrf_failed" && attempt === 0) {
      const out = await resyncSession();
      if (out === "ok") continue;
      csrfRecovery(out);
    }
    throw new ApiError(res.status, code, (data.error && data.error.message) || fallback);
  }
}
const uploadAvatar = (file) => _postFile("/api/v1/profile/avatar?" + new URLSearchParams({ filename: file.name }), file, "Rasm yuklanmadi.");
function uploadMedia(file, meta = {}) {
  const q = new URLSearchParams({ filename: file.name });
  for (const k of ["alt", "source", "license"]) if (meta[k]) q.set(k, meta[k]);
  return _postFile("/api/v1/media?" + q, file, "Fayl yuklanmadi.");
}

/* m: {kind,url,alt,filename}. Faqat DOM API: matn textContent orqali, manzil esa serverning o'z yo'li. */
function mediaView(m, opts = {}) {
  if (!m || !m.url) return null;
  const cls = "media " + (opts.small ? "small" : "");
  if (m.kind === "video") return h("video", { class: cls, src: m.url, controls: true, preload: "metadata", playsinline: true, "aria-label": m.alt || m.filename || "Video" });
  if (m.kind === "pdf") return h("a", { class: "btn ghost sm", href: m.url, target: "_blank", rel: "noopener", text: "📄 " + (m.filename || "PDF") });
  const img = h("img", { class: cls + " zoomable", src: m.url, alt: m.alt || "", loading: "lazy", tabindex: "0", title: "Kattalashtirish" });
  const open = () => zoomImage(m.url, m.alt);
  img.addEventListener("click", open);
  img.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); open(); } });
  return img;
}
/* D-12: rasmni to'liq ekranda ochish (belgi/chizma tafsilotlari uchun); bosish yoki Esc bilan yopiladi */
function zoomImage(url, alt) {
  const back = h("div", { class: "zoom-back", role: "dialog", "aria-modal": "true", "aria-label": "Rasm" }, h("img", { src: url, alt: alt || "" }),
    h("button", { class: "btn", type: "button", text: "Yopish ✕" }));
  const close = () => { back.remove(); document.removeEventListener("keydown", onKey); };
  const onKey = (e) => { if (e.key === "Escape") close(); };
  back.addEventListener("click", close); document.addEventListener("keydown", onKey);
  document.body.append(back);
  back.querySelector("button").focus();
}
const mediaGallery = (list) => (list && list.length ? h("div", { class: "gallery" }, list.map((m) => mediaView(m))) : null);

/* Fayl tanlagich: darhol yuklaydi, id'lar ro'yxatini qaytaradi. kinds: ruxsat etilgan turlar. */
let activePicker = null;   // hujjat darajasidagi paste/drop shu tanlagichga boradi (oxirgi ochilgan)
function pickedFiles(dt) { return dt ? [...(dt.files || [])] : []; }
document.addEventListener("paste", (e) => {
  const p = activePicker; if (!p || !p.el.isConnected) return;
  const files = pickedFiles(e.clipboardData); if (!files.length) return;
  e.preventDefault(); p.addFiles(files);
});
document.addEventListener("dragover", (e) => { const p = activePicker; if (p && p.el.isConnected && [...(e.dataTransfer ? e.dataTransfer.types : [])].includes("Files")) { e.preventDefault(); p.el.classList.add("drop"); } });
document.addEventListener("dragleave", (e) => { if (!e.relatedTarget && activePicker) activePicker.el.classList.remove("drop"); });
document.addEventListener("drop", (e) => {
  const p = activePicker; if (!p || !p.el.isConnected) return;
  p.el.classList.remove("drop");
  const files = pickedFiles(e.dataTransfer); if (!files.length) return;
  e.preventDefault(); p.addFiles(files);
});

function mediaPicker(initial, { max = 5, kinds = ["image", "gif", "video", "pdf"] } = {}) {
  const items = (initial || []).filter(Boolean).slice(0, max);
  const accept = { image: "image/jpeg,image/png,image/webp", gif: "image/gif", video: "video/mp4,video/webm", pdf: "application/pdf" };
  const list = h("div", { class: "gallery" }), msg = h("small", { class: "muted" });
  const alt = input("text", "", { maxlength: 300, placeholder: "Rasm tavsifi (ixtiyoriy)" });
  const src = input("text", "", { maxlength: 300, placeholder: "Manba / litsenziya (ixtiyoriy)" });
  const file = h("input", { type: "file", accept: kinds.map((k) => accept[k]).join(","), multiple: max > 1, hidden: true });
  const addBtn = h("button", { class: "btn ghost sm", type: "button", text: "+ Fayl qo'shish", onclick: () => file.click() });
  const draw = () => {
    clear(list).append(...items.map((m, i) => h("div", { class: "thumb" }, mediaView(m, { small: true }),
      h("button", { class: "btn ghost sm", type: "button", text: "✕ Olib tashlash", onclick: () => { items.splice(i, 1); draw(); } }))));
    addBtn.disabled = items.length >= max;
  };
  let busy = false;
  async function addFiles(files) {
    if (busy) return;
    busy = true; addBtn.disabled = true;
    try {
      for (const f of files) {
        if (items.length >= max) { toast(`Ko'pi bilan ${max} ta fayl biriktirish mumkin.`, "bad"); break; }
        msg.textContent = `Yuklanmoqda: ${f.name || "fayl"}…`;
        try { const m = await uploadMedia(f, { alt: alt.value.trim(), source: src.value.trim(), license: "" }); items.push(m); alt.value = ""; draw(); }
        catch (e) { fail(e); }
      }
    } finally { msg.textContent = ""; busy = false; draw(); }
  }
  file.addEventListener("change", () => { const fs = [...file.files]; file.value = ""; if (fs.length) addFiles(fs); });
  draw();
  const el = h("div", { class: "picker", tabindex: "0" }, list,
    h("div", { class: "drop-hint", text: "Faylni shu yerga sudrab tashlang yoki Ctrl+V bilan qo'ying (skrinshot ham bo'ladi)" }),
    h("div", { class: "grid two" }, alt, src), h("div", { class: "row" }, addBtn, msg), file,
    h("small", { class: "muted", text: "Ruxsat: " + kinds.map((k) => ({ image: "JPG/PNG/WebP (5 MB)", gif: "GIF (10 MB)", video: "MP4/WebM (50 MB)", pdf: "PDF (20 MB)" })[k]).join(", ") + ". Faqat o'zingizga tegishli yoki ruxsat berilgan manbadan foydalaning." }));
  const api_ = { el, addFiles, ids: () => items.map((m) => m.id), first: () => (items[0] ? items[0].id : null) };
  activePicker = api_;
  return api_;
}

const qs = (o) => {
  const p = new URLSearchParams();
  for (const [k, v] of Object.entries(o || {})) if (v !== undefined && v !== null && v !== "") p.set(k, v);
  const s = p.toString();
  return s ? "?" + s : "";
};

/* ---------- formatlash (Toshkent vaqti) ---------- */
const pad = (n) => String(n).padStart(2, "0");
function tz(iso) {
  const d = new Date(iso);
  const f = new Intl.DateTimeFormat("en-GB", {
    timeZone: "Asia/Tashkent", year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", hour12: false,
  }).formatToParts(d).reduce((a, p) => (a[p.type] = p.value, a), {});
  return f;
}
const fmtDT = (iso) => { if (!iso) return "—"; const f = tz(iso); return `${f.day}.${f.month}.${f.year} ${f.hour}:${f.minute}`; };
const fmtD = (s) => { if (!s) return "—"; const [y, m, d] = s.slice(0, 10).split("-"); return `${d}.${m}.${y}`; };
const uzs = (n) => String(Math.round(n || 0)).replace(/\B(?=(\d{3})+(?!\d))/g, " ") + " so'm";
const mmss = (s) => `${pad(Math.floor(s / 60))}:${pad(s % 60)}`;
const todayStr = () => { const f = tz(new Date().toISOString()); return `${f.year}-${f.month}-${f.day}`; };

/* «3 daqiqa oldin» ko'rinishida */
function ago(iso) {
  if (!iso) return "hali kirmagan";
  const m = Math.max(0, Math.round((Date.now() - new Date(iso).getTime()) / 60000));
  if (m < 1) return "hozirgina";
  if (m < 60) return `${m} daqiqa oldin`;
  const hh = Math.floor(m / 60); if (hh < 24) return `${hh} soat oldin`;
  const d = Math.floor(hh / 24); if (d < 30) return `${d} kun oldin`;
  if (d < 365) return `${Math.floor(d / 30)} oy oldin`;
  return `${Math.floor(d / 365)} yil oldin`;
}
/* Aniq vaqt: bugun bo'lsa faqat soat:daqiqa, eski bo'lsa sana ham qo'shiladi */
function seenExact(iso) {
  if (!iso) return "";
  const a = tz(iso), b = tz(new Date().toISOString());
  return a.day === b.day && a.month === b.month && a.year === b.year ? `bugun ${a.hour}:${a.minute}` : `${a.day}.${a.month}.${a.year} ${a.hour}:${a.minute}`;
}
/* Xodimlar ro'yxati uchun */
const presence = (u) => u.online ? h("span", { class: "presence on", text: "● Onlayn" })
  : h("span", { class: "presence", title: u.last_seen_at ? seenExact(u.last_seen_at) : "", text: u.last_seen_at ? ago(u.last_seen_at) : "Hali kirmagan" });
/* O'quvchilar uchun (Telegram kabi): onlayn — yashil chiroq; aks holda «5 daqiqa oldin onlayn edi». Yashirgan bo'lsa — hech narsa. */
const seenLine = (u) => (!u || u.presence_hidden ? null : u.online ? h("span", { class: "seen on", text: "onlayn" })
  : u.last_seen_at ? h("span", { class: "seen", title: "Oxirgi faollik: " + seenExact(u.last_seen_at), text: `${ago(u.last_seen_at)} onlayn edi` }) : null);
const ROLE = { student: "O'quvchi", teacher: "Ustoz", founder: "Boshqaruvchi", developer: "Dasturchi" };
const STATUS = {
  draft: "Qoralama", pending: "Tasdiq kutmoqda", published: "Nashr qilingan", archived: "Arxiv",
  active: "Faol", blocked: "Bloklangan", present: "Keldi", absent: "Kelmadi", late: "Kechikdi", excused: "Sababli",
  open: "Ochiq", upcoming: "Boshlanmagan", closed: "Yopilgan", exhausted: "Urinish tugagan",
};
const badge = (text, kind = "") => h("span", { class: "badge " + kind, text });
const statusBadge = (s) => badge(STATUS[s] || s, { published: "ok", active: "ok", present: "ok", open: "ok", pending: "warn", late: "warn",
  excused: "warn", upcoming: "warn", draft: "", archived: "", blocked: "bad", absent: "bad", closed: "", exhausted: "bad" }[s] || "");

/* ---------- toast / modal ---------- */
function toast(msg, kind = "") {
  let box = $("#toasts");
  if (!box) { box = h("div", { id: "toasts", "aria-live": "polite" }); document.body.append(box); }
  for (const old of box.children) if (old.textContent === msg) { old.remove(); break; }   // bir xil xabar ketma-ket to'planib qolmasin
  const t = h("div", { class: "toast " + kind, role: kind === "bad" ? "alert" : "status", text: msg });
  box.append(t);
  setTimeout(() => t.remove(), kind === "bad" ? 6000 : 3500);
}
const fail = (e) => { if (!(e && e.status === 401)) toast(e && e.message ? e.message : "Xatolik yuz berdi.", "bad"); };

function modal(title, body, actions = [], opts = {}) {
  const prevFocus = document.activeElement;
  const close = () => { back.remove(); document.removeEventListener("keydown", onKey); if (prevFocus && prevFocus.focus) prevFocus.focus(); };
  const onKey = (e) => { if (e.key === "Escape") close(); };
  const foot = h("div", { class: "modal-foot" });
  const err = h("p", { class: "error", role: "alert", hidden: true });
  const dlg = h("div", { class: "modal" + (opts.wide ? " wide" : ""), role: "dialog", "aria-modal": "true", "aria-label": title },
    h("div", { class: "modal-head" }, h("h2", { text: title }), h("button", { class: "btn ghost sm", type: "button", "aria-label": "Yopish", text: "✕", onclick: close })),
    h("div", { class: "modal-body" }, body), err, foot);
  const back = h("div", { class: "backdrop", onmousedown: (e) => { if (e.target === back) close(); } }, dlg);
  for (const a of actions) {
    const b = h("button", { class: "btn " + (a.kind || ""), type: "button", text: a.label });
    b.addEventListener("click", async () => {
      if (b.disabled) return;
      b.disabled = true; err.hidden = true;
      try { const r = await a.onClick({ close, setError: (m) => { err.textContent = m; err.hidden = false; } }); if (r !== false && a.close !== false) close(); }
      catch (e) { if (e.status !== 401) { err.textContent = e.message || "Xatolik"; err.hidden = false; } }
      finally { b.disabled = false; }
    });
    foot.append(b);
  }
  document.body.append(back);
  document.addEventListener("keydown", onKey);
  const first = dlg.querySelector("input,select,textarea,button.btn:not(.ghost)");
  if (first) first.focus();
  return close;
}
function confirmBox(title, text, okLabel, onOk, kind = "danger") {
  return modal(title, h("p", { text }), [
    { label: "Bekor qilish", kind: "ghost", onClick: () => {} },
    { label: okLabel, kind, onClick: onOk },
  ]);
}

/* ---------- forma yordamchilari ---------- */
const field = (label, input, hint) => h("label", { class: "field" }, h("span", { class: "lbl", text: label }), input, hint && h("small", { text: hint }));
const input = (type, value, attrs = {}) => h("input", { type, value: value ?? "", ...attrs });
const select = (options, value, attrs = {}) =>
  h("select", { value, ...attrs }, options.map((o) => h("option", { value: o.value ?? o, text: o.label ?? o })));
const val = (el) => el.value.trim();

function table(headers, rows, empty = "Ma'lumot yo'q") {
  if (!rows.length) return h("p", { class: "muted", text: empty });
  return h("div", { class: "table-wrap" }, h("table", null,
    h("thead", null, h("tr", null, headers.map((x) => h("th", null, x)))),
    h("tbody", null, rows.map((r) => h("tr", null, r.map((c, i) => h("td", { "data-label": typeof headers[i] === "string" ? headers[i] || null : headers[i] ? "Tanlash" : null }, c)))))));
}
function pager(st, load) {
  return h("div", { class: "pager" },
    h("button", { class: "btn ghost sm", type: "button", disabled: st.offset === 0, onclick: () => { st.offset = Math.max(0, st.offset - st.limit); load(); } }, icon("arrow-left"), h("span", { class: "lbl-t", text: "Oldingi" })),
    h("span", { class: "muted", text: `${st.offset + 1}–${st.offset + st.count}` }),
    h("button", { class: "btn ghost sm", type: "button", disabled: st.count < st.limit, onclick: () => { st.offset += st.limit; load(); } }, h("span", { class: "lbl-t", text: "Keyingi" }), icon("arrow-right")));
}
const stat = (label, value, sub, cls = "") => h("div", { class: "stat " + cls }, h("div", { class: "stat-v", text: value }), h("div", { class: "stat-l", text: label }), sub && h("div", { class: "stat-s", text: sub }));
const card = (title, ...kids) => h("section", { class: "card" }, title && h("h2", { text: title }), kids);
const loading = () => h("p", { class: "muted", text: "Yuklanmoqda…" });

/* ---------- router ---------- */
const router = { routes: [], cleanup: null };
function route(pattern, render) {
  const keys = [];
  const rx = new RegExp("^" + pattern.replace(/:(\w+)/g, (_, k) => (keys.push(k), "([^/]+)")) + "$");
  router.routes.push({ rx, keys, render });
}
/* Test/imtihon paytida yuqori panel va menyu yashiriladi (chalg'itmaslik va ekran joyini ko'paytirish uchun) */
function focusMode(on) { document.body.classList.toggle("focus", !!on); }
function go(path) { if (location.hash === "#" + path) render(); else location.hash = path; }
async function render() {
  if (!state.user || state.user.must_change_password) return;
  const path = location.hash.replace(/^#/, "") || "/";
  if (router.cleanup) { router.cleanup(); router.cleanup = null; }
  focusMode(false);
  const view = $("#view");
  if (!view) return;
  if (state.user.status === "blocked" && path !== "/help") { clear(view).append(blockedScreen()); document.querySelectorAll("#nav a, #tabbar a, #who").forEach((a) => a.classList.toggle("active", a.getAttribute("href") === "#/")); return; }
  for (const r of router.routes) {
    const m = path.match(r.rx);
    if (!m) continue;
    const params = Object.fromEntries(r.keys.map((k, i) => [k, decodeURIComponent(m[i + 1])]));
    clear(view).append(loading());
    window.scrollTo(0, 0);
    try {
      const node = await r.render(params, (fn) => { router.cleanup = fn; });
      if (node === false) continue;   // bu marshrut boshqa rol uchun — keyingisini sinab ko'ramiz
      if (node) clear(view).append(node);
      if (state.user.status === "blocked") view.prepend(h("div", { class: "blocked-note" }, h("span", { text: "🔒 Akkauntingiz bloklangan" }), h("a", { class: "btn ghost sm", href: "#/" }, icon("arrow-left"), h("span", { class: "lbl-t", text: "Orqaga" }))));
    } catch (e) { clear(view).append(card("Xatolik", h("p", { class: "error", text: e.message || "Xatolik" }))); fail(e); }
    document.querySelectorAll("#nav a, #tabbar a, #who").forEach((a) => a.classList.toggle("active", path === a.getAttribute("href").slice(1) ||
      (a.getAttribute("href") !== "#/" && path.startsWith(a.getAttribute("href").slice(1) + "/"))));
    $("#view").focus({ preventScroll: true });
    return;
  }
  clear(view).append(card("Sahifa topilmadi", h("p", { class: "muted", text: "Siz izlagan sahifa mavjud emas yoki ko'chirilgan." }),
    h("div", { class: "row" }, h("a", { class: "btn", href: "#/", text: "Bosh sahifaga qaytish" }), h("button", { class: "btn ghost", type: "button", text: "Orqaga", onclick: () => history.back() }))));
}

/* Yoqish/o'chirish tumbleri (galochka o'rniga). `input` — odatdagi checkbox element, shuning uchun .checked va "change" avvalgidek ishlaydi. */
function switchRow(title, hint, input) {
  input.classList.add("sw"); input.setAttribute("role", "switch");
  return h("label", { class: "sw-row" }, h("span", { class: "sw-text" }, h("strong", { text: title }), hint ? h("small", { class: "muted", text: hint }) : null), input);
}
window.addEventListener("hashchange", render);

/* ---------- tab ---------- */
function tabs(items, initial) {
  const body = h("div", { class: "tab-body" });
  const bar = h("div", { class: "tabs", role: "tablist" });
  let cur = null;
  const show = async (i) => {
    cur = i;
    bar.querySelectorAll("button").forEach((b, j) => { b.classList.toggle("active", j === i); b.setAttribute("aria-selected", j === i); });
    clear(body).append(loading());
    try { const n = await items[i].render(); if (cur === i) clear(body).append(n); } catch (e) { clear(body).append(h("p", { class: "error", text: e.message })); fail(e); }
  };
  items.forEach((it, i) => { const ic = it.icon || labelIcon(it.label) || TAB_ICONS[it.label]; bar.append(h("button", { type: "button", role: "tab", class: "tab", onclick: () => show(i) }, ic ? icon(ic) : null, h("span", { text: it.label }))); });
  show(initial || 0);
  return h("div", null, bar, body);
}
