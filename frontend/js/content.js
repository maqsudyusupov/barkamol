"use strict";
/* Kontent boshqaruvi (Boshqaruvchi va Ustoz): savollar banki, testlar, darslar. */

const CONTENT_STATUS_OPTIONS = [{ value: "", label: "Barcha holatlar" }, { value: "draft", label: "Qoralama" }, { value: "pending", label: "Tasdiq kutmoqda" },
  { value: "published", label: "Nashr qilingan" }, { value: "archived", label: "Arxiv" }];
const isFounder = () => ["founder", "developer"].includes(state.user.role);
const isDeveloper = () => state.user.role === "developer";
const TRASH_KIND = { questions: "question", tests: "test", lessons: "lesson", materials: "material", tickets: "ticket", signs: "sign" };
const LETTERS = "ABCDEFGH";

/* kontent holatini o'zgartirish tugmalari (savol/test/dars uchun umumiy) */
function statusButtons(kind, item, reload) {
  const base = `/content/${kind}/${item.id}/status`;
  const set = async (status, okMsg) => {
    try { await api("POST", base, { status }); toast(okMsg, "ok"); reload(); } catch (e) { fail(e); }
  };
  const btn = (label, status, msg, cls = "ghost") => h("button", { class: `btn sm ${cls}`, type: "button", text: label, onclick: () => set(status, msg) });
  const out = [];
  if (isFounder()) {
    if (item.status === "draft") out.push(btn("Nashr qilish", "published", "Nashr qilindi.", "ok"));
    if (item.status === "pending") out.push(btn("Tasdiqlash", "published", "Tasdiqlandi va nashr qilindi.", "ok"), btn("Qaytarish", "draft", "Qoralamaga qaytarildi."));
    if (item.status === "published") out.push(btn("Arxivlash", "archived", "Arxivlandi."));
    if (item.status === "archived") out.push(btn("Qoralamaga", "draft", "Qoralamaga qaytarildi."));
  } else if (item.status === "draft") {
    // Ustoz: avval to'g'ridan-to'g'ri nashr qilishni sinaydi (Boshqaruvchi ruxsat bergan bo'lsa), bo'lmasa tasdiqqa yuboradi
    out.push(h("button", { class: "btn sm ok", type: "button", text: "Nashr / tasdiqqa yuborish", onclick: async () => {
      try { await api("POST", base, { status: "published" }); toast("Nashr qilindi.", "ok"); }
      catch (e) {
        if (e.code === "approval_required") {
          try { await api("POST", base, { status: "pending" }); toast("Boshqaruvchi tasdig'iga yuborildi.", "ok"); } catch (e2) { fail(e2); return; }
        } else { fail(e); return; }
      }
      reload();
    } }));
  } else if (item.status === "pending") out.push(btn("Qaytarib olish", "draft", "Qoralamaga qaytarildi."));
  if (TRASH_KIND[kind]) out.push(h("button", { class: "btn sm danger", type: "button", text: "O'chirish", onclick: () => confirmBox("Savatga o'chirish",
    "Element savatga tushadi va o'quvchilarga ko'rinmay qoladi. Keyin uni savatdan tiklash mumkin.", "O'chirish",
    async () => { await api("POST", "/content/trash/delete", { kind: TRASH_KIND[kind], id: item.id }); toast("Savatga o'chirildi.", "ok"); reload(); }, "danger") }));
  return out;
}

async function loadCategories() { return (await api("GET", "/content/categories")).items; }
const catSelect = (cats, value, withAll = false) => select([{ value: "", label: withAll ? "Barcha toifalar" : "— toifasiz —" }, ...cats.map((c) => ({ value: c.id, label: c.name }))], value ?? "");

