"use strict";
/* Moliya (Boshqaruvchi uchun): oddiy tilda, katta yozuvlar, tez amallar. */

let finBranch = "";
const fmtMonth = (ym) => { const [y, m] = ym.split("-"); return ["Yan", "Fev", "Mar", "Apr", "May", "Iyun", "Iyul", "Avg", "Sen", "Okt", "Noy", "Dek"][+m - 1] + " " + y.slice(2); };
const lastPay = (c) => (c.last_payment_date ? `${fmtD(c.last_payment_date)}${c.days_since > 0 ? ` (${c.days_since} kun oldin)` : " (bugun)"}` : "hali to'lamagan");

/* summa kiritish: bo'shliq bilan yozish mumkin, pastda o'qilishi ko'rinadi */
function moneyInput(initial, placeholder = "Masalan: 500 000") {
  const el = h("input", { type: "text", inputmode: "numeric", autocomplete: "off", value: initial ? String(initial) : "", placeholder, class: "money-input" });
  const hint = h("div", { class: "money-hint" });
  const upd = () => { const n = money(el); hint.textContent = Number.isFinite(n) && n > 0 ? "= " + uzs(n) : ""; };
  el.addEventListener("input", upd); upd();
  return { el, hint, get value() { return money(el); }, set(n) { el.value = String(n); upd(); } };
}

function showReceipt(paymentId) {
  return api("GET", `/founder/finance/payments/${paymentId}/receipt`).then((r) => {
    const row = (k, v) => h("div", { class: "rc-row" }, h("span", { text: k }), h("strong", { text: v }));
    const body = h("div", { class: "receipt" },
      h("div", { class: "rc-title", text: "Barkamol Avto Maktab" }), h("div", { class: "rc-sub", text: "To'lov kvitansiyasi" }),
      row("Kvitansiya №", r.receipt_no || `T-${String(r.id).padStart(5, "0")}`), row("Sana", fmtD(r.received_date)), row("O'quvchi", r.student),
      row("Kurs", r.course_name), row("Filial", r.branch_name), row("Shartnoma", r.contract_number), row("To'lov usuli", METHOD[r.method] || r.method),
      h("div", { class: "rc-amount", text: uzs(r.amount_uzs) }),
      row("Jami to'langan", uzs(r.paid_total_uzs)), row("Qolgan qarz", uzs(Math.max(0, r.balance_uzs))),
      h("div", { class: "rc-sign", text: "Qabul qildi: ____________________" }));
    modal("Kvitansiya", body, [{ label: "Yopish", kind: "ghost", onClick: () => {} },
      { label: "🖨 Chop etish", kind: "ok", close: false, onClick: () => { document.body.classList.add("print-receipt"); window.addEventListener("afterprint", () => document.body.classList.remove("print-receipt"), { once: true }); window.print(); } }]);
  });
}

