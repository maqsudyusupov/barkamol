"use strict";
/* Ustoz paneli: guruhlar, o'quvchilar, natijalar, davomat. Davomat paneli Boshqaruvchi uchun ham ishlatiladi. */

const ATT = [{ value: "present", label: "Keldi" }, { value: "absent", label: "Kelmadi" }, { value: "late", label: "Kechikdi" }, { value: "excused", label: "Sababli" }];
const fmtDur = (sec) => { sec = Math.max(0, Math.round(sec || 0)); const hh = Math.floor(sec / 3600), mm = Math.floor((sec % 3600) / 60);
  return hh ? `${hh} soat ${mm} daq` : mm ? `${mm} daq` : sec ? "1 daqiqadan kam" : "0"; };
const pct = (r) => (r ? `${r.score} / ${r.total}${r.passed == null ? "" : r.passed ? " ✓" : " ✗"}` : "—");

/* base: "/teacher" yoki "/founder" — ikkalasida ham GET/POST /attendance bor */
function attendancePanel(base, groupId) {
  const date = input("date", todayStr(), { max: todayStr() });
  const box = h("div"), saveBtn = h("button", { class: "btn", type: "button", text: "Saqlash" });
  let rows = [];
  const load = async () => {
    const r = await api("GET", `${base}/attendance` + qs({ group_id: groupId, lesson_date: date.value }));
    rows = r.items.map((s) => ({ s, sel: select(ATT, s.status || "present"), note: input("text", s.note || "", { placeholder: "Izoh", maxlength: 200 }) }));
    saveBtn.disabled = !rows.length;
    clear(box).append(table(["O'quvchi", "Holat", "Izoh"], rows.map((x) => [`${x.s.last_name} ${x.s.first_name}`, x.sel, x.note]), "Guruhda o'quvchi yo'q"));
  };
  date.addEventListener("change", () => load().catch(fail));
  saveBtn.addEventListener("click", async () => {
    saveBtn.disabled = true;
    try {
      const r = await api("POST", `${base}/attendance`, { group_id: +groupId, lesson_date: date.value, records: rows.map((x) => ({ student_id: x.s.student_id, status: x.sel.value, note: x.note.value.trim() || null })) });
      toast(r.changed ? `Davomat saqlandi (${r.changed} ta o'zgarish).` : "O'zgarish yo'q.", "ok"); load();
    } catch (e) { fail(e); } finally { saveBtn.disabled = false; }
  });
  const wrap = h("div", null, h("div", { class: "row" }, field("Dars sanasi", date), saveBtn), box);
  load().catch(fail);
  return wrap;
}

route("/", async () => {
  if (state.user.role !== "teacher") return false;
  const r = await api("GET", "/teacher/groups");
  const risk = await teacherRiskCard().catch(() => null);
  return h("div", null, h("h1", { text: "Mening guruhlarim" }), risk, r.items.length
    ? h("div", { class: "grid two" }, r.items.map((g) => h("section", { class: "card" }, h("h2", null, h("a", { href: `#/teacher/groups/${g.id}`, text: g.name })),
      h("div", { class: "muted", text: `${g.branch_name}${g.course_name ? " · " + g.course_name : ""}` }), h("div", { text: `O'quvchilar: ${g.members}` }),
      h("div", { class: "row", style: "margin-top:10px" }, h("a", { class: "btn sm", href: `#/teacher/groups/${g.id}`, text: "Ochish" })))))
    : card(null, h("p", { class: "muted", text: "Sizga hali guruh biriktirilmagan. Ma'muriyatga murojaat qiling." })));
});