/* ================= SAVOLLAR ================= */
function questionForm(cats, q) {
  const content = q || { text: "", options: [{ key: "A", text: "" }, { key: "B", text: "" }], correct: [], explanation: "", media: "" };
  const text = h("textarea", { value: content.text, maxlength: 2000 });
  const expl = h("textarea", { value: content.explanation || "", maxlength: 2000, style: "min-height:70px" });
  const ref = input("text", content.reference || "", { maxlength: 300, placeholder: "Normativ asos (masalan: YHQ 12-band)" });
  const media = mediaPicker(content.media && content.media.id ? [content.media] : [], { max: 1, kinds: ["image", "gif", "video"] });
  const cat = catSelect(cats, q ? q.category_id ?? "" : "");
  const diff = select([{ value: 1, label: "1 — oson" }, { value: 2, label: "2 — o'rta" }, { value: 3, label: "3 — qiyin" }], q ? q.difficulty : 1);
  const rows = h("div");
  const grp = "ok" + Math.random().toString(36).slice(2, 8);   // faqat BITTA to'g'ri javob tanlanadi
  const optRows = [];
  const addOpt = (o = { text: "" }, isCorrect = false) => {
    if (optRows.length >= 7) return;
    const t = input("text", o.text, { placeholder: "Variant matni", maxlength: 500 });
    const c = h("input", { type: "radio", name: grp, "aria-label": "To'g'ri javob", checked: isCorrect });
    const n = input("text", ((content.option_notes || {})[o.key]) || "", { placeholder: "Bu variant nega noto'g'ri (ixtiyoriy — o'quvchi xato qilganda ko'rsatiladi)", maxlength: 400, class: "opt-note-in" });
    const row = { t, c, n, el: null };
    const del = h("button", { class: "btn ghost sm", type: "button", text: "✕", "aria-label": "Variantni o'chirish", onclick: () => {
      if (optRows.length <= 2) return;
      optRows.splice(optRows.indexOf(row), 1); row.el.remove(); relabel();
    } });
    const lab = h("strong", { style: "width:20px" });
    row.lab = lab; row.el = h("div", { style: "margin-bottom:10px" }, h("div", { class: "inline" }, lab, t, h("label", { class: "inline" }, c, h("small", { text: "to'g'ri" })), del), n);
    optRows.push(row); rows.append(row.el); relabel();
  };
  const relabel = () => optRows.forEach((r, i) => { r.lab.textContent = LETTERS[i]; });
  (content.options.length ? content.options : []).forEach((o) => addOpt(o, content.correct.includes(o.key)));
  const el = h("div", null, field("Savol matni", text), field("Toifa", cat), field("Qiyinlik", diff),
    h("div", { class: "field" }, h("span", { class: "lbl", text: "Variantlar (2–7 ta; aynan bittasini to'g'ri deb belgilang)" }), rows,
      h("button", { class: "btn ghost sm", type: "button", text: "+ Variant qo'shish", onclick: () => addOpt() })),
    field("Izoh (to'g'ri javob tushuntirishi)", expl), field("Normativ asos / manba", ref), field("Rasm / GIF / video (ixtiyoriy)", media.el));
  const get = () => ({
    category_id: cat.value ? +cat.value : null, difficulty: +diff.value,
    content: {
      text: text.value.trim(), explanation: expl.value.trim(), media: media.first(), reference: ref.value.trim() || null,
      options: optRows.map((r, i) => ({ key: LETTERS[i], text: r.t.value.trim() })),
      correct: optRows.map((r, i) => (r.c.checked ? LETTERS[i] : null)).filter(Boolean),
      option_notes: Object.fromEntries(optRows.map((r, i) => [LETTERS[i], r.n.value.trim()]).filter(([k, v], i) => v && !optRows[i].c.checked)),
    },
  });
  return { el, get };
}

/* Darsning ichki mini-testi: savollar darsni yaratish oynasida yoziladi, dars nashr qilinganda «Testlar» bo'limida alohida test bo'lib ham chiqadi. */
function miniEditor(cats, initial) {
  const items = [];
  const list = h("div", { class: "mini-list" });
  const info = h("small", { class: "muted" });
  const redraw = () => {
    clear(list);
    items.forEach((it, i) => {
      const sum = h("span", { text: `${i + 1}-savol` });
      it.sum = sum;
      const ctl = h("span", { class: "row", style: "gap:4px" },
        h("button", { class: "btn ghost sm", type: "button", text: "↑", "aria-label": "Yuqoriga", disabled: i === 0, onclick: (e) => { e.preventDefault(); items.splice(i - 1, 0, items.splice(i, 1)[0]); redraw(); } }),
        h("button", { class: "btn ghost sm", type: "button", text: "↓", "aria-label": "Pastga", disabled: i === items.length - 1, onclick: (e) => { e.preventDefault(); items.splice(i + 1, 0, items.splice(i, 1)[0]); redraw(); } }),
        h("button", { class: "btn ghost sm", type: "button", text: "✕ O'chirish", onclick: (e) => { e.preventDefault(); items.splice(i, 1); redraw(); } }));
      list.append(h("details", { class: "mini-q", open: it.open !== false }, h("summary", { class: "row between" }, sum, ctl), it.form.el));
    });
    info.textContent = items.length ? `${items.length} ta savol. Dars nashr qilinganda mini-test «Testlar» bo'limida ham chiqadi.` : "Hozircha savollar yo'q.";
  };
  const add = (q) => {
    const form = questionForm(cats, q ? { ...q.content, category_id: null, difficulty: q.difficulty || 1 } : null);
    items.push({ id: q ? q.id : null, form, open: !q }); redraw();
  };
  (initial || []).forEach((q) => add(q));
  const el = h("div", { class: "field" }, h("span", { class: "lbl", text: "Mini-test savollari (darsning oxirida yechiladi)" }),
    h("p", { class: "muted small", text: "Har bir savolda 2–7 ta variant, bittasi to'g'ri. Rasm, GIF yoki video qo'shish mumkin." }), list,
    h("div", { class: "row" }, h("button", { class: "btn ghost", type: "button", text: "+ Savol qo'shish", onclick: () => add(null) }), info));
  redraw();
  return { el, count: () => items.length, get: () => items.map((it) => { const g = it.form.get(); return { id: it.id, content: g.content, difficulty: g.difficulty }; }) };
}

