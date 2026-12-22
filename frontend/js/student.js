"use strict";
/* O'quvchi paneli: bosh sahifa, imtihon/mashq, darslar, natijalar, to'lov, davomat. */

const KIND = { exam: "Imtihon", practice: "Mashq", assignment: "Topshiriq" };
const RULES = "20 ta savol · 25 daqiqa · har savolga bir marta javob · 18 ta to'g'ri javob bilan o'tiladi";
const MODE = { simulator: "Imtihon simulyatori", ticket: "Bilet", marathon: "Marafon", daily: "Kunlik o'rganish", sign: "Belgi testi", lesson_mini: "Dars mini-testi", mistakes: "Xatolar ustida ishlash" };
const kindLabel = (a) => MODE[a.mode_label] || KIND[a.kind] || a.kind;
const END = { submitted: "Topshirildi", time_expired: "Vaqt tugadi" };

async function startAttempt(body) {
  try {
    const r = await api("POST", "/exam/start", body);
    if (r.resumed) toast("Tugallanmagan urinishingiz davom ettirildi.");
    go(`/run/${r.attempt_id}`);
  } catch (e) { fail(e); }
}

function resultRow(a) {
  const pass = a.passed == null ? badge("—") : a.passed ? badge("O'tdi", "ok") : badge("Yiqildi", "bad");
  return [fmtDT(a.submitted_at || a.started_at), kindLabel(a), a.status === "scored" ? `${a.score} / ${a.total}` : "jarayonda", pass,
    a.status === "scored" ? h("a", { class: "btn ghost sm", href: `#/result/${a.id}`, title: "Ko'rish" }, icon("eye"), h("span", { class: "lbl-t", text: "Ko'rish" })) : h("a", { class: "btn sm", href: `#/run/${a.id}`, title: "Davom etish" }, icon("play"), h("span", { class: "lbl-t", text: "Davom etish" }))];
}

/* ---------- bosh sahifa: o'quv bloklari (hujjat 20.1) ---------- */
const bar = (v, max) => h("div", { class: "bar", role: "img", "aria-label": `${v} / ${max}` }, h("span", { style: `width:${Math.min(100, max ? Math.round(100 * v / max) : 0)}%` }));
const READY_TONE = (n) => (n >= 85 ? "ok" : n >= 65 ? "" : n >= 40 ? "warn" : "bad");
function readinessCard(R) {
  return card("Imtihonga tayyorlik", h("div", { class: "ready" },
    h("div", { class: "ready-top" }, h("div", { class: "ready-num " + READY_TONE(R.score) }, h("b", { text: String(R.score) }), h("span", { text: "/100" })),
      h("div", null, badge(R.label, READY_TONE(R.score)), h("div", { class: "muted", text: `So'nggi 14 kun: ${R.answered_14d} javob, ${R.accuracy_14d}% to'g'ri · mavzular: ${R.topics_covered}/${R.topics_total}` }))),
    bar(R.score, 100),
    R.tips.length ? h("ul", { class: "ready-tips" }, R.tips.map((t) => h("li", { text: t }))) : null,
    h("div", { class: "row", style: "margin-top:10px" }, h("a", { class: "btn ghost sm", href: "#/tickets", text: "Imtihon simulyatori" }), h("a", { class: "btn ghost sm", href: "#/analytics", text: "Batafsil tahlil" }))));
}
function questsCard(Q) {
  const done = Q.filter((x) => x.done).length;
  return card(`Kunlik vazifalar · ${done}/${Q.length}`, h("ul", { class: "quests" }, Q.map((x) => h("li", { class: "quest" + (x.done ? " done" : "") },
    h("span", { class: "q-ic", "aria-hidden": "true", text: x.done ? "✓" : "○" }),
    h("div", { class: "q-body" }, h("div", { text: x.title }), bar(x.progress, x.target)),
    h("small", { class: "muted", text: `${x.progress}/${x.target}` })))));
}
function calendarView(C) {
  const first = new Date(C.start + "T00:00:00").getDay();   // 0=yakshanba; start har doim dushanba
  const cols = [];
  for (let i = 0; i < C.days.length; i += 7) cols.push(C.days.slice(i, i + 7));
  return h("div", null,
    h("div", { class: "heat", role: "img", "aria-label": `Oxirgi ${C.weeks} hafta faolligi` }, cols.map((col) => h("div", { class: "heat-col" }, col.map((d) =>
      h("span", { class: "heat-cell l" + d.level, title: `${d.date}: ${d.answered} javob` }))))),
    h("div", { class: "row between" }, h("small", { class: "muted", text: `${C.active_days} faol kun · ${C.total_answered} javob` }),
      h("small", { class: "heat-legend muted" }, "Kam ", [0, 1, 2, 3, 4].map((l) => h("span", { class: "heat-cell l" + l })), " Ko'p")));
}
function planCard(P, due) {
  const kids = [];
  if (P) kids.push(h("div", null, h("strong", { text: P.days_left > 0 ? `${P.days_left} kun qoldi` : P.days_left === 0 ? "Bugun imtihon" : "Sana o'tgan" }), h("span", { class: "muted", text: ` · ${fmtD(P.exam_date)}` })),
    h("p", { class: "muted", text: P.message }),
    P.recommended_daily ? h("div", null, badge(`Tavsiya: kuniga ${P.recommended_daily} ta savol`, P.on_track ? "ok" : "warn")) : null);
  if (due) kids.push(h("div", { class: "row", style: "margin-top:8px" }, h("span", { text: `Takrorlash vaqti kelgan savollar: ${due}` }),
    h("button", { class: "btn sm", type: "button", text: "Takrorlash", onclick: () => startAttempt({ kind: "practice", count: Math.min(50, Math.max(5, due)), review_only: true }) })));
  if (!P) kids.push(h("p", { class: "muted" }, "Imtihon sanangizni ", h("a", { href: "#/analytics", text: "Tahlil" }), " sahifasida belgilang — kuniga necha savol yechish kerakligini hisoblab beramiz."));
  return card("Imtihon rejasi", h("div", null, kids));
}
function learningBlocks(L) {
  const wk = L.week, mx = Math.max(1, ...wk.days.map((x) => x.answered));
  const days = h("div", { class: "week" }, wk.days.map((x) => h("div", { class: "day" },
    h("div", { class: "col" }, h("span", { style: `height:${Math.round(100 * x.answered / mx)}%` })), h("small", { text: x.date.slice(8) }), h("small", { class: "muted", text: String(x.answered) }))));
  const out = h("div", { class: "grid two" },
    card("Bugungi reja", h("div", null, h("div", { text: `${L.today.answered} / ${L.today.target} savol` }), bar(L.today.answered, L.today.target),
      h("small", { class: "muted", text: L.continue_lesson ? `Keyingi dars: ${L.continue_lesson.title}` : "" }))),
    card("Haftalik progress", h("div", null, h("div", { text: `${wk.answered} / ${wk.target} savol · to'g'ri: ${wk.correct}` }), bar(wk.answered, wk.target), days,
      h("div", { class: "muted", text: `Ketma-ket kunlar: ${L.streak.current} 🔥 (eng yaxshisi: ${L.streak.best})` }))));
  const frag = h("div", null, h("div", { class: "grid two" }, L.readiness ? readinessCard(L.readiness) : null, L.quests ? questsCard(L.quests) : null),
    planCard(L.plan, L.reviews_due), out);
  if (L.weak_topics.length) frag.append(card("Zaif mavzular", table(["Mavzu", "Javoblar", "To'g'rilik", ""], L.weak_topics.map((w) => [w.topic, w.answered, w.accuracy + "%",
    w.category_id ? h("button", { class: "btn sm", type: "button", text: "Mashq", onclick: () => startAttempt({ kind: "practice", count: 10, category_ids: [w.category_id] }) }) : ""]))));
  return frag;
}