route("/teacher/groups/:id", async ({ id }) => {
  return h("div", null, h("a", { class: "btn ghost sm", href: "#/" }, icon("arrow-left"), h("span", { class: "lbl-t", text: "Guruhlar" })), h("h1", { text: "Guruh" }), tabs([
    { label: "O'quvchilar", render: async () => {
      const students = await api("GET", `/teacher/groups/${id}/students`);   // har safar yangidan: davomat o'zgargan bo'lishi mumkin
      return card(null, table(["O'quvchi", "Faollik", "Telefon", "Kurs boshlangan", "So'nggi natija", "Test vaqti", "Davomat", ""],
      students.items.map((s) => [`${s.last_name} ${s.first_name}`, presence(s), s.phone || "—", fmtD(s.course_start_date), pct(s.last_result), fmtDur(s.time_spent && s.time_spent.total_sec), s.attendance_percent == null ? "—" : s.attendance_percent + "%",
        h("a", { class: "btn ghost sm", href: `#/teacher/students/${s.id}`, title: "Batafsil" }, icon("eye"), h("span", { class: "lbl-t", text: "Batafsil" }))]), "Guruhda o'quvchi yo'q")); } },
    { label: "Natijalar", render: async () => {
      const r = await api("GET", `/teacher/groups/${id}/results`);
      return card(null, table(["Sana", "O'quvchi", "Test", "Natija", "Holat", ""], r.items.map((a) => [fmtDT(a.submitted_at), `${a.last_name} ${a.first_name}`, a.test_title || KIND[a.kind] || a.kind,
        `${a.score} / ${a.total}`, a.passed == null ? badge("—") : a.passed ? badge("O'tdi", "ok") : badge("Yiqildi", "bad"), h("a", { class: "btn ghost sm", href: `#/teacher/review/${a.id}`, title: "Tahlil" }, icon("chart-bar"), h("span", { class: "lbl-t", text: "Tahlil" }))]), "Natijalar hali yo'q"));
    } },
    { label: "Xatolar", render: async () => {
      const r = await api("GET", `/teacher/groups/${id}/mistakes`);
      return h("div", null, card("O'quvchilar bo'yicha qolgan xatolar", table(["O'quvchi", "Qolgan xatolar", "Tozalangan", ""], r.students.map((s) => [`${s.last_name} ${s.first_name}`, s.active, s.mastered,
        h("a", { class: "btn ghost sm", href: `#/teacher/students/${s.id}`, title: "Batafsil" }, icon("eye"), h("span", { class: "lbl-t", text: "Batafsil" }))]), "Guruhda o'quvchi yo'q")),
        card("Guruhda eng ko'p xato qilingan savollar", h("p", { class: "muted small", text: "Savol ustiga bosing — to'g'ri javob, izoh va kim xato qilgani ko'rinadi." }),
          r.top_questions.length ? h("button", { class: "btn", type: "button", text: "▶ Shu savollarni birga yechish", onclick: () => startPractice({ source: "group_mistakes", group_id: +id, count: 20 }) }) : null,
          table(["Savol", "Mavzu", "O'quvchilar", "Xatolar"], r.top_questions.map((q) => [h("a", { href: `#/teacher/groups/${id}/q/${q.question_id}`, text: trunc(q.text, 110) }), q.topic, q.students, q.wrongs]), "Xatolar yo'q")));
    } },
    { label: "Xarita", render: () => heatmapTab("/teacher", id) },
    { label: "Reyting", render: async () => { const r = await api("GET", `/teacher/groups/${id}/leaderboard?period=week`); return card("Shu hafta (top 50)", boardTable(r)); } },
    { label: "Davomat", render: async () => card(null, attendancePanel("/teacher", id)) },
  ]));
});

