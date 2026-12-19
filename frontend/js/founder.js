"use strict";
/* Boshqaruvchi paneli: boshqaruv, foydalanuvchilar, tuzilma, moliya, imtihon profillari, tasdiqlash, tizim. */

const METHOD = { cash: "Naqd", bank_transfer: "Bank o'tkazmasi", other: "Boshqa" };
const uid = () => (window.crypto && crypto.randomUUID ? crypto.randomUUID() : `k${Date.now()}${Math.random().toString(16).slice(2)}`);
const cancelBtn = { label: "Bekor qilish", kind: "ghost", onClick: () => {} };
const money = (el) => { const n = parseInt(String(el.value).replace(/\s/g, ""), 10); return Number.isFinite(n) ? n : NaN; };
const optInt = (el) => (el.value === "" ? null : +el.value);

function userPicker(role, label) {
  const q = input("search", "", { placeholder: "Ism yoki login bo'yicha qidirish…" });
  const sel = select([], "");
  const load = async () => {
    const r = await api("GET", "/founder/users" + qs({ role, q: q.value.trim(), limit: 50 }));
    clear(sel).append(...r.items.map((u) => h("option", { value: u.id, text: `${u.last_name || ""} ${u.first_name || ""} (${u.username})`.trim() })));
  };
  let t; q.addEventListener("input", () => { clearTimeout(t); t = setTimeout(() => load().catch(fail), 300); });
  load().catch(fail);
  return { el: h("div", null, field(label, q), sel), get: () => sel.value };
}

/* ================= BOSHQARUV PANELI ================= */
route("/", async () => {
  if (!["founder", "developer"].includes(state.user.role)) return false;
  const d = await api("GET", "/founder/dashboard");
  const f = d.finance;
  return h("div", null, h("h1", { text: "Boshqaruv paneli" }),
    h("div", { class: "grid" }, stat("O'quvchilar", d.students), stat("Ustozlar", d.teachers), stat("Guruhlar", d.groups), stat("Filiallar", d.branches),
      stat("Nashr qilingan savollar", d.published_questions), stat("Bugungi urinishlar", d.attempts_today), stat("Hozir onlayn", d.online_now, `bugun kirgan: ${d.active_today}`, d.online_now ? "ok" : ""), stat("Faol sessiyalar", d.active_sessions),
      h("a", { href: "#/f/approvals", style: "text-decoration:none;color:inherit" }, stat("Tasdiq kutmoqda", d.pending_review, "ko'rib chiqish →", d.pending_review ? "warn" : ""))),
    h("h2", { text: "Moliya" }),
    h("div", { class: "grid" }, stat("Bugungi tushum", uzs(f.today_income_uzs), null, "ok"), stat("Oylik tushum", uzs(f.month_income_uzs), null, "ok"),
      stat("Umumiy qarzdorlik", uzs(f.debt_total_uzs), `${f.contracts - f.fully_paid} ta shartnoma`, f.debt_total_uzs > 0 ? "warn" : "ok"), stat("Sof natija", uzs(f.net_uzs), "tushum − qaytarish − xarajat")),
    card("Shartnomalar holati", h("div", { class: "grid" }, stat("To'liq to'langan", f.fully_paid, null, "ok"), stat("Qisman to'langan", f.partially_paid, null, "warn"), stat("To'lanmagan", f.not_paid, null, f.not_paid ? "bad" : ""))),
    card("Filiallar kesimi", table(["Filial", "Tushum", "Qaytarish", "Xarajat", "Sof"], f.by_branch.map((b) => [b.branch, uzs(b.income_uzs), uzs(b.refunds_uzs), uzs(b.expenses_uzs), uzs(b.net_uzs)]), "Filial yo'q")));
});

/* ================= FOYDALANUVCHILAR ================= */
async function enrollModal(studentId, onDone) {
  const [courses, branches, groups] = await Promise.all([api("GET", "/founder/courses"), api("GET", "/founder/branches"), api("GET", "/founder/groups")]);
  if (!courses.items.length || !branches.items.length) { toast("Avval kurs va filial yarating (Tuzilma bo'limi).", "bad"); return; }
  const picker = studentId ? null : userPicker("student", "O'quvchi");
  const course = select(courses.items.map((c) => ({ value: c.id, label: c.name })), courses.items[0].id);
  const branch = select(branches.items.map((b) => ({ value: b.id, label: b.name })), branches.items[0].id);
  const group = select([], "");
  const fillGroups = () => clear(group).append(h("option", { value: "", text: "— guruhsiz —" }), ...groups.items.filter((g) => String(g.branch_id) === String(branch.value)).map((g) => h("option", { value: g.id, text: g.name })));
  branch.addEventListener("change", fillGroups); fillGroups();
  const start = input("date", todayStr()), disc = input("number", 0, { min: 0, step: 1000 }), price = input("number", "", { min: 0, step: 1000, placeholder: "Kurs narxi avtomatik olinadi" });
  modal("Kursga yozish", h("div", null, picker && picker.el, field("Kurs", course), field("Filial", branch), field("Guruh", group), field("Boshlanish sanasi", start),
    field("Chegirma (so'm)", disc), field("Shartnoma summasi (so'm)", price, "Bo'sh qoldirsangiz, joriy kurs narxi qo'llanadi va shartnomada muzlatiladi.")), [
    cancelBtn, { label: "Yozish", onClick: async () => {
      const sid = studentId || picker.get();
      if (!sid) throw new Error("O'quvchi tanlanmagan.");
      const r = await api("POST", "/founder/enrollments", { student_id: +sid, course_id: +course.value, branch_id: +branch.value, group_id: optInt(group), start_date: start.value,
        discount_uzs: money(disc) || 0, price_uzs: price.value === "" ? null : money(price) });
      toast(`Yozildi. Shartnoma: ${r.contract ? r.contract.contract_number : "—"}`, "ok"); if (onDone) onDone();
    } }]);
}

function userForm(role) {
  const f = { username: input("text", "", { maxlength: 64, autocomplete: "off" }), password: input("text", "", { autocomplete: "off", placeholder: "Parol" }),
    first: input("text", "", { maxlength: 80 }), last: input("text", "", { maxlength: 80 }), phone: input("tel", "", { placeholder: "+998…" }),
    birth: input("date", ""), start: input("date", todayStr()) };
  return { f, el: h("div", null, field("Login (username)", f.username), field(role === "founder" || role === "developer" ? "Parol (kamida 12 belgi)" : "Parol (kamida 8 belgi)", f.password, "Parolni siz tayinlaysiz va foydalanuvchiga o'zingiz aytasiz. Birinchi kirishda almashtirish so'ralmaydi."),
    h("div", { class: "grid two" }, field("Ism", f.first), field("Familiya", f.last)), field("Telefon", f.phone), field("Tug'ilgan sana", f.birth),
    role === "student" ? field("Kursni boshlagan sana", f.start) : null) };
}
const isDev = () => state.user.role === "developer";
const ROLE_NEW = { student: "Yangi o'quvchi", teacher: "Yangi ustoz", founder: "Yangi Boshqaruvchi", developer: "Yangi Dasturchi" };