/* ---------- bosh sahifa ---------- */
route("/", async () => {
  if (state.user.role !== "student") return false;
  const d = await api("GET", "/student/dashboard");
  const p = d.profile, e = p.enrollment, s = d.stats;
  const root = h("div");
  const g = d.game, hr = new Date().getHours();
  const greet = hr < 5 ? "Xayrli tun" : hr < 12 ? "Xayrli tong" : hr < 18 ? "Xayrli kun" : "Xayrli kech";
  const tip = g.answered_today >= g.daily_goal ? "Bugungi maqsad yopildi! 🎉 Kuch ketyapsiz." : g.streak >= 3 ? `${g.streak} kundan beri to'xtamayapsiz — seriyani uzmang 🔥` :
    g.answered_today ? `Yana ${g.daily_goal - g.answered_today} ta savol — va bugungi maqsad yopiladi 💪` : "Bir nechta savol yechib, seriyani boshlang 🔥";
  const span = g.next_at ? g.next_at - g.level_from : 1, got = Math.max(0, d.points.all - g.level_from);
  root.append(h("section", { class: "hero" },
    h("div", { class: "hero-top" }, h("div", null, h("div", { class: "hero-hi", text: `${greet}, ${p.first_name}!` }), h("div", { class: "hero-sub", text: tip })),
      h("div", { class: "hero-streak", title: "Ketma-ket kunlar" }, h("b", { text: String(g.streak) }), h("span", { text: "🔥 kun" }))),
    h("div", { class: "hero-lvl" }, h("span", { class: "lvl-badge", text: `${g.level}-daraja · ${g.level_name}` }), h("span", { class: "hero-pts", text: g.next_at ? `${d.points.all} / ${g.next_at} ball` : `${d.points.all} ball · eng yuqori daraja!` })),
    h("div", { class: "hero-bar", role: "img", "aria-label": "Keyingi darajagacha" }, h("span", { style: `width:${g.next_at ? Math.min(100, Math.round(100 * got / span)) : 100}%` })),
    h("div", { class: "hero-goal" }, h("span", { text: `Kunlik maqsad: ${Math.min(g.answered_today, g.daily_goal)}/${g.daily_goal} savol` }), h("div", { class: "hero-bar sm" }, h("span", { style: `width:${Math.min(100, Math.round(100 * g.answered_today / g.daily_goal))}%` })))));
  if (!d.current_attempt) {   // D-03: bosh sahifada BITTA asosiy harakat
    const L = d.learning, nl = L.continue_lesson;
    root.append(h("section", { class: "card cta-main" }, h("div", { class: "row between" },
      h("div", null, h("strong", { text: "Hozir nima qilay?" }), h("div", { class: "muted", text: nl ? `Bugungi mashq yoki keyingi dars: ${nl.title}` : `Bugungi mashq: ${L.today.answered} / ${L.today.target} savol` })),
      h("div", { class: "row" }, h("button", { class: "btn", type: "button", text: "Bugungi mashqni boshlash 🚀", onclick: () => startAttempt({ kind: "practice", mode: "daily" }) }),
        nl ? h("a", { class: "btn ghost", href: `#/lessons/${nl.id}`, text: "Darsga o'tish" }) : null))));
  }
  if (d.current_attempt) {
    root.append(h("section", { class: "card", style: null },
      h("div", { class: "row between" }, h("div", null, h("strong", { text: "Tugallanmagan urinish bor" }), h("div", { class: "muted", text: "Yangi test boshlashdan oldin uni yakunlang." })),
        h("a", { class: "btn", href: `#/run/${d.current_attempt.attempt_id}`, text: "Davom etish" }))));
  }
  root.append(card("Mening kursim", e
    ? h("div", null, h("div", null, h("strong", { text: e.course_name }), " · ", e.branch_name), h("div", { class: "muted" }, `Guruh: ${e.group_name || "biriktirilmagan"} · Boshlangan: ${fmtD(e.start_date)}`),
      p.teachers.length ? h("div", { class: "muted", text: "Ustoz: " + p.teachers.join(", ") }) : null)
    : h("p", { class: "muted", text: "Hali kursga yozilmagansiz. Ma'muriyatga murojaat qiling." })));
  root.append(h("div", { class: "grid" },
    stat("Urinishlar", s.attempts || "Hali yo'q", s.attempts ? `O'rtacha natija: ${s.average_percent}%` : "Birinchi mashqni boshlang"),
    stat("Imtihonlar", s.exams ? `${s.exams_passed} / ${s.exams}` : "Hali yo'q", s.exams ? "o'tilgan / jami" : "Birinchi imtihonni topshiring", s.exams ? (s.exams_passed ? "ok" : "warn") : ""),
    stat("Darslar", d.lessons_total ? `${d.lessons_done} / ${d.lessons_total}` : "Hali yo'q", d.lessons_total ? "o'qilgan / jami" : "Darslar tayinlanmagan"),
    stat("Davomat", d.attendance == null ? "Hali yo'q" : d.attendance + "%", d.attendance == null ? "Davomat belgilanmagan" : "qatnashish ulushi"),
    d.debt_uzs > 0 ? stat("To'lov qoldig'i", uzs(d.debt_uzs), "To'lovlar bo'limida batafsil") : null));

  if (d.open_assignments.length) {
    root.append(card("Topshiriqlar", h("ul", { class: "list" }, d.open_assignments.map((a) => h("li", { class: "item" },
      h("div", { class: "row between" }, h("div", null, h("strong", { text: a.title }), h("div", { class: "muted", text: `Muddat: ${fmtDT(a.deadline_at)} · urinish ${a.used}/${a.attempts_limit}` })),
        h("button", { class: "btn sm", type: "button", text: "Boshlash", onclick: () => startAttempt({ kind: "assignment", assignment_id: a.id }) })))))));
  }
  root.append(learningBlocks(d.learning));
  if (s.last_attempts.length) {
    root.append(card("So'nggi natijalar", table(["Sana", "Tur", "Natija", "Holat", ""], s.last_attempts.map((a) => resultRow({ ...a, status: "scored" })))));
  }
  return root;
});