const ATT_LABEL = { present: "Keldi", absent: "Kelmadi", late: "Kechikdi", excused: "Uzrli" };
route("/teacher/students/:id", async ({ id }) => {
  const r = await api("GET", `/teacher/students/${id}`);
  const s = r.student, st = r.stats;
  return h("div", null, h("button", { class: "btn ghost sm", type: "button", onclick: () => history.back() }, icon("arrow-left"), h("span", { class: "lbl-t", text: "Orqaga" })), h("h1", { text: `${s.last_name} ${s.first_name}` }),
    h("div", { class: "muted" }, `${s.phone || "telefon yo'q"} · kurs boshlangan: ${fmtD(s.course_start_date)} · `, presence(s)),
    h("div", { class: "grid", style: "margin-top:12px" }, stat("Urinishlar", st.attempts, `O'rtacha: ${st.average_percent}%`), stat("Imtihonlar", `${st.exams_passed} / ${st.exams}`, "o'tilgan / jami"),
      stat("Qolgan xatolar", r.mistakes_active, `tozalangan: ${r.mistakes_mastered}`), stat("Ball (hafta)", r.points.week, `jami: ${r.points.all} XP`),
      stat("Davomat", r.attendance.percent == null ? "—" : r.attendance.percent + "%", `${r.attendance.present} / ${r.attendance.total} dars`),
      stat("Test ishlagan vaqti", fmtDur(r.time_spent.total_sec), `7 kun: ${fmtDur(r.time_spent.week_sec)} · 30 kun: ${fmtDur(r.time_spent.month_sec)}`)),
    await notesCard(id),
    r.mistakes.length ? h("div", { class: "row", style: "margin-top:10px" }, h("button", { class: "btn", type: "button", text: "▶ Xatolari ustida birga ishlash", onclick: () => startPractice({ source: "student_mistakes", student_id: +id, count: 20 }) })) : null,
    r.mistakes.length ? card("Qolgan xatolari", table(["Savol", "Mavzu", "Xatolar", "So'nggi xato"], r.mistakes.map((m) => [trunc(m.text, 110), m.topic, m.wrong_count, fmtD(m.last_wrong_at)]))) : null,
    r.attendance.items.length ? card("Davomat tarixi", table(["Sana", "Holat", "Izoh"], r.attendance.items.slice(0, 30).map((a) => [fmtD(a.lesson_date), ATT_LABEL[a.status] || a.status, a.note || "—"]))) : null,
    st.weak_categories.length ? card("Qiyin mavzular", table(["Mavzu", "Javoblar", "To'g'rilik"], st.weak_categories.map((w) => [w.category, w.answered, w.accuracy + "%"]))) : null,
    card("Urinishlar tarixi", table(["Sana", "Tur", "Natija", "Holat", ""], r.history.items ? r.history.items.map(teacherAttemptRow) : r.history.map(teacherAttemptRow), "Urinish yo'q")));
});
function teacherAttemptRow(a) {
  const pass = a.passed == null ? badge("—") : a.passed ? badge("O'tdi", "ok") : badge("Yiqildi", "bad");
  return [fmtDT(a.submitted_at || a.started_at), KIND[a.kind] || a.kind, a.status === "scored" ? `${a.score} / ${a.total}` : "jarayonda", pass,
    a.status === "scored" ? h("a", { class: "btn ghost sm", href: `#/teacher/review/${a.id}`, title: "Tahlil" }, icon("chart-bar"), h("span", { class: "lbl-t", text: "Tahlil" })) : ""];
}

route("/teacher/review/:id", async ({ id }) => {
  const r = await api("GET", `/teacher/attempts/${id}`);
  return h("div", null, h("button", { class: "btn ghost sm", type: "button", onclick: () => history.back() }, icon("arrow-left"), h("span", { class: "lbl-t", text: "Orqaga" })), h("h1", { text: "Urinish tahlili" }),
    card(null, h("div", { class: "row between" }, h("div", null, h("div", { class: "score", text: `${r.score} / ${r.total}` }), h("div", { class: "muted", text: `${r.percent}% · ${fmtDT(r.submitted_at)}` })),
      r.passed == null ? null : h("div", { class: "verdict " + (r.passed ? "ok" : "bad"), text: r.passed ? "O'tdi" : "Yiqildi" }))),
    card("Javoblar", reviewList(r.review)));
});

route("/teacher/message", async () => {
  if (state.user.role !== "teacher") return false;
  const groups = (await api("GET", "/teacher/groups")).items;
  if (!groups.length) return card(null, h("p", { class: "muted", text: "Sizga guruh biriktirilmagan." }));
  const grp = select(groups.map((g) => ({ value: g.id, label: g.name })), groups[0].id);
  const title = input("text", "", { maxlength: 200 }), body = h("textarea", { maxlength: 4000 });
  const mp = mediaPicker([], { max: 5, kinds: ["image", "gif", "video"] });
  return h("div", null, h("h1", { text: "Guruhga xabar yuborish" }), card(null, field("Guruh", grp), field("Sarlavha", title), field("Matn", body), field("Rasm / GIF / video", mp.el),
    h("button", { class: "btn", type: "button", text: "Yuborish", onclick: async () => {
      try {
        const r = await api("POST", "/teacher/messages", { group_id: +grp.value, title: title.value.trim(), body: body.value.trim(), media_ids: mp.ids() });
        toast(`Yuborildi: ${r.recipients} ta o'quvchi.`, "ok"); go("/teacher/message");
      } catch (e) { fail(e); } } })));
});