route("/f/users", async () => {
  const st = { offset: 0, limit: 20, count: 0 };
  const fRole = select([{ value: "", label: "Barcha rollar" }, { value: "student", label: "O'quvchilar" }, { value: "teacher", label: "Ustozlar" }, { value: "founder", label: "Boshqaruvchilar" }, ...(isDev() ? [{ value: "developer", label: "Dasturchilar" }] : [])], "");
  const fStatus = select([{ value: "", label: "Faol va bloklangan" }, { value: "archived", label: "O'chirilganlar" }], "");
  const canManage = (u) => isDev() || ["student", "teacher"].includes(u.role);
  const fQ = input("search", "", { placeholder: "Ism yoki login…" });
  const box = h("div");
  const load = async () => {
    const r = await api("GET", "/founder/users" + qs({ role: fRole.value, status: fStatus.value, q: fQ.value.trim(), limit: st.limit, offset: st.offset }));
    st.count = r.items.length;
    clear(box).append(table(["Login", "F.I.Sh.", "Rol", "Holat", "Faollik", "Tug'ilgan", "Kurs boshlangan", ""], r.items.map((u) => [u.username, `${u.last_name || ""} ${u.first_name || ""}`.trim() || "—", ROLE[u.role], statusBadge(u.status), presence(u), fmtD(u.birth_date), fmtD(u.course_start_date),
      !canManage(u) ? h("small", { class: "muted", text: "Faqat Dasturchi boshqaradi" }) : h("div", null,
        u.status === "archived" ? h("button", { class: "btn ok sm", type: "button", text: "Tiklash", onclick: async () => { try { await api("PATCH", `/founder/users/${u.id}/status`, { status: "active" }); toast("Akkaunt tiklandi.", "ok"); load(); } catch (e) { fail(e); } } }) : [
        ["student", "teacher"].includes(u.role) ? h("button", { class: "btn ghost sm", type: "button", text: "Tahrir", onclick: () => editUser(u) }) : null,
        u.role === "student" ? h("button", { class: "btn ghost sm", type: "button", text: "Kursga yozish", onclick: () => enrollModal(u.id, load).catch(fail) }) : null,
        h("button", { class: "btn ghost sm", type: "button", text: "Parol", onclick: () => resetPw(u) }),
        h("button", { class: "btn ghost sm", type: "button", text: "Sessiyani tugatish", onclick: () => confirmBox("Sessiyani tugatish", `${u.username} tizimdan chiqariladi.`, "Tugatish", async () => { const r2 = await api("POST", `/founder/users/${u.id}/force-logout`); toast(`Bekor qilingan sessiyalar: ${r2.revoked}`, "ok"); }) }),
        u.id !== state.user.id ? [h("button", { class: "btn sm " + (u.status === "active" ? "danger" : "ok"), type: "button", text: u.status === "active" ? "Bloklash" : "Faollashtirish",
          onclick: () => confirmBox(u.status === "active" ? "Bloklash" : "Faollashtirish", `${u.username} akkauntini ${u.status === "active" ? "bloklaysizmi? Faol sessiyasi ham tugatiladi." : "qayta faollashtirasizmi?"}`, "Ha",
            async () => { await api("PATCH", `/founder/users/${u.id}/status`, { status: u.status === "active" ? "blocked" : "active" }); toast("Saqlandi.", "ok"); load(); }, u.status === "active" ? "danger" : "ok") }),
          h("button", { class: "btn danger sm", type: "button", text: "O'chirish", onclick: () => confirmBox("Akkauntni o'chirish", `${u.username} akkauntiga kirish yopiladi (tarix saqlanadi). Keyin "O'chirilganlar" ro'yxatidan tiklash mumkin.`, "O'chirish",
            async () => { await api("PATCH", `/founder/users/${u.id}/status`, { status: "archived" }); toast("Akkaunt o'chirildi.", "ok"); load(); }, "danger") })] : null])]), "Foydalanuvchi topilmadi"), pager(st, load));
  };
  const reset = () => { st.offset = 0; load(); };
  fRole.addEventListener("change", reset); fStatus.addEventListener("change", reset);
  let t; fQ.addEventListener("input", () => { clearTimeout(t); t = setTimeout(reset, 350); });

  function createUser(role) {
    const form = userForm(role);
    modal(ROLE_NEW[role], form.el, [cancelBtn, { label: "Yaratish", onClick: async () => {
      const f = form.f;
      await api("POST", "/founder/users", { username: f.username.value.trim(), password: f.password.value, role, first_name: f.first.value.trim(), last_name: f.last.value.trim(),
        phone: f.phone.value.trim() || null, birth_date: f.birth.value || null, course_start_date: role === "student" ? f.start.value : null });
      toast("Akkaunt yaratildi.", "ok"); load();
    } }]);
  }
  function editUser(u) {
    const first = input("text", u.first_name || ""), last = input("text", u.last_name || ""), phone = input("tel", ""), birth = input("date", u.birth_date || ""), start = input("date", u.course_start_date || "");
    modal(`Tahrirlash: ${u.username}`, h("div", null, h("div", { class: "grid two" }, field("Ism", first), field("Familiya", last)), field("Telefon (o'zgartirish uchun kiriting)", phone), field("Tug'ilgan sana", birth),
      u.role === "student" ? field("Kursni boshlagan sana", start) : null), [cancelBtn, { label: "Saqlash", onClick: async () => {
      await api("PATCH", `/founder/users/${u.id}`, { first_name: first.value.trim() || null, last_name: last.value.trim() || null, phone: phone.value.trim() || null,
        birth_date: birth.value || null, course_start_date: u.role === "student" ? start.value || null : null });
      toast("Saqlandi.", "ok"); load();
    } }]);
  }
  function resetPw(u) {
    const pw = input("text", "", { autocomplete: "off", placeholder: "Yangi vaqtinchalik parol" });
    modal(`Parolni tiklash: ${u.username}`, h("div", null, field(["founder", "developer"].includes(u.role) ? "Yangi parol (kamida 12 belgi)" : "Yangi parol (kamida 8 belgi)", pw), h("p", { class: "muted", text: "Parol esdan chiqqanda yangisini tayinlab, foydalanuvchiga aytasiz. Eski sessiyalari tugatiladi; almashtirish so'ralmaydi." })),
      [cancelBtn, { label: "Tiklash", onClick: async () => { await api("POST", "/auth/reset-password", { user_id: u.id, new_password: pw.value }); toast("Parol almashtirildi.", "ok"); } }]);
  }
  await load();
  return h("div", null, h("div", { class: "row between" }, h("h1", { text: "Foydalanuvchilar" }), h("div", { class: "row" },
    h("button", { class: "btn", type: "button", text: "+ O'quvchi", onclick: () => createUser("student") }), h("button", { class: "btn ghost", type: "button", text: "+ Ustoz", onclick: () => createUser("teacher") }),
    isDev() ? h("button", { class: "btn ghost", type: "button", text: "+ Boshqaruvchi", onclick: () => createUser("founder") }) : null,
    isDev() ? h("button", { class: "btn ghost", type: "button", text: "+ Dasturchi", onclick: () => createUser("developer") }) : null)),
    card(null, h("div", { class: "row" }, fQ, fRole, fStatus), box));
});

