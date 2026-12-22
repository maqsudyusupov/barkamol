"use strict";
/* Ilova qobig'i: kirish, parol almashtirish, rol bo'yicha menyu, xabarlar, mavzu. */

/* D-02: menyu bo'limlarga guruhlangan. Har bir element: [yo'l, nom]; bo'lim: {g: "Nomi", items: [...]} */
const NAV_GROUPS = {
  student: [
    { g: "", items: [["/", "Bosh sahifa"]] },
    { g: "O'rganish", items: [["/lessons", "Darslar"], ["/materials", "Materiallar"], ["/signs", "Yo'l belgilari"], ["/tickets", "Biletlar"]] },
    { g: "Mashq", items: [["/start", "Test va imtihon"], ["/mistakes", "Xatolarim"], ["/saved", "Saqlanganlar"], ["/analytics", "Tahlil"]] },
    { g: "Musobaqa", items: [["/battles", "Battle"], ["/leaderboard", "Reyting"], ["/people", "Do'stlar"]] },
    { g: "Mening hisobim", items: [["/history", "Natijalar"], ["/finance", "To'lovlar"], ["/attendance", "Davomat"], ["/help", "Yordam"]] },
  ],
  teacher: [
    { g: "", items: [["/", "Guruhlarim"]] },
    { g: "Nazorat", items: [["/teacher/risk", "Xavf ostida"], ["/teacher/reports", "Savol xabarlari"], ["/teacher/message", "Xabar yuborish"]] },
    { g: "Mashq", items: [["/teacher/practice", "Test yechish"]] },
    { g: "Kontent", items: [["/manage/questions", "Savollar"], ["/manage/tests", "Testlar"], ["/manage/tickets", "Biletlar"], ["/manage/lessons", "Darslar"], ["/manage/materials", "Materiallar"], ["/manage/trash", "Savat"]] },
    { g: "", items: [["/help", "Yordam"]] },
  ],
  founder: [
    { g: "", items: [["/", "Boshqaruv"]] },
    { g: "Odamlar", items: [["/f/users", "Foydalanuvchilar"], ["/f/structure", "Tuzilma"], ["/f/attendance", "Davomat"], ["/f/risk", "Xavf ostida"], ["/f/state-exams", "Davlat imtihoni"]] },
    { g: "Moliya", items: [["/f/finance", "Moliya"]] },
    { g: "Kontent", items: [["/manage/questions", "Savollar"], ["/manage/tests", "Testlar"], ["/manage/tickets", "Biletlar"], ["/f/signs", "Yo'l belgilari"], ["/manage/lessons", "Darslar"], ["/manage/materials", "Materiallar"], ["/f/exams", "Imtihon profillari"], ["/f/approvals", "Tasdiqlash"], ["/f/reports", "Savol xabarlari"], ["/manage/trash", "Savat"]] },
    { g: "Tizim", items: [["/f/rating", "Reyting"], ["/f/popups", "Popup xabarlar"], ["/f/system", "Tizim"], ["/help", "Yordam"]] },
  ],
};
NAV_GROUPS.developer = NAV_GROUPS.founder.map((g) => (g.g === "Tizim" ? { ...g, items: [["/f/medals", "Medallar"], ...g.items] } : g));
const NAV = Object.fromEntries(Object.entries(NAV_GROUPS).map(([k, gs]) => [k, gs.flatMap((g) => g.items)]));

/* Menyu ikonkalari */
const NAV_ICON = { "/start": "clipboard-text", "/battles": "sword", "/people": "users", "/tickets": "ticket", "/mistakes": "warning-circle", "/saved": "bookmark-simple", "/signs": "traffic-sign", "/leaderboard": "trophy", "/analytics": "chart-line-up",
  "/lessons": "graduation-cap", "/materials": "folder-open", "/history": "clock-counter-clockwise", "/finance": "wallet", "/attendance": "calendar-check", "/teacher/practice": "play-circle", "/manage/questions": "question",
  "/manage/tests": "clipboard-text", "/manage/tickets": "ticket", "/manage/lessons": "graduation-cap", "/manage/materials": "folder-open", "/manage/trash": "trash", "/teacher/message": "paper-plane-tilt",
  "/f/users": "users", "/f/structure": "tree-structure", "/f/finance": "wallet", "/f/exams": "seal-check", "/f/approvals": "stamp", "/f/rating": "trophy", "/f/signs": "traffic-sign", "/f/attendance": "calendar-check",
  "/f/popups": "megaphone", "/teacher/risk": "warning-circle", "/teacher/reports": "flag", "/f/risk": "warning-circle", "/f/state-exams": "seal-check", "/f/reports": "flag", "/f/system": "gear", "/f/medals": "medal", "/help": "lifebuoy", "/profile": "user-circle" };
