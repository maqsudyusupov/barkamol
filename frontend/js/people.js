"use strict";
/* O'quvchilar profili, medallar, qidiruv va do'stlik. Barcha ma'lumot va shartlar serverdan keladi (klient hech narsani hisoblab bermaydi). */

/* ---------------- medal belgisi (daraja oshgani sari kuchayadi) ---------------- */
const TIER_NAMES = ["", "Bronza", "Kumush", "Oltin", "Platina", "Zumrad", "Yoqut", "Olmos", "Afsonaviy", "Mifik", "GOAT", "Cheksiz"];
const tierLabel = (lv) => TIER_NAMES[Math.min(lv, TIER_NAMES.length - 1)] || "";

function medalBadge(m, size = "md") {
  const lv = m.level || 0;
  const cls = `medal ms-${size} ${lv ? "lv" + Math.min(lv, 12) : "locked"}`;
  const root = h("span", { class: cls, style: `--mc:${m.color || "#2563eb"}`, role: "img", "aria-label": `${m.title}${lv ? ", " + lv + "-daraja" : ", qulflangan"}` },
    h("span", { class: "medal-ring" }), h("span", { class: "medal-core" }, h("span", { class: "medal-ico", text: m.icon })));
  if (lv >= 9) root.append(h("span", { class: "medal-crown", text: "👑" }));
  root.append(h("span", { class: "medal-lv", text: lv ? String(lv) : "🔒" }));
  return root;
}

function medalDetail(m, isMe) {
  const body = h("div", { class: "md" });
  body.append(h("div", { class: "md-head" }, medalBadge(m, "lg"),
    h("div", null, h("strong", { class: "md-title", text: m.title }),
      h("div", { class: "muted", text: m.level ? `${m.level}-daraja · ${m.tier}` : "Hali olinmagan" }))));
  body.append(h("p", { text: m.description }));
  if (isMe && m.value !== undefined) {
    const nxt = m.next_at;
    body.append(h("div", { class: "md-prog" },
      h("div", { class: "row between" }, h("span", { text: "Joriy natija" }), h("b", { text: `${m.value} ${m.unit}` })),
      h("div", { class: "bar" }, h("span", { style: `width:${m.progress_pct}%` })),
      nxt != null
        ? h("p", { class: "muted small", text: `${m.level + 1}-daraja (${tierLabel(m.level + 1)}) uchun ${nxt} ${m.unit} kerak — yana ${m.remaining} ${m.unit} qoldi.` })
        : h("p", { class: "ok-text", text: "🎉 Barcha darajalar ochilgan!" })));
  }
  const got = new Map((m.history || []).map((x) => [x.level, x.awarded_at]));
  body.append(h("h3", { class: "md-sub", text: "Darajalar" }), h("ol", { class: "md-ladder" }, (m.thresholds || []).map((t, i) => {
    const L = i + 1, on = got.has(L);
    return h("li", { class: on ? "on" : "" }, h("span", { class: "md-lv", text: on ? "✔" : String(L) }),
      h("span", { class: "md-t" }, h("b", { text: `${L}-daraja · ${tierLabel(L)}` }), h("small", { class: "muted", text: `${t} ${m.unit}` })),
      h("span", { class: "muted small", text: on ? fmtD(got.get(L)) : "" }));
  })));
  modal(m.title, body, [{ label: "Yopish", kind: "ghost", onClick: () => {} }]);
}