route("/manage/questions", async () => {
  const cats = await loadCategories();
  const st = { offset: 0, limit: 20, count: 0 };
  const fStatus = select(CONTENT_STATUS_OPTIONS, ""), fCat = catSelect(cats, "", true), fQ = input("search", "", { placeholder: "Qidiruv…" });
  const box = h("div");
  const catName = (id) => (cats.find((c) => c.id === id) || {}).name || "—";
  const load = async () => {
    const r = await api("GET", "/content/questions" + qs({ status: fStatus.value, category_id: fCat.value, q: fQ.value.trim(), limit: st.limit, offset: st.offset }));
    st.count = r.items.length;
    clear(box).append(table(["#", "Savol", "Toifa", "Holat", ""], r.items.map((q) => [q.id,
      h("div", null, trunc(q.text), h("div", { class: "muted", text: `${q.options.length} variant · qiyinlik ${q.difficulty}` }), q.review_required ? badge("Qayta ko'rib chiqish kerak", "warn") : null), catName(q.category_id), statusBadge(q.status),
      h("div", null, h("button", { class: "btn ghost sm", type: "button", text: "Ko'rish / tahrir", onclick: () => editQuestion(q) }), statusButtons("questions", q, load))]), "Savollar topilmadi"), pager(st, load));
  };
  const reset = () => { st.offset = 0; load(); };
  [fStatus, fCat].forEach((x) => x.addEventListener("change", reset));
  let timer; fQ.addEventListener("input", () => { clearTimeout(timer); timer = setTimeout(reset, 350); });

  function editQuestion(q) {
    const f = questionForm(cats, q || null);
    const locked = q && !isFounder() && !["draft", "pending"].includes(q.status);
    if (q && q.reviewed_at) f.el.append(h("p", { class: "muted", text: `Tasdiqlangan: ${fmtDT(q.reviewed_at)} (tekshiruvchi #${q.reviewer_id}) · versiya ${q.version}` }));
    const rrBtn = q && isFounder() ? h("button", { class: "btn ghost", type: "button", text: q.review_required ? "Qayta ko'rib chiqildi ✓" : "Qayta ko'rib chiqish talab qilinsin (YHQ o'zgardi)", onclick: async ({ target }) => {
      try { await api("POST", `/content/questions/${q.id}/review-required`, { review_required: !q.review_required }); toast("Saqlandi.", "ok"); load(); } catch (e) { fail(e); } } }) : null;
    if (rrBtn) f.el.append(rrBtn);
    modal(q ? `Savol #${q.id}` : "Yangi savol", f.el, [
      { label: "Bekor qilish", kind: "ghost", onClick: () => {} },
      ...(locked ? [] : [{ label: "Saqlash", onClick: async () => {
        const body = f.get();
        if (q) await api("PUT", `/content/questions/${q.id}`, body); else await api("POST", "/content/questions", body);
        toast("Saqlandi.", "ok"); load();
      } }]),
    ], { wide: true });
  }
  const importQuestions = () => {
    const ta = h("textarea", { style: "min-height:220px;font-family:monospace;font-size:13px", placeholder: '[\n  {"text":"Savol?","options":[{"key":"A","text":"Ha"},{"key":"B","text":"Yo\'q"}],"correct":["A"],"explanation":"Izoh"}\n]' });
    const cat = catSelect(cats, "");
    const pub = h("input", { type: "checkbox" });
    modal("Savollarni JSON orqali import qilish", h("div", null,
      h("p", { class: "muted", text: "Hammasi yoki hech narsa: bitta xato bo'lsa, hech qaysi savol qo'shilmaydi. Bir martada 500 tagacha." }),
      field("Standart toifa", cat), field("JSON ro'yxat", ta),
      isFounder() ? h("label", { class: "inline" }, pub, h("span", { text: "Darhol nashr qilish" })) : null), [
      { label: "Bekor qilish", kind: "ghost", onClick: () => {} },
      { label: "Import", onClick: async ({ setError }) => {
        let items;
        try { items = JSON.parse(ta.value); } catch (_) { setError("JSON formati noto'g'ri."); return false; }
        const r = await api("POST", "/content/questions/import", { items, category_id: cat.value ? +cat.value : null, publish: pub.checked });
        toast(`${r.imported} ta savol qo'shildi (${STATUS[r.status] || r.status}).`, "ok"); load();
      } },
    ], { wide: true });
  };
  const addCategory = () => {
    const name = input("text", "", { maxlength: 100 });
    modal("Yangi toifa", field("Toifa nomi", name), [{ label: "Bekor qilish", kind: "ghost", onClick: () => {} },
      { label: "Qo'shish", onClick: async () => { await api("POST", "/content/categories", { name: name.value.trim() }); toast("Toifa qo'shildi.", "ok"); go("/manage/questions"); } }]);
  };
  await load();
  return h("div", null, h("div", { class: "row between" }, h("h1", { text: "Savollar banki" }), h("div", { class: "row" },
    h("button", { class: "btn", type: "button", text: "+ Yangi savol", onclick: () => editQuestion(null) }),
    h("button", { class: "btn ghost", type: "button", text: "JSON import", onclick: importQuestions }),
    isFounder() ? h("button", { class: "btn ghost", type: "button", text: "+ Toifa", onclick: addCategory }) : null)),
  card(null, h("div", { class: "row" }, fQ, fStatus, fCat), box));
});

