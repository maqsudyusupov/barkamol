"use strict";
/* Ustoz va Boshqaruvchi uchun tahlil va tizim paneli:
   xavf ostidagilar (U-01), issiqlik xaritasi (U-02), ustoz eslatmalari (U-03), Boshqaruvchi paneli (B-01), davlat imtihoni (B-04),
   savol xabarlari (O-05), dars jadvali (O-08), tizim holati va xato jurnali (R-01/R-02), audit filtrlari (B-08). */

const RISK_LEVEL = { high: ["Yuqori", "bad"], medium: ["O'rta", "warn"] };
const fmtN = (n) => (n == null ? "—" : String(Math.round(n)).replace(/\B(?=(\d{3})+(?!\d))/g, " "));

/* oddiy ustunli diagramma (rasm emas: DOM, shuning uchun CSP'ga to'g'ri keladi) */
function monthBarChart(title, labels, values, fmt = fmtN) {
  const max = Math.max(1, ...values);
  return h("div", { class: "barchart", role: "img", "aria-label": `${title}: ` + labels.map((l, i) => `${l} ${fmt(values[i])}`).join(", ") },
    h("div", { class: "bc-title", text: title }),
    h("div", { class: "bc-bars" }, values.map((v, i) => h("div", { class: "bc-col" }, h("div", { class: "bc-val", text: fmt(v) }),
      h("div", { class: "bc-bar", style: `height:${Math.max(3, Math.round(100 * v / max))}%` }), h("div", { class: "bc-lab", text: labels[i] })))));
}

/* ---------------- U-01: xavf ostida ---------------- */
function riskTable(items, link) {
  return table(["O'quvchi", "Guruh", "Daraja", "Sabablar"], items.map((x) => [link ? h("a", { href: `#/teacher/students/${x.id}`, text: `${x.last_name} ${x.first_name}` }) : `${x.last_name} ${x.first_name}`,
    x.group_name, badge(RISK_LEVEL[x.level][0], RISK_LEVEL[x.level][1]), h("ul", { class: "reasons" }, x.reasons.map((t) => h("li", { text: t })))]), "Hozircha e'tibor talab qiladigan o'quvchi yo'q 👍");
}
async function teacherRiskCard() {
  const r = await api("GET", "/teacher/at-risk");
  if (!r.items.length) return card("Xavf ostidagi o'quvchilar", h("p", { class: "muted", text: `${r.checked} ta o'quvchi tekshirildi — hozircha e'tibor talab qiladigani yo'q 👍` }));
  return card(`Xavf ostidagi o'quvchilar (${r.items.length})`, riskTable(r.items.slice(0, 5), true),
    r.items.length > 5 ? h("a", { class: "btn ghost sm", href: "#/teacher/risk" }, h("span", { class: "lbl-t", text: `Hammasi (${r.items.length})` }), icon("arrow-right")) : null);
}
route("/teacher/risk", async () => {
  if (state.user.role !== "teacher") return false;
  const r = await api("GET", "/teacher/at-risk");
  return h("div", null, h("a", { class: "btn ghost sm", href: "#/" }, icon("arrow-left"), h("span", { class: "lbl-t", text: "Guruhlar" })), h("h1", { text: "Xavf ostidagi o'quvchilar" }),
    h("p", { class: "muted", text: "Faolsizlik, past aniqlik, ko'p xato, davomat va yaqinlashgan imtihon bo'yicha avtomatik hisoblanadi." }), card(null, riskTable(r.items, true)));
});

/* ---------------- U-02: issiqlik xaritasi ---------------- */
async function heatmapTab(base, gid) {
  const r = await api("GET", `${base}/groups/${gid}/heatmap`);
  if (!r.topics.length) return card(null, h("p", { class: "muted", text: "Hali yetarli javob yo'q." }));
  const cls = (c) => (!c || c.acc == null ? "hm-na" : c.acc < 50 ? "hm-0" : c.acc < 70 ? "hm-1" : c.acc < 85 ? "hm-2" : "hm-3");
  return card("Guruh issiqlik xaritasi", h("p", { class: "muted small", text: "Katak — mavzu bo'yicha to'g'ri javoblar ulushi (kamida 3 ta javob bo'lsa). Qizil — qiyin mavzu." }),
    h("div", { class: "table-wrap" }, h("table", { class: "heatmap" }, h("thead", null, h("tr", null, h("th", { text: "O'quvchi" }), r.topics.map((t) => h("th", { class: "hm-th" }, h("span", { text: trunc(t.name, 18), title: t.name }))))),
      h("tbody", null, r.students.map((s) => h("tr", null, h("td", { text: s.name }), s.cells.map((c) => h("td", { class: "hm " + cls(c), title: c ? `${c.n} ta javob` : "ma'lumot yo'q", text: c && c.acc != null ? c.acc + "%" : "·" }))))))));
}