/* ---- To'lov qabul qilish: 1) o'quvchini toping 2) summani yozing ---- */
function payFlow(done, preContractId) {
  const q = input("search", "", { placeholder: "O'quvchi ismi yoki shartnoma raqami…", class: "big-input" });
  const list = h("div", { class: "pick-list" });
  const stepBox = h("div");
  let closeM;
  const search = async () => {
    const r = await api("GET", "/founder/finance/contracts" + qs({ q: q.value.trim(), only_debt: "true", limit: 8, branch_id: finBranch }));
    clear(list);
    if (!r.items.length) { list.append(h("p", { class: "muted", text: q.value.trim() ? "Qarzi bor o'quvchi topilmadi. (To'liq to'lagan o'quvchilar bu ro'yxatda chiqmaydi.)" : "Qarzdor o'quvchi yo'q." })); return; }
    r.items.forEach((c) => list.append(h("button", { type: "button", class: "pick", onclick: () => choose(c) },
      h("span", { class: "pick-name", text: `${c.last_name} ${c.first_name}` }), h("span", { class: "pick-sub", text: `${c.course_name} · ${c.branch_name}` }),
      h("span", { class: "pick-debt", text: "Qarzi: " + uzs(c.balance_uzs) }))));
  };
  const choose = (c) => {
    const amt = moneyInput(c.balance_uzs), method = h("div", { class: "seg" }); let m = "cash";
    Object.entries(METHOD).forEach(([v, l]) => { const b = h("button", { type: "button", class: "seg-b" + (v === m ? " on" : ""), text: l, onclick: () => { m = v; method.querySelectorAll("button").forEach((x) => x.classList.toggle("on", x === b)); } }); method.append(b); });
    const date = input("date", todayStr()), note = input("text", "", { maxlength: 200, placeholder: "Ixtiyoriy" }), key = uid();
    const quick = h("div", { class: "row" }, h("button", { type: "button", class: "btn ghost sm", text: "To'liq qarz", onclick: () => amt.set(c.balance_uzs) }),
      c.balance_uzs >= 2 ? h("button", { type: "button", class: "btn ghost sm", text: "Yarmi", onclick: () => amt.set(Math.floor(c.balance_uzs / 2)) }) : null);
    clear(stepBox).append(h("div", { class: "pay-sel" }, h("strong", { text: `${c.last_name} ${c.first_name}` }), h("div", { class: "muted", text: `${c.course_name} · Shartnoma ${c.contract_number}` }),
      h("div", { class: "pay-debt", text: "Qolgan qarz: " + uzs(c.balance_uzs) })),
      field("Qancha pul oldingiz?", amt.el), amt.hint, quick, field("Qanday to'landi?", method), field("Sana", date), field("Izoh", note));
    list.hidden = true; q.hidden = true; sendBtn.hidden = false;
    sendBtn.onclick = async () => {
      const n = amt.value;
      if (!Number.isFinite(n) || n <= 0) return fail({ message: "Summani yozing." });
      if (n > c.balance_uzs) return fail({ message: `Summa qarzdan ko'p. Qolgan qarz: ${uzs(c.balance_uzs)}.` });
      sendBtn.disabled = true;
      try { const r = await api("POST", "/founder/finance/payments", { contract_id: c.id, amount_uzs: n, method: m, received_date: date.value, note: note.value.trim() || null, idempotency_key: key });
        toast("To'lov qabul qilindi.", "ok"); closeM(); if (done) done(); showReceipt(r.id).catch(fail); } catch (e) { fail(e); sendBtn.disabled = false; }
    };
  };
  const sendBtn = h("button", { class: "btn ok lg", type: "button", text: "✔ To'lovni saqlash", hidden: true });
  let t; q.addEventListener("input", () => { clearTimeout(t); t = setTimeout(() => search().catch(fail), 300); });
  closeM = modal("To'lov qabul qilish", h("div", null, h("p", { class: "muted", text: "1. O'quvchini toping.  2. Olingan summani yozing.  3. Saqlang — kvitansiya chiqadi." }), q, list, stepBox, h("div", { class: "row end", style: "margin-top:14px" }, sendBtn)), [{ label: "Yopish", kind: "ghost", onClick: () => {} }], { wide: true });
  if (preContractId) api("GET", `/founder/finance/contracts/${preContractId}`).then(choose).catch(fail); else search().catch(fail);
}

/* ---- Xarajat yozish ---- */
async function expenseFlow(done) {
  const [br, cats] = await Promise.all([api("GET", "/founder/branches"), api("GET", "/founder/finance/expense-categories")]);
  const b = select(br.items.map((x) => ({ value: x.id, label: x.name })), finBranch || (br.items[0] ? br.items[0].id : ""));
  const a = moneyInput(""), c = input("text", "", { maxlength: 80, placeholder: "Nima uchun? Masalan: Ijara", class: "big-input" }), d = input("date", todayStr()), n = input("text", "", { maxlength: 200, placeholder: "Ixtiyoriy" });
  const chips = h("div", { class: "chips" }, cats.items.slice(0, 10).map((x) => h("button", { type: "button", class: "chip", text: x, onclick: () => { c.value = x; } })));
  modal("Xarajat yozish", h("div", null, h("p", { class: "muted", text: "Maktabdan chiqqan pulni yozib boring: ijara, maosh, benzin va hokazo." }),
    field("Qancha pul sarflandi?", a.el), a.hint, field("Nima uchun?", c), chips, br.items.length > 1 ? field("Qaysi filial uchun", b) : null, field("Sana", d), field("Izoh", n)),
    [cancelBtn, { label: "✔ Saqlash", kind: "ok", onClick: async () => {
      await api("POST", "/founder/finance/expenses", { branch_id: +b.value, amount_uzs: a.value, category: c.value.trim(), expense_date: d.value, note: n.value.trim() || null });
      toast("Xarajat yozildi.", "ok"); if (done) done(); } }], { wide: true });
}