/* ================= TESTLAR ================= */
async function pickQuestions(cats, selected) {
  const box = h("div"), counter = h("strong");
  const fCat = catSelect(cats, "", true), fQ = input("search", "", { placeholder: "Savol qidirish…" });
  const upd = () => { counter.textContent = `Tanlangan: ${selected.size} ta`; };
  const load = async () => {
    const r = await api("GET", "/content/questions" + qs({ status: "published", category_id: fCat.value, q: fQ.value.trim(), limit: 50 }));
    clear(box).append(r.items.length ? h("ul", { class: "list" }, r.items.map((q) => {
      const c = h("input", { type: "checkbox", checked: selected.has(q.id), onchange: () => { c.checked ? selected.add(q.id) : selected.delete(q.id); upd(); } });
      return h("li", { class: "item" }, h("label", { class: "inline" }, c, h("span", { text: `#${q.id} ${trunc(q.text, 110)}` })));
    })) : h("p", { class: "muted", text: "Nashr qilingan savol topilmadi." }));
  };
  fCat.addEventListener("change", load);
  let t; fQ.addEventListener("input", () => { clearTimeout(t); t = setTimeout(load, 350); });
  upd(); await load();
  return h("div", null, h("div", { class: "row" }, fQ, fCat, counter), h("div", { style: "max-height:300px;overflow-y:auto" }, box));
}

async function assignTestModal(test) {
  const groups = isFounder() ? (await api("GET", "/founder/groups")).items : (await api("GET", "/teacher/groups")).items;
  const type = select([{ value: "group", label: "Butun guruh" }, { value: "student", label: "Bitta o'quvchi" }], "group");
  const grp = select(groups.map((g) => ({ value: g.id, label: `${g.name}${g.branch_name ? " · " + g.branch_name : ""}` })), groups[0] ? groups[0].id : "");
  const stu = select([], ""), stuField = field("O'quvchi", stu);
  stuField.hidden = true;
  const start = input("datetime-local", ""), end = input("datetime-local", "");
  const now = new Date(); const p2 = (n) => String(n).padStart(2, "0");
  const loc = (d) => `${d.getFullYear()}-${p2(d.getMonth() + 1)}-${p2(d.getDate())}T${p2(d.getHours())}:${p2(d.getMinutes())}`;
  start.value = loc(now); end.value = loc(new Date(now.getTime() + 7 * 864e5));
  const tries = input("number", 1, { min: 1, max: 20 }), pass = input("number", 60, { min: 1, max: 100 });
  const loadStudents = async () => {
    if (!grp.value) return;
    const r = isFounder() ? (await api("GET", "/founder/enrollments" + qs({ group_id: grp.value }))).items.map((x) => ({ id: x.student_id, first_name: x.first_name, last_name: x.last_name }))
      : (await api("GET", `/teacher/groups/${grp.value}/students`)).items;
    clear(stu).append(...r.map((s) => h("option", { value: s.id, text: `${s.last_name} ${s.first_name}` })));
  };
  type.addEventListener("change", () => { stuField.hidden = type.value !== "student"; if (type.value === "student") loadStudents(); });
  grp.addEventListener("change", () => { if (type.value === "student") loadStudents(); });
  modal(`Topshiriq: ${test.title}`, h("div", null, field("Kimga", type), field("Guruh", grp), stuField, field("Boshlanish (Toshkent vaqti)", start), field("Tugash (Toshkent vaqti)", end),
    field("Urinishlar soni", tries), field("O'tish foizi", pass)), [
    { label: "Bekor qilish", kind: "ghost", onClick: () => {} },
    { label: "Topshiriq berish", onClick: async ({ setError }) => {
      const target = type.value === "group" ? grp.value : stu.value;
      if (!target) { setError("Maqsad tanlanmagan."); return false; }
      const r = await api("POST", `/content/tests/${test.id}/assign`, { target_type: type.value, target_id: +target, start_at: start.value, deadline_at: end.value, attempts_limit: +tries.value, pass_percent: +pass.value });
      toast(`Topshiriq berildi. Xabar yuborildi: ${r.students_notified} ta o'quvchi.`, "ok");
    } },
  ]);
}