/* ---------------- U-03: ustoz eslatmalari ---------------- */
async function notesCard(studentId) {
  const box = h("div"), body = h("textarea", { maxlength: 2000, placeholder: "Eslatma: qo'ng'iroq, kelishuv, kuzatuv… (faqat ustozlar ko'radi)", style: "min-height:70px" }), pin = h("input", { type: "checkbox" });
  const load = async () => {
    const r = await api("GET", `/teacher/students/${studentId}/notes`);
    clear(box).append(r.items.length ? h("div", { class: "notes" }, r.items.map((n) => h("div", { class: "note" + (n.pinned ? " pinned" : "") },
      h("div", { class: "muted small", text: `${n.pinned ? "📌 " : ""}${n.author} · ${fmtDT(n.created_at)}` }), h("div", { text: n.body }),
      n.author_id === state.user.id ? h("div", { class: "row" }, h("button", { class: "btn ghost sm", type: "button", text: n.pinned ? "Yechish" : "Mahkamlash", onclick: async () => { try { await api("PATCH", `/teacher/notes/${n.id}`, { pinned: !n.pinned }); load(); } catch (e) { fail(e); } } }),
        h("button", { class: "btn ghost sm", type: "button", text: "O'chirish", onclick: () => confirmBox("Eslatmani o'chirish", "Bu eslatma butunlay o'chadi.", "O'chirish", async () => { await api("DELETE", `/teacher/notes/${n.id}`); load(); }) })) : null)))
      : h("p", { class: "muted", text: "Eslatma yo'q." }));
  };
  const add = h("button", { class: "btn", type: "button", text: "Qo'shish", onclick: async () => {
    if (!body.value.trim()) return;
    try { await api("POST", `/teacher/students/${studentId}/notes`, { body: body.value.trim(), pinned: pin.checked }); body.value = ""; pin.checked = false; load(); } catch (e) { fail(e); } } });
  await load();
  return card("Ustoz eslatmalari", box, field("Yangi eslatma", body), h("label", { class: "inline" }, pin, h("small", { text: " Mahkamlash" })), h("div", { class: "row" }, add));
}

/* ---------------- O-05: savol xabarlari triaji ---------------- */
function reportsPanel(base) {
  const status = select([{ value: "open", label: "Ochiq" }, { value: "resolved", label: "Hal qilingan" }, { value: "dismissed", label: "Rad etilgan" }], "open"), box = h("div");
  const load = async () => {
    const r = await api("GET", `${base}/question-reports` + qs({ status: status.value, limit: 50 }));
    clear(box).append(table(["Savol", "Sabab", "Kim", "Xabarlar", ""], r.items.map((x) => [h("div", null, h("a", { href: base === "/teacher" ? "#/manage/questions" : "#/manage/questions", text: trunc(x.text, 90) }), x.review_required ? h("div", null, badge("Tekshiruvda", "warn")) : null),
      h("div", null, x.reason_label, x.comment ? h("div", { class: "muted small", text: x.comment }) : null), `${x.reporter}\n${fmtD(x.created_at)}`, x.open_count > 1 ? `${x.open_count} ta` : "1",
      x.status === "open" ? h("button", { class: "btn sm", type: "button", text: "Ko'rib chiqish", onclick: () => handle(x) }) : badge(x.status === "resolved" ? "Hal qilindi" : "Rad etildi", x.status === "resolved" ? "ok" : "")]),
      "Xabar yo'q 🎉"));
  };
  const handle = (x) => {
    const note = h("textarea", { maxlength: 500, placeholder: "O'quvchiga javob / nima qilindi (ixtiyoriy)", style: "min-height:70px" }), rev = h("input", { type: "checkbox" });
    modal("Savol xabari", h("div", null, h("p", { class: "qtext", text: x.text }), h("p", { class: "muted", text: `${x.reason_label}${x.comment ? ": " + x.comment : ""}` }), field("Izoh", note),
      h("label", { class: "inline" }, rev, h("small", { text: " Savolni tekshiruvga qo'yish (simulyatordan vaqtincha chiqariladi)" }))), [
      cancelBtnLocal, { label: "Rad etish", kind: "ghost", onClick: async () => { await api("POST", `${base}/question-reports/${x.id}`, { action: "dismissed", resolution: note.value.trim() || null }); toast("Rad etildi.", "ok"); load(); } },
      { label: "Hal qilindi", onClick: async () => { await api("POST", `${base}/question-reports/${x.id}`, { action: "resolved", resolution: note.value.trim() || null, mark_review: rev.checked }); toast("Yopildi.", "ok"); load(); } }]);
  };
  status.addEventListener("change", () => load().catch(fail)); load().catch(fail);
  return h("div", null, h("div", { class: "row" }, field("Holat", status)), card(null, box));
}
const cancelBtnLocal = { label: "Bekor qilish", kind: "ghost", onClick: () => {} };
route("/teacher/reports", async () => (state.user.role === "teacher" ? h("div", null, h("h1", { text: "Savol xabarlari" }), reportsPanel("/teacher")) : false));
route("/f/reports", async () => h("div", null, h("h1", { text: "Savol xabarlari" }), reportsPanel("/founder")));