const HOME_ICON = { student: "house", teacher: "users-three", founder: "squares-four", developer: "squares-four" };
const TAB_ITEMS = {   // pastki tezkor menyu (telefon): 4 ta asosiy bo'lim + «Yana»
  student: [["/", "Asosiy", "house"], ["/start", "Test", "clipboard-text"], ["/lessons", "Darslar", "graduation-cap"], ["/leaderboard", "Reyting", "trophy"]],
  teacher: [["/", "Guruhlar", "users-three"], ["/teacher/practice", "Mashq", "play-circle"], ["/manage/tests", "Testlar", "clipboard-text"], ["/manage/lessons", "Darslar", "graduation-cap"]],
  founder: [["/", "Boshqaruv", "squares-four"], ["/f/users", "Odamlar", "users"], ["/f/finance", "Moliya", "wallet"], ["/manage/tests", "Testlar", "clipboard-text"]],
};
TAB_ITEMS.developer = TAB_ITEMS.founder;
function navIcon(name) {
  const off = icon(name, { cls: "off" }), on = ICON_PATHS[name] && ICON_PATHS[name][1] ? icon(name, { fill: true, cls: "on" }) : null;
  return h("span", { class: "nav-ic" }, off, on);
}

let unreadTimer = null;

function showOnly(id) {
  for (const v of ["view-login", "view-change", "view"]) $("#" + v).hidden = v !== id;
}

function setTheme(t) {
  document.documentElement.dataset.theme = t;
  const mt = document.querySelectorAll('meta[name="theme-color"]'); mt.forEach((m) => { m.removeAttribute("media"); m.content = t === "dark" ? "#000000" : "#f2f2f7"; });
  try { localStorage.setItem("bam-theme", t); } catch (_) {}
}
function initTheme() {
  let t = null;
  try { t = localStorage.getItem("bam-theme"); } catch (_) {}
  if (t !== "light") t = "dark";   // tun rejimi — asosiy
  setTheme(t);
}

function chrome(loggedIn) {
  const u = state.user;
  const ready = loggedIn && u && !u.must_change_password && u.status !== "blocked";
  $("#bell").hidden = !ready;
  $("#menu-btn").hidden = !loggedIn;
  const full = u ? [u.first_name, u.last_name].filter(Boolean).join(" ") : "";
  clear($("#who-ava")).append(loggedIn && u ? avatarEl(u.avatar, full || u.username) : null);
  $("#who-name").textContent = loggedIn && u ? (full || u.username) : "";
  $("#who-sub").textContent = loggedIn && u ? `@${u.username} · ${ROLE[u.role] || u.role}` : "";
  document.body.classList.toggle("has-nav", !!(loggedIn && u && !u.must_change_password));
  if (!loggedIn) closeDrawer();
}
function initChrome() {   // statik ikonkalar
  document.querySelectorAll(".brand-mark").forEach((m) => m.append(icon("steering-wheel", { fill: true })));
  $("#menu-btn").append(icon("list")); $("#drawer-close").append(icon("x")); $("#bell-ic").append(icon("bell"));
  $("#theme").append(icon("moon-stars", { cls: "ico-moon" }), icon("sun", { cls: "ico-sun" }));
  const lo = $("#logout"); lo.textContent = ""; lo.append(icon("sign-out"), h("span", { class: "lbl-t", text: "Akkauntdan chiqish" }));
}