/* ---------- boshlash sahifasi ---------- */
route("/start", async () => {
  const [prof, tests, cats, cur] = await Promise.all([api("GET", "/exam/profiles"), api("GET", "/student/tests"), api("GET", "/student/categories"), api("GET", "/exam/current")]);
  const root = h("div", null, h("h1", { text: "Test va imtihon" }));
  if (cur.current) root.append(h("section", { class: "card" }, h("div", { class: "row between" }, h("strong", { text: "Tugallanmagan urinishingiz bor" }),
    h("a", { class: "btn", href: `#/run/${cur.current.attempt_id}`, text: "Davom etish" }))));
  root.append(card("Imtihon (haqiqiy imtihon sharoitida)", prof.items.length
    ? h("ul", { class: "list" }, prof.items.map((p) => h("li", { class: "item" }, h("div", { class: "row between" },
      h("div", null, h("strong", { text: p.name }), h("div", { class: "muted", text: `${p.question_count} savol · ${Math.round(p.duration_seconds / 60)} daqiqa · o'tish: ${p.pass_threshold} ta to'g'ri javob` })),
      h("button", { class: "btn", type: "button", text: "Boshlash", onclick: () => confirmBox("Imtihonni boshlaysizmi?",
        `Vaqt ${Math.round(p.duration_seconds / 60)} daqiqa. Taymer boshlangach to'xtamaydi. Har savolga bir marta javob beriladi.`, "Boshlash",
        () => startAttempt({ kind: "exam", profile_id: p.id }), "") })))))
    : h("p", { class: "muted", text: "Hozircha imtihon profili yo'q. Ma'muriyat nashr qilgach shu yerda paydo bo'ladi. Hozircha simulyator va mashqdan foydalaning." })));
  const open = tests.assigned.filter((a) => a.state === "open");
  if (tests.assigned.length) root.append(card("Ustoz topshiriqlari", table(["Test", "Muddat", "Urinish", "Holat", ""], tests.assigned.map((a) => [a.title, fmtDT(a.deadline_at), `${a.used}/${a.attempts_limit}`, statusBadge(a.state),
    a.state === "open" ? h("button", { class: "btn sm", type: "button", text: "Boshlash", onclick: () => startAttempt({ kind: "assignment", assignment_id: a.id }) }) : ""]))));
  const catSel = select([{ value: "", label: "Barcha mavzular" }, ...cats.items.map((c) => ({ value: c.id, label: `${c.name} (${c.published_questions})` }))], "");
  const cntSel = select([10, 20, 30, 40, 50].map((n) => ({ value: n, label: n + " ta savol" })), "20");
  root.append(card("Mashq (har savolga bir marta javob, natija darhol; 75 soniya/savol)", h("div", { class: "row" }, h("div", { style: null }, catSel), cntSel,
    h("button", { class: "btn", type: "button", text: "Mashqni boshlash", onclick: () => startAttempt({ kind: "practice", count: +cntSel.value, category_ids: catSel.value ? [+catSel.value] : null }) }),
    h("button", { class: "btn ghost", type: "button", text: "Faqat xatolarim", onclick: () => startAttempt({ kind: "practice", count: +cntSel.value, mistakes_only: true }) }))));
  const mar = select([20, 50, 100, 200].map((n) => ({ value: n, label: n + " ta savol" })), "20");
  root.append(card("Marafon", h("div", { class: "row" }, mar,
    h("button", { class: "btn", type: "button", text: "Marafonni boshlash", onclick: () => startAttempt({ kind: "practice", mode: "marathon", count: +mar.value, category_ids: catSel.value ? [+catSel.value] : null }) }),
    h("a", { class: "btn", href: "#/tickets", text: "Imtihon simulyatori" }), h("a", { class: "btn ghost", href: "#/tickets", text: "Biletlar" }), h("a", { class: "btn ghost", href: "#/saved", text: "☆ Saqlanganlar" }), h("a", { class: "btn ghost", href: "#/signs", text: "Yo'l belgilari" }))));
  if (tests.public.length) root.append(card("Ochiq testlar", table(["Test", "Savollar", ""], tests.public.map((t) => [h("div", null, h("strong", { text: t.title }), t.description ? h("div", { class: "muted", text: t.description }) : null), t.question_count,
    h("button", { class: "btn sm", type: "button", text: "Boshlash", onclick: () => startAttempt({ kind: "practice", test_id: t.id }) })]))));
  return root;
});

/* ---------- imtihon ekrani ----------
   Qoidalar (barcha test va imtihonlarda): yuqorida doimiy taymer, savol raqami (7/20) va progress bar; har savolga BIR marta javob beriladi,
   to'g'ri/noto'g'riligi izoh bilan darhol ko'rinadi va javobni o'zgartirib yoki olib tashlab bo'lmaydi; «Keyingi» bilan o'tiladi;
   vaqt tugasa test o'zi yakunlanadi. */