/* ---------------- B-01: Boshqaruvchi paneli ---------------- */
async function founderOverview() {
  const o = await api("GET", "/founder/overview"), t = o.trend, lab = t.months.map((m) => fmtMonth(m));
  return h("div", null,
    card("E'tibor talab qiladi", o.attention.length ? h("ul", { class: "attn" }, o.attention.map((a) => h("li", null, h("a", { href: "#" + a.href }, h("strong", { text: a.count }), ` ${a.text}`)))) : h("p", { class: "muted", text: "Hozircha shoshilinch narsa yo'q 👍" })),
    card("So'nggi 6 oy", h("div", { class: "grid two" }, monthBarChart("Yangi o'quvchilar", lab, t.new_students), monthBarChart("Tushum (so'm)", lab, t.income, fmtN),
      monthBarChart("Test urinishlari", lab, t.attempts), monthBarChart("Davlat imtihonidan o'tganlar", lab, t.state_exam_passed))),
    card("Filiallar taqqoslashi", table(["Filial", "O'quvchilar", "Guruhlar", "Shu oy tushum", "Qarz", "Shu hafta faol"], o.branches.map((b) => [b.name, b.students, b.groups, uzs(b.income_month), uzs(b.debt), `${b.active_week} / ${b.students}`]), "Filial yo'q")));
}

/* ---------------- Boshqaruvchi: xavf + imtihon prognozi ---------------- */
route("/f/risk", async () => {
  const r = await api("GET", "/founder/at-risk"), st = await api("GET", "/founder/state-exams/stats");
  return h("div", null, h("h1", { text: "Xavf ostidagilar" }), card(`Xavf ostidagi o'quvchilar (${r.items.length} / ${r.checked})`, riskTable(r.items, false)),
    card("Imtihoni yaqinlar: tayyorlik prognozi", h("p", { class: "muted small", text: st.note }),
      table(["O'quvchi", "Imtihon sanasi", "Tayyorlik", "Prognoz"], st.forecast.map((f) => [f.name, fmtD(f.exam_date), `${f.readiness} / 100`,
        f.forecast === "ready" ? badge("Tayyor", "ok") : f.forecast === "risk" ? badge("Xavf", "bad") : badge("Noaniq", "warn")]), "Imtihon sanasi belgilangan o'quvchi yo'q")));
});