function buildNav() {
  const nav = clear($("#nav"));
  const blocked = state.user.status === "blocked";
  const groups = blocked ? [{ g: "", items: [["/", "Akkaunt holati"], ["/help", "Yordam"]] }] : NAV_GROUPS[state.user.role] || [];
  for (const grp of groups) {
    if (grp.g) nav.append(h("div", { class: "nav-group", role: "presentation", text: grp.g }));
    for (const [path, label] of grp.items) nav.append(h("a", { href: "#" + path }, navIcon(path === "/" ? HOME_ICON[state.user.role] || "house" : NAV_ICON[path] || "circle"), h("span", { class: "nav-t", text: label })));
  }
  buildTabbar();
  if (typeof refreshFriendBadge === "function") refreshFriendBadge();
}

function buildTabbar() {
  const bar = clear($("#tabbar")), u = state.user;
  if (!u || u.status === "blocked") return;
  for (const [path, label, ic] of TAB_ITEMS[u.role] || []) bar.append(h("a", { href: "#" + path }, navIcon(ic), h("span", { class: "nav-t", text: label })));
  bar.append(h("button", { type: "button", "aria-label": "Barcha bo'limlar", onclick: openDrawer }, navIcon("list"), h("span", { class: "nav-t", text: "Yana" })));
}

/* ---------- ochiladigan menyu (3 chiziq) ---------- */
function openDrawer() {
  $("#drawer").classList.add("open"); $("#drawer").setAttribute("aria-hidden", "false");
  $("#drawer-backdrop").hidden = false; $("#menu-btn").setAttribute("aria-expanded", "true");
  document.body.classList.add("drawer-open");
  const a = $("#nav a.active") || $("#nav a"); if (a) a.focus({ preventScroll: true });
}
function closeDrawer() {
  $("#drawer").classList.remove("open"); $("#drawer").setAttribute("aria-hidden", "true");
  $("#drawer-backdrop").hidden = true; $("#menu-btn").setAttribute("aria-expanded", "false");
  document.body.classList.remove("drawer-open");
}
$("#menu-btn").addEventListener("click", () => ($("#drawer").classList.contains("open") ? closeDrawer() : openDrawer()));
$("#drawer-close").addEventListener("click", closeDrawer);
$("#drawer-backdrop").addEventListener("click", closeDrawer);
$("#nav").addEventListener("click", (e) => { if (e.target.closest("a")) closeDrawer(); });
document.addEventListener("keydown", (e) => { if (e.key === "Escape") closeDrawer(); });
window.addEventListener("hashchange", closeDrawer);

async function refreshUnread() {
  if (!state.user || document.hidden) return;
  try {
    const r = await api("GET", "/notifications?limit=1", undefined, { quiet401: true });
    state.unread = r.unread;
    const dot = $("#bell-dot");
    dot.textContent = r.unread > 99 ? "99+" : r.unread;
    dot.hidden = !r.unread;
    if (typeof refreshFriendBadge === "function") refreshFriendBadge();
  } catch (_) { /* xabarlar muhim emas, jim o'tamiz */ }
}

/* Rolga kerakli skriptlargina yuklanadi (o'quvchi ~40% kam kod oladi, kirish sahifasi esa deyarli bo'sh).
   Parallel yuklanadi, lekin tartib bilan bajariladi (async=false), shuning uchun skriptlar o'rtasidagi bog'liqlik saqlanadi. */
const ASSET_V = (() => { try { return new URL(document.currentScript.src).search; } catch (_) { return ""; } })();
const ROLE_SCRIPTS = {
  student: ["richtext", "blocks", "student", "study", "battle", "people", "site"],
  teacher: ["richtext", "blocks", "student", "study", "assign", "content", "teacher", "insight", "site"],
  founder: ["richtext", "blocks", "student", "study", "assign", "content", "teacher", "founder", "finance", "usage", "insight", "site"],
  developer: ["richtext", "blocks", "student", "study", "people", "assign", "content", "teacher", "founder", "finance", "usage", "insight", "site"],
};
const loadedScripts = new Set();
function loadScript(name) {
  if (loadedScripts.has(name)) return Promise.resolve();
  loadedScripts.add(name);
  return new Promise((ok, bad) => {
    const el = document.createElement("script");
    el.src = `js/${name}.js${ASSET_V}`; el.async = false;
    el.onload = ok; el.onerror = () => { loadedScripts.delete(name); bad(new Error(name)); };
    document.head.append(el);
  });
}
async function loadRole(role) { await Promise.all((ROLE_SCRIPTS[role] || []).map(loadScript)); }