/* ================= TUZILMA: filial, kurs, guruh, yozilish ================= */
/* tuzilma elementini savatga o'chirish */
const trashBtn = (kind, id, label, after) => h("button", { class: "btn danger sm", type: "button", text: "O'chirish", onclick: () => confirmBox("Savatga o'chirish",
  `"${label}" savatga tushadi, keyin Savat bo'limidan tiklash mumkin.`, "O'chirish", async () => { await api("POST", "/content/trash/delete", { kind, id }); toast("Savatga o'chirildi.", "ok"); after(); }, "danger") });

route("/f/structure", async () => h("div", null, h("h1", { text: "Tuzilma" }), tabs([
  { label: "Filiallar", render: async () => {
    const r = await api("GET", "/founder/branches");
    const add = () => { const n = input("text", ""), a = input("text", ""), p = input("tel", "");
      modal("Yangi filial", h("div", null, field("Nomi", n), field("Manzil", a), field("Telefon", p)), [cancelBtn, { label: "Qo'shish", onClick: async () => {
        await api("POST", "/founder/branches", { name: n.value.trim(), address: a.value.trim() || null, phone: p.value.trim() || null }); toast("Filial qo'shildi.", "ok"); go("/f/structure"); } }]); };
    return card(null, h("div", { class: "row end" }, h("button", { class: "btn", type: "button", text: "+ Filial", onclick: add })),
      table(["#", "Nomi", "Manzil", "Telefon", "Holat", ""], r.items.map((b) => [b.id, b.name, b.address || "—", b.phone || "—", statusBadge(b.status), trashBtn("branch", b.id, b.name, () => go("/f/structure"))]), "Filial yo'q"));
  } },
  { label: "Kurslar", render: async () => {
    const [r, br] = await Promise.all([api("GET", "/founder/courses"), api("GET", "/founder/branches")]);
    const addCourse = () => { const n = input("text", ""), c = input("text", "", { placeholder: "Masalan: B" }), d = input("number", 60, { min: 1 });
      modal("Yangi kurs", h("div", null, field("Nomi", n), field("Toifa", c), field("Davomiyligi (kun)", d)), [cancelBtn, { label: "Qo'shish", onClick: async () => {
        await api("POST", "/founder/courses", { name: n.value.trim(), category: c.value.trim(), duration_days: +d.value }); toast("Kurs qo'shildi.", "ok"); go("/f/structure"); } }]); };
    const setPrice = (course) => { const p = input("number", "", { min: 0, step: 1000 }), b = select([{ value: "", label: "Barcha filiallar" }, ...br.items.map((x) => ({ value: x.id, label: x.name }))], ""), d = input("date", todayStr());
      modal(`Narx: ${course.name}`, h("div", null, field("Narx (so'm)", p), field("Filial", b), field("Amal qilish boshlanishi", d), h("p", { class: "muted", text: "Yangi narx faqat yangi shartnomalarga ta'sir qiladi. Eski shartnomalar o'zgarmaydi." })),
        [cancelBtn, { label: "Saqlash", onClick: async () => { await api("POST", `/founder/courses/${course.id}/price`, { price_uzs: money(p), branch_id: optInt(b), valid_from: d.value }); toast("Narx saqlandi.", "ok"); go("/f/structure"); } }]); };
    return card(null, h("div", { class: "row end" }, h("button", { class: "btn", type: "button", text: "+ Kurs", onclick: addCourse })),
      table(["Kurs", "Toifa", "Davomiylik", "Joriy narxlar", ""], r.items.map((c) => [c.name, c.category, `${c.duration_days} kun`,
        c.prices.filter((p) => !p.valid_to).map((p) => `${p.branch_name || "Barcha filiallar"}: ${uzs(p.price_uzs)}`).join("; ") || h("span", { class: "muted", text: "narx belgilanmagan" }),
        h("div", null, h("button", { class: "btn ghost sm", type: "button", text: "Narx belgilash", onclick: () => setPrice(c) }), trashBtn("course", c.id, c.name, () => go("/f/structure")))]), "Kurs yo'q"));
  } },
  { label: "Guruhlar", render: async () => {
    const [gr, br, co] = await Promise.all([api("GET", "/founder/groups"), api("GET", "/founder/branches"), api("GET", "/founder/courses")]);
    const addGroup = () => { const n = input("text", ""), b = select(br.items.map((x) => ({ value: x.id, label: x.name })), br.items[0] ? br.items[0].id : ""), c = select([{ value: "", label: "— kurssiz —" }, ...co.items.map((x) => ({ value: x.id, label: x.name }))], "");
      modal("Yangi guruh", h("div", null, field("Nomi", n), field("Filial", b), field("Kurs", c)), [cancelBtn, { label: "Qo'shish", onClick: async () => {
        await api("POST", "/founder/groups", { name: n.value.trim(), branch_id: +b.value, course_id: optInt(c) }); toast("Guruh qo'shildi.", "ok"); go("/f/structure"); } }]); };
    const assign = (g) => { const p = userPicker("teacher", "Ustoz");
      modal(`Ustoz biriktirish: ${g.name}`, p.el, [cancelBtn, { label: "Biriktirish", onClick: async () => { await api("POST", `/founder/groups/${g.id}/teachers`, { teacher_id: +p.get() }); toast("Biriktirildi.", "ok"); go("/f/structure"); } }]); };
    const unassign = (g) => { const p = userPicker("teacher", "Olib tashlanadigan ustoz");
      modal(`Ustozni olib tashlash: ${g.name}`, p.el, [cancelBtn, { label: "Olib tashlash", kind: "danger", onClick: async () => { await api("DELETE", `/founder/groups/${g.id}/teachers/${p.get()}`); toast("Olib tashlandi.", "ok"); go("/f/structure"); } }]); };
    return card(null, h("div", { class: "row end" }, h("button", { class: "btn", type: "button", text: "+ Guruh", onclick: addGroup })),
      table(["Guruh", "Filial", "Kurs", "O'quvchilar", "Ustozlar", ""], gr.items.map((g) => [g.name, g.branch_name, g.course_name || "—", g.members, g.teachers || h("span", { class: "muted", text: "biriktirilmagan" }),
        h("div", null, h("button", { class: "btn ghost sm", type: "button", text: "+ Ustoz", onclick: () => assign(g) }), g.teachers ? h("button", { class: "btn ghost sm", type: "button", text: "− Ustoz", onclick: () => unassign(g) }) : null, trashBtn("group", g.id, g.name, () => go("/f/structure")))]), "Guruh yo'q"));
  } },
  { label: "Yozilishlar", render: async () => {
    const r = await api("GET", "/founder/enrollments");
    const move = async (e) => { const groups = (await api("GET", "/founder/groups")).items, brs = (await api("GET", "/founder/branches")).items;
      const g = select([{ value: "", label: "— o'zgarmasin —" }, ...groups.map((x) => ({ value: x.id, label: `${x.name} (${x.branch_name})` }))], ""), b = select([{ value: "", label: "— o'zgarmasin —" }, ...brs.map((x) => ({ value: x.id, label: x.name }))], "");
      modal(`Ko'chirish: ${e.last_name} ${e.first_name}`, h("div", null, field("Yangi guruh", g), field("Yangi filial", b), h("p", { class: "muted", text: "Tarixiy natijalar, davomat va to'lovlar saqlanadi." })),
        [cancelBtn, { label: "Ko'chirish", onClick: async () => { await api("POST", `/founder/students/${e.student_id}/move`, { group_id: optInt(g), branch_id: optInt(b) }); toast("Ko'chirildi.", "ok"); go("/f/structure"); } }]); };
    return card(null, h("div", { class: "row end" }, h("button", { class: "btn", type: "button", text: "+ Kursga yozish", onclick: () => enrollModal(null, () => go("/f/structure")).catch(fail) })),
      table(["O'quvchi", "Kurs", "Filial", "Guruh", "Boshlangan", "Holat", ""], r.items.map((e) => [`${e.last_name} ${e.first_name}`, e.course_name, e.branch_name, e.group_name || "—", fmtD(e.start_date), statusBadge(e.status),
        e.status === "active" ? h("button", { class: "btn ghost sm", type: "button", text: "Ko'chirish", onclick: () => move(e).catch(fail) }) : ""]), "Yozilishlar yo'q"));
  } },
])));