/* ---------------- B-04: davlat imtihoni natijalari ---------------- */
const SE_RESULT = { passed: ["O'tdi", "ok"], failed: ["Yiqildi", "bad"], absent: ["Kelmadi", "warn"] };
route("/f/state-exams", async () => {
  const [st, list] = await Promise.all([api("GET", "/founder/state-exams/stats"), api("GET", "/founder/state-exams?limit=50")]);
  const rate = (x) => (x == null ? "—" : x + "%");
  const add = () => {
    const p = userPicker("student", "O'quvchi"), date = input("date", todayStr(), { max: todayStr() }), kind = select([{ value: "theory", label: "Nazariy" }, { value: "practice", label: "Amaliy (maydon/shahar)" }], "theory"),
      res = select([{ value: "passed", label: "O'tdi" }, { value: "failed", label: "Yiqildi" }, { value: "absent", label: "Kelmadi" }], "passed"), score = input("number", "", { min: 0, max: 100, placeholder: "ixtiyoriy" }), note = input("text", "", { maxlength: 500 });
    modal("Imtihon natijasini kiritish", h("div", null, p.el, field("Sana", date), field("Turi", kind), field("Natija", res), field("Ball (ixtiyoriy)", score), field("Izoh", note)), [cancelBtnLocal, { label: "Saqlash", onClick: async () => {
      if (!p.get()) throw new Error("O'quvchi tanlanmagan.");
      await api("POST", "/founder/state-exams", { student_id: +p.get(), exam_date: date.value, kind: kind.value, result: res.value, score: score.value === "" ? null : +score.value, note: note.value.trim() || null });
      toast("Saqlandi.", "ok"); go("/f/state-exams"); } }]);
  };
  return h("div", null, h("div", { class: "row between" }, h("h1", { text: "Davlat imtihoni natijalari" }), h("button", { class: "btn", type: "button", text: "+ Natija kiritish", onclick: add })),
    h("div", { class: "grid" }, stat("Topshirish ko'rsatkichi", rate(st.pass_rate), `nazariy: ${st.passed} o'tdi / ${st.failed} yiqildi`, st.pass_rate >= 70 ? "ok" : st.pass_rate != null ? "warn" : ""),
      stat("Birinchi urinishda", rate(st.first_try_rate)), stat("Kelmaganlar", st.absent)),
    h("div", { class: "grid two" }, card("Oylar bo'yicha", table(["Oy", "O'tdi", "Yiqildi", "Ko'rsatkich"], st.months.map((m) => [fmtMonth(m.month), m.passed, m.failed, rate(m.rate)]), "Ma'lumot yo'q")),
      card("Ustozlar bo'yicha", table(["Ustoz", "O'tdi", "Yiqildi", "Ko'rsatkich"], st.by_teacher.map((m) => [m.teacher, m.passed, m.failed, rate(m.rate)]), "Ma'lumot yo'q"))),
    card("Guruhlar bo'yicha", table(["Guruh", "O'tdi", "Yiqildi", "Ko'rsatkich"], st.by_group.map((m) => [m.group, m.passed, m.failed, rate(m.rate)]), "Ma'lumot yo'q")),
    card("So'nggi natijalar", table(["Sana", "O'quvchi", "Turi", "Urinish", "Natija", "Izoh", ""], list.items.map((e) => [fmtD(e.exam_date), `${e.last_name} ${e.first_name}`, e.kind === "theory" ? "Nazariy" : "Amaliy", e.attempt_no,
      badge(SE_RESULT[e.result][0], SE_RESULT[e.result][1]), e.note || (e.score != null ? `${e.score} ball` : ""),
      h("button", { class: "btn ghost sm", type: "button", text: "O'chirish", onclick: () => confirmBox("Yozuvni o'chirish", "Bu natija yozuvi o'chiriladi.", "O'chirish", async () => { await api("DELETE", `/founder/state-exams/${e.id}`); go("/f/state-exams"); }) })]), "Hali natija kiritilmagan")));
});