const hbars = (rows, fmt = uzs) => { const mx = Math.max(1, ...rows.map((r) => r.v)); return h("div", { class: "hbars" }, rows.map((r) => h("div", { class: "hb" },
  h("div", { class: "hb-l", text: r.l }), h("div", { class: "hb-t" }, h("div", { class: "hb-f " + (r.cls || ""), style: `width:${Math.max(2, Math.round(r.v * 100 / mx))}%` })), h("div", { class: "hb-v", text: fmt(r.v) })))); };

const periodBtns = (from, to, run) => {
  const t = todayStr(), d = new Date(t + "T00:00:00"), pad = (n) => String(n).padStart(2, "0"), iso = (x) => `${x.getFullYear()}-${pad(x.getMonth() + 1)}-${pad(x.getDate())}`;
  const wk = new Date(d); wk.setDate(d.getDate() - ((d.getDay() + 6) % 7));
  const pm1 = new Date(d.getFullYear(), d.getMonth() - 1, 1), pm2 = new Date(d.getFullYear(), d.getMonth(), 0);
  const set = (a, b) => () => { from.value = a; to.value = b; run(); };
  return h("div", { class: "row" }, [["Bugun", t, t], ["Shu hafta", iso(wk), t], ["Shu oy", t.slice(0, 8) + "01", t], ["O'tgan oy", iso(pm1), iso(pm2)], ["Shu yil", t.slice(0, 5) + "01-01", t], ["Hammasi", "", ""]]
    .map(([l, a, b]) => h("button", { class: "btn ghost sm", type: "button", text: l, onclick: set(a, b) })));
};

