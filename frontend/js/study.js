"use strict";
/* O'quvchi uchun o'quv vositalari: variant izohlari (O-03), «Savolda muammo bor» (O-05), belgi flashcard'lari va mini-test (O-04).
   Bu vositalar XP/ball bermaydi. */

/* ---- savol tili: o'zbek (lotin) asosiy; kirill va rus tarjimasi bo'lsa tanlash mumkin ---- */
const LANG_LABEL = { lotin: "O'zbekcha", krill: "Ўзбекча", rus: "Русский" };
function getLang() { try { return localStorage.getItem("bam_lang") || "lotin"; } catch (_) { return "lotin"; } }
function setLang(l) { try { localStorage.setItem("bam_lang", l); } catch (_) {} }
/* q: {text, options?, explanation?, i18n?} -> tanlangan tildagi ko'rinish (tarjima yo'q bo'lsa asosiy til) */
function locQ(q) {
  const t = q.i18n && q.i18n[getLang()];
  if (!t) return { text: q.text, options: q.options, explanation: q.explanation };
  return { text: t.text || q.text, options: q.options ? q.options.map((o, i) => ({ ...o, text: (t.options && t.options[i]) || o.text })) : q.options,
    explanation: t.explanation ? t.explanation : q.explanation };
}
function langBar(q, redraw) {
  if (!q || !q.i18n || !Object.keys(q.i18n).length) return null;
  const cur = getLang(), langs = ["lotin", ...Object.keys(q.i18n)];
  return h("div", { class: "langbar", role: "group", "aria-label": "Savol tili" }, langs.map((l) => h("button", { type: "button", class: "chip" + (l === (q.i18n[cur] || cur === "lotin" ? cur : "lotin") ? " on" : ""), "aria-pressed": l === cur, text: LANG_LABEL[l], onclick: () => { setLang(l); redraw(); } })));
}
const locSign = (s) => { const t = s.i18n && s.i18n[getLang()]; return t ? { ...s, name: t.name || s.name, meaning: t.meaning || s.meaning, group_name: t.group || s.group_name, usage_note: t.usage_note || s.usage_note } : s; };

/* variant izohlari: tanlagan noto'g'ri variantingiz nega xato + qolgan variantlar */
function optionNotes(options, notes, selected, correct) {
  if (!notes || !Object.keys(notes).length) return null;
  const wrongSel = (selected || []).filter((k) => !(correct || []).includes(k) && notes[k]);
  const text = (k) => (options.find((o) => o.key === k) || {}).text || k;
  const rest = options.filter((o) => !(correct || []).includes(o.key) && notes[o.key] && !wrongSel.includes(o.key));
  return h("div", { class: "opt-notes" },
    wrongSel.map((k) => h("div", { class: "opt-note mine" }, h("strong", { text: `Tanlagan javobingiz («${text(k)}») nega noto'g'ri: ` }), notes[k])),
    rest.length ? h("details", null, h("summary", { text: "Boshqa variantlar nega noto'g'ri" }),
      rest.map((o) => h("div", { class: "opt-note" }, h("strong", { text: `«${o.text}»: ` }), notes[o.key]))) : null);
}

const REPORT_REASONS = [{ value: "wrong_answer", label: "To'g'ri javob noto'g'ri ko'rsatilgan" }, { value: "unclear", label: "Savol tushunarsiz" },
  { value: "image", label: "Rasm bilan muammo" }, { value: "typo", label: "Imlo / xato yozilgan" }, { value: "other", label: "Boshqa" }];
function reportModal(qid) {
  const reason = select(REPORT_REASONS, "wrong_answer"), note = h("textarea", { maxlength: 500, placeholder: "Qisqacha izoh (ixtiyoriy)", style: "min-height:80px" });
  modal("Savolda muammo bor", h("div", null, field("Nima muammo?", reason), field("Izoh", note), h("p", { class: "muted small", text: "Xabar ustoz/ma'muriyatga boradi. U ball yoki natijangizga ta'sir qilmaydi." })), [
    { label: "Bekor qilish", kind: "ghost", onClick: () => {} },
    { label: "Yuborish", onClick: async () => { await api("POST", `/student/questions/${qid}/report`, { reason: reason.value, comment: note.value.trim() || null }); toast("Rahmat! Xabaringiz yuborildi.", "ok"); } }]);
}
const reportBtn = (qid, cls = "btn ghost sm") => (state.user.role === "student" ? h("button", { class: cls, type: "button", text: "⚑ Muammo bor", onclick: () => reportModal(qid) }) : null);

/* O-03: xato qilingan savol izohi */
async function explainMistake(qid) {
  const d = await api("GET", `/student/mistakes/${qid}/explain`);
  let close = () => {};
  const L = locQ(d);
  close = modal("Xato tahlili", h("div", null, langBar(d, () => { close(); explainMistake(qid).catch(fail); }), h("p", { class: "qtext", text: L.text }), mediaView(d.media, { small: true }),
    L.options.map((o) => h("div", { class: "rev-opt " + (d.correct.includes(o.key) ? "is-correct" : "") },
      (d.correct.includes(o.key) ? "✓ " : "• ") + o.text, d.option_notes[o.key] ? h("div", { class: "opt-note", text: d.option_notes[o.key] }) : null)),
    L.explanation ? h("div", { class: "explain", text: L.explanation }) : null,
    d.reference ? h("p", { class: "muted small", text: "Manba: " + d.reference }) : null,
    d.lessons.length ? h("div", { style: "margin-top:10px" }, h("strong", { text: "Mavzuni qayta o'qing: " }), d.lessons.map((l) => h("a", { class: "btn ghost sm", href: `#/lessons/${l.id}`, text: l.title, onclick: () => close() }))) : null), [
    { label: "Yopish", kind: "ghost", onClick: () => {} }], { wide: true });
}