route("/manage/tests", async () => {
  const cats = await loadCategories();
  const st = { offset: 0, limit: 20, count: 0 };
  const fStatus = select(CONTENT_STATUS_OPTIONS, "");
  const box = h("div");
  const picked = new Map(); let pageItems = [];
  const bar = selectBar(picked, (items) => assignTestsModal(items, () => { picked.clear(); load(); }).catch(fail), () => load(), () => pageItems.filter((x) => x.status === "published"));
  const load = async () => {
    const r = await api("GET", "/content/tests" + qs({ status: fStatus.value, limit: st.limit, offset: st.offset }));
    st.count = r.items.length; pageItems = r.items;
    const ov = await loadOverview("test", r.items.filter((t) => t.status === "published").map((t) => t.id)).catch(() => ({}));
    const head = headCheck(picked, () => pageItems.filter((t) => t.status === "published"), bar, load);
    clear(box).append(table([head, "#", "Test", "Rejim", "Savollar", "Guruhlar", "Holat", ""], r.items.map((t) => [
      t.status === "published" ? checkCell(picked, t, bar, head) : "", t.id,
      h("div", null, h("strong", { text: t.title }), t.description ? h("div", { class: "muted", text: trunc(t.description, 70) }) : null),
      t.mode === "exam" ? "Imtihon" : "Mashq", t.question_count, t.status === "published" ? assignChips(ov[t.id], "test", () => testAssignmentsModal(t, load).catch(fail)) : "—", statusBadge(t.status),
      h("div", null, h("button", { class: "btn ghost sm", type: "button", text: "Tahrir", onclick: () => editTest(t.id) }),
        t.status === "published" ? h("button", { class: "btn sm", type: "button", text: "Topshiriq berish", onclick: () => assignTestsModal([t], load).catch(fail) }) : null, statusButtons("tests", t, load))]), "Testlar yo'q"), pager(st, load));
    head.sync(); bar.update();
  };
  fStatus.addEventListener("change", () => { st.offset = 0; load(); });
  async function editTest(id) {
    const t = id ? await api("GET", `/content/tests/${id}`) : { title: "", description: "", category_id: "", mode: "practice", time_limit_seconds: null, shuffle_options: 1, is_public: 0, questions: [] };
    const selected = new Set(t.questions.map((q) => q.id));
    const title = input("text", t.title, { maxlength: 200 }), desc = h("textarea", { value: t.description || "", style: "min-height:60px" });
    const mode = select([{ value: "practice", label: "Mashq" }, { value: "exam", label: "Imtihon" }], t.mode);
    const mins = input("number", t.time_limit_seconds ? Math.round(t.time_limit_seconds / 60) : "", { min: 1, max: 300, placeholder: "Chegarasiz" });
    const shuffle = h("input", { type: "checkbox", checked: !!t.shuffle_options }), pub = h("input", { type: "checkbox", checked: !!t.is_public });
    const picker = await pickQuestions(cats, selected);
    const locked = id && !isFounder() && !["draft", "pending"].includes(t.status);
    modal(id ? `Test #${id}` : "Yangi test", h("div", null, field("Nomi", title), field("Tavsif", desc), h("div", { class: "grid two" }, field("Rejim", mode), field("Vaqt (daqiqa)", mins)),
      h("div", { class: "row" }, h("label", { class: "inline" }, shuffle, h("span", { text: "Variantlarni aralashtirish" })), h("label", { class: "inline" }, pub, h("span", { text: "Barcha o'quvchilarga ochiq" }))),
      h("h3", { text: "Savollar" }), picker), [
      { label: "Bekor qilish", kind: "ghost", onClick: () => {} },
      ...(locked ? [] : [{ label: "Saqlash", onClick: async () => {
        const body = { title: title.value.trim(), description: desc.value.trim() || null, mode: mode.value, time_limit_seconds: mins.value ? +mins.value * 60 : null,
          shuffle_options: shuffle.checked, is_public: pub.checked, question_ids: [...selected] };
        if (id) await api("PUT", `/content/tests/${id}`, body); else await api("POST", "/content/tests", body);
        toast("Saqlandi.", "ok"); load();
      } }]),
    ], { wide: true });
  }
  await load();
  return h("div", null, h("div", { class: "row between" }, h("h1", { text: "Testlar" }), h("button", { class: "btn", type: "button", text: "+ Yangi test", onclick: () => editTest(null).catch(fail) })),
    card(null, h("div", { class: "row" }, fStatus), bar, box));
});