/* ================= MOLIYA ================= */
async function contractModal(id, reload) {
  const c = await api("GET", `/founder/finance/contracts/${id}`);
  const paid = c.paid_uzs - c.reversed_uzs;
  const amount = input("number", c.balance_uzs > 0 ? c.balance_uzs : "", { min: 1, step: 1000 }), method = select(Object.entries(METHOD).map(([v, l]) => ({ value: v, label: l })), "cash");
  const date = input("date", todayStr()), receipt = input("text", "", { maxlength: 60 }), note = input("text", "", { maxlength: 200 });
  const key = uid();   // takroriy bosishda to'lov ikki marta yozilmasligi uchun
  let close;
  const refresh = () => { close(); reload(); contractModal(id, reload).catch(fail); };
  const payBtn = h("button", { class: "btn ok", type: "button", text: "To'lovni qabul qilish", disabled: c.balance_uzs <= 0, onclick: async () => {
    payBtn.disabled = true;
    try { const r = await api("POST", "/founder/finance/payments", { contract_id: id, amount_uzs: money(amount), method: method.value, received_date: date.value, receipt_no: receipt.value.trim() || null, note: note.value.trim() || null, idempotency_key: key });
      toast(r.duplicate ? "Bu to'lov allaqachon yozilgan." : "To'lov qabul qilindi.", "ok"); refresh(); } catch (e) { fail(e); payBtn.disabled = false; } } });
  const reverse = (p) => { const a = input("number", p.amount_uzs - p.reversed_uzs, { min: 1, step: 1000 }), why = input("text", "", { maxlength: 200, placeholder: "Sabab (majburiy)" });
    modal("To'lovni qaytarish", h("div", null, h("p", { class: "muted", text: `To'lov: ${uzs(p.amount_uzs)} (${fmtD(p.received_date)}). To'lov o'chirilmaydi — qaytarish alohida yozuv sifatida saqlanadi.` }), field("Qaytariladigan summa", a), field("Sabab", why)),
      [cancelBtn, { label: "Qaytarish", kind: "danger", onClick: async () => { await api("POST", `/founder/finance/payments/${p.id}/reverse`, { amount_uzs: money(a), reason: why.value.trim() }); toast("Qaytarildi.", "ok"); refresh(); } }]); };
  const changeDiscount = () => { const d = input("number", c.discount_uzs, { min: 0, step: 1000 }), why = input("text", "", { maxlength: 200, placeholder: "Sabab (majburiy)" });
    modal("Chegirmani o'zgartirish", h("div", null, h("p", { class: "muted", text: `Shartnoma summasi: ${uzs(c.total_amount_uzs)}. Hozirgi chegirma: ${uzs(c.discount_uzs)}.` }), field("Yangi chegirma (so'm)", d), field("Sabab", why)),
      [cancelBtn, { label: "Saqlash", onClick: async () => { await api("POST", `/founder/finance/contracts/${id}/discount`, { discount_uzs: money(d), reason: why.value.trim() }); toast("Chegirma saqlandi.", "ok"); refresh(); } }]); };
  close = modal(`Shartnoma ${c.contract_number}`, h("div", null, h("div", { class: "muted", text: `${c.last_name} ${c.first_name} · ${c.course_name} · ${c.branch_name}` }),
    c.phone ? h("div", null, h("a", { href: "tel:" + c.phone.replace(/[^\d+]/g, ""), text: "📞 " + c.phone })) : null,
    h("div", { class: "grid", style: "margin-top:12px" }, stat("Shartnoma", uzs(c.total_amount_uzs), c.discount_uzs ? `Chegirma: ${uzs(c.discount_uzs)}` : null), stat("To'langan", uzs(paid), null, "ok"), stat("Qoldiq", uzs(c.balance_uzs), null, c.balance_uzs > 0 ? "warn" : "ok")),
    h("h3", { text: "To'lovlar" }), table(["Sana", "Summa", "Usul", "Chek", "Qaytarilgan", ""], c.payments.map((p) => [fmtD(p.received_date), uzs(p.amount_uzs), METHOD[p.method] || p.method, p.receipt_no || "—", p.reversed_uzs ? uzs(p.reversed_uzs) : "—",
      h("div", null, h("button", { class: "btn ghost sm", type: "button", text: "Kvitansiya", onclick: () => showReceipt(p.id).catch(fail) }),
        p.amount_uzs - p.reversed_uzs > 0 ? h("button", { class: "btn ghost sm", type: "button", text: "Qaytarish", onclick: () => reverse(p) }) : "")]), "To'lovlar yo'q"),
    h("div", { class: "row", style: "margin-top:10px" }, h("button", { class: "btn ghost sm", type: "button", text: "Chegirmani o'zgartirish", onclick: changeDiscount })),
    c.balance_uzs > 0 ? h("div", null, h("h3", { text: "Yangi to'lov" }), h("div", { class: "grid two" }, field("Summa (so'm)", amount), field("Usul", method)), h("div", { class: "grid two" }, field("Sana", date), field("Chek raqami", receipt)), field("Izoh", note), payBtn)
      : h("p", { class: "muted", text: "Shartnoma to'liq to'langan." })), [], { wide: true });
}

