/* ================= BIRIKTIRISH MARKAZI: dars, material, testlarni guruhlarga biriktirish =================
   Ko'rinish (qaysi guruhlarga biriktirilgani), belgilab ko'plab biriktirish/olib tashlash, test topshiriqlarini boshqarish. */
const TEST_STATE = { open: "Ochiq", upcoming: "Kutilmoqda", closed: "Yopilgan" };
const KIND_LABEL = { lesson: "Dars", material: "Material", test: "Test" };

async function loadTargets() { return (await api("GET", "/content/assign/targets")).items; }
async function loadOverview(kind, ids) {
  if (!ids.length) return {};
  return (await api("GET", `/content/assign/overview?kind=${kind}&ids=${ids.join(",")}`)).items;
}
const groupLabel = (g) => [g.branch_name, g.course_name].filter(Boolean).join(" · ");

/* Jadval qatoridagi «Guruhlar» katagi: kichik belgilar, bosilsa boshqarish oynasi ochiladi */
function assignChips(info, kind, onClick) {
  const gs = (info && info.groups) || [];
  const seen = new Set(), uniq = gs.filter((g) => (seen.has(g.group_id) ? false : seen.add(g.group_id)));
  const extra = kind === "test" && info && info.students ? ` · ${info.students} ta o'quvchi` : "";
  if (!uniq.length && !extra) return h("button", { class: "chip-empty", type: "button", text: "Biriktirilmagan", onclick: onClick });
  const cls = (g) => "asg-chip" + (kind === "test" ? " " + (g.state || "") : "");
  return h("button", { class: "asg-chips", type: "button", title: "Guruhlarni boshqarish", onclick: onClick },
    uniq.slice(0, 3).map((g) => h("span", { class: cls(g), text: g.name })),
    uniq.length > 3 ? h("span", { class: "asg-chip more", text: `+${uniq.length - 3}` }) : null,
    extra ? h("span", { class: "muted small", text: extra }) : null);
}

/* Belgilab tanlash: sel — Map(id -> element). Sahifalar almashganda tanlov saqlanadi. */
function selectBar(sel, onAssign, redraw, pageAll) {
  const countEl = h("strong", { text: "0" });
  const go = h("button", { class: "btn sm", type: "button", text: "Biriktirish", disabled: true, onclick: () => onAssign([...sel.values()]) });
  const all = h("button", { class: "btn ghost sm", type: "button", text: "Sahifadagisini tanlash", onclick: () => { pageAll().forEach((it) => sel.set(it.id, it)); bar.update(); redraw(); } });
  const none = h("button", { class: "btn ghost sm", type: "button", text: "Bekor", hidden: true, onclick: () => { sel.clear(); bar.update(); redraw(); } });
  const bar = h("div", { class: "asg-bar" }, h("span", null, countEl, h("span", { class: "muted", text: " ta tanlandi" })), all, none, go);
  bar.update = () => { countEl.textContent = sel.size; go.disabled = !sel.size; none.hidden = !sel.size; };
  return bar;
}
function checkCell(sel, item, bar, headBox) {
  const c = h("input", { type: "checkbox", checked: sel.has(item.id), "aria-label": "Tanlash", onchange: () => { c.checked ? sel.set(item.id, item) : sel.delete(item.id); bar.update(); if (headBox) headBox.sync(); } });
  return c;
}
function headCheck(sel, page, bar, redraw) {
  const c = h("input", { type: "checkbox", "aria-label": "Sahifadagi hammasini tanlash", onchange: () => { page().forEach((it) => (c.checked ? sel.set(it.id, it) : sel.delete(it.id))); bar.update(); redraw(); } });
  c.sync = () => { const l = page(); c.checked = !!l.length && l.every((it) => sel.has(it.id)); };
  return c;
}