route("/run/:id", async ({ id }, onLeave) => {
  let data = await api("GET", `/exam/${id}`);
  if (data.status === "scored") { go(`/result/${id}`); return null; }
  let idx = Math.max(0, data.questions.findIndex((q) => !q.selected.length));
  if (data.questions.every((q) => q.selected.length)) idx = data.total - 1;
  let baseLeft = data.remaining_seconds, baseAt = performance.now(), busy = false, finishing = false, shownAt = Date.now();
  let pending = null;   // faqat eski ko'p javobli savollar uchun
  const saved = new Set();
  api("GET", "/student/bookmarks").then((b) => { b.items.forEach((x) => saved.add(x.question_id)); draw(); }).catch(() => {});
  const toggleSave = async (q) => {
    try {
      if (saved.has(q.question_id)) { await api("DELETE", `/student/bookmarks/${q.question_id}`); saved.delete(q.question_id); toast("Saqlanganlardan olindi.", "ok"); }
      else { await api("PUT", `/student/bookmarks/${q.question_id}`, {}); saved.add(q.question_id); toast("Savol saqlandi.", "ok"); }
      draw();
    } catch (e) { fail(e); }
  };
  const left = () => (baseLeft == null ? null : Math.max(0, baseLeft - Math.floor((performance.now() - baseAt) / 1000)));
  const root = h("div");
  const timerEl = h("span", { class: "timer", "aria-live": "off" });
  const numEl = h("strong", { class: "qcount" });
  const bar = h("div", { class: "pbar-fill" });
  const nav = h("div", { class: "qnav", role: "group", "aria-label": "Savollar holati" });
  const body = h("div", { class: "card" });
  const foot = h("div", { class: "row end" });
  root.append(h("div", { class: "exam-head" },
    h("div", { class: "exam-line" }, h("div", null, h("span", { class: "muted", text: kindLabel(data) + " · " }), numEl),
      data.remaining_seconds != null ? h("span", { class: "timer-wrap", role: "timer" }, h("span", { class: "timer-ic", "aria-hidden": "true", text: "⏱" }), timerEl) : null),
    h("div", { class: "pbar", role: "progressbar", "aria-valuemin": "0", "aria-valuemax": String(data.total) }, bar)), body, nav, foot);
  root.classList.add("exam");
  const pbar = root.querySelector(".pbar");
  const sr = h("div", { class: "sr-only", role: "status", "aria-live": "polite" });   // taymer: ekran o'qigichga har daqiqada
  root.append(sr);
  let lastMin = -1;
  tick();

  const answered = () => data.questions.filter((q) => q.selected.length).length;
  function tick() {
    const l = left();
    if (l == null) return;
    timerEl.textContent = mmss(l);
    timerEl.classList.toggle("low", l <= 60);
    const mn = Math.ceil(l / 60);
    if (mn !== lastMin && (l % 60 === 0 || lastMin < 0)) { lastMin = mn; sr.textContent = `Qolgan vaqt: ${mn} daqiqa`; }
    if (l === 0 && !finishing) timeUp();
  }
  async function timeUp() {
    finishing = true;
    for (let i = 0; i < 6; i++) {   // server soati bir necha soniya orqada bo'lishi mumkin
      const r = await api("GET", `/exam/${id}`).catch(() => null);
      if (r && r.status === "scored") { toast("Vaqt tugadi. Test avtomatik yakunlandi.", "bad"); go(`/result/${id}`); return; }
      await new Promise((ok) => setTimeout(ok, 1500));
    }
    finishing = false;
  }
  async function resync() {
    if (busy || finishing) return;
    try {
      const r = await api("GET", `/exam/${id}`);
      if (r.status === "scored") { go(`/result/${id}`); return; }
      baseLeft = r.remaining_seconds; baseAt = performance.now();
    } catch (_) { /* tarmoq vaqtincha uzilgan bo'lishi mumkin */ }
  }
  const timer = setInterval(tick, 500), sync = setInterval(resync, 30000);
  const onVisible = () => { if (!document.hidden) { resync(); tick(); } };   // telefon uyquga ketib qaytganda taymerni serverga moslaymiz
  document.addEventListener("visibilitychange", onVisible);
  focusMode(true);
  /* Klaviatura (D-07): 1–4 yoki A–D — javob; ← → — savollar orasida; Enter — keyingi/yakunlash */
  const onKey = (e) => {
    if (e.ctrlKey || e.metaKey || e.altKey || finishing || document.querySelector(".modal")) return;
    const tag = (e.target && e.target.tagName) || "";
    if (["INPUT", "TEXTAREA", "SELECT"].includes(tag)) return;
    const q = data.questions[idx];
    if (!q) return;
    const locked = q.is_correct !== undefined, k = e.key.length === 1 ? e.key.toLowerCase() : e.key;
    const i = "1234".indexOf(k) >= 0 ? "1234".indexOf(k) : "abcd".indexOf(k);
    if (e.key.length === 1 && i >= 0 && q.options[i]) { if (!locked && !busy) { e.preventDefault(); choose(q, q.options[i].key); } return; }
    if (e.key === "ArrowRight" && locked && idx < data.total - 1) { e.preventDefault(); idx++; pending = null; shownAt = Date.now(); draw(); window.scrollTo({ top: 0 }); }
    else if (e.key === "ArrowLeft" && idx > 0) { e.preventDefault(); idx--; pending = null; draw(); window.scrollTo({ top: 0 }); }
    else if (e.key === "Enter" && locked && tag !== "BUTTON" && tag !== "A") {
      e.preventDefault();
      if (idx < data.total - 1) { idx++; pending = null; shownAt = Date.now(); draw(); window.scrollTo({ top: 0 }); } else finish();
    }
  };
  document.addEventListener("keydown", onKey);
  onLeave(() => { document.removeEventListener("keydown", onKey); clearInterval(timer); clearInterval(sync); document.removeEventListener("visibilitychange", onVisible); focusMode(false); window.onbeforeunload = null; });
  window.onbeforeunload = () => "Test davom etmoqda.";

  function drawHead() {
    numEl.textContent = `${idx + 1}/${data.total}`;
    const done = answered();
    bar.style.width = Math.round(100 * done / data.total) + "%";
    pbar.setAttribute("aria-valuenow", String(done)); pbar.setAttribute("aria-label", `${done} / ${data.total} savolga javob berildi`);
    clear(nav);
    data.questions.forEach((q, i) => nav.append(h("span", {
      "aria-label": `${i + 1}-savol` + (q.is_correct === true ? ", to'g'ri" : q.is_correct === false ? ", noto'g'ri" : ""), text: i + 1,
      class: ["qn", i === idx ? "current" : "", q.is_correct === true ? "right" : "", q.is_correct === false ? "wrong" : ""].join(" "),
    })));
    const cur = nav.querySelector(".current"); if (cur && cur.scrollIntoView) cur.scrollIntoView({ block: "nearest", inline: "center" });
  }
  async function send(q, sel) {
    if (busy) return;
    busy = true;
    try {
      const r = await api("POST", `/exam/${id}/answer`, { question_id: q.question_id, selected: sel, response_time_ms: Date.now() - shownAt });
      q.selected = sel; q.is_correct = r.is_correct; q.correct = r.correct; q.explanation = r.explanation; q.option_notes = r.option_notes; q.i18n = r.i18n || q.i18n;
    } catch (e) {
      if (e.code === "time_expired" || e.code === "attempt_closed") { toast(e.message, "bad"); go(`/result/${id}`); return; }
      if (e.code === "already_answered") { const r = await api("GET", `/exam/${id}`).catch(() => null); if (r && r.questions) data = r; } else fail(e);
    } finally { busy = false; pending = null; draw(); }
  }
  function choose(q, key) {
    if (q.multi) {   // eski ko'p javobli savollar: tanlab, so'ng «Javobni tasdiqlash»
      const cur = new Set(pending || []); cur.has(key) ? cur.delete(key) : cur.add(key); pending = [...cur]; draw();
    } else send(q, [key]);   // bitta bosish = yagona javob (o'zgartirib bo'lmaydi)
  }
  function draw() {
    drawHead();
    const q = data.questions[idx];
    const locked = q.is_correct !== undefined;
    const sel = new Set(locked ? q.selected : (pending || []));
    const Lq = locQ(q);
    clear(body).append(
      langBar(q, draw),
      h("p", { class: "qtext", text: Lq.text }),
      h("div", { class: "ex-grid" + (q.media || q.needs_image ? "" : " nomedia") },
      h("div", { class: "ex-media" }, mediaView(q.media),
      q.needs_image ? h("div", { class: "explain bad", role: "note", text: "Bu savolning rasmi hali yuklanmagan — ma'muriyat uni qo'shgach savol to'liq ko'rinadi. Hozircha javobni taxmin qilib belgilashingiz mumkin." }) : null), h("div", { class: "ex-left" },
      h("div", { class: "opts", role: q.multi ? "group" : "radiogroup", "aria-label": "Javob variantlari" }, Lq.options.map((o, i) => {
        const isSel = sel.has(o.key), isRight = locked && q.correct.includes(o.key);
        const cls = ["opt", q.multi ? "multi" : "", isSel ? "sel" : "", isRight ? "right" : "", locked && isSel && !isRight ? "wrong" : ""].join(" ");
        return h("button", { type: "button", class: cls, disabled: locked || busy, role: q.multi ? "checkbox" : "radio", "aria-checked": isSel, onclick: () => choose(q, o.key) },
          h("span", { class: "mark", text: isRight ? "✓" : locked && isSel ? "✗" : isSel ? "✓" : String.fromCharCode(65 + i) }), h("span", { text: o.text }));
      })),
      !locked && !q.multi ? h("p", { class: "kbd-hint muted", "aria-hidden": "true", text: "Klaviatura: 1–4 yoki A–D — javob · ← → — savollar · Enter — keyingi" }) : null,
      locked ? h("div", { class: "explain " + (q.is_correct ? "ok" : "bad"), role: "status" }, h("strong", { text: q.is_correct ? "To'g'ri! " : "Noto'g'ri. " }),
        q.is_correct ? "" : `To'g'ri javob: ${Lq.options.filter((o) => q.correct.includes(o.key)).map((o) => o.text).join(", ")}. `, Lq.explanation || "") : null,
      locked && !q.is_correct ? optionNotes(q.options, q.option_notes, q.selected, q.correct) : null)));
    const last = idx === data.total - 1;
    clear(foot).append(
      h("button", { class: "btn ghost" + (saved.has(q.question_id) ? " on" : ""), type: "button", "aria-pressed": saved.has(q.question_id), text: saved.has(q.question_id) ? "★ Saqlangan" : "☆ Saqlash", onclick: () => toggleSave(q) }),
      locked ? reportBtn(q.question_id) : null,
      !locked && q.multi ? h("button", { class: "btn", type: "button", disabled: !(pending && pending.length) || busy, text: "Javobni tasdiqlash", onclick: () => send(q, pending) }) : null,
      last ? h("button", { class: "btn ok", type: "button", disabled: !locked, text: "Yakunlash", onclick: () => finish() })
        : h("button", { class: "btn", type: "button", disabled: !locked, text: "Keyingi →", onclick: () => { idx++; pending = null; shownAt = Date.now(); draw(); window.scrollTo({ top: 0 }); } }));
  }
  async function finish() {
    finishing = true;
    try { await api("POST", `/exam/${id}/submit`); go(`/result/${id}`); } catch (e) { finishing = false; fail(e); }
  }
  draw(); tick();
  return root;
});