async function enter(user, csrf) {
  state.user = user; state.csrf = csrf;
  clearInterval(unreadTimer);
  GET_CACHE.clear();
  if (user.must_change_password) { chrome(true); showOnly("view-change"); return; }
  const blocked = user.status === "blocked";
  try { await Promise.all((blocked ? ["richtext", "blocks", "site"] : ROLE_SCRIPTS[user.role] || []).map(loadScript)); } catch (_) { toast("Sahifani yuklab bo'lmadi. Internetni tekshirib, qayta urinib ko'ring.", "bad"); loggedOut(); return; }
  chrome(true); buildNav(); showOnly("view");
  if (!location.hash || location.hash === "#") location.hash = "#/";
  await render();
  if (blocked) return;   // bloklangan akkauntga xabarlar, popup va boshqa so'rovlar yuborilmaydi
  refreshUnread();
  showPopups();
  unreadTimer = setInterval(refreshUnread, 60000);
}

function loggedOut() {
  clearInterval(unreadTimer);
  GET_CACHE.clear();
  state.user = null; state.csrf = null;
  chrome(false); showOnly("view-login");
  window.onbeforeunload = null;
  $("#username").focus();
}

async function boot() {
  initTheme(); initChrome();
  try {
    const me = await api("GET", "/auth/me", undefined, { quiet401: true });
    await enter(me.user, me.csrf_token);
  } catch (_) { loggedOut(); }
}

/* ---------- kirish ---------- */
$("#login-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const err = $("#login-error"), btn = e.submitter || $("#login-form button");
  err.hidden = true; btn.disabled = true;
  try {
    const r = await api("POST", "/auth/login", { username: $("#username").value.trim(), password: $("#password").value }, { quiet401: true });
    $("#password").value = "";
    location.hash = "#/";
    await enter(r.user, r.csrf_token);
  } catch (ex) {
    err.textContent = ex.message; err.hidden = false;   // masalan: "Bu akkaunt boshqa qurilmada faol…"
  } finally { btn.disabled = false; }
});

$("#change-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const err = $("#change-error");
  err.hidden = true;
  try {
    await api("POST", "/auth/change-password", { current_password: $("#cur-pass").value, new_password: $("#new-pass").value }, { quiet401: true });
    $("#cur-pass").value = ""; $("#new-pass").value = "";
    toast("Parol almashtirildi.", "ok");
    await enter({ ...state.user, must_change_password: false }, state.csrf);
  } catch (ex) { err.textContent = ex.message; err.hidden = false; }
});

$("#logout").addEventListener("click", async () => {
  try { await api("POST", "/auth/logout", undefined, { quiet401: true }); } catch (_) {}
  loggedOut();
});

window.addEventListener("session-lost", (e) => {
  if (!state.user) return;
  toast(e && e.detail && e.detail.code === "session_replaced" ? e.detail.message : "Sessiya tugadi. Qayta kiring.", "bad");
  loggedOut();
});

$("#bell").addEventListener("click", () => { closeDrawer(); go("/notifications"); });
$("#theme").addEventListener("click", () => setTheme(document.documentElement.dataset.theme === "dark" ? "light" : "dark"));
document.addEventListener("visibilitychange", () => {
  if (document.hidden) return;
  refreshUnread();
  if (state.user) resyncSession().then(csrfRecovery);   // boshqa oynada qayta kirilgan bo'lsa, token/akkaunt holati yangilanadi
});