/* ================= DARSLAR ================= */
route("/manage/lessons", async () => {
  const st = { offset: 0, limit: 20, count: 0 };
  const fStatus = select(CONTENT_STATUS_OPTIONS, "");
  const box = h("div");
  const picked = new Map(); let pageItems = [];
  const bar = selectBar(picked, (items) => assignContentModal("lesson", items, () => { picked.clear(); load(); }).catch(fail), () => load(), () => pageItems.filter((x) => x.status === "published"));
  const load = async () => {
    const r = await api("GET", "/content/lessons" + qs({ status: fStatus.value, limit: st.limit, offset: st.offset }));
    st.count = r.items.length; pageItems = r.items;
    const ov = await loadOverview("lesson", r.items.filter((x) => x.status === "published").map((x) => x.id)).catch(() => ({}));
    const head = headCheck(picked, () => pageItems.filter((x) => x.status === "published"), bar, load);
    clear(box).append(table([head, "#", "Dars", "Toifa", "Guruhlar", "Holat", ""], r.items.map((l) => [l.status === "published" ? checkCell(picked, l, bar, head) : "", l.id,
      h("div", null, h("strong", { text: l.title }), l.description ? h("div", { class: "muted", text: trunc(l.description, 70) }) : null), l.category || "—", l.status === "published" ? assignChips(ov[l.id], "lesson", () => assignLessonModal(l)) : "—", statusBadge(l.status),
      h("div", null, h("button", { class: "btn ghost sm", type: "button", text: "Tahrir", onclick: () => editLesson(l.id).catch(fail) }),
        l.status === "published" ? h("button", { class: "btn sm", type: "button", text: "Guruhlar", onclick: () => assignLessonModal(l) }) : null, statusButtons("lessons", l, load))]), "Darslar yo'q"), pager(st, load));
    head.sync(); bar.update();
  };
  fStatus.addEventListener("change", () => { st.offset = 0; load(); });
  async function editLesson(id) {
    const l = id ? await api("GET", `/content/lessons/${id}`) : { title: "", category: "", description: "", body: "", status: "draft" };
    const title = input("text", l.title, { maxlength: 200 }), cat = input("text", l.category || "", { maxlength: 100, placeholder: "Masalan: Yo'l belgilari" });
    const desc = input("text", l.description || "", { maxlength: 300 });
    const body = blockEditor(l.body_format === "blocks" ? l.blocks : legacyToBlocks(l));
    const locked = id && !isFounder() && !["draft", "pending"].includes(l.status);
    const pubTests = (await api("GET", "/content/tests?status=published&limit=50")).items;
    const mini = select([{ value: "", label: "— mavjud testni tanlamaslik —" }, ...pubTests.map((t) => ({ value: t.id, label: t.title }))], l.mini_questions && l.mini_questions.length ? "" : (l.mini_test_id ?? ""));
    const miniEd = miniEditor(await loadCategories(), l.mini_questions);
    modal(id ? `Dars #${id}` : "Yangi dars", h("div", null, field("Sarlavha", title), field("Toifa", cat), field("Qisqa tavsif", desc), h("div", { class: "field" }, h("span", { class: "lbl", text: "Dars mazmuni" }), body.el), miniEd.el, field("Yoki mavjud testni mini-test qilib tanlang (yuqoridagi savollar bo'lmasa)", mini)), [
      { label: "Bekor qilish", kind: "ghost", onClick: () => {} },
      ...(locked ? [] : [{ label: "Saqlash", onClick: async () => {
        if (body.busy()) throw new Error("Fayllar yuklanmoqda — tugashini kuting.");
        const data = { title: title.value.trim(), category: cat.value.trim() || null, description: desc.value.trim() || null, blocks: body.value(), mini_questions: miniEd.get() };
        if (!miniEd.count() && mini.value) data.mini_test_id = +mini.value;
        if (id) await api("PUT", `/content/lessons/${id}`, data); else await api("POST", "/content/lessons", data);
        toast("Saqlandi.", "ok"); load();
      } }]),
    ], { wide: true });
  }
  const assignLessonModal = (l) => assignContentModal("lesson", [l], load).catch(fail);
  await load();
  return h("div", null, h("div", { class: "row between" }, h("h1", { text: "Darslar" }), h("button", { class: "btn", type: "button", text: "+ Yangi dars", onclick: () => editLesson(null).catch(fail) })),
    card(null, h("div", { class: "row" }, fStatus), bar, box));
});