function medalsSection(md, isMe) {
  const grid = h("div", { class: "medal-grid" }, md.items.map((m) =>
    h("button", { class: "medal-tile" + (m.earned ? "" : " is-locked"), type: "button", onclick: () => medalDetail(m, isMe), "aria-label": `${m.title}: tafsilot` },
      medalBadge(m), h("strong", { text: m.title }),
      h("small", { class: "muted", text: m.earned ? `${m.level}-daraja · ${m.tier}` : "🔒 Qulflangan" }),
      isMe && m.value !== undefined && m.next_at != null ? h("span", { class: "mini-bar", "aria-hidden": "true" }, h("span", { style: `width:${m.progress_pct}%` })) : null)));
  return card(`🏅 Medallar (${md.earned}/${md.total})`, grid,
    h("p", { class: "muted small", text: "Medalni bosing: olish sharti, joriy natija va keyingi darajagacha qolgani ko'rinadi. Medallar natijalaringizga qarab avtomatik beriladi." }));
}

/* ---------------- profil ---------------- */
function friendAction(p, reload) {
  const rel = p.relation || { status: "none" };
  const act = (fn, ok) => async () => { try { await fn(); if (ok) toast(ok, "ok"); await reload(); } catch (e) { fail(e); } };
  if (rel.status === "friends") return h("div", { class: "row" }, badge("✓ Do'stlar", "ok"),
    h("button", { class: "btn ghost sm danger", type: "button", text: "Do'stlikni tugatish", onclick: () => confirmBox("Do'stlikni tugatish", `${p.first_name} do'stlar ro'yxatidan chiqariladi. Olingan medallar saqlanadi.`, "Tugatish", act(() => api("DELETE", `/social/friends/${p.id}`), "Do'stlik tugatildi.")) }));
  if (rel.status === "pending_out") return h("div", { class: "row" }, badge("So'rov yuborilgan", "warn"),
    h("button", { class: "btn ghost sm", type: "button", text: "Bekor qilish", onclick: act(() => api("DELETE", `/social/friends/${p.id}`), "So'rov bekor qilindi.") }));
  if (rel.status === "pending_in") return h("div", { class: "row" },
    h("button", { class: "btn sm", type: "button", text: "✔ Qabul qilish", onclick: act(() => api("POST", `/social/requests/${rel.id}/accept`), "Endi do'stsiz!") }),
    h("button", { class: "btn ghost sm", type: "button", text: "Rad etish", onclick: act(() => api("POST", `/social/requests/${rel.id}/decline`)) }));
  return h("button", { class: "btn", type: "button", text: "＋ Do'st qo'shish", onclick: act(() => api("POST", `/social/friends/${p.id}/request`), "So'rov yuborildi.") });
}

function statTiles(s) {
  const t = (ico, v, l, cls = "") => h("div", { class: "pf-stat " + cls }, h("span", { class: "pf-ico", "aria-hidden": "true", text: ico }), h("b", { text: v }), h("small", { text: l }));
  return h("div", { class: "pf-stats" },
    t("⭐", s.points_all, "Umumiy ball", "hl"), t("🏆", s.rank ? `${s.rank}-o'rin` : "—", s.rank ? `${s.ranked_total} kishi ichida` : "Reytingda yo'q", "hl"),
    t("📝", s.tests, "Bajarilgan test"), t("✅", s.correct_answers, "To'g'ri javob"), t("📊", `${s.average_percent}%`, "O'rtacha natija"),
    t("🎓", `${s.exams_passed}/${s.exams}`, "Imtihondan o'tgan"), t("🔥", s.streak, `Ketma-ket kun (eng yaxshi ${s.best_streak})`),
    t("⚔️", `${s.battles_won}/${s.battles}`, "Battle g'alaba"), t("🛠️", s.mistakes_fixed, "Tuzatilgan xato"),
    t("📅", s.active_days, "Faol kun"), t("🤝", s.friends, "Do'st"), t("⚡", s.points_week, "Shu hafta ball"));
}

function recentMedals(list) {
  if (!list || !list.length) return null;
  return card("🆕 So'nggi yutuqlar", h("div", { class: "recent-medals" }, list.map((m) =>
    h("div", { class: "recent-medal" }, medalBadge({ ...m, description: "" }, "sm"),
      h("div", null, h("strong", { text: m.title }), h("small", { class: "muted", text: `${m.level}-daraja · ${m.tier} · ${fmtD(m.awarded_at)}` }))))));
}