/* Guruh tanlagich: qidiruv, hammasini tanlash, har guruhda «biriktirilgan» belgisi */
function groupPicker(groups, preset, counts, total) {
  const sel = new Set(preset || []);
  const q = h("input", { type: "search", placeholder: "Guruh qidirish…", "aria-label": "Guruh qidirish" });
  const list = h("div", { class: "asg-list" }), info = h("span", { class: "muted" });
  const rows = groups.map((g) => {
    const c = h("input", { type: "checkbox", checked: sel.has(g.id), onchange: () => { c.checked ? sel.add(g.id) : sel.delete(g.id); upd(); } });
    const have = counts ? counts[g.id] || 0 : 0;
    const tag = !counts ? null : have === 0 ? null : (total && total > 1 ? badge(`${have}/${total} biriktirilgan`, have === total ? "ok" : "warn") : badge("biriktirilgan", "ok"));
    const el = h("label", { class: "asg-row" }, c, h("span", { class: "asg-name" }, h("strong", { text: g.name }), h("small", { class: "muted", text: ` ${groupLabel(g)} · ${g.members} o'quvchi` })), tag);
    return { g, c, el, hay: `${g.name} ${groupLabel(g)}`.toLocaleLowerCase("uz") };
  });
  const upd = () => { info.textContent = `Tanlangan guruhlar: ${sel.size} / ${groups.length}`; };
  const draw = () => {
    const t = q.value.trim().toLocaleLowerCase("uz");
    clear(list).append(...rows.filter((r) => !t || r.hay.includes(t)).map((r) => r.el));
    if (!list.children.length) list.append(h("p", { class: "muted", text: "Guruh topilmadi." }));
  };
  q.addEventListener("input", draw);
  const all = () => { const t = q.value.trim().toLocaleLowerCase("uz"); rows.filter((r) => !t || r.hay.includes(t)).forEach((r) => { r.c.checked = true; sel.add(r.g.id); }); upd(); };
  const none = () => { rows.forEach((r) => { r.c.checked = false; }); sel.clear(); upd(); };
  draw(); upd();
  return { el: h("div", { class: "asg-picker" }, q, h("div", { class: "row" }, h("button", { class: "btn ghost sm", type: "button", text: "Hammasini tanlash", onclick: all }),
    h("button", { class: "btn ghost sm", type: "button", text: "Tozalash", onclick: none }), info), list), selected: () => [...sel] };
}

const skipNote = (skipped) => {
  if (!skipped || !skipped.length) return "";
  const np = skipped.filter((s) => s.reason === "not_published").length, aa = skipped.filter((s) => s.reason === "already_active").length, nf = skipped.filter((s) => s.reason === "not_found").length;
  return " " + [np && `${np} ta nashr qilinmagani`, aa && `${aa} ta allaqachon faol`, nf && `${nf} ta topilmagani`].filter(Boolean).join(", ") + " uchun o'tkazib yuborildi.";
};

/* Dars/material: items = [{id,title}] */
async function assignContentModal(kind, items, onDone) {
  const groups = await loadTargets();
  if (!groups.length) { toast("Sizda biriktirish mumkin bo'lgan guruh yo'q.", "bad"); return; }
  const ov = await loadOverview(kind, items.map((i) => i.id));
  const counts = {}; for (const i of items) for (const g of (ov[i.id] || { groups: [] }).groups) counts[g.group_id] = (counts[g.group_id] || 0) + 1;
  const single = items.length === 1;
  const preset = single ? Object.keys(counts).map(Number) : [];
  const picker = groupPicker(groups, preset, counts, items.length);
  const mode = select([{ value: "add", label: "Tanlangan guruhlarga QO'SHISH" }, { value: "remove", label: "Tanlangan guruhlardan OLIB TASHLASH" }], "add");
  const what = single ? `«${items[0].title}»` : `${items.length} ta ${KIND_LABEL[kind].toLowerCase()}`;
  const hint = single ? "Belgilangan guruhlarga biriktiriladi, belgisi olib tashlangan guruhlardan olib tashlanadi."
    : "Tanlangan barcha elementlar tanlangan guruhlarning hammasiga qo'shiladi (yoki olib tashlanadi).";
  modal(`${what} — guruhlarga biriktirish`, h("div", null, single ? null : h("div", { class: "asg-items" }, items.slice(0, 8).map((i) => h("span", { class: "asg-chip", text: trunc(i.title, 28) })), items.length > 8 ? h("span", { class: "asg-chip more", text: `+${items.length - 8}` }) : null),
    h("p", { class: "muted small", text: hint }), single ? null : field("Amal", mode), picker.el), [
    { label: "Bekor qilish", kind: "ghost", onClick: () => {} },
    { label: "Saqlash", onClick: async ({ setError }) => {
      const gids = picker.selected(), md = single ? "set" : mode.value;
      if (!gids.length && md !== "set") { setError("Kamida bitta guruh tanlang."); return false; }
      if (single && !gids.length && !preset.length) { setError("Kamida bitta guruh tanlang."); return false; }
      const r = await api("POST", "/content/assign/bulk", { kind, item_ids: items.map((i) => i.id), group_ids: gids, mode: md });
      toast(`Biriktirildi: ${r.added}, olib tashlandi: ${r.removed}.${skipNote(r.skipped)}`, r.added || r.removed ? "ok" : "");
      if (onDone) onDone();
    } },
  ], { wide: true });
}