/* ================= MATERIALLAR ================= */
route("/manage/materials", async () => {
  const st = { offset: 0, limit: 20, count: 0 };
  const fStatus = select(CONTENT_STATUS_OPTIONS, "");
  const box = h("div");
  const picked = new Map(); let pageItems = [];
  const bar = selectBar(picked, (items) => assignContentModal("material", items, () => { picked.clear(); load(); }).catch(fail), () => load(), () => pageItems.filter((x) => x.status === "published"));
  const load = async () => {
    const r = await api("GET", "/content/materials" + qs({ status: fStatus.value, limit: st.limit, offset: st.offset }));
    st.count = r.items.length; pageItems = r.items;
    const ov = await loadOverview("material", r.items.filter((x) => x.status === "published").map((x) => x.id)).catch(() => ({}));
    const head = headCheck(picked, () => pageItems.filter((x) => x.status === "published"), bar, load);
    clear(box).append(table([head, "#", "Material", "Toifa", "Fayllar", "Guruhlar", "Holat", ""], r.items.map((m) => [m.status === "published" ? checkCell(picked, m, bar, head) : "", m.id,
      h("div", null, h("strong", { text: m.title }), m.description ? h("div", { class: "muted", text: trunc(m.description, 70) }) : null), m.category || "—", m.files, m.status === "published" ? assignChips(ov[m.id], "material", () => assignMaterial(m)) : "—", statusBadge(m.status),
      h("div", null, h("button", { class: "btn ghost sm", type: "button", text: "Tahrir", onclick: () => editMaterial(m.id).catch(fail) }),
        m.status === "published" ? h("button", { class: "btn sm", type: "button", text: "Guruhlar", onclick: () => assignMaterial(m) }) : null, statusButtons("materials", m, load))]), "Materiallar yo'q"), pager(st, load));
    head.sync(); bar.update();
  };
  fStatus.addEventListener("change", () => { st.offset = 0; load(); });
  async function editMaterial(id) {
    const m = id ? await api("GET", `/content/materials/${id}`) : { title: "", category: "", description: "", body: "", status: "draft", media: [] };
    const title = input("text", m.title, { maxlength: 200 }), cat = input("text", m.category || "", { maxlength: 100 });
    const desc = input("text", m.description || "", { maxlength: 300 });
    const body = blockEditor(m.body_format === "blocks" ? m.blocks : legacyToBlocks(m));
    const locked = id && !isFounder() && !["draft", "pending"].includes(m.status);
    modal(id ? `Material #${id}` : "Yangi material", h("div", null, field("Sarlavha", title), field("Toifa", cat), field("Qisqa tavsif", desc), h("div", { class: "field" }, h("span", { class: "lbl", text: "Material mazmuni" }), body.el)), [
      { label: "Bekor qilish", kind: "ghost", onClick: () => {} },
      ...(locked ? [] : [{ label: "Saqlash", onClick: async () => {
        if (body.busy()) throw new Error("Fayllar yuklanmoqda — tugashini kuting.");
        const data = { title: title.value.trim(), category: cat.value.trim() || null, description: desc.value.trim() || null, blocks: body.value() };
        if (id) await api("PUT", `/content/materials/${id}`, data); else await api("POST", "/content/materials", data);
        toast("Saqlandi.", "ok"); load();
      } }]),
    ], { wide: true });
  }
  const assignMaterial = (m) => assignContentModal("material", [m], load).catch(fail);
  await load();
  return h("div", null, h("div", { class: "row between" }, h("h1", { text: "Materiallar" }), h("button", { class: "btn", type: "button", text: "+ Yangi material", onclick: () => editMaterial(null).catch(fail) })),
    card(null, h("div", { class: "row" }, fStatus), bar, box));
});