function profileHero(p, extra) {
  const full = `${p.first_name} ${p.last_name}`;
  const facts = [p.group ? `👥 ${p.group}` : null, p.birth_date ? `🎂 ${fmtD(p.birth_date)}` : null, p.member_since ? `📅 Platformada: ${fmtD(p.member_since)}` : null].filter(Boolean);
  return h("section", { class: "card pf-hero" }, h("div", { class: "pf-hero-in" }, avatarEl(p.avatar, full, "xl", p),
    h("div", { class: "pf-who" }, h("h2", { text: full }), p.is_me ? null : seenLine(p),
      h("div", { class: "pf-facts" }, facts.map((f) => h("span", { class: "chip", text: f }))), extra)));
}

/* Boshqa o'quvchi profili */
route("/p/:id", async ({ id }) => {
  if (state.user.role !== "student") return h("p", { class: "muted", text: "Bu bo'lim faqat o'quvchilar uchun." });
  if (String(id) === String(state.user.id)) { go("/profile"); return null; }
  const root = h("div", { class: "profile pf" });
  const draw = async () => {
    const p = await api("GET", `/social/profile/${id}`);
    clear(root).append(
      h("div", { class: "row between" }, h("h1", { text: "O'quvchi profili" }), h("a", { class: "btn ghost sm", href: "#/people" }, icon("arrow-left"), h("span", { class: "lbl-t", text: "Do'stlar" }))),
      profileHero(p, friendAction(p, draw)), card("📈 Statistika", statTiles(p.stats)), recentMedals(p.recent_medals), medalsSection(p.medals, false));
  };
  try { await draw(); }
  catch (e) { return h("div", null, card(null, h("div", { class: "bt-empty" }, h("div", { class: "bt-empty-i", "aria-hidden": "true", text: "🔍" }), h("strong", { text: "O'quvchi topilmadi" }), h("p", { class: "muted", text: e.message }), h("a", { class: "btn", href: "#/people", text: "Qidiruvga qaytish" })))); }
  return root;
});

/* O'zining profilidagi qo'shimcha bo'limlar (app.js /profile ichida chaqiriladi) */
async function profileExtras() {
  const root = h("div", { class: "pf" }), prRoot = h("div", { class: "pf" });
  const draw = async () => {
    let p;
    try { p = await api("GET", `/social/profile/${state.user.id}`); }
    catch (e) { clear(root).append(card(null, h("p", { class: "error", text: e.message || "Yuklanmadi." }), h("button", { class: "btn ghost sm", type: "button", text: "Qayta urinish", onclick: draw }))); clear(prRoot); return; }
    const chk = h("input", { type: "checkbox", checked: p.show_birth_date });
    chk.addEventListener("change", async () => {
      try { await api("PUT", "/social/privacy", { show_birth_date: chk.checked }); toast(chk.checked ? "Tug'ilgan kuningiz boshqalarga ko'rinadi." : "Tug'ilgan kuningiz berkitildi.", "ok"); }
      catch (e) { chk.checked = !chk.checked; fail(e); }
    });
    const onl = h("input", { type: "checkbox", checked: p.show_online });
    onl.addEventListener("change", async () => {
      try { await api("PUT", "/social/privacy", { show_online: onl.checked }); toast(onl.checked ? "Onlayn holatingiz boshqalarga ko'rinadi." : "Onlayn holatingiz berkitildi.", "ok"); }
      catch (e) { onl.checked = !onl.checked; fail(e); }
    });
    clear(root).append(
      card("📈 Mening statistikam", statTiles(p.stats), h("div", { class: "pf-links" },
        h("a", { class: "btn ghost sm", href: "#/people" }, icon("handshake"), h("span", { class: "lbl-t", text: "Do'stlar va qidiruv" })),
        h("a", { class: "btn ghost sm", href: "#/leaderboard" }, icon("trophy"), h("span", { class: "lbl-t", text: "Reyting" })))),
      recentMedals(p.recent_medals), medalsSection(p.medals, true));
    clear(prRoot).append(
      card("🔒 Maxfiylik", switchRow("Tug'ilgan kunim", "Boshqa o'quvchilar tug'ilgan kuningizni ko'rishi mumkin. Odatda yashirin.", chk),
        switchRow("Onlayn holat va oxirgi faollik", "Boshqa o'quvchilar onlayn ekaningizni va oxirgi faolligingizni ko'rishi mumkin. Odatda yashirin.", onl),
        h("p", { class: "muted small", text: "Login (username) va telefon raqamingiz hech qachon boshqalarga ko'rinmaydi. Ismingiz, familiyangiz, guruhingiz, statistikangiz va medallaringizni boshqa o'quvchilar ko'ra oladi." })));
  };
  await draw();
  return { overview: [root, await battleHistorySection()], privacy: prRoot };
}