/* ---------- natija ---------- */
function reviewList(review) {
  const box = h("div", { class: "review" });
  const draw = () => clear(box).append(langBar(review.find((x) => x.i18n), draw), reviewItems(review));
  draw();
  return box;
}
function reviewItems(review) {
  return h("div", null, review.map((r0) => { const L = locQ(r0), r = { ...r0, text: L.text, options: L.options, explanation: L.explanation }; return h("div", { class: "item " + (r.is_correct ? "right" : "wrong") },
    h("div", { class: "row between" }, h("strong", { text: `${r.number}. ${r.text}` }), r.is_correct ? badge("To'g'ri", "ok") : badge(r.selected.length ? "Noto'g'ri" : "Javobsiz", "bad")),
    mediaView(r.media, { small: true }),
    r.options.map((o) => h("div", { class: "rev-opt " + (r.correct.includes(o.key) ? "is-correct" : r.selected.includes(o.key) ? "is-wrong" : "") },
      (r.correct.includes(o.key) ? "✓ " : r.selected.includes(o.key) ? "✗ " : "• ") + o.text, r.selected.includes(o.key) ? h("small", { text: "  (sizning javobingiz)" }) : null)),
    r.explanation ? h("div", { class: "explain", text: r.explanation }) : null,
    r.is_correct ? null : optionNotes(r.options, r.option_notes, r.selected, r.correct),
    state.user.role === "student" ? h("div", { class: "row", style: "margin-top:6px" }, reportBtn(r.question_id)) : null); }));
}
route("/result/:id", async ({ id }) => {
  const r = await api("GET", `/exam/${id}/result`);
  const root = h("div", null, h("h1", { text: `${KIND[r.kind] || "Test"} natijasi` }));
  const wrong = r.total - r.score;
  if (r.passed) { const conf = h("div", { class: "confetti", "aria-hidden": "true" }, ["🎉", "⭐", "🎊", "✨", "🏆", "🎉", "⭐", "🎊"].map((e, i) => h("i", { style: `left:${8 + i * 12}%;animation-delay:${(i % 4) * .15}s`, text: e }))); root.append(conf); setTimeout(() => conf.remove(), 3500); }
  root.append(h("section", { class: "card" }, h("div", { class: "row between" },
    h("div", null, h("div", { class: "score", text: `${r.percent}%` }), h("div", { class: "muted", text: `${END[r.end_reason] || ""} · ${fmtDT(r.submitted_at)}` })),
    r.passed == null ? null : h("div", { class: "verdict " + (r.passed ? "ok" : "bad"), text: r.passed ? "O'tdi" : "Yiqildi" })),
    h("div", { class: "res-grid" },
      h("div", { class: "res-box ok" }, h("b", { text: r.score }), h("span", { text: "To'g'ri javob" })),
      h("div", { class: "res-box bad" }, h("b", { text: wrong }), h("span", { text: r.unanswered ? `Noto'g'ri (${r.unanswered} tasi javobsiz)` : "Noto'g'ri javob" })),
      h("div", { class: "res-box" }, h("b", { text: `${r.score}/${r.total}` }), h("span", { text: r.pass_score != null ? `O'tish uchun: ${r.pass_score} ta to'g'ri` : "Jami savol" })))));
  root.append(h("div", { class: "row" }, h("a", { class: "btn", href: "#/start", text: "Yana mashq qilish" }), h("a", { class: "btn ghost", href: "#/history", text: "Barcha natijalar" })));
  root.append(card("Javoblar tahlili", reviewList(r.review)));
  return root;
});

/* ---------- natijalar tarixi ---------- */
route("/history", async () => {
  const st = { offset: 0, limit: 20, count: 0 };
  const box = h("div");
  const load = async () => {
    const r = await api("GET", "/exam/history" + qs({ limit: st.limit, offset: st.offset }));
    st.count = r.items.length;
    clear(box).append(table(["Sana", "Tur", "Natija", "Holat", ""], r.items.map(resultRow), "Hali urinishlar yo'q — vaqt keldi, boshlang!"), pager(st, load));
  };
  await load();
  return h("div", null, h("h1", { text: "Natijalarim" }), card(null, box));
});