/* ---------- guruh xatosi: savolni to'liq ko'rish ---------- */
route("/teacher/groups/:gid/q/:qid", async ({ gid, qid }) => {
  const q = await api("GET", `/teacher/groups/${gid}/questions/${qid}`);
  return h("div", null, h("a", { class: "btn ghost sm", href: `#/teacher/groups/${gid}` }, icon("arrow-left"), h("span", { class: "lbl-t", text: "Guruhga qaytish" })), h("h1", { text: "Savol tahlili" }),
    card(q.topic, h("p", { class: "qtext", text: q.text }), mediaView(q.media),
      h("div", { class: "review" }, q.options.map((o, i) => h("div", { class: "rev-opt " + (q.correct.includes(o.key) ? "is-correct" : "") },
        `${q.correct.includes(o.key) ? "✓" : "•"} ${String.fromCharCode(65 + i)}. ${o.text}`))),
      q.explanation ? h("div", { class: "explain", text: q.explanation }) : null,
      h("div", { class: "row", style: "margin-top:10px" }, h("button", { class: "btn", type: "button", text: "▶ Shu savolni yechib ko'rish", onclick: () => startPractice({ source: "question", group_id: +gid, question_id: +qid, count: 1 }) }))),
    card("Kim xato qilgan", table(["O'quvchi", "Xato soni", "Holat", ""], q.students.map((s) => [`${s.last_name} ${s.first_name}`, s.wrong_count,
      s.status === "active" ? badge("Hali xato", "bad") : badge("Tozalagan", "ok"), h("a", { class: "btn ghost sm", href: `#/teacher/students/${s.id}`, title: "Profil" }, icon("user-circle"), h("span", { class: "lbl-t", text: "Profil" }))]), "Hech kim")));
});