/* ================= BILETLAR (REF-01) ================= */
route("/manage/tickets", async () => {
  const cats = await loadCategories();
  const st = { offset: 0, limit: 20, count: 0 };
  const fStatus = select(CONTENT_STATUS_OPTIONS, "");
  const box = h("div");
  const load = async () => {
    const r = await api("GET", "/content/tickets" + qs({ status: fStatus.value, limit: st.limit, offset: st.offset }));
    st.count = r.items.length;
    clear(box).append(table(["#", "Bilet", "Savollar", "Versiya", "Holat", ""], r.items.map((t) => [t.id,
      h("div", null, h("strong", { text: t.title }), t.category ? h("div", { class: "muted", text: t.category }) : null), t.question_count, "v" + t.version, statusBadge(t.status),
      h("div", null, h("button", { class: "btn ghost sm", type: "button", text: "Tahrir", onclick: () => editTicket(t.id).catch(fail) }), statusButtons("tickets", t, load))]), "Biletlar yo'q"), pager(st, load));
  };
  fStatus.addEventListener("change", () => { st.offset = 0; load(); });
  async function editTicket(id) {
    const t = id ? await api("GET", `/content/tickets/${id}`) : { title: "", category: "", question_ids: [], status: "draft" };
    const selected = new Set(t.question_ids);
    const title = input("text", t.title, { maxlength: 200 }), cat = input("text", t.category || "", { maxlength: 100, placeholder: "Masalan: B toifa" });
    const picker = await pickQuestions(cats, selected);
    const locked = id && !isFounder() && !["draft", "pending"].includes(t.status);
    modal(id ? `Bilet #${id}` : "Yangi bilet", h("div", null, field("Nomi", title), field("Toifa", cat), h("p", { class: "muted", text: "Bilet 5–100 ta nashr qilingan savoldan iborat. Har tahrirda versiya oshadi." }), picker), [
      { label: "Bekor qilish", kind: "ghost", onClick: () => {} },
      ...(locked ? [] : [{ label: "Saqlash", onClick: async () => {
        const body = { title: title.value.trim(), category: cat.value.trim() || null, question_ids: [...selected] };
        if (id) await api("PUT", `/content/tickets/${id}`, body); else await api("POST", "/content/tickets", body);
        toast("Saqlandi.", "ok"); load();
      } }]),
    ], { wide: true });
  }
  await load();
  return h("div", null, h("div", { class: "row between" }, h("h1", { text: "Biletlar" }), h("button", { class: "btn", type: "button", text: "+ Yangi bilet", onclick: () => editTicket(null).catch(fail) })),
    card(null, h("div", { class: "row" }, fStatus), box));
});


/* ---------- Savat (korzinka): tiklash — ustoz (o'zinikini) / Boshqaruvchi / Dasturchi; butunlay o'chirish — faqat Dasturchi ---------- */
route("/manage/trash", async () => {
  const box = h("div");
  const load = async () => {
    const r = await api("GET", "/content/trash");
    clear(box).append(table(["Turi", "Nomi", "Oldingi holat", "O'chirilgan", "Kim", ""], r.items.map((x) => [x.kind_label, trunc(x.title), x.prev_status || "—", fmtDT(x.deleted_at), x.deleted_by || "—",
      h("div", null, h("button", { class: "btn ok sm", type: "button", text: "Tiklash", onclick: async () => { try { await api("POST", "/content/trash/restore", { kind: x.kind, id: x.id }); toast("Tiklandi.", "ok"); load(); } catch (e) { fail(e); } } }),
        isDeveloper() ? h("button", { class: "btn danger sm", type: "button", text: "Butunlay o'chirish", onclick: () => confirmBox("Butunlay o'chirish", "Bu amalni qaytarib bo'lmaydi.", "O'chirish",
          async () => { await api("POST", "/content/trash/purge", { kind: x.kind, id: x.id }); toast("Butunlay o'chirildi.", "ok"); load(); }, "danger") }) : null)]), "Savat bo'sh"));
  };
  await load();
  return h("div", null, h("div", { class: "row between" }, h("h1", { text: "Savat" }),
    isDeveloper() ? h("button", { class: "btn danger", type: "button", text: "Savatni tozalash", onclick: () => confirmBox("Savatni tozalash", "Hammasi butunlay o'chiriladi (natijalar tarixida ishlatilganlari qoladi).", "Tozalash",
      async () => { const r = await api("POST", "/content/trash/purge-all"); toast(`O'chirildi: ${r.purged}, tarix uchun qoldi: ${r.kept}`, "ok"); load(); }, "danger") }) : null),
    card(null, h("p", { class: "muted", text: isDeveloper() ? "Siz Dasturchi sifatida elementlarni butunlay o'chira olasiz." : "Tiklash mumkin. Butunlay o'chirish faqat Dasturchi uchun." }), box));
});