/* ================= IMTIHON PROFILLARI ================= */
const PROFILE_PRESETS = [
  { label: "B toifa — rasmiy format (20 savol)", q: 20, m: 25, p: 18 },
  { label: "Tezkor mashq (10 savol)", q: 10, m: 10, p: 9 },
  { label: "Katta sinov (50 savol)", q: 50, m: 60, p: 45 },
];
const pctOf = (a, b) => (b ? Math.round((a * 100) / b) : 0);

async function profileForm(p, done) {
  const isNew = !p;
  p = p || { name: "", category: "B", mode: "exam", question_count: 20, duration_seconds: 1500, pass_threshold: 18, selection_rules: {}, source_note: "" };
  const cats = await loadCategories();
  const name = input("text", p.name, { maxlength: 100, placeholder: "Masalan: B toifa — haqiqiy imtihon" }), cat = input("text", p.category, { maxlength: 20, style: "max-width:120px" });
  const q = input("number", p.question_count, { min: 1, max: 200, inputmode: "numeric" }), m = input("number", Math.round(p.duration_seconds / 60), { min: 1, max: 360, inputmode: "numeric" }), thr = input("number", p.pass_threshold, { min: 0, inputmode: "numeric" });
  const mode = select([{ value: "exam", label: "Imtihon" }, { value: "practice", label: "Mashq" }], p.mode), note = input("text", p.source_note || "", { maxlength: 300, placeholder: "Ixtiyoriy: o'quvchilarga ko'rinadigan qisqa izoh" });
  const sum = h("div", { class: "pf-sum" });
  const per0 = (p.selection_rules && p.selection_rules.per_category) || {};
  const byCat = h("input", { type: "checkbox", checked: Object.keys(per0).length > 0 });
  const quotas = h("div", { class: "pf-quotas" }), inputs = {};
  cats.forEach((c) => { const i = input("number", per0[c.id] || "", { min: 0, max: 200, inputmode: "numeric", placeholder: "0" }); inputs[c.id] = i; i.addEventListener("input", upd); quotas.append(h("label", { class: "pf-q" }, h("span", { text: c.name }), i)); });
  const quotaSum = () => Object.values(inputs).reduce((a, i) => a + (+i.value || 0), 0);
  function upd() {
    quotas.hidden = !byCat.checked;
    const n = +q.value || 0, t = +thr.value || 0, mins = +m.value || 0;
    let msg = `${n} savol · ${mins} daqiqa · o'tish: ${t} ta to'g'ri (${pctOf(t, n)}%) · ruxsat etilgan xato: ${Math.max(0, n - t)} ta`;
    let bad = t > n;
    if (byCat.checked) { const qs_ = quotaSum(); msg += ` · toifalar yig'indisi: ${qs_}/${n}`; if (qs_ !== n) bad = true; }
    setRich(sum, (bad ? "⚠ " : "✔ ") + msg); sum.classList.toggle("bad", bad);
  }
  [q, m, thr].forEach((i) => i.addEventListener("input", upd)); byCat.addEventListener("change", upd);
  const presets = h("div", { class: "chips" }, PROFILE_PRESETS.map((x) => h("button", { type: "button", class: "chip", text: x.label, onclick: () => { q.value = x.q; m.value = x.m; thr.value = x.p; if (!name.value.trim()) name.value = x.label.split(" (")[0]; upd(); } })));
  upd();
  modal(isNew ? "Yangi imtihon profili" : "Profilni tahrirlash", h("div", null,
    isNew ? h("div", null, h("div", { class: "muted", text: "Tayyor shablon:" }), presets) : null,
    field("Nomi", name), h("div", { class: "grid two" }, field("Toifa", cat), field("Turi", mode)),
    h("div", { class: "grid three" }, field("Savollar soni", q), field("Vaqt (daqiqa)", m), field("O'tish uchun to'g'ri javob", thr)),
    h("label", { class: "inline" }, byCat, h("span", { text: "Savollarni mavzular (toifalar) bo'yicha taqsimlash" })), quotas,
    field("Izoh", note), sum,
    p.version > 1 || !isNew ? h("small", { class: "muted", text: "Savollar soni, vaqt yoki o'tish bali o'zgarsa yangi versiya bo'ladi; eski natijalar o'z qoidalari bilan saqlanadi." }) : null),
    [cancelBtn, { label: isNew ? "Yaratish" : "Saqlash", kind: "ok", onClick: async () => {
      const rules = byCat.checked ? { per_category: Object.fromEntries(Object.entries(inputs).filter(([, i]) => +i.value > 0).map(([k, i]) => [k, +i.value])) } : {};
      const body = { name: name.value.trim(), category: cat.value.trim() || "B", mode: mode.value, question_count: +q.value, duration_seconds: Math.round(+m.value * 60), pass_threshold: +thr.value, selection_rules: rules, description: note.value.trim() };
      if (isNew) await api("POST", "/founder/exam-profiles", body); else await api("PUT", `/founder/exam-profiles/${p.id}`, body);
      toast(isNew ? "Profil yaratildi." : "Saqlandi.", "ok"); done(); } }], { wide: true });
}