/* ---------------- R-01: tizim holati ---------------- */
async function healthTab() {
  const hl = await api("GET", "/founder/system/health");
  const ok = hl.status === "ok", bk = hl.backup, lat = hl.latency;
  const jobs = Object.entries(hl.jobs || {});
  return h("div", null,
    card(null, h("div", { class: "row between" }, h("h2", { text: ok ? "Hammasi joyida ✅" : "E'tibor kerak ⚠️" }), h("span", { class: "muted", text: `v${hl.version} · baza sxemasi №${hl.schema_version ?? "—"} · ishlash vaqti ${hl.uptime_hours} soat` })),
      hl.problems.length ? h("ul", { class: "reasons" }, hl.problems.map((p) => h("li", { text: p }))) : null),
    h("div", { class: "grid" }, stat("So'rov kechikishi (p50)", lat.p50_ms == null ? "—" : lat.p50_ms + " ms", `p95: ${lat.p95_ms == null ? "—" : lat.p95_ms + " ms"} · ${lat.count} so'rov`),
      stat("Server xatolari (5xx)", lat.errors_5xx, `24 soatda jurnalda: ${hl.errors_24h}`, hl.errors_24h > 5 ? "bad" : hl.errors_24h ? "warn" : "ok"),
      stat("Diskda bo'sh joy", hl.disk.free_percent + "%", `${hl.disk.free_gb} GB`, hl.disk.free_percent < 10 ? "bad" : "ok"),
      stat("Faol sessiyalar", hl.active_sessions, `faol Battle: ${hl.battles_active}`)),
    card("Ma'lumotlar bazasi", table(["Baza", "Hajm", "WAL"], [["Akkauntlar", hl.db.accounts_mb + " MB", hl.db.accounts_wal_mb + " MB"], ["Kontent", hl.db.content_mb + " MB", hl.db.content_wal_mb + " MB"]])),
    card("Zaxira nusxa", bk.last_ok ? h("div", null, h("p", { text: `Oxirgi muvaffaqiyatli: ${fmtDT(bk.last_ok)} (${bk.age_hours} soat oldin)` }),
      h("div", { class: "row" }, badge(bk.verified ? "Tiklash sinovidan o'tgan" : "Tekshirilmagan", bk.verified ? "ok" : "bad"), badge(bk.telegram_sent ? "Telegram'ga yuborilgan" : "Telegram'ga yuborilmagan", bk.telegram_sent ? "ok" : "warn"),
        bk.size_bytes ? badge(Math.round(bk.size_bytes / 1048576 * 10) / 10 + " MB") : null)) : h("p", { class: "muted", text: bk.problem || "Zaxira hali olinmagan." })),
    card("Fon vazifalari", table(["Vazifa", "Ishga tushgan", "Xatolar", "Oxirgi muvaffaqiyat", "Oxirgi xato"], jobs.map(([k, j]) => [k, j.runs, j.errors, j.last_ok ? fmtDT(j.last_ok) : "—", j.last_error ? trunc(j.last_error, 80) : "—"]), "Ma'lumot yo'q")));
}

/* ---------------- R-02: xato jurnali (faqat Dasturchi) ---------------- */
async function errorsTab() {
  const q = input("search", "", { placeholder: "So'rov kodi, yo'l yoki xabar…" }), box = h("div");
  const load = async () => {
    const r = await api("GET", "/founder/system/errors" + qs({ limit: 100, q: q.value.trim() }));
    clear(box).append(table(["Vaqt", "Kod", "Tur", "So'rov", "Xabar", ""], r.items.map((e) => [fmtDT(e.at), e.request_id || "—", e.kind, `${e.method || ""} ${e.path || ""}`.trim() || "—", trunc(e.message, 80),
      h("button", { class: "btn ghost sm", type: "button", text: "Tafsilot", onclick: () => modal(`Xato ${e.request_id || e.id}`, h("pre", { class: "trace", text: `${e.at}\n${e.method || ""} ${e.path || ""}\n${e.message}\n\n${e.detail || ""}` }), [{ label: "Yopish", kind: "ghost", onClick: () => {} }], { wide: true }) })]), "Xato yo'q 🎉"));
  };
  let t; q.addEventListener("input", () => { clearTimeout(t); t = setTimeout(() => load().catch(fail), 300); });
  await load();
  return card(null, h("p", { class: "muted small", text: "Foydalanuvchi ekranda ko'rgan xato kodini shu yerdan qidiring. Stack trace faqat shu yerda saqlanadi, 30 kundan keyin o'chadi." }), field("Qidirish", q), box);
}