/* ---------- xabarlar sahifasi ---------- */
route("/notifications", async () => {
  const st = { offset: 0, limit: 20, count: 0 }, box = h("div");
  const load = async () => {
    const r = await api("GET", "/notifications" + qs({ limit: st.limit, offset: st.offset }));
    st.count = r.items.length;
    clear(box).append(r.items.length ? h("ul", { class: "list" }, r.items.map((n) => h("li", { class: "item", style: n.is_read ? "opacity:.75" : "border-left:4px solid var(--primary)" },
      h("div", { class: "row between", style: "margin:0" }, h("strong", { text: n.title }), h("small", { text: fmtDT(n.created_at) })), n.body ? h("div", { class: "muted", text: n.body }) : null, mediaGallery(n.media)))) :
      h("p", { class: "muted", text: "Xabarlar yo'q." }), pager(st, load));
    refreshUnread();
  };
  await load();
  return h("div", null, h("div", { class: "row between" }, h("h1", { text: "Xabarlar" }),
    h("button", { class: "btn ghost sm", type: "button", text: "Hammasini o'qilgan deb belgilash", onclick: async () => { try { await api("POST", "/notifications/read", {}); load(); } catch (e) { fail(e); } } })), card(null, box));
});

boot();


/* ================= PROFIL: ma'lumotlar faqat o'qish uchun; rasmni egasi o'zi boshqaradi ================= */
/* Telegram: bir martalik kod bilan bog'lash (eslatmalar, Dasturchi uchun ogohlantirish va zaxira) */
async function telegramCard() {
  let t;
  try { t = await api("GET", "/profile/telegram"); } catch (_) { return null; }
  if (!t.enabled) return null;
  const box = h("div");
  const redraw = async () => { const n = await telegramCard(); box.replaceWith(n); };
  const kids = [];
  if (t.linked) {
    const rem = h("input", { type: "checkbox", checked: !!t.reminders });
    rem.addEventListener("change", async () => { try { await api("PUT", "/profile/telegram", { reminders: rem.checked }); toast("Saqlandi.", "ok"); } catch (e) { fail(e); } });
    kids.push(h("p", { text: "✅ Telegram ulangan." }), switchRow("Eslatmalar", "Dars, to'lov va kunlik maqsad haqida Telegramga xabar yuborish", rem),
      h("div", { class: "row", style: "margin-top:8px" }, h("button", { class: "btn ghost danger", type: "button", text: "Uzish", onclick: async () => { try { await api("DELETE", "/profile/telegram"); await redraw(); } catch (e) { fail(e); } } })));
  } else {
    kids.push(h("p", { class: "muted", text: "Telegram botni ulang — dars vaqti, to'lov muddati va kunlik maqsad haqida eslatmalar shu yerga keladi." }),
      h("button", { class: "btn", type: "button", text: "Ulash kodini olish", onclick: async () => {
        try {
          const c = await api("POST", "/profile/telegram/code");
          clear(box).append(card("Telegram", h("div", null, h("p", null, "1) Telegramda ", c.link ? h("a", { href: c.link, target: "_blank", rel: "noopener", text: "@" + c.bot }) : h("strong", { text: "@" + (c.bot || "bot") }), " ni oching."),
            h("p", null, "2) Unga yuboring: ", h("code", { text: "/start " + c.code })), h("p", { class: "muted", text: `Kod ${c.expires_minutes} daqiqa amal qiladi.` }),
            h("button", { class: "btn ghost", type: "button", text: "Ulandi, tekshirish", onclick: redraw }))));
        } catch (e) { fail(e); }
      } }));
  }
  box.append(card("Telegram", h("div", null, kids)));
  return box;
}