route("/f/exams", async () => {
  const r = await api("GET", "/founder/exam-profiles");
  const reload = () => go("/f/exams");
  const act = (p, action, okMsg) => async () => { try { await api("POST", `/founder/exam-profiles/${p.id}/status`, { action }); toast(okMsg, "ok"); reload(); } catch (e) { fail(e); } };
  const count = (s) => r.items.filter((x) => x.status === s).length;
  let filter = "all";
  const box = h("div", { class: "pf-list" }), chips = h("div", { class: "chips" });
  const check = async (p, out) => { try { const c = await api("GET", `/founder/exam-profiles/${p.id}/check`); setRich(out, (c.ok ? "✔ " : "⚠ ") + c.message); out.className = "pf-check " + (c.ok ? "ok" : "bad"); } catch (e) { fail(e); } };
  const menu = (p) => { const items = [
    ["✏️ Tahrirlash", () => profileForm(p, reload).catch(fail)], ["⧉ Nusxa olish", async () => { await api("POST", `/founder/exam-profiles/${p.id}/duplicate`); toast("Nusxa qoralama sifatida yaratildi.", "ok"); reload(); }],
    p.status === "archived" ? ["♻️ Arxivdan chiqarish", act(p, "restore", "Arxivdan chiqarildi.")] : ["🗄 Arxivlash", act(p, "archive", "Arxivlandi.")],
    ["🗑 O'chirish", () => confirmBox("Profilni o'chirish", p.attempts ? `«${p.name}» bilan ${p.attempts} ta imtihon topshirilgan — o'chirib bo'lmaydi. Arxivlansinmi?` : `«${p.name}» butunlay o'chirilsinmi?`, p.attempts ? "Arxivlash" : "O'chirish",
      async () => { if (p.attempts) await api("POST", `/founder/exam-profiles/${p.id}/status`, { action: "archive" }); else await api("DELETE", `/founder/exam-profiles/${p.id}`); toast("Tayyor.", "ok"); reload(); })]];
    modal(p.name, h("div", { class: "pf-menu" }, items.map(([l, fn]) => h("button", { class: "btn ghost", type: "button", text: l, onclick: (e) => { e.target.closest(".backdrop").remove(); fn(); } }))), [cancelBtn]); };
  const draw = () => {
    clear(chips).append(...[["all", `Hammasi (${r.items.length})`], ["published", `Nashr qilingan (${count("published")})`], ["draft", `Qoralama (${count("draft")})`], ["archived", `Arxiv (${count("archived")})`]]
      .map(([k, l]) => h("button", { type: "button", class: "chip" + (filter === k ? " on" : ""), text: l, onclick: () => { filter = k; draw(); } })));
    const list = r.items.filter((p) => filter === "all" ? p.status !== "archived" : p.status === filter);
    clear(box);
    if (!list.length) box.append(h("p", { class: "muted", text: "Bu bo'limda profil yo'q." }));
    list.forEach((p) => { const out = h("div", { class: "pf-check" });
      box.append(h("section", { class: "card pf-card " + p.status },
        h("div", { class: "row between" }, h("div", null, h("strong", { class: "pf-name", text: p.name }), h("div", { class: "pf-badges" }, statusBadge(p.status), badge(p.category), badge(p.mode === "exam" ? "Imtihon" : "Mashq"), p.version > 1 ? badge("v" + p.version) : null)),
          h("button", { class: "btn ghost sm pf-more", type: "button", "aria-label": "Boshqa amallar", text: "⋯", onclick: () => menu(p) })),
        h("div", { class: "pf-facts" }, h("span", { text: `📝 ${p.question_count} savol` }), h("span", { text: `⏱ ${Math.round(p.duration_seconds / 60)} daq` }), h("span", { text: `🎯 ${p.pass_threshold} ta to'g'ri (${pctOf(p.pass_threshold, p.question_count)}%)` })),
        p.source_note && !p.source_note.startsWith("Namuna qiymat") ? h("div", { class: "muted", text: p.source_note }) : null,
        h("div", { class: "muted pf-stats", text: p.attempts ? `${p.attempts} ta urinish · o'tgan: ${pctOf(p.passed_count, p.attempts)}% · o'rtacha natija: ${p.avg_pct ?? 0}%` : "Hali topshirilmagan" }),
        out,
        h("div", { class: "row pf-actions" },
          p.status === "published" ? h("button", { class: "btn ghost", type: "button", text: "Yashirish", onclick: act(p, "unpublish", "Qoralamaga qaytarildi.") }) : h("button", { class: "btn ok", type: "button", text: "✔ Nashr qilish", onclick: act(p, "publish", "Nashr qilindi — o'quvchilar ko'radi.") }),
          h("button", { class: "btn ghost", type: "button", text: "Savollar yetarlimi?", onclick: () => check(p, out) }))));
      if (p.status === "published") check(p, out); });
  };
  draw();
  return h("div", null, h("div", { class: "row between" }, h("h1", { text: "Imtihon profillari" }), h("button", { class: "btn", type: "button", text: "+ Yangi profil", onclick: () => profileForm(null, reload).catch(fail) })),
    h("p", { class: "muted", text: "Profil — imtihon qoidalari: savollar soni, vaqt va o'tish bali. «Nashr qilish» bosilishi bilan o'quvchilar shu profil bilan imtihon topshira oladi." }), chips, box);
});

/* ================= TASDIQLASH NAVBATI ================= */
route("/f/approvals", async () => {
  const [qs_, ts, ls, ms] = await Promise.all([api("GET", "/content/questions?status=pending&limit=50"), api("GET", "/content/tests?status=pending&limit=50"), api("GET", "/content/lessons?status=pending&limit=50"), api("GET", "/content/materials?status=pending&limit=50")]);
  const reload = () => go("/f/approvals");
  const viewTest = async (t) => { const d = await api("GET", `/content/tests/${t.id}`); modal(t.title, h("ol", null, d.questions.map((q) => h("li", { text: trunc(q.text, 140) }))), [cancelBtn]); };
  const viewLesson = async (l) => { const d = await api("GET", `/content/lessons/${l.id}`); modal(d.title, h("div", null, h("div", { class: "pre", text: d.body }), mediaGallery(d.media)), [cancelBtn], { wide: true }); };
  const viewMaterial = async (m) => { const d = await api("GET", `/content/materials/${m.id}`); modal(d.title, h("div", null, d.body ? h("div", { class: "pre", text: d.body }) : null, mediaGallery(d.media)), [cancelBtn], { wide: true }); };
  const empty = !qs_.items.length && !ts.items.length && !ls.items.length && !ms.items.length;
  return h("div", null, h("h1", { text: "Tasdiqlash navbati" }), empty ? card(null, h("p", { class: "muted", text: "Hozircha tasdiq kutayotgan kontent yo'q." })) : null,
    qs_.items.length ? card(`Savollar (${qs_.items.length})`, h("ul", { class: "list" }, qs_.items.map((q) => h("li", { class: "item" }, h("strong", { text: q.text }), mediaView(q.media, { small: true }),
      h("div", { class: "muted" }, q.options.map((o) => `${q.correct.includes(o.key) ? "✓" : "•"} ${o.key}) ${o.text}`).join("   ")), q.explanation ? h("div", { class: "explain", text: q.explanation }) : null, h("div", { class: "row", style: "margin-top:8px" }, statusButtons("questions", q, reload)))))) : null,
    ts.items.length ? card(`Testlar (${ts.items.length})`, table(["Test", "Savollar", ""], ts.items.map((t) => [t.title, t.question_count, h("div", null, h("button", { class: "btn ghost sm", type: "button", text: "Ko'rish", onclick: () => viewTest(t).catch(fail) }), statusButtons("tests", t, reload))]))) : null,
    ls.items.length ? card(`Darslar (${ls.items.length})`, table(["Dars", "Toifa", ""], ls.items.map((l) => [l.title, l.category || "—", h("div", null, h("button", { class: "btn ghost sm", type: "button", text: "Ko'rish", onclick: () => viewLesson(l).catch(fail) }), statusButtons("lessons", l, reload))]))) : null,
    ms.items.length ? card(`Materiallar (${ms.items.length})`, table(["Material", "Fayllar", ""], ms.items.map((m) => [m.title, m.files, h("div", null, h("button", { class: "btn ghost sm", type: "button", text: "Ko'rish", onclick: () => viewMaterial(m).catch(fail) }), statusButtons("materials", m, reload))]))) : null);
});