/* O-04: flashcard'lar */
route("/signs/cards", async () => {
  const d = await api("GET", "/student/signs/deck" + qs({ limit: 20 }));
  const root = h("div", null, h("a", { class: "btn ghost sm", href: "#/signs" }, icon("arrow-left"), h("span", { class: "lbl-t", text: "Yo'l belgilari" })), h("h1", { text: "Belgi kartochkalari" }));
  if (!d.cards.length) return (root.append(card(null, h("p", { class: "muted", text: "Hozircha kartochka yo'q." }))), root);
  let i = 0, flipped = false, known = 0;
  const box = h("div");
  const draw = () => {
    if (i >= d.cards.length) {
      clear(box).append(card(null, h("h2", { text: "Tamom! 🎉" }), h("p", { text: `${d.cards.length} ta kartochkadan ${known} tasini bildingiz.` }),
        h("div", { class: "row" }, h("button", { class: "btn", type: "button", text: "Yana", onclick: () => go("/signs/cards") }), h("a", { class: "btn ghost", href: "#/signs/quiz", text: "Mini-test" }))));
      return;
    }
    const c = locSign(d.cards[i]);
    const front = h("div", { class: "flash-face" }, mediaView(c.media) || h("div", { class: "noimg", text: "🚧" }), h("p", { class: "muted", text: "Bu qanday belgi? Javobni ko'rish uchun bosing." }));
    const back = h("div", { class: "flash-face" }, h("h2", { text: (c.code ? c.code + " " : "") + c.name }), h("p", { text: c.meaning }), h("small", { class: "muted", text: c.group_name }));
    clear(box).append(h("div", { class: "muted small", text: `${i + 1} / ${d.cards.length} · bugun takrorlash: ${d.due} · yangi: ${d.new} · o'zlashtirilgan: ${d.mastered}/${d.total}` }),
      h("button", { class: "flash", type: "button", "aria-label": flipped ? "Javob" : "Javobni ko'rish", onclick: () => { flipped = !flipped; draw(); } }, flipped ? back : front),
      flipped ? h("div", { class: "row" },
        h("button", { class: "btn bad", type: "button", text: "Bilmadim", onclick: () => rate(false) }),
        h("button", { class: "btn ok", type: "button", text: "Bildim", onclick: () => rate(true) })) : h("button", { class: "btn", type: "button", text: "Javobni ko'rish", onclick: () => { flipped = true; draw(); } }));
  };
  const rate = async (k) => { try { await api("POST", `/student/signs/${d.cards[i].id}/rate`, { known: k }); if (k) known++; i++; flipped = false; draw(); } catch (e) { fail(e); } };
  draw(); root.append(card(null, box)); return root;
});

/* O-04: mini-test — rasm bo'yicha nomini toping */
route("/signs/quiz", async () => {
  const d = await api("GET", "/student/signs/quiz" + qs({ n: 10 }));
  const root = h("div", null, h("a", { class: "btn ghost sm", href: "#/signs" }, icon("arrow-left"), h("span", { class: "lbl-t", text: "Yo'l belgilari" })), h("h1", { text: "Belgi mini-testi" }));
  let i = 0, score = 0, locked = false;
  const box = h("div");
  const draw = () => {
    if (i >= d.items.length) { clear(box).append(h("h2", { text: `${score} / ${d.items.length}` }), h("p", { class: "muted", text: score === d.items.length ? "Zo'r! Hammasini topdingiz." : "Qaytadan urinib ko'ring." }),
      h("div", { class: "row" }, h("button", { class: "btn", type: "button", text: "Yangi test", onclick: () => go("/signs/quiz") }), h("a", { class: "btn ghost", href: "#/signs/cards", text: "Kartochkalar" }))); return; }
    const it = d.items[i]; locked = false;
    clear(box).append(h("div", { class: "muted small", text: `${i + 1} / ${d.items.length}` }), h("div", { class: "quiz-img" }, mediaView(it.media) || h("div", { class: "noimg", text: "🚧" })),
      h("div", { class: "opts" }, it.options.map((o, k) => h("button", { type: "button", class: "opt", onclick: (ev) => pick(it, o, ev.currentTarget) }, h("span", { class: "mark", text: String.fromCharCode(65 + k) }), h("span", { text: locSign(o).name })))), h("div", { id: "qz-fb" }));
  };
  const pick = async (it, o, btn) => {
    if (locked) return; locked = true;
    try {
      const r = await api("POST", `/student/signs/${it.sign_id}/quiz-check`, { choice_id: o.id });
      if (r.correct) score++;
      btn.classList.add(r.correct ? "right" : "wrong");
      box.querySelectorAll(".opt").forEach((b) => { b.disabled = true; });
      const fb = $("#qz-fb", box); fb.className = "explain " + (r.correct ? "ok" : "bad");
      const A = locSign(r.answer); fb.append(h("strong", { text: r.correct ? "To'g'ri! " : `Noto'g'ri. Bu: ${(A.code ? A.code + " " : "") + A.name}. ` }), A.meaning, h("div", { class: "row", style: "margin-top:8px" }, h("button", { class: "btn", type: "button", text: i + 1 < d.items.length ? "Keyingi →" : "Natija", onclick: () => { i++; draw(); } })));
    } catch (e) { locked = false; fail(e); }
  };
  draw(); root.append(card(null, box)); return root;
});