/* ---------------- O-08: dars jadvali (Telegram eslatmalari uchun) ---------------- */
async function scheduleTab() {
  const gr = (await api("GET", "/founder/groups")).items;
  if (!gr.length) return card(null, h("p", { class: "muted", text: "Avval guruh yarating." }));
  const sel = select(gr.map((g) => ({ value: g.id, label: g.name })), gr[0].id), box = h("div");
  const DAYS = ["Dushanba", "Seshanba", "Chorshanba", "Payshanba", "Juma", "Shanba", "Yakshanba"];
  let rows = [];
  const draw = () => {
    clear(box).append(rows.length ? rows.map((r, i) => h("div", { class: "inline", style: "margin-bottom:8px" }, r.day, r.time, r.note, h("button", { class: "btn ghost sm", type: "button", text: "✕", "aria-label": "O'chirish", onclick: () => { rows.splice(i, 1); draw(); } }))) : h("p", { class: "muted", text: "Jadval bo'sh — eslatma yuborilmaydi." }));
  };
  const mk = (it = { weekday: 0, start_time: "09:00", note: "" }) => ({ day: select(DAYS.map((d, i) => ({ value: i, label: d })), it.weekday), time: input("time", it.start_time), note: input("text", it.note || "", { placeholder: "Izoh (masalan: nazariya)", maxlength: 100 }) });
  const load = async () => { rows = (await api("GET", `/founder/groups/${sel.value}/schedule`)).items.map(mk); draw(); };
  sel.addEventListener("change", () => load().catch(fail));
  await load();
  return card("Guruh dars jadvali", h("p", { class: "muted small", text: "Telegram'ni ulagan o'quvchilarga dars boshlanishidan ~1 soat oldin eslatma boradi (O'zbekiston vaqti)." }), field("Guruh", sel), box,
    h("div", { class: "row" }, h("button", { class: "btn ghost", type: "button", text: "+ Dars qo'shish", onclick: () => { rows.push(mk()); draw(); } }),
      h("button", { class: "btn", type: "button", text: "Saqlash", onclick: async () => { try { await api("PUT", `/founder/groups/${sel.value}/schedule`, { items: rows.map((r) => ({ weekday: +r.day.value, start_time: r.time.value, note: r.note.value.trim() || null })) }); toast("Jadval saqlandi.", "ok"); await load(); } catch (e) { fail(e); } } })));
}

/* ---------------- B-08: audit jurnali (filtr, CSV, farq) ---------------- */
function auditDiff(a) {
  const parse = (s) => { try { return s ? JSON.parse(s) : null; } catch (_) { return null; } };
  const b = parse(a.before_data), n = parse(a.after_data);
  const keys = [...new Set([...Object.keys(b || {}), ...Object.keys(n || {})])];
  return keys.length ? table(["Maydon", "Oldin", "Keyin"], keys.map((k) => [k, b && k in b ? JSON.stringify(b[k]) : "—", n && k in n ? JSON.stringify(n[k]) : "—"])) : h("p", { class: "muted", text: "Qo'shimcha ma'lumot yo'q." });
}
async function auditTab() {
  const f = { action: select([{ value: "", label: "Barcha amallar" }], ""), entity: select([{ value: "", label: "Barcha obyektlar" }], ""), from: input("date", ""), to: input("date", ""), q: input("search", "", { placeholder: "Obyekt ID yoki matn" }) };
  const st = { offset: 0, limit: 20, count: 0 }, box = h("div");
  const params = () => ({ action: f.action.value, entity_type: f.entity.value, date_from: f.from.value, date_to: f.to.value, q: f.q.value.trim() });
  const load = async () => {
    const r = await api("GET", "/founder/audit-logs" + qs({ limit: st.limit, offset: st.offset, ...params() }));
    if (r.facets && f.action.options.length === 1) { r.facets.actions.forEach((x) => f.action.append(h("option", { value: x, text: x }))); r.facets.entities.forEach((x) => f.entity.append(h("option", { value: x, text: x }))); }
    st.count = r.items.length;
    clear(box).append(table(["Vaqt", "Foydalanuvchi", "Amal", "Obyekt", ""], r.items.map((a) => [fmtDT(a.created_at), a.actor, a.action, `${a.entity_type} ${a.entity_id || ""}`,
      (a.before_data || a.after_data) ? h("button", { class: "btn ghost sm", type: "button", text: "Farq", onclick: () => modal(a.action, auditDiff(a), [{ label: "Yopish", kind: "ghost", onClick: () => {} }], { wide: true }) }) : ""]), "Yozuv yo'q"), pager(st, load));
  };
  const reload = () => { st.offset = 0; load().catch(fail); };
  Object.values(f).forEach((el) => el.addEventListener("change", reload));
  await load();
  return card(null, h("div", { class: "grid two" }, field("Amal", f.action), field("Obyekt", f.entity), field("Sanadan", f.from), field("Sanagacha", f.to)), field("Qidirish", f.q),
    isDev() ? h("div", { class: "row" }, h("a", { class: "btn ghost sm", href: "#", text: "CSV yuklab olish", onclick: (e) => { e.preventDefault(); location.href = "/api/v1/founder/audit-logs.csv" + qs(params()); } })) : null, box);
}