/* ================= DAVOMAT (Boshqaruvchi) ================= */
route("/f/attendance", async () => {
  const groups = (await api("GET", "/founder/groups")).items;
  if (!groups.length) return h("div", null, h("h1", { text: "Davomat" }), card(null, h("p", { class: "muted", text: "Avval guruh yarating." })));
  const sel = select(groups.map((g) => ({ value: g.id, label: `${g.name} · ${g.branch_name}` })), groups[0].id);
  const holder = h("div");
  const draw = () => clear(holder).append(attendancePanel("/founder", sel.value));
  sel.addEventListener("change", draw); draw();
  return h("div", null, h("h1", { text: "Davomat" }), card(null, field("Guruh", sel), holder));
});

/* ================= TIZIM ================= */
route("/f/system", async () => h("div", null, h("h1", { text: "Tizim" }), tabs([
  { label: "Statistika", render: () => usageTab() },
  { label: "Sozlamalar", render: async () => {
    const s = await api("GET", "/founder/settings");
    const tp = select([{ value: "0", label: "Yo'q — Boshqaruvchi tasdig'i kerak" }, { value: "1", label: "Ha — mustaqil nashr qiladi" }], s.teacher_can_publish);
    const hrs = input("number", s.attendance_edit_hours, { min: 0, max: 720 });
    const save = async (key, el) => { try { await api("PUT", `/founder/settings/${key}`, { value: el.value }); toast("Saqlandi.", "ok"); } catch (e) { fail(e); } };
    return card(null, field("Ustoz kontentni (savol, test, dars) mustaqil nashr qila oladimi?", tp), h("button", { class: "btn", type: "button", text: "Saqlash", onclick: () => save("teacher_can_publish", tp) }),
      h("hr", { style: "border:0;border-top:1px solid var(--border);margin:18px 0" }),
      field("Ustoz davomatni qayd etgandan keyin necha soat tahrirlay oladi?", hrs), h("button", { class: "btn", type: "button", text: "Saqlash", onclick: () => save("attendance_edit_hours", hrs) }));
  } },
  { label: "E'lon yuborish", render: async () => {
    const br = (await api("GET", "/founder/branches")).items;
    const title = input("text", "", { maxlength: 200 }), body = h("textarea", { maxlength: 4000 }), b = select([{ value: "", label: "Barcha filiallar" }, ...br.map((x) => ({ value: x.id, label: x.name }))], "");
    const mp = mediaPicker([], { max: 5, kinds: ["image", "gif", "video"] });
    return card(null, field("Sarlavha", title), field("Matn", body), field("Rasm / GIF / video", mp.el), field("Kimga", b), h("button", { class: "btn", type: "button", text: "Yuborish", onclick: () => confirmBox("E'lon yuborish", "E'lon tanlangan filial o'quvchilariga xabar sifatida yuboriladi.", "Yuborish", async () => {
      const r = await api("POST", "/founder/announcements", { title: title.value.trim(), body: body.value.trim(), branch_id: optInt(b), media_ids: mp.ids() }); toast(`Yuborildi: ${r.recipients} ta o'quvchi.`, "ok"); title.value = ""; body.value = ""; go("/f/system"); }, "") }));
  } },
  { label: "Audit jurnali", render: async () => {
    const st = { offset: 0, limit: 20, count: 0 }, box = h("div");
    const load = async () => { const r = await api("GET", "/founder/audit-logs" + qs({ limit: st.limit, offset: st.offset })); st.count = r.items.length;
      clear(box).append(table(["Vaqt", "Foydalanuvchi", "Amal", "Obyekt", "Tafsilot"], r.items.map((a) => [fmtDT(a.created_at), a.actor_id || "tizim", a.action, `${a.entity_type} ${a.entity_id || ""}`, trunc(a.after_data || "", 70)]), "Yozuv yo'q"), pager(st, load)); };
    await load(); return card(null, box);
  } },
  { label: "Holat", render: async () => {
    const [hl, d] = await Promise.all([api("GET", "/founder/system/health"), api("GET", "/founder/dashboard")]);
    return card(null, h("div", { class: "grid" }, stat("Server", hl.status === "ok" ? "Ishlayapti" : hl.status, null, "ok"), stat("Ma'lumotlar bazasi", hl.db === "ok" ? "Ulangan" : hl.db, null, "ok"), stat("Faol sessiyalar", d.active_sessions)),
      h("p", { class: "muted", text: "Zaxira nusxa (backup) bo'yicha ko'rsatma README faylida." }));
  } },
])));


/* ================= YO'L BELGILARI (REF-09) ================= */
route("/f/signs", async () => {
  const box = h("div");
  const load = async () => {
    const r = await api("GET", "/content/signs");
    clear(box).append(table(["", "Kod / nom", "Guruh", "Holat", ""], r.items.map((x) => [mediaView(x.media, { small: true }) || "—", (x.code ? x.code + " · " : "") + x.name, x.group_name, statusBadge(x.status),
      h("div", null, h("button", { class: "btn ghost sm", type: "button", text: "Tahrir", onclick: () => edit(x.id).catch(fail) }),
        h("button", { class: "btn danger sm", type: "button", text: "O'chirish", onclick: () => confirmBox("Savatga o'chirish", "Belgi savatga tushadi, keyin tiklash mumkin.", "O'chirish", async () => { await api("POST", "/content/trash/delete", { kind: "sign", id: x.id }); toast("Savatga o'chirildi.", "ok"); load(); }, "danger") }))]), "Belgilar kutubxonasi bo'sh"));
  };
  async function edit(id) {
    const x = id ? await api("GET", `/content/signs/${id}`) : { group_name: "", code: "", name: "", meaning: "", usage_note: "", similar_ids: [], question_ids: [], status: "draft", media: null };
    const group = input("text", x.group_name, { maxlength: 100, placeholder: "Ogohlantiruvchi, Taqiqlovchi, …" }), code = input("text", x.code || "", { maxlength: 20 });
    const name = input("text", x.name, { maxlength: 200 }), meaning = h("textarea", { value: x.meaning, style: "min-height:70px" }), usage = h("textarea", { value: x.usage_note || "", style: "min-height:60px" });
    const sim = input("text", x.similar_ids.join(", "), { placeholder: "O'xshash belgi ID'lari: 3, 7" }), qids = input("text", x.question_ids.join(", "), { placeholder: "Savol ID'lari: 12, 15, 20" });
    const st = select([{ value: "draft", label: "Qoralama" }, { value: "published", label: "Nashr qilingan" }, { value: "archived", label: "Arxiv" }], x.status);
    const mp = mediaPicker(x.media ? [x.media] : [], { max: 1, kinds: ["image", "gif"] });
    const nums = (el) => el.value.split(",").map((v) => v.trim()).filter(Boolean).map(Number);
    modal(id ? `Belgi #${id}` : "Yangi belgi", h("div", null, h("div", { class: "grid two" }, field("Guruh", group), field("Kod", code)), field("Nomi", name), field("Ma'nosi", meaning), field("Qo'llanilishi", usage),
      field("O'xshash belgilar", sim), field("Bog'langan savollar (shu belgi bo'yicha test uchun)", qids), field("Holat", st), h("div", { class: "field" }, h("span", { class: "lbl", text: "Rasm" }), mp.el)), [
      { label: "Bekor qilish", kind: "ghost", onClick: () => {} },
      { label: "Saqlash", onClick: async () => {
        const body = { group_name: group.value.trim(), code: code.value.trim() || null, name: name.value.trim(), meaning: meaning.value.trim(), usage_note: usage.value.trim() || null,
          similar_ids: nums(sim), question_ids: nums(qids), media_id: mp.first(), status: st.value };
        if (id) await api("PUT", `/content/signs/${id}`, body); else await api("POST", "/content/signs", body);
        toast("Saqlandi.", "ok"); load();
      } },
    ], { wide: true });
  }
  await load();
  return h("div", null, h("div", { class: "row between" }, h("h1", { text: "Yo'l belgilari kutubxonasi" }), h("button", { class: "btn", type: "button", text: "+ Yangi belgi", onclick: () => edit(null).catch(fail) })),
    card(null, h("p", { class: "muted", text: "Belgi rasmlarini faqat o'zingiz tayyorlagan yoki ruxsat olingan manbadan yuklang; boshqa saytlardan ruxsatsiz nusxa ko'chirmang." }), box));
});