/* ---------- darslar ---------- */
route("/lessons", async () => {
  const r = await api("GET", "/student/lessons");
  return h("div", null, h("h1", { text: "Darslar" }), r.items.length
    ? h("ul", { class: "list" }, r.items.map((l) => h("li", { class: "item" }, h("div", { class: "row between" },
      h("div", null, h("h3", null, h("a", { href: `#/lessons/${l.id}`, text: l.title })), l.description ? h("div", { class: "muted", text: l.description }) : null, l.category ? badge(l.category) : null),
      l.done ? badge("O'qilgan", "ok") : badge("Yangi", "warn")))))
    : card(null, h("p", { class: "muted", text: "Sizning guruhingizga hali dars biriktirilmagan." })));
});
route("/materials", async () => {
  const r = await api("GET", "/student/materials");
  return h("div", null, h("h1", { text: "Materiallar" }), r.items.length
    ? h("ul", { class: "list" }, r.items.map((m) => h("li", { class: "item" }, h("h3", null, h("a", { href: `#/materials/${m.id}`, text: m.title })),
      m.description ? h("div", { class: "muted", text: m.description }) : null, m.category ? badge(m.category) : null)))
    : card(null, h("p", { class: "muted", text: "Sizning guruhingizga hali material biriktirilmagan." })));
});
route("/materials/:id", async ({ id }) => {
  const m = await api("GET", `/student/materials/${id}`);
  return h("div", null, h("a", { class: "btn ghost sm", href: "#/materials" }, icon("arrow-left"), h("span", { class: "lbl-t", text: "Materiallar" })), h("h1", { text: m.title }),
    card(null, m.description ? h("p", { class: "muted", text: m.description }) : null, m.body_format === "blocks" ? blockView(m.blocks) : richView(m.body, m.body_format), mediaGallery(m.media)));
});
route("/lessons/:id", async ({ id }) => {
  const l = await api("GET", `/student/lessons/${id}`);
  const doneBtn = h("button", { class: "btn ok", type: "button", disabled: l.done, text: l.done ? "O'qilgan ✓" : "O'qib bo'ldim", onclick: async () => {
    try { await api("POST", `/student/lessons/${id}/complete`); setRich(doneBtn, "O'qilgan ✓"); doneBtn.disabled = true; toast("Dars o'qilgan deb belgilandi.", "ok"); } catch (e) { fail(e); } } });
  return h("div", null, h("a", { class: "btn ghost sm", href: "#/lessons" }, icon("arrow-left"), h("span", { class: "lbl-t", text: "Darslar" })), h("h1", { text: l.title }), card(null, l.description ? h("p", { class: "muted", text: l.description }) : null, l.body_format === "blocks" ? blockView(l.blocks) : richView(l.body, l.body_format), mediaGallery(l.media)), h("div", { class: "row" }, doneBtn,
    l.has_mini_test ? h("button", { class: "btn", type: "button", text: "Mini-testni boshlash", onclick: () => startAttempt({ kind: "practice", lesson_id: +id }) }) : null));
});

/* ---------- to'lov va davomat ---------- */
route("/finance", async () => {
  const r = await api("GET", "/student/finance");
  const root = h("div", null, h("h1", { text: "To'lovlarim" }));
  if (!r.items.length) return h("div", null, root, card(null, h("p", { class: "muted", text: "Shartnoma topilmadi." })));
  for (const c of r.items) {
    const payable = c.payable_uzs, paid = c.paid_uzs - c.reversed_uzs, pct = payable ? Math.min(100, Math.round(100 * paid / payable)) : 100;
    const bar = h("div", { class: "bar", role: "progressbar", "aria-valuenow": pct, "aria-valuemin": 0, "aria-valuemax": 100 }, h("span"));
    bar.firstChild.style.width = pct + "%";
    root.append(card(`Shartnoma ${c.contract_number}`, h("div", { class: "muted", text: `${c.course_name} · ${c.branch_name}` }),
      h("div", { class: "grid", }, stat("Shartnoma summasi", uzs(c.total_amount_uzs), c.discount_uzs ? `Chegirma: ${uzs(c.discount_uzs)}` : null), stat("To'langan", uzs(paid), null, "ok"), stat("Qoldiq", uzs(c.balance_uzs), null, c.balance_uzs > 0 ? "warn" : "ok")),
      bar, h("h3", { text: "To'lovlar tarixi" }),
      table(["Sana", "Summa", "Usul", "Chek", "Qaytarilgan"], c.payments.map((p) => [fmtD(p.received_date), uzs(p.amount_uzs), { cash: "Naqd", bank_transfer: "Bank", other: "Boshqa" }[p.method] || p.method, p.receipt_no || "—", p.reversed_uzs ? uzs(p.reversed_uzs) : "—"]), "To'lovlar yo'q")));
  }
  return root;
});
route("/attendance", async () => {
  const r = await api("GET", "/student/attendance");
  return h("div", null, h("h1", { text: "Davomat" }), h("div", { class: "grid" }, stat("Qatnashish", r.percent == null ? "—" : r.percent + "%", `${r.present} / ${r.total} dars`)),
    card(null, table(["Sana", "Holat", "Izoh"], r.items.map((a) => [fmtD(a.lesson_date), statusBadge(a.status), a.note || ""]), "Davomat hali kiritilmagan")));
});


/* ---------- biletlar (REF-01) ---------- */
route("/tickets", async () => {
  const r = await api("GET", "/student/tickets");
  const sim = card("Imtihon simulyatori — haqiqiy nazariy imtihon (B toifa)", h("p", { class: "muted", text: "Bazadan tasodifiy tanlangan savollar bilan imtihon sharoitida ishlang." }),
    h("ul", { class: "rules" }, ["20 ta test savoli, har birida 2–7 ta javob varianti, faqat bittasi to'g'ri", "Imtihon vaqti — 25 daqiqa; vaqt tugasa test o'zi yakunlanadi",
      "Har savolga faqat bir marta javob beriladi: to'g'ri yoki noto'g'riligi izoh bilan darhol ko'rinadi, javobni o'zgartirib bo'lmaydi",
      "18 yoki undan ko'p to'g'ri javob — O'tdi, aks holda — Yiqildi"].map((t) => h("li", { text: t }))),
    h("button", { class: "btn", type: "button", text: "Imtihonni boshlash", onclick: () => confirmBox("Imtihonni boshlaysizmi?", "20 ta savol, 25 daqiqa. Taymer boshlangach to'xtamaydi.", "Boshlash", () => startAttempt({ kind: "practice", mode: "simulator" }), "") }));
  return h("div", null, h("h1", { text: "Biletlar" }), sim, r.items.length
    ? card("Tayyor biletlar", table(["Bilet", "Savollar", "Eng yaxshi natija", ""], r.items.map((t) => [h("div", null, h("strong", { text: t.title }), t.category ? h("div", { class: "muted", text: t.category }) : null),
      t.question_count, t.best_score == null ? "—" : `${t.best_score} / ${t.question_count} (${t.tries} urinish)`,
      h("button", { class: "btn sm", type: "button", text: "Boshlash", onclick: () => startAttempt({ kind: "practice", ticket_id: t.id }) })])))
    : card("Tayyor biletlar", h("p", { class: "muted", text: "Hozircha biletlar nashr qilinmagan." })));
});