route("/f/finance", async () => {
  const branches = (await api("GET", "/founder/branches")).items;
  const bOpts = (all) => [{ value: "", label: all }, ...branches.map((b) => ({ value: b.id, label: b.name }))];
  const reload = () => go("/f/finance");
  const bSel = select(bOpts("Barcha filiallar"), finBranch);
  bSel.addEventListener("change", () => { finBranch = bSel.value; reload(); });

  const overview = async () => {
    const o = await api("GET", "/founder/finance/overview" + qs({ branch_id: finBranch }));
    const per = (label, p, cls) => h("div", { class: "stat big " + cls }, h("div", { class: "stat-l", text: label }), h("div", { class: "stat-v", text: uzs(p.income_uzs) }), h("div", { class: "stat-s", text: "Sarflangan: " + uzs(p.expenses_uzs) }));
    const profit = o.month.income_uzs - o.month.expenses_uzs;
    const help = h("details", { class: "help" }, h("summary", { text: "ℹ️ Bu bo'lim qanday ishlaydi?" }), h("ul", null,
      h("li", { text: "«Kirgan pul» — o'quvchilardan olingan to'lovlar (qaytarilganlari ayirilgan)." }),
      h("li", { text: "«Sarflangan» — siz yozgan xarajatlar (ijara, maosh, benzin…)." }),
      h("li", { text: "«Qarz» — o'quvchi shartnoma bo'yicha hali to'lamagan qismi." }),
      h("li", { text: "Xato to'lov yozilsa, o'chirib bo'lmaydi: «Qaytarish» tugmasi bilan tuzatiladi — shunda hisob doim to'g'ri qoladi." }),
      h("li", { text: "Hamma jadvalni Excel (CSV) ko'rinishida yuklab olish mumkin." })));
    return h("div", null,
      h("div", { class: "grid four" }, per("Bugun kirgan pul", o.today, "ok"), per("Shu hafta", o.week, ""), per("Shu oy", o.month, ""), per("Shu yil", o.year, "")),
      card(null, h("div", { class: "sentence" }, "Shu oy ", h("strong", { text: uzs(o.month.income_uzs) }), " kirdi, ", h("strong", { text: uzs(o.month.expenses_uzs) }), " sarflandi. ",
        profit >= 0 ? h("span", { class: "pos" }, "Qolgan foyda: ", h("strong", { text: uzs(profit) })) : h("span", { class: "neg" }, "Zarar: ", h("strong", { text: uzs(-profit) })))),
      card("Qarzdorlik", o.debtors ? h("div", null, h("div", { class: "sentence" }, "O'quvchilar hali ", h("strong", { class: "neg", text: uzs(o.debt_total_uzs) }), ` to'lamagan (${o.debtors} kishi).`,
          o.overdue ? h("div", { class: "neg", text: `⚠ ${o.overdue} kishi 30 kundan ortiq to'lamagan — jami ${uzs(o.overdue_uzs)}.` }) : null),
        table(["O'quvchi", "Telefon", "Qarzi", "Oxirgi to'lov", ""], o.top_debtors.map((c) => [`${c.last_name} ${c.first_name}`, c.phone ? h("a", { href: "tel:" + c.phone.replace(/[^\d+]/g, ""), text: c.phone }) : "—", h("strong", { text: uzs(c.balance_uzs) }),
          lastPay(c), h("button", { class: "btn ok sm", type: "button", text: "To'lov olish", onclick: () => payFlow(reload, c.id) })])))
        : h("p", { class: "pos", text: "✔ Qarzdor o'quvchi yo'q." })),
      h("div", { class: "grid two" },
        card("Oxirgi 6 oy: kirgan va sarflangan", o.months.some((m) => m.income_uzs || m.expenses_uzs) ? h("div", null, hbars(o.months.map((m) => ({ l: fmtMonth(m.month) + " kirdi", v: m.income_uzs, cls: "in" }))), h("div", { class: "sp" }), hbars(o.months.map((m) => ({ l: fmtMonth(m.month) + " sarf", v: m.expenses_uzs, cls: "out" })))) : h("p", { class: "muted", text: "Hozircha ma'lumot yo'q." })),
        card("Shu oy pul nimaga sarflandi", o.expense_categories.length ? hbars(o.expense_categories.map((x) => ({ l: x.category, v: x.amount_uzs, cls: "out" }))) : h("p", { class: "muted", text: "Shu oy xarajat yozilmagan." }))),
      card("Oxirgi qabul qilingan to'lovlar", table(["Sana", "O'quvchi", "Summa", "Usul", ""], o.recent_payments.map((p) => [fmtD(p.received_date), `${p.last_name} ${p.first_name}`, uzs(p.amount_uzs), METHOD[p.method] || p.method,
        h("button", { class: "btn ghost sm", type: "button", text: "Kvitansiya", onclick: () => showReceipt(p.id).catch(fail) })]), "Hali to'lov yo'q")), help);
  };

  const debtorsTab = async () => {
    const r = await api("GET", "/founder/finance/debtors" + qs({ branch_id: finBranch }));
    return card(null, h("div", { class: "row between" }, h("p", { class: "sentence" }, r.items.length ? `${r.items.length} ta o'quvchining qarzi bor. Eng uzoq to'lamaganlar yuqorida.` : "✔ Qarzdor o'quvchi yo'q."),
      h("a", { class: "btn ghost sm", href: "/api/v1/founder/finance/debtors.csv" + qs({ branch_id: finBranch }), text: "Excel (CSV) yuklab olish" })),
      table(["O'quvchi", "Telefon", "Kurs", "Qarzi", "Oxirgi to'lov", ""], r.items.map((c) => [`${c.last_name} ${c.first_name}`, c.phone ? h("a", { href: "tel:" + c.phone.replace(/[^\d+]/g, ""), text: c.phone }) : "—", c.course_name, h("strong", { text: uzs(c.balance_uzs), style: c.days_since >= 30 ? "color:var(--bad)" : "color:var(--warn)" }),
        lastPay(c),
        h("div", null, h("button", { class: "btn ok sm", type: "button", text: "To'lov olish", onclick: () => payFlow(reload, c.id) }), h("button", { class: "btn ghost sm", type: "button", text: "Ochish", onclick: () => contractModal(c.id, reload).catch(fail) }))]), "Qarzdor yo'q"));
  };

  const incomeTab = async () => {
    const from = input("date", todayStr().slice(0, 8) + "01"), to = input("date", todayStr()), q = input("search", "", { placeholder: "O'quvchi ismi…" });
    const st = { offset: 0, limit: 30, count: 0 }, box = h("div"), tot = h("div", { class: "sentence" }), csv = h("a", { class: "btn ghost sm", text: "Excel (CSV) yuklab olish" });
    const load = async () => {
      const p = { branch_id: finBranch, date_from: from.value, date_to: to.value, q: q.value.trim() };
      const r = await api("GET", "/founder/finance/payments" + qs({ ...p, limit: st.limit, offset: st.offset })); st.count = r.items.length;
      csv.href = "/api/v1/founder/finance/payments.csv" + qs({ branch_id: p.branch_id, date_from: p.date_from, date_to: p.date_to });
      clear(tot).append("Tanlangan davrda jami kirgan: ", h("strong", { text: uzs(r.total_uzs) }));
      clear(box).append(table(["Sana", "O'quvchi", "Filial", "Summa", "Usul", "Qaytarilgan", ""], r.items.map((x) => [fmtD(x.received_date), `${x.last_name} ${x.first_name}`, x.branch_name, h("strong", { text: uzs(x.amount_uzs) }), METHOD[x.method] || x.method, x.reversed_uzs ? uzs(x.reversed_uzs) : "—",
        h("button", { class: "btn ghost sm", type: "button", text: "Kvitansiya", onclick: () => showReceipt(x.id).catch(fail) })]), "Bu davrda to'lov yo'q"), pager(st, load));
    };
    const run = () => { st.offset = 0; load().catch(fail); };
    let t; q.addEventListener("input", () => { clearTimeout(t); t = setTimeout(run, 350); }); from.addEventListener("change", run); to.addEventListener("change", run);
    await load();
    return card(null, h("div", { class: "row" }, h("button", { class: "btn ok", type: "button", text: "+ To'lov qabul qilish", onclick: () => payFlow(reload) })), periodBtns(from, to, run),
      h("div", { class: "row" }, field("Dan", from), field("Gacha", to), q, csv), tot, box);
  };

  const expenseTab = async () => {
    const st = { offset: 0, limit: 20, count: 0 }, box = h("div");
    const load = async () => { const r = await api("GET", "/founder/finance/expenses" + qs({ branch_id: finBranch, limit: st.limit, offset: st.offset })); st.count = r.items.length;
      clear(box).append(table(["Sana", "Filial", "Nima uchun", "Summa", "Izoh", ""], r.items.map((x) => [fmtD(x.expense_date), x.branch_name, x.category, h("strong", { text: uzs(x.amount_uzs) }), x.note || "",
        h("button", { class: "btn ghost sm", type: "button", text: "Xato — o'chirish", onclick: () => { const why = input("text", "", { maxlength: 200, placeholder: "Sabab (majburiy)" });
          modal("Xarajatni o'chirish", h("div", null, h("p", { text: `${x.category}: ${uzs(x.amount_uzs)} (${fmtD(x.expense_date)}) — noto'g'ri yozilgan bo'lsa o'chiring. Yozuv tizim jurnalida saqlanib qoladi.` }), field("Sabab", why)),
            [cancelBtn, { label: "O'chirish", kind: "danger", onClick: async () => { await api("POST", `/founder/finance/expenses/${x.id}/delete`, { reason: why.value.trim() }); toast("O'chirildi.", "ok"); load(); } }]); } })]), "Xarajat yozilmagan"), pager(st, load)); };
    await load();
    return card(null, h("div", { class: "row between" }, h("button", { class: "btn", type: "button", text: "+ Xarajat yozish", onclick: () => expenseFlow(load).catch(fail) }),
      h("a", { class: "btn ghost sm", href: "/api/v1/founder/finance/expenses.csv" + qs({ branch_id: finBranch }), text: "Excel (CSV) yuklab olish" })), box);
  };

  const contractsTab = async () => {
    const st = { offset: 0, limit: 20, count: 0 }, fQ = input("search", "", { placeholder: "Ism yoki shartnoma raqami…" }), fD = h("input", { type: "checkbox" }), box = h("div");
    const load = async () => { const r = await api("GET", "/founder/finance/contracts" + qs({ q: fQ.value.trim(), branch_id: finBranch, only_debt: fD.checked ? "true" : "", limit: st.limit, offset: st.offset })); st.count = r.items.length;
      clear(box).append(table(["Shartnoma", "O'quvchi", "Kurs", "Kelishilgan summa", "To'langan", "Qarzi", ""], r.items.map((c) => [c.contract_number, `${c.last_name} ${c.first_name}`, c.course_name, uzs(c.payable_uzs), uzs(c.paid_uzs - c.reversed_uzs),
        h("strong", { text: c.balance_uzs > 0 ? uzs(c.balance_uzs) : "To'liq to'langan", style: c.balance_uzs > 0 ? "color:var(--warn)" : "color:var(--ok)" }), h("button", { class: "btn sm", type: "button", text: "Ochish", onclick: () => contractModal(c.id, load).catch(fail) })]), "Shartnoma topilmadi"), pager(st, load)); };
    const reset = () => { st.offset = 0; load().catch(fail); }; fD.addEventListener("change", reset);
    let t; fQ.addEventListener("input", () => { clearTimeout(t); t = setTimeout(reset, 350); });
    await load();
    return card(null, h("div", { class: "row" }, fQ, h("label", { class: "inline" }, fD, h("span", { text: "Faqat qarzdorlar" }))), box);
  };

  const reportTab = async () => {
    const from = input("date", todayStr().slice(0, 8) + "01"), to = input("date", todayStr()), out = h("div");
    const run = async () => { const r = await api("GET", "/founder/finance/report" + qs({ date_from: from.value, date_to: to.value, branch_id: finBranch }));
      clear(out).append(h("div", { class: "grid" }, stat("Kirgan pul", uzs(r.income_uzs), null, "ok"), stat("Qaytarilgan pul", uzs(r.refunds_uzs), null, r.refunds_uzs ? "warn" : ""), stat("Sarflangan", uzs(r.expenses_uzs)),
        stat("Qolgan foyda", uzs(r.net_uzs), "Kirgan − qaytarilgan − sarflangan", r.net_uzs >= 0 ? "ok" : "bad"), stat("Hozirgi qarz", uzs(r.debt_total_uzs), null, r.debt_total_uzs ? "warn" : "ok")),
        table(["Filial", "Kirgan", "Qaytarilgan", "Sarflangan", "Foyda"], r.by_branch.map((b) => [b.branch, uzs(b.income_uzs), uzs(b.refunds_uzs), uzs(b.expenses_uzs), uzs(b.net_uzs)]), "Filial yo'q")); };
    await run();
    return card(null, periodBtns(from, to, () => run().catch(fail)), h("div", { class: "row" }, field("Dan", from), field("Gacha", to), h("button", { class: "btn", type: "button", text: "Ko'rsatish", onclick: () => run().catch(fail) })), out);
  };

  return h("div", { class: "fin" }, h("div", { class: "row between" }, h("h1", { text: "Moliya" }), branches.length > 1 ? bSel : null),
    h("div", { class: "fin-actions" },
      h("button", { class: "btn ok lg", type: "button", text: "💵 To'lov qabul qilish", onclick: () => payFlow(reload) }),
      h("button", { class: "btn lg", type: "button", text: "🧾 Xarajat yozish", onclick: () => expenseFlow(reload).catch(fail) })),
    tabs([{ label: "Umumiy ko'rinish", render: overview }, { label: "Qarzdorlar", render: debtorsTab }, { label: "Kirgan to'lovlar", render: incomeTab },
      { label: "Xarajatlar", render: expenseTab }, { label: "Shartnomalar", render: contractsTab }, { label: "Hisobot", render: reportTab }]));
});