/* ================= REYTING (Boshqaruvchi/Dasturchi): guruh / filial / umumiy ================= */
route("/f/rating", async () => {
  const [gs, bs] = await Promise.all([api("GET", "/founder/groups"), api("GET", "/founder/branches")]);
  const scope = select([{ value: "all", label: "Umumiy" }, { value: "branch", label: "Filial" }, { value: "group", label: "Guruh" }], "all");
  const period = select([{ value: "week", label: "Shu hafta" }, { value: "all", label: "Hammasi" }], "week");
  const grp = select(gs.items.map((g) => ({ value: g.id, label: g.name })), gs.items[0] ? gs.items[0].id : "");
  const br = select(bs.items.map((b) => ({ value: b.id, label: b.name })), bs.items[0] ? bs.items[0].id : "");
  const box = h("div");
  const load = async () => {
    grp.hidden = scope.value !== "group"; br.hidden = scope.value !== "branch";
    try { clear(box).append(boardTable(await api("GET", "/founder/leaderboard" + qs({ scope: scope.value, period: period.value, group_id: scope.value === "group" ? grp.value : "", branch_id: scope.value === "branch" ? br.value : "" })))); }
    catch (e) { clear(box).append(h("p", { class: "muted", text: e.message })); }
  };
  [scope, period, grp, br].forEach((x) => x.addEventListener("change", load));
  await load();
  return h("div", null, h("h1", { text: "Reyting" }), card(null, h("div", { class: "row" }, scope, grp, br, period), box));
});


/* ---------- 2026 yil biletlari: bazaga yuklash va rasmlarni biriktirish ---------- */
route("/f/ticket-images", async () => {
  const root = h("div", null, h("h1", { text: "Biletlar (2026) va rasmlar" }));
  const stat = h("div"), log = h("div", { class: "muted small" });
  const waitBox = h("div");
  const load = async () => {
    const r = await api("GET", "/founder/tickets/images");
    clear(stat).append(h("p", null, r.total ? `Bazada ${r.total} ta savol bor; ` : "Biletlar hali bazaga yuklanmagan. ", r.total ? h("strong", { text: `${r.waiting} tasi rasm kutmoqda.` }) : null));
    clear(waitBox);
    if (r.waiting) waitBox.append(h("details", null, h("summary", { text: "Rasm kutayotgan savollar (bilet-savol)" }), h("p", { class: "muted small", text: r.list.join(", ") })));
  };
  const importBtn = h("button", { class: "btn", type: "button", text: "Biletlarni bazaga yuklash", onclick: async (e) => {
    e.currentTarget.disabled = true;
    try {
      const r = await api("POST", "/founder/tickets/import");
      toast(`Qo'shildi: ${r.tickets_added} bilet, ${r.questions_added} savol.`, "ok");
      clear(log).append(h("p", { text: `Jami: ${r.tickets_total} bilet, bazada ${r.questions_total} savol, rasm kutayotgani: ${r.waiting_image}.` }),
        r.problems.length ? h("details", null, h("summary", { text: `Manba faylda buzilgan yoki yo'q savollar: ${r.problems.length} ta (qo'shilmagan)` }),
          h("ul", null, r.problems.map((p) => h("li", { text: `${p.ticket}-bilet, ${p.question}-savol — ${p.reason}` })))) : null);
      await load();
    } catch (err) { fail(err); } finally { e.currentTarget.disabled = false; }
  } });
  const files = h("input", { type: "file", multiple: true, accept: "image/jpeg,image/png,image/webp,image/gif,video/mp4,video/webm" });
  const res = h("div", { class: "small" });
  const upBtn = h("button", { class: "btn", type: "button", text: "Rasmlarni biriktirish", onclick: async (e) => {
    const list = [...files.files];
    if (!list.length) { toast("Fayllarni tanlang.", "bad"); return; }
    e.currentTarget.disabled = true; clear(res);
    let ok = 0, bad = 0;
    for (const f of list) {
      const m = /^(\d+)[-_](\d+)\.[a-z0-9]+$/i.exec(f.name);
      if (!m) { bad++; res.append(h("div", { class: "err", text: `${f.name}: nom «bilet-savol.jpg» ko'rinishida bo'lishi kerak (masalan 12-5.jpg)` })); continue; }
      try {
        const media = await uploadMedia(f);
        await api("POST", "/founder/tickets/image", { ticket_number: +m[1], question_number: +m[2], media_id: media.id }); ok++;
      } catch (err) { bad++; res.append(h("div", { class: "err", text: `${f.name}: ${err.message}` })); }
    }
    res.prepend(h("div", { text: `Biriktirildi: ${ok}, xato: ${bad}.` }));
    e.currentTarget.disabled = false; files.value = ""; load();
  } });
  root.append(card("Holat", stat, waitBox),
    card("1. Biletlarni bazaga yuklash", h("p", { class: "muted", text: "139 ta bilet va ularning savollari o'z tartibi va raqami bilan yoziladi. Qayta bosish xavfsiz: mavjudlari takrorlanmaydi." }), importBtn, log),
    card("2. Savol rasmlarini biriktirish", h("p", { class: "muted", text: "Rasm fayllarini «bilet-savol» nomi bilan tanlang: masalan 12-5.jpg — 12-bilet 5-savol rasmi. GIF va video ham mumkin. Birdaniga ko'p fayl tanlash mumkin." }),
      h("div", { class: "row" }, files, upBtn), res));
  await load();
  return root;
});