/* ---------- xatolarim (REF-04): faqat qolgan xatolar; to'g'ri yechilgan savol ro'yxatdan o'zi chiqib ketadi ---------- */
route("/mistakes", async () => {
  const r = await api("GET", "/student/mistakes" + qs({ status: "active", limit: 100 }));
  const need = r.items[0] ? r.items[0].needed : 3;
  return h("div", null, h("div", { class: "row between" }, h("h1", { text: "Xatolarim" }),
    r.active ? h("button", { class: "btn", type: "button", text: "Xatolar ustida mashq", onclick: () => startAttempt({ kind: "practice", count: 10, mistakes_only: true }) }) : null),
    card(null, h("p", { class: "muted", text: r.active ? `Qolgan xatolar: ${r.active}. Savolga ketma-ket ${need} marta to'g'ri javob bersangiz, u ro'yxatdan o'chadi.` : "" }),
      table(["Savol", "Mavzu", "Xatolar", "Ketma-ket to'g'ri", "So'nggi xato", ""], r.items.map((m) => [h("div", null, trunc(locQ(m).text, 120), mediaView(m.media, { small: true })), m.topic, m.wrong_count,
        `${m.consecutive_correct} / ${m.needed}`, fmtD(m.last_wrong_at), m.available ? h("button", { class: "btn ghost sm", type: "button", text: "Izoh", onclick: () => explainMistake(m.question_id).catch(fail) }) : ""]), "Xato qolmadi — siz kuchlisiz 😎")));
});

/* ---------- saqlangan savollar: belgilab qo'yilgan savollar + shaxsiy izoh ---------- */
route("/saved", async () => {
  const r = await api("GET", "/student/bookmarks");
  const root = h("div", null, h("div", { class: "row between" }, h("h1", { text: "Saqlangan savollar" }),
    r.total ? h("button", { class: "btn", type: "button", text: "Saqlanganlardan mashq", onclick: () => startAttempt({ kind: "practice", count: Math.min(50, Math.max(5, r.total)), saved_only: true }) }) : null));
  if (!r.total) { root.append(card(null, h("p", { class: "muted", text: "Hali savol saqlamadingiz. Test paytida savol ostidagi «☆ Saqlash» tugmasini bosing — murakkab savollar shu yerda yig'iladi." }))); return root; }
  if (r.total < 5) root.append(h("p", { class: "muted", text: "Mashq boshlash uchun kamida 5 ta savol saqlang (kam bo'lsa, ro'yxat tasodifiy savollar bilan to'ldirilmaydi)." }));
  for (const it of r.items) {
    const note = h("textarea", { rows: 2, maxlength: 500, placeholder: "Shaxsiy izoh (masalan: qoidani eslab qolish usuli)…", text: it.note || "" });
    note.value = it.note || "";
    const box = card(null, h("div", { class: "row between" }, h("strong", { text: trunc(locQ(it).text, 160) }), badge(it.topic)), note,
      h("div", { class: "row", style: "margin-top:8px" },
        h("button", { class: "btn sm", type: "button", text: "Izohni saqlash", onclick: async () => { try { await api("PUT", `/student/bookmarks/${it.question_id}`, { note: note.value }); toast("Saqlandi.", "ok"); } catch (e) { fail(e); } } }),
        h("button", { class: "btn ghost sm", type: "button", text: "Olib tashlash", onclick: async () => { try { await api("DELETE", `/student/bookmarks/${it.question_id}`); box.remove(); toast("Olib tashlandi.", "ok"); } catch (e) { fail(e); } } })));
    root.append(box);
  }
  return root;
});

/* ---------- reyting (Duolingo uslubida: top 50). 1-3 o'rin alohida animatsiyali fon, 4-10 o'rin alohida fon ---------- */
const tierOf = (rank) => (rank === 1 ? "lb-r1" : rank === 2 ? "lb-r2" : rank === 3 ? "lb-r3" : rank <= 10 ? "lb-top10" : "");
function boardRow(x, label) {
  const medal = x.rank === 1 ? "👑" : x.rank === 2 ? "🥈" : x.rank === 3 ? "🥉" : String(x.rank);
  return h("li", { class: ["lb-row", tierOf(x.rank), x.me ? "me" : ""].filter(Boolean).join(" ") },
    x.rank === 1 ? h("span", { class: "lb-sparks", "aria-hidden": "true" }, [0, 1, 2, 3, 4, 5, 6, 7].map(() => h("i", { text: "✦" }))) : null,
    h("span", { class: "lb-rank", text: medal, "aria-label": `${x.rank}-o'rin` }),
    avatarEl(x.avatar, x.name, x.rank === 1 ? "lg" : "md"),
    h("span", { class: "lb-name" }, h("strong", { text: x.name + (label ? " (siz)" : "") }), x.group ? h("small", { text: x.group }) : null),
    x.idle_days ? h("span", { class: "lb-idle", title: `${x.idle_days} kundan beri faol emas: ball kamaymoqda`, text: `💤 ${x.idle_days} kun` }) : null,
    h("span", { class: "lb-pts", text: `${x.points} XP` }));
}
function boardTable(r) {
  const rows = r.items.map((x) => boardRow(x));
  const mine = r.me && !r.items.some((x) => x.me) ? boardRow(r.me, true) : null;
  return rows.length ? h("ol", { class: "lb" }, rows, mine) : h("p", { class: "muted", text: "Reyting hozircha bo'sh. Testni kamida 50% yechib, birinchi bo'lib topga chiqing! 🏆" });
}
route("/leaderboard", async () => {
  const st = { scope: "group", period: "week" }, box = h("div"), head = h("div"), note = h("p", { class: "muted small" });
  const load = async () => {
    try {
      const r = await api("GET", "/student/leaderboard" + qs(st));
      clear(head).append(h("div", { class: "row between" }, h("strong", { text: r.title }), h("span", { class: "badge ok", text: `${st.period === "week" ? "Haftalik" : "Umumiy"} ballingiz: ${r.my_points} XP` })),
        st.period === "all" && r.my_idle_days > r.grace_days ? h("div", { class: "lb-warn", role: "status", text: `💤 Siz ${r.my_idle_days} kundan beri faol emassiz — umumiy ballingiz kamaymoqda (jami −${r.my_lost} ball). Bugun savol yechib, pasayishni to'xtating!` }) : null);
      clear(box).append(boardTable(r), h("p", { class: "muted", text: r.me ? `Sizning o'rningiz: ${r.me.rank} / ${r.total}` : "Siz hali bu ro'yxatda ball ishlamagansiz — savol yechib reytingga kiring." }));
    } catch (e) { clear(head); clear(box).append(h("p", { class: "muted", text: e.message || "Reyting mavjud emas." })); }
    note.textContent = st.period === "week"
      ? "Shu hafta: ballar har dushanba 0 dan boshlanadi va umumiy ballingizga ta'sir qilmaydi."
      : "Hammasi: umumiy ball. Faol bo'lmasangiz ball kamayadi: 2 kun kechiriladi, keyin har kuni ~3% (kamida 3 ball) ayriladi.";
  };
  const seg = (key, opts) => h("div", { class: "seg", role: "group" }, opts.map(([v, label, ic]) =>
    h("button", { class: "btn ghost sm no-ic" + (st[key] === v ? " on" : ""), type: "button", "aria-pressed": String(st[key] === v), onclick: () => { st[key] = v; draw(); load(); } }, icon(ic), h("span", { class: "lbl-t", text: label }))));
  const bar = h("div", { class: "lb-bar" });
  const draw = () => clear(bar).append(
    seg("scope", [["group", "Guruhim", "users-three"], ["branch", "Filialim", "buildings"], ["all", "Umumiy", "globe"]]),
    seg("period", [["week", "Shu hafta", "calendar-blank"], ["all", "Hammasi", "trophy"]]));
  draw(); await load();
  const rules = h("details", { class: "lb-rules" }, h("summary", null, icon("info"), h("span", { text: "Ball hisoblash qoidalari" })), note,
    h("p", { text: "Ball: faqat tugatilgan va kamida 50% to'g'ri yechilgan testda, har bir to'g'ri javobga +1 (bir savol bir kunda 1 marta). Testni boshlash yoki 50% dan past natija — ball yo'q. Bonus: kuniga 100 ballga yetsangiz +10, 200 dan oshsangiz +30; jami 600 ballga yetsangiz +50 (bir marta)." }));
  return h("div", null, h("h1", { text: "Reyting" }), card(null, bar, head, box, rules));
});