/* ---------- ustoz: o'quvchilar bilan birga test yechish (saqlanmaydi) ---------- */
let PRACTICE = null;
try { PRACTICE = JSON.parse(sessionStorage.getItem("bam_tp") || "null"); } catch (e) { PRACTICE = null; }
function savePractice() { try { sessionStorage.setItem("bam_tp", JSON.stringify(PRACTICE)); } catch (e) { /* ixtiyoriy */ } }
async function startPractice(req) {
  try {
    const r = await api("POST", "/teacher/practice", req);
    PRACTICE = { qs: r.questions, i: 0, res: {}, label: req.source }; savePractice(); go("/teacher/practice/run");
  } catch (e) { fail(e); }
}
route("/teacher/practice", async () => {
  if (state.user.role !== "teacher") return false;
  const [groups, tickets, cats] = await Promise.all([api("GET", "/teacher/groups"), api("GET", "/content/tickets?status=published&limit=50"), api("GET", "/content/categories")]);
  const src = select([{ value: "bank", label: "Savollar bazasi (tasodifiy)" }, { value: "group_mistakes", label: "Guruhning eng ko'p xatolari" }, { value: "ticket", label: "Tayyor bilet" }], "group_mistakes");
  const grp = select(groups.items.map((g) => ({ value: g.id, label: g.name })), groups.items[0] && groups.items[0].id);
  const tk = select(tickets.items.map((t) => ({ value: t.id, label: t.title })), tickets.items[0] && tickets.items[0].id);
  const cat = select([{ value: "", label: "Barcha mavzular" }, ...cats.items.map((c) => ({ value: c.id, label: c.name }))], "");
  const cnt = select([5, 10, 15, 20, 30, 40].map((n) => ({ value: n, label: `${n} ta` })), 10);
  const fG = field("Guruh", grp), fT = field("Bilet", tk), fC = field("Mavzu", cat), fN = field("Savollar soni", cnt);
  const sync = () => { fG.hidden = src.value !== "group_mistakes"; fT.hidden = src.value !== "ticket"; fC.hidden = src.value !== "bank"; fN.hidden = src.value === "ticket"; };
  src.addEventListener("change", sync); sync();
  return h("div", null, h("h1", { text: "Test yechish" }),
    card(null, h("p", { class: "muted", text: "O'quvchilar bilan birga savollarni yeching va xatolarni tushuntiring. Natijalar saqlanmaydi, reytingga ta'sir qilmaydi." }),
      field("Manba", src), fG, fT, fC, fN,
      h("button", { class: "btn", type: "button", text: "Boshlash", onclick: () => startPractice({ source: src.value, group_id: grp.value ? +grp.value : null, ticket_id: tk.value ? +tk.value : null,
        category_ids: cat.value ? [+cat.value] : null, count: +cnt.value }) })));
});
route("/teacher/practice/run", async () => {
  if (state.user.role !== "teacher") return false;
  if (!PRACTICE || !PRACTICE.qs || !PRACTICE.qs.length) { go("/teacher/practice"); return h("div"); }
  const P = PRACTICE, root = h("div"), head = h("div", { class: "card" }), body = h("section", { class: "card" }), foot = h("div", { class: "row", style: "margin-top:10px" });
  let pending = [], busy = false;
  const draw = () => {
    if (P.i >= P.qs.length) { drawEnd(); return; }
    const q = P.qs[P.i], done = P.res[q.question_id];
    const sel = new Set(done ? done.selected : pending);
    clear(head).append(h("div", { class: "row between" }, h("strong", { text: `Savol ${P.i + 1} / ${P.qs.length}` }), h("span", { class: "muted", text: q.topic || "" })),
      h("div", { class: "bar" }, h("span", { style: `width:${Math.round(100 * P.i / P.qs.length)}%` })));
    clear(body).append(h("p", { class: "qtext", text: q.text }), mediaView(q.media),
      h("div", { class: "opts" }, q.options.map((o, i) => {
        const isSel = sel.has(o.key), right = done && done.correct.includes(o.key);
        return h("button", { type: "button", class: ["opt", q.multi ? "multi" : "", isSel ? "sel" : "", right ? "right" : "", done && isSel && !right ? "wrong" : ""].join(" "), disabled: !!done || busy,
          onclick: () => { if (q.multi) { pending = pending.includes(o.key) ? pending.filter((k) => k !== o.key) : [...pending, o.key]; draw(); } else check(q, [o.key]); } },
          h("span", { class: "mark", text: right ? "✓" : done && isSel ? "✗" : isSel ? "✓" : String.fromCharCode(65 + i) }), h("span", { text: o.text }));
      })),
      done ? h("div", { class: "explain " + (done.is_correct ? "ok" : "bad"), role: "status" }, h("strong", { text: done.is_correct ? "To'g'ri! " : "Noto'g'ri. " }),
        done.is_correct ? "" : `To'g'ri javob: ${q.options.filter((o) => done.correct.includes(o.key)).map((o) => o.text).join(", ")}. `, done.explanation || "") : null);
    clear(foot).append(!done && q.multi ? h("button", { class: "btn", type: "button", disabled: !pending.length || busy, text: "Javobni tasdiqlash", onclick: () => check(q, pending) }) : null,
      h("button", { class: "btn" + (P.i === P.qs.length - 1 ? " ok" : ""), type: "button", disabled: !done, text: P.i === P.qs.length - 1 ? "Yakunlash" : "Keyingi →", onclick: () => { P.i++; pending = []; savePractice(); draw(); window.scrollTo({ top: 0 }); } }),
      h("button", { class: "btn ghost", type: "button", text: "Chiqish", onclick: () => go("/teacher/practice") }));
  };
  async function check(q, selected) {
    busy = true;
    try { const r = await api("POST", "/teacher/practice/check", { question_id: q.question_id, selected }); P.res[q.question_id] = { ...r, selected }; savePractice(); }
    catch (e) { fail(e); } finally { busy = false; draw(); }
  }
  function drawEnd() {
    const ok = P.qs.filter((q) => P.res[q.question_id] && P.res[q.question_id].is_correct).length, bad = P.qs.filter((q) => P.res[q.question_id] && !P.res[q.question_id].is_correct);
    clear(head).append(h("strong", { text: "Mashq yakunlandi" }));
    clear(body).append(h("div", { class: "res-grid" }, h("div", { class: "res-box ok" }, h("b", { text: ok }), h("span", { text: "To'g'ri" })),
      h("div", { class: "res-box bad" }, h("b", { text: P.qs.length - ok }), h("span", { text: "Xato / javobsiz" })), h("div", { class: "res-box" }, h("b", { text: `${Math.round(100 * ok / P.qs.length)}%` }), h("span", { text: "Natija" }))),
      bad.length ? h("div", { class: "review" }, h("h3", { text: "Xato qilingan savollar" }), bad.map((q) => h("div", { class: "item wrong" }, h("strong", { text: q.text }), mediaView(q.media, { small: true }),
        q.options.map((o) => h("div", { class: "rev-opt " + (P.res[q.question_id].correct.includes(o.key) ? "is-correct" : P.res[q.question_id].selected.includes(o.key) ? "is-wrong" : ""), text: (P.res[q.question_id].correct.includes(o.key) ? "✓ " : P.res[q.question_id].selected.includes(o.key) ? "✗ " : "• ") + o.text })),
        P.res[q.question_id].explanation ? h("div", { class: "explain", text: P.res[q.question_id].explanation }) : null))) : h("p", { class: "muted", text: "Hammasi to'g'ri 🔥" }));
    clear(foot).append(h("button", { class: "btn", type: "button", text: "Qaytadan", onclick: () => { P.i = 0; P.res = {}; savePractice(); draw(); } }), h("button", { class: "btn ghost", type: "button", text: "Yangi mashq", onclick: () => go("/teacher/practice") }));
  }
  root.append(h("h1", { text: "Test yechish" }), head, body, foot); draw();
  return root;
});