/* ---------------- qidiruv va do'stlar ---------------- */
function personRow(p, actions) {
  return h("div", { class: "person" }, h("a", { class: "person-main", href: `#/p/${p.id}` }, avatarEl(p.avatar, `${p.first_name} ${p.last_name}`, "md", p),
    h("span", { class: "person-who" }, h("strong", { text: `${p.first_name} ${p.last_name}` }), h("small", { class: "muted", text: [p.group, p.points != null ? `${p.points} ball` : null].filter(Boolean).join(" · ") || "—" }), seenLine(p))), actions);
}

route("/people", async (_, onLeave) => {
  const root = h("div", { class: "people" });
  let tab = "search", data = { friends: [], incoming: [], outgoing: [] }, timer = null, seq = 0;
  const body = h("div"), tabs = h("div", { class: "tabs" });
  const q = h("input", { type: "search", placeholder: "Ism yoki familiya…", maxlength: "60", "aria-label": "Ism yoki familiya bo'yicha qidirish", autocomplete: "off", enterkeyhint: "search" });
  const results = h("div", { class: "people-list" });

  const reloadLists = async () => { data = await api("GET", "/social/friends"); if (typeof refreshFriendBadge === "function") refreshFriendBadge(); };
  const act = (fn, msg, after) => async () => { try { await fn(); if (msg) toast(msg, "ok"); await reloadLists(); await (after || drawTab)(); } catch (e) { fail(e); } };

  const relButtons = (p) => {
    const rel = p.relation || {};
    const redo = () => doSearch(true);
    if (rel.status === "friends") return badge("✓ Do'st", "ok");
    if (rel.status === "pending_out") return badge("Yuborilgan", "warn");
    if (rel.status === "pending_in") return h("button", { class: "btn sm", type: "button", text: "Qabul qilish", onclick: act(() => api("POST", `/social/requests/${rel.id}/accept`), "Endi do'stsiz!", redo) });
    return h("button", { class: "btn ghost sm", type: "button", text: "＋ Qo'shish", onclick: act(() => api("POST", `/social/friends/${p.id}/request`), "So'rov yuborildi.", redo) });
  };
  async function doSearch(silent) {
    const text = q.value.trim();
    const my = ++seq;
    if (text.length < 2) { clear(results).append(h("p", { class: "muted", text: "Qidirish uchun kamida 2 ta harf yozing. Faqat ism yoki familiya bo'yicha qidiriladi." })); return; }
    if (!silent) clear(results).append(loading());
    try {
      const r = await api("GET", "/social/search?q=" + encodeURIComponent(text));
      if (my !== seq) return;
      clear(results).append(r.items.length ? h("div", null, r.items.map((p) => personRow(p, relButtons(p))), r.more ? h("p", { class: "muted small", text: "Ko'proq natija bor: ism yoki familiyani aniqroq yozing." }) : null)
        : h("div", { class: "bt-empty" }, h("div", { class: "bt-empty-i", "aria-hidden": "true", text: "🔍" }), h("strong", { text: "Hech kim chiqmadi 🤔" }), h("p", { class: "muted", text: "Ism yoki familiyani boshqacha yozib ko'ring." })));
    } catch (e) { if (my === seq) clear(results).append(h("p", { class: "error", text: e.message || "Qidiruv ishlamadi." })); }
  }
  q.addEventListener("input", () => { clearTimeout(timer); timer = setTimeout(doSearch, 280); });

  function drawTabs() {
    const n = data.incoming.length;
    clear(tabs).append(...[["search", "🔍 Qidiruv"], ["friends", `🤝 Do'stlar (${data.friends.length})`], ["requests", n ? `📨 So'rovlar (${n})` : "📨 So'rovlar"]].map(([k, label]) =>
      h("button", { class: "tab" + (tab === k ? " active" : ""), type: "button", text: label, onclick: () => { tab = k; drawTabs(); drawTab(); } })));
  }
  function drawTab() {
    drawTabs();
    if (tab === "search") { clear(body).append(card(null, h("div", { class: "search-box" }, q), results)); doSearch(true); return; }
    if (tab === "friends") {
      clear(body).append(card(null, data.friends.length ? data.friends.map((p) => personRow(p, h("button", { class: "btn ghost sm", type: "button", text: "Profil", onclick: () => go(`/p/${p.id}`) })))
        : h("div", { class: "bt-empty" }, h("div", { class: "bt-empty-i", "aria-hidden": "true", text: "🤝" }), h("strong", { text: "Hozircha do'st yo'q — jamoa yig'ing 🤝" }), h("p", { class: "muted", text: "Qidiruv orqali sinfdoshlaringizni toping va do'stlik so'rovi yuboring." }),
          h("button", { class: "btn", type: "button", text: "Qidirish", onclick: () => { tab = "search"; drawTab(); } }))));
      return;
    }
    const inc = data.incoming.map((p) => personRow(p, h("div", { class: "row" },
      h("button", { class: "btn sm", type: "button", text: "Qabul", onclick: act(() => api("POST", `/social/requests/${p.request_id}/accept`), "Endi do'stsiz!") }),
      h("button", { class: "btn ghost sm", type: "button", text: "Rad", onclick: act(() => api("POST", `/social/requests/${p.request_id}/decline`)) }))));
    const out = data.outgoing.map((p) => personRow(p, h("button", { class: "btn ghost sm", type: "button", text: "Bekor qilish", onclick: act(() => api("DELETE", `/social/friends/${p.id}`), "So'rov bekor qilindi.") })));
    clear(body).append(card("Kelgan so'rovlar", inc.length ? inc : h("p", { class: "muted", text: "Yangi so'rov yo'q." })),
      out.length ? card("Yuborilgan so'rovlar", out) : null);
  }
  root.append(h("h1", { text: "Do'stlar" }), tabs, body);
  try { await reloadLists(); } catch (e) { fail(e); }
  if (data.incoming.length) tab = "requests";
  drawTab();
  onLeave(() => clearTimeout(timer));
  return root;
});