/* ---------- tahlil va maqsadlar (REF-07/08/11) ---------- */
const LEVEL = { strong: ["Kuchli", "ok"], medium: ["O'rta", "warn"], weak: ["Zaif", "bad"], insufficient: ["Ma'lumot kam", ""] };
route("/analytics", async () => {
  const [ts, g, cal, rd] = await Promise.all([api("GET", "/student/topic-stats"), api("GET", "/student/goals"), api("GET", "/student/activity"), api("GET", "/student/readiness")]);
  const daily = input("number", g.daily_target, { min: 5, max: 200 }), weekly = input("number", g.weekly_target, { min: 5, max: 1400 });
  const rem = h("input", { type: "checkbox", checked: !!g.reminder_enabled });
  const examDate = input("date", g.exam_date || "", {});
  return h("div", null, h("h1", { text: "Tahlil va maqsadlar" }),
    h("div", { class: "grid two" }, readinessCard(rd), card("Faollik kalendari", calendarView(cal))),
    card("Mavzular kesimida", table(["Mavzu", "Javoblar", "To'g'rilik", "O'rtacha vaqt", "Daraja", ""], ts.topics.map((t) => [t.topic, t.answered, t.accuracy + "%", t.avg_seconds == null ? "—" : t.avg_seconds + " s",
      badge(LEVEL[t.level][0], LEVEL[t.level][1]), t.category_id ? h("button", { class: "btn ghost sm", type: "button", text: "Mashq", onclick: () => startAttempt({ kind: "practice", count: 10, category_ids: [t.category_id] }) }) : ""]), "Hali javoblar yo'q")),
    ts.top_mistakes.length ? card("Eng ko'p xato qilingan savollar", table(["Savol", "Mavzu", "Xatolar"], ts.top_mistakes.map((m) => [trunc(m.text, 120), m.topic, m.wrong_count]))) : null,
    card("Maqsadlarim", h("div", null, h("div", { class: "muted", text: `Ketma-ket kunlar: ${g.streak.current} 🔥 · eng yaxshisi: ${g.streak.best}` }),
      h("div", { class: "grid two" }, field("Kunlik maqsad (savol)", daily), field("Haftalik maqsad (savol)", weekly), field("Imtihon sanasi (ixtiyoriy)", examDate)),
      switchRow("Kunlik eslatma", "Kunlik maqsad bajarilmaganda eslatma ko'rsatiladi", rem),
      h("div", { style: "margin-top:10px" }, h("button", { class: "btn", type: "button", text: "Saqlash", onclick: async () => {
        try { await api("PUT", "/student/goals", { daily_target: +daily.value, weekly_target: +weekly.value, reminder_enabled: rem.checked, exam_date: examDate.value || null }); toast("Saqlandi.", "ok"); } catch (e) { fail(e); } } })))));
});

/* ---------- yo'l belgilari kutubxonasi (REF-09) ---------- */
route("/signs", async () => {
  const st = { group: "", q: "" }, box = h("div"), groupSel = select([{ value: "", label: "Barcha guruhlar" }], ""), search = input("search", "", { placeholder: "Nomi yoki ma'nosi…" });
  const load = async () => {
    const r = await api("GET", "/student/signs" + qs({ group_name: st.group, q: st.q }));
    if (groupSel.options.length === 1) { r.groups.forEach((g) => groupSel.append(h("option", { value: g, text: g }))); }
    clear(box).append(r.items.length ? h("div", { class: "signs" }, r.items.map((x0) => { const x = locSign(x0); return h("button", { class: "sign", type: "button", onclick: () => openSign(x.id).catch(fail) },
      mediaView(x.media, { small: true }) || h("div", { class: "noimg", text: "🚧" }), h("strong", { text: (x.code ? x.code + " " : "") + x.name }), h("small", { class: "muted", text: x.group_name }))})) : h("p", { class: "muted", text: "Belgi topilmadi." }));
  };
  async function openSign(id) {
    const d = locSign(await api("GET", `/student/signs/${id}`));
    modal(`${d.code ? d.code + " · " : ""}${d.name}`, h("div", null, mediaView(d.media), h("p", null, h("strong", { text: "Ma'nosi: " }), d.meaning),
      d.usage_note ? h("p", null, h("strong", { text: "Qo'llanilishi: " }), d.usage_note) : null,
      d.similar.length ? h("div", null, h("strong", { text: "O'xshash belgilar (farqlang):" }), h("div", { class: "gallery" }, d.similar.map((x) => h("div", { class: "thumb" }, mediaView(x.media, { small: true }), h("small", { text: x.name }))))) : null), [
      { label: "Yopish", kind: "ghost", onClick: () => {} },
      ...(d.question_ids.length ? [{ label: "Shu belgi bo'yicha test", onClick: () => startAttempt({ kind: "practice", sign_id: id }) }] : []),
    ], { wide: true });
  }
  const langSel = select([{ value: "lotin", label: "O'zbekcha (lotin)" }, { value: "krill", label: "Ўзбекча (кирилл)" }, { value: "rus", label: "Русский" }], getLang());
  langSel.addEventListener("change", () => { setLang(langSel.value); load().catch(fail); });
  groupSel.addEventListener("change", () => { st.group = groupSel.value; load().catch(fail); });
  let t; search.addEventListener("input", () => { clearTimeout(t); t = setTimeout(() => { st.q = search.value.trim(); load().catch(fail); }, 300); });
  await load();
  return h("div", null, h("h1", { text: "Yo'l belgilari" }), h("div", { class: "row", style: "margin-bottom:12px" }, h("a", { class: "btn", href: "#/signs/cards", text: "Kartochkalar" }), h("a", { class: "btn ghost", href: "#/signs/quiz", text: "Mini-test" })),
    card(null, h("div", { class: "row" }, search, groupSel, langSel), box));
});