/* Ko'rinish: yengil rejim va katta shrift (qurilma sekin bo'lsa yoki ko'rish qiyin bo'lsa) */
function appearanceCard() {
  const get = (k) => { try { return localStorage.getItem(k); } catch (_) { return null; } };
  const set = (k, v) => { try { localStorage.setItem(k, v); } catch (_) {} };
  const lite = h("input", { type: "checkbox", checked: get("bam_lite") === "1" }), big = h("input", { type: "checkbox", checked: get("bam_big") === "1" });
  lite.addEventListener("change", () => { set("bam_lite", lite.checked ? "1" : "0"); document.documentElement.classList.toggle("lite", lite.checked); toast(lite.checked ? "Yengil rejim yoqildi." : "Yengil rejim o'chirildi.", "ok"); });
  big.addEventListener("change", () => { set("bam_big", big.checked ? "1" : "0"); document.documentElement.classList.toggle("big-text", big.checked); });
  const lang = typeof getLang === "function" ? select([{ value: "lotin", label: "O'zbekcha (lotin)" }, { value: "krill", label: "Ўзбекча (кирилл)" }, { value: "rus", label: "Русский" }], getLang()) : null;
  if (lang) lang.addEventListener("change", () => { setLang(lang.value); toast("Til saqlandi. Tarjimasi bor savollar shu tilda ko'rinadi.", "ok"); });
  return card("Ko'rinish va til", h("div", null,
    lang ? field("Savollar tili", lang, "Tarjimasi mavjud savollar tanlangan tilda chiqadi; tarjimasi yo'qlari o'zbek (lotin) tilida qoladi. Test paytida ham almashtirish mumkin.") : null,
    switchRow("Yengil rejim", "Tezroq ishlaydi, kamroq effekt — sekin telefon yoki internet uchun", lite),
    switchRow("Katta shrift", "Savol va matnlar kattaroq ko'rinadi", big)));
}

/* Ustoz profilida: biriktirilgan guruhlar — har biri uchun «Ochish» tugmasi */
async function teacherGroupsCard() {
  let r;
  try { r = await api("GET", "/teacher/groups"); } catch (_) { return null; }
  return card("Mening guruhlarim", r.items.length
    ? h("div", { class: "pf-groups" }, r.items.map((g) => h("div", { class: "pf-group" },
      h("div", { class: "pf-group-t" }, h("strong", { text: g.name }), h("small", { class: "muted", text: `${g.branch_name}${g.course_name ? " · " + g.course_name : ""} · ${g.members} o'quvchi` })),
      h("a", { class: "btn sm", href: `#/teacher/groups/${g.id}` }, icon("eye"), h("span", { class: "lbl-t", text: "Ochish" })))))
    : h("p", { class: "muted", text: "Sizga hali guruh biriktirilmagan. Ma'muriyatga murojaat qiling." }));
}