async function refreshFriendBadge() {
  if (!state.user || state.user.role !== "student" || document.hidden) return;
  try {
    const r = await api("GET", "/social/counts", undefined, { quiet401: true });
    const a = document.querySelector('#nav a[href="#/people"]');
    if (!a) return;
    let b = a.querySelector(".nav-badge");
    if (!r.incoming) { if (b) b.remove(); return; }
    if (!b) { b = h("span", { class: "nav-badge" }); a.append(b); }
    b.textContent = r.incoming;
  } catch (_) { /* muhim emas */ }
}

/* ---------------- Dasturchi: medal sozlamalari ---------------- */
route("/f/medals", async () => {
  if (state.user.role !== "developer") return h("p", { class: "muted", text: "Bu bo'lim faqat Dasturchi uchun." });
  const root = h("div", { class: "medal-admin" });
  const draw = async () => {
    const r = await api("GET", "/developer/medals");
    clear(root).append(
      h("div", { class: "row between" }, h("h1", { text: "Medallar sozlamalari" }),
        h("button", { class: "btn ghost sm", type: "button", text: "♻ Hammani qayta hisoblash", onclick: () => confirmBox("Qayta hisoblash", "Barcha o'quvchilarning medallari hozirgi chegaralar bo'yicha qayta tekshiriladi (bildirishnomasiz). Olingan darajalar hech qachon olib tashlanmaydi.", "Hisoblash", async () => { const x = await api("POST", "/developer/medals/recalc"); toast(`${x.students} ta o'quvchi tekshirildi, ${x.given} ta yangi daraja berildi.`, "ok"); }, "") })),
      h("p", { class: "muted", text: "Har bir medalning daraja chegaralari (1, 2, 3… darajalar uchun kerakli son) va shartlari shu yerda sozlanadi. Chegaralar vergul bilan yoziladi va o'sib borishi kerak." }),
      r.items.map(medalAdminCard));
  };
  function medalAdminCard(m) {
    const th = h("input", { type: "text", value: m.thresholds.join(", "), "aria-label": `${m.title}: daraja chegaralari`, inputmode: "numeric" });
    const en = h("input", { type: "checkbox", checked: m.enabled });
    const pin = Object.entries(m.param_defs).map(([k, d]) => [k, d, h("input", { type: "number", value: m.params[k], min: d.min, max: d.max, "aria-label": d.label })]);
    const save = async () => {
      const arr = th.value.split(/[,\s]+/).filter(Boolean).map(Number);
      if (!arr.length || arr.some((x) => !Number.isInteger(x))) return toast("Chegaralar butun sonlar bo'lishi kerak (masalan 1, 3, 5, 10).", "bad");
      try {
        await api("PUT", `/developer/medals/${m.code}`, { enabled: en.checked, thresholds: arr, params: Object.fromEntries(pin.map(([k, , i]) => [k, Number(i.value)])) });
        toast(`«${m.title}» saqlandi.`, "ok"); await draw();
      } catch (e) { fail(e); }
    };
    return h("section", { class: "card" }, h("div", { class: "ma-head" }, medalBadge({ ...m, level: Math.min(m.thresholds.length, 8), color: (CATALOG_COLORS[m.code] || "#2563eb") }, "sm"),
      h("div", { class: "ma-t" }, h("strong", { text: m.title }), h("small", { class: "muted", text: m.description })),
      h("label", { class: "bt-check" }, en, h("span", { text: "Yoqilgan" }))),
      field(`Daraja chegaralari (${m.unit})`, th, `Standart: ${m.default_thresholds.join(", ")} · ${m.thresholds.length} ta daraja`),
      pin.length ? h("div", { class: "ma-params" }, pin.map(([, d, i]) => field(d.label, i, `${d.min}–${d.max}`))) : null,
      h("div", { class: "row" }, h("button", { class: "btn", type: "button", text: "Saqlash", onclick: save }),
        h("button", { class: "btn ghost", type: "button", text: "Standartga qaytarish", onclick: async () => { try { await api("POST", `/developer/medals/${m.code}/reset`); toast("Standart sozlama tiklandi.", "ok"); await draw(); } catch (e) { fail(e); } } })));
  }
  await draw();
  return root;
});
const CATALOG_COLORS = { perfect: "#16a34a", mistake_master: "#ea580c", scholar: "#7c3aed", tireless: "#0891b2", speedster: "#eab308", topic_expert: "#2563eb", exam_champion: "#d97706", battle_champion: "#dc2626", friendly: "#db2777", active: "#f97316", perfect_streak: "#0d9488", explorer: "#4f46e5", comeback: "#65a30d", top10: "#b45309" };