/* Testlar: guruhlarga bir xil shartlar bilan topshiriq */
async function assignTestsModal(tests, onDone) {
  const groups = await loadTargets();
  if (!groups.length) { toast("Sizda biriktirish mumkin bo'lgan guruh yo'q.", "bad"); return; }
  const ov = await loadOverview("test", tests.map((t) => t.id));
  const counts = {}; for (const t of tests) for (const g of new Set(ov[t.id].groups.filter((x) => x.state !== "closed").map((x) => x.group_id))) counts[g] = (counts[g] || 0) + 1;
  const picker = groupPicker(groups, [], counts, tests.length);
  const p2 = (n) => String(n).padStart(2, "0"), now = new Date();
  const loc = (d) => `${d.getFullYear()}-${p2(d.getMonth() + 1)}-${p2(d.getDate())}T${p2(d.getHours())}:${p2(d.getMinutes())}`;
  const start = input("datetime-local", loc(now)), end = input("datetime-local", loc(new Date(now.getTime() + 7 * 864e5)));
  const tries = input("number", 1, { min: 1, max: 20 }), pass = input("number", 60, { min: 1, max: 100 });
  const single = tests.length === 1;
  modal(single ? `Topshiriq: ${tests[0].title}` : `${tests.length} ta testni topshiriq qilib berish`, h("div", null,
    single ? null : h("div", { class: "asg-items" }, tests.slice(0, 8).map((t) => h("span", { class: "asg-chip", text: trunc(t.title, 28) })), tests.length > 8 ? h("span", { class: "asg-chip more", text: `+${tests.length - 8}` }) : null),
    h("p", { class: "muted small", text: "Faol topshirig'i bor guruh belgilangan bo'lsa, o'sha test shu guruhga qayta berilmaydi." }), picker.el,
    h("div", { class: "grid two" }, field("Boshlanish (Toshkent vaqti)", start), field("Tugash (Toshkent vaqti)", end)), h("div", { class: "grid two" }, field("Urinishlar soni", tries), field("O'tish foizi", pass))), [
    { label: "Bekor qilish", kind: "ghost", onClick: () => {} },
    ...(single ? [{ label: "Bitta o'quvchiga…", kind: "ghost", onClick: () => { assignTestModal(tests[0]).catch(fail); } }] : []),
    { label: "Topshiriq berish", onClick: async ({ setError }) => {
      const gids = picker.selected(); if (!gids.length) { setError("Kamida bitta guruh tanlang."); return false; }
      const r = await api("POST", "/content/assign/tests", { test_ids: tests.map((t) => t.id), group_ids: gids, start_at: start.value, deadline_at: end.value, attempts_limit: +tries.value, pass_percent: +pass.value });
      toast(`Topshiriqlar berildi: ${r.created}. Xabar: ${r.students_notified} ta o'quvchiga.${skipNote(r.skipped)}`, r.created ? "ok" : "");
      if (onDone) onDone();
    } },
  ], { wide: true });
}

/* Testning mavjud topshiriqlari: holat, muddat, urinishlar; bekor qilish */
async function testAssignmentsModal(test, onDone) {
  const body = h("div"), close = { fn: null };
  const draw = async () => {
    const info = (await loadOverview("test", [test.id]))[test.id];
    const rows = info.groups.map((g) => [g.name, badge(TEST_STATE[g.state], g.state === "open" ? "ok" : g.state === "upcoming" ? "warn" : ""), `${fmtDT(g.start_at)} — ${fmtDT(g.deadline_at)}`,
      `${g.attempts_limit} ta / ${g.pass_percent}%`, g.attempts, g.state === "closed" ? "" : h("button", { class: "btn ghost sm", type: "button", text: g.attempts ? "Tugatish" : "Bekor qilish",
        onclick: () => confirmBox(g.attempts ? "Topshiriqni tugatish" : "Topshiriqni bekor qilish",
          g.attempts ? `«${g.name}» guruhida urinishlar boshlangan: topshiriq hozir yopiladi, natijalar saqlanadi.` : `«${g.name}» guruhiga berilgan topshiriq o'chiriladi.`, g.attempts ? "Tugatish" : "Bekor qilish",
          async () => { await api("POST", `/content/test-assignments/${g.assignment_id}/revoke`, {}); toast("Bajarildi.", "ok"); if (onDone) onDone(); await draw(); }) })]);
    clear(body).append(table(["Guruh", "Holat", "Muddat", "Urinish / o'tish", "Boshlangan", ""], rows, "Bu test hali hech bir guruhga berilmagan."),
      info.students ? h("p", { class: "muted small", text: `Alohida o'quvchilarga berilgan topshiriqlar: ${info.students} ta.` }) : null);
  };
  await draw();
  modal(`«${test.title}» — topshiriqlar`, body, [{ label: "Yopish", kind: "ghost", onClick: () => {} }, { label: "Yangi topshiriq", onClick: () => { assignTestsModal([test], onDone).catch(fail); } }], { wide: true });
}