route("/profile", async () => {
  let tabNo = 0;
  const draw = async () => {
    const p = await api("GET", "/profile");
    const full = [p.first_name, p.last_name].filter(Boolean).join(" ") || p.username;
    state.user = { ...state.user, first_name: p.first_name, last_name: p.last_name, avatar: p.avatar };
    chrome(true);
    const file = h("input", { type: "file", accept: "image/jpeg,image/png,image/webp", hidden: true });
    file.addEventListener("change", async () => {
      const f = file.files[0]; file.value = "";
      if (!f) return;
      if (f.size > 2 * 1024 * 1024) return toast("Rasm 2 MB dan oshmasligi kerak.", "bad");
      try { await uploadAvatar(f); toast("Profil rasmi saqlandi.", "ok"); await draw(); } catch (e) { fail(e); }
    });
    const rows = [["Ism", p.first_name], ["Familiya", p.last_name], ["Login", p.username], ["Rol", ROLE[p.role] || p.role], ["Telefon", p.phone], ["Tug'ilgan sana", p.birth_date ? fmtD(p.birth_date) : null]];
    if (p.role === "student") {
      rows.push(["Kurs boshlangan sana", p.course_start_date ? fmtD(p.course_start_date) : null]);
      if (p.enrollment) rows.push(["Filial", p.enrollment.branch], ["Kurs", p.enrollment.course], ["Guruh", p.enrollment.grp]);
    }
    if (p.role === "teacher") rows.push(["Guruhlar", p.groups.length ? p.groups.join(", ") : null]);
    rows.push(["Akkaunt yaratilgan", fmtD(p.created_at)]);
    const canEdit = ["founder", "developer"].includes(state.user.role);
    const extras = p.role === "student" ? await profileExtras() : null;
    const teacherGroups = p.role === "teacher" ? await teacherGroupsCard() : null;
    const tg = await telegramCard();

    const hero = card(null, h("div", { class: "profile-head" }, avatarEl(p.avatar, full, "xl"),
      h("div", { class: "profile-who" }, h("h2", { text: full }), h("p", { class: "muted", text: `@${p.username} · ${ROLE[p.role] || p.role}` }),
        h("div", { class: "pf-photo-actions" }, file,
          h("button", { class: "btn sm pf-pic-btn icon-only no-ic", type: "button", title: "Add profile pic", "aria-label": "Add profile pic", onclick: () => file.click() }, icon("image-square")),
          p.avatar ? h("button", { class: "btn ghost danger sm pf-pic-btn icon-only no-ic", type: "button", title: "Delete profile pic", "aria-label": "Delete profile pic",
            onclick: () => confirmBox("Profil rasmini o'chirish", "Rasm o'chiriladi, o'rniga bosh harflaringiz ko'rinadi.", "O'chirish",
              async () => { await api("DELETE", "/profile/avatar"); toast("Profil rasmi o'chirildi.", "ok"); await draw(); }, "danger") },
            icon("trash")) : null),
        h("p", { class: "muted small", text: "JPG, PNG yoki WebP, 2 MB gacha. Rasm reytingda ismingiz yonida ko'rinadi." }))));

    const items = [
      { label: "Umumiy", icon: "squares-four", render: async () => h("div", { class: "pf" }, extras ? extras.overview : null, teacherGroups,
        extras || teacherGroups ? null : card(null, h("p", { class: "muted", text: "Bu yerda umumiy ma'lumotlaringiz ko'rinadi." }))) },
      { label: "Sozlamalar", icon: "gear", render: async () => h("div", { class: "pf" }, extras ? extras.privacy : null, tg, appearanceCard()) },
      { label: "Ma'lumotlar", icon: "identification-card", render: async () => card("Shaxsiy ma'lumotlar", h("dl", { class: "profile-dl" }, rows.map(([k, v]) => h("div", null, h("dt", { text: k }), h("dd", { text: v || "—" })))),
        h("p", { class: "muted small", text: canEdit ? "Ma'lumotlarni «Foydalanuvchilar» bo'limida o'zgartirasiz." : "Bu ma'lumotlar o'zgartirilmaydi. Tuzatish kerak bo'lsa Boshqaruvchi yoki Dasturchiga murojaat qiling." })) },
    ];
    const tabsEl = tabs(items.map((it, i) => ({ ...it, render: async () => { tabNo = i; return it.render(); } })), tabNo);
    clear(view).append(h("div", { class: "profile" }, h("h1", { text: "Profil" }), hero, tabsEl));
  };
  const view = h("div");
  await draw();
  return view;
});


/* ---------- bloklangan akkaunt: faqat shu ekran va Yordam sahifasi ---------- */
function blockedScreen() {
  const recheck = async (btn) => {
    btn.disabled = true;
    try { const me = await api("GET", "/auth/me", undefined, { quiet401: true }); if (me.user.status === "active") { location.hash = "#/"; location.reload(); return; } toast("Akkaunt hali bloklangan.", "bad"); }
    catch (e) { fail(e); } finally { btn.disabled = false; }
  };
  const again = h("button", { class: "btn ghost", type: "button", text: "Qayta tekshirish", onclick: () => recheck(again) });
  return h("div", { class: "blocked-box" }, h("section", { class: "card blocked-card" },
    h("div", { class: "blocked-ico", "aria-hidden": "true", text: "🔒" }),
    h("h1", { text: "Akkauntingiz bloklangan" }),
    h("p", { text: "Hozircha platformadagi sahifalar siz uchun yopiq. Sabab yoki blokdan chiqarish haqida bilish uchun yordam sahifasi orqali biz bilan bog'laning." }),
    h("a", { class: "btn block", href: "#/help", text: "Yordam sahifasiga o'tish" }),
    h("div", { class: "row center" }, again, h("button", { class: "btn ghost", type: "button", text: "Chiqish", onclick: () => $("#logout").click() }))));
}

/* Oflayn rejim: service worker faqat statik fayllarni keshlaydi */
if ("serviceWorker" in navigator && location.protocol !== "file:") window.addEventListener("load", () => { navigator.serviceWorker.register("/sw.js").catch(() => {}); });
