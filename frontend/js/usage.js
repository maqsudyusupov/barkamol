/* ================= FOYDALANISH STATISTIKASI (Tizim → Statistika): faqat Boshqaruvchi va Dasturchi ================= */
const fmtMinutes = (m) => fmtDur((m || 0) * 60);
const DAY_NAMES = ["Yak", "Dush", "Sesh", "Chor", "Pay", "Jum", "Shan"];
const MONTH_NAMES = ["Yan", "Fev", "Mar", "Apr", "May", "Iyun", "Iyul", "Avg", "Sen", "Okt", "Noy", "Dek"];
const DEVICE_ICON = { Android: "🤖", "iPhone/iPad": "📱", Windows: "🖥️", Mac: "💻", Linux: "🐧", Boshqa: "❔" };

/* Oddiy ustunli diagramma (CSS): items = [{label, value, tip, strong}] */
function barChart(items, { unit = "", labelEvery = 1 } = {}) {
  const max = Math.max(1, ...items.map((i) => i.value));
  return h("div", { class: "bars", role: "img", "aria-label": "Diagramma" }, items.map((i, n) => h("div", { class: "bar-col", title: i.tip || `${i.label}: ${i.value}${unit}` },
    h("div", { class: "bar-val", text: i.value || "" }),
    h("div", { class: "bar-track" }, h("div", { class: "bar-fill" + (i.strong ? " strong" : ""), style: `height:${Math.round((i.value / max) * 100)}%` })),
    h("div", { class: "bar-lbl", text: n % labelEvery === 0 ? i.label : "" }))));
}

async function usageTab() {
  const root = h("div", { class: "usage" });
  const todayStr = new Date(Date.now() + 5 * 3600 * 1000).toISOString().slice(0, 10);   // Toshkent sanasi
  const fRole = select([{ value: "", label: "Hamma foydalanuvchilar" }, { value: "student", label: "Faqat o'quvchilar" }, { value: "teacher", label: "Faqat ustozlar" }, { value: "staff", label: "Boshqaruvchi / Dasturchi" }], "");
  const fDate = input("date", todayStr, { max: todayStr });
  let series = "daily";
  const onlineBox = h("div"), body = h("div");

  const roleLine = (by) => ["student", "teacher", "founder", "developer"].filter((k) => by[k]).map((k) => `${ROLE[k]}: ${by[k]}`).join(" · ") || "—";

  const drawOnline = (now, online) => {
    clear(onlineBox).append(card("Hozir platformada",
      h("div", { class: "grid" }, stat("Onlayn", now.online, `oxirgi ${now.threshold_min} daqiqada faol`, now.online ? "ok" : ""),
        stat("O'quvchilar", now.by_role.student || 0), stat("Ustozlar", now.by_role.teacher || 0), stat("Boshqaruv", (now.by_role.founder || 0) + (now.by_role.developer || 0))),
      online.length ? table(["Foydalanuvchi", "Rol", "Oxirgi faollik"], online.map((o) => [o.name, ROLE[o.role], ago(o.last_seen_at)]), "") : h("p", { class: "muted", text: "Hozir hech kim onlayn emas." })));
  };
  async function refreshOnline() {
    if (!root.isConnected) return;
    try { const r = await api("GET", "/founder/usage/online" + qs({ role: fRole.value === "staff" ? "" : fRole.value })); const by = {}; r.items.forEach((o) => { by[o.role] = (by[o.role] || 0) + 1; });
      drawOnline({ online: r.items.length, by_role: by, threshold_min: r.threshold_min }, r.items); } catch (_) { /* jim */ }
  }

  const periodRow = (label, p) => [label, p.active, p.visits, fmtMinutes(p.minutes), p.active ? fmtMinutes(p.avg_minutes) : "—", roleLine(p.by_role)];

  function seriesView(r) {
    const hold = h("div");
    const draw = () => {
      let items, rows, head;
      if (series === "daily") {
        items = r.daily.map((d, n) => { const dt = new Date(d.day + "T00:00:00"); return { label: n % 5 === 4 || n === 0 ? `${dt.getDate()}.${String(dt.getMonth() + 1).padStart(2, "0")}` : "", value: d.active, tip: `${d.day}: ${d.active} kishi, ${d.visits} kirish, ${fmtMinutes(d.minutes)}`, strong: d.day === todayStr }; });
        head = "Kun"; rows = [...r.daily].reverse().slice(0, 14).map((d) => [`${d.day.split("-").reverse().join(".")} (${DAY_NAMES[new Date(d.day + "T00:00:00").getDay()]})`, d.active, d.visits, fmtMinutes(d.minutes)]);
      } else if (series === "weekly") {
        items = r.weekly.map((w, n) => ({ label: w.start.slice(8) + "." + w.start.slice(5, 7), value: w.active, tip: `${w.start} — ${w.end}: ${w.active} kishi`, strong: n === r.weekly.length - 1 }));
        head = "Hafta"; rows = [...r.weekly].reverse().map((w) => [`${w.start.split("-").reverse().join(".")} — ${w.end.split("-").reverse().join(".")}`, w.active, w.visits, fmtMinutes(w.minutes)]);
      } else {
        items = r.monthly.map((m, n) => ({ label: MONTH_NAMES[+m.month.slice(5) - 1], value: m.active, tip: `${m.month}: ${m.active} kishi`, strong: n === r.monthly.length - 1 }));
        head = "Oy"; rows = [...r.monthly].reverse().map((m) => [`${MONTH_NAMES[+m.month.slice(5) - 1]} ${m.month.slice(0, 4)}`, m.active, m.visits, fmtMinutes(m.minutes)]);
      }
      clear(hold).append(h("p", { class: "muted small", text: "Ustun balandligi — shu davrda kamida bir marta kirgan turli foydalanuvchilar soni." + (series === "daily" ? " Jadvalda oxirgi 14 kun." : "") }), barChart(items), table([head, "Faol foydalanuvchi", "Kirishlar", "Faol vaqt"], rows, ""));
    };
    const seg = h("div", { class: "seg", role: "tablist" }, [["daily", "Kunlik (30 kun)"], ["weekly", "Haftalik (12 hafta)"], ["monthly", "Oylik (12 oy)"]].map(([k, l]) =>
      h("button", { class: "btn sm " + (series === k ? "" : "ghost"), type: "button", text: l, onclick: (e) => { series = k; seg.querySelectorAll("button").forEach((b) => b.classList.add("ghost")); e.target.classList.remove("ghost"); draw(); } })));
    draw();
    return card("Dinamika", seg, hold);
  }

  async function load() {
    const r = await api("GET", "/founder/usage" + qs({ date: fDate.value || todayStr, role: fRole.value }));
    drawOnline(r.now, r.online);
    const s = r.selected, totalUsers = Object.values(r.users.total).reduce((a, b) => a + b, 0), never = Object.values(r.users.never_logged_in).reduce((a, b) => a + b, 0);
    const isToday = s.date === todayStr;
    clear(body).append(
      card("Umumiy ko'rsatkichlar", table(["Davr", "Faol foydalanuvchi", "Kirishlar", "Faol vaqt", "O'rtacha / kishi", "Rollar bo'yicha"], [
        periodRow("Bugun", r.periods.today), periodRow("Kecha", r.periods.yesterday), periodRow("So'nggi 7 kun", r.periods.week), periodRow("So'nggi 30 kun", r.periods.month)], ""),
        h("p", { class: "muted small", text: `Faol foydalanuvchi — shu davrda kirgan turli kishilar. Kirish — yangi sessiya ochilishi. Faol vaqt — platformada ochiq turgan daqiqalar. Jami faol akkaunt: ${totalUsers}; hali bir marta ham kirmagan: ${never}.` })),
      card(`Tanlangan kun: ${s.date.split("-").reverse().join(".")} (${DAY_NAMES[new Date(s.date + "T00:00:00").getDay()]})`,
        h("div", { class: "grid" }, stat("Faol foydalanuvchi", s.active, roleLine(s.by_role)), stat("Kirishlar", s.visits), stat("Faol vaqt", fmtMinutes(s.minutes), s.active ? `o'rtacha ${fmtMinutes(s.avg_minutes)} / kishi` : ""), stat("Yangi akkauntlar", s.new_users, isToday ? "bugun qo'shilgan" : "shu kuni qo'shilgan")),
        h("h3", { text: "Soatlar bo'yicha faol kishilar (Toshkent vaqti)" }),
        barChart(s.hourly.map((v, i) => ({ label: String(i), value: v, tip: `${String(i).padStart(2, "0")}:00 — ${v} kishi` })), { labelEvery: 3 }),
        Object.keys(s.devices).length ? h("div", { class: "row wrap", style: "margin-top:12px" }, h("strong", { text: "Qurilmalar: " }), Object.entries(s.devices).map(([k, v]) => h("span", { class: "asg-chip", text: `${DEVICE_ICON[k] || ""} ${k}: ${v}` }))) : null,
        s.top.length ? [h("h3", { text: "Eng faol foydalanuvchilar" }), table(["Foydalanuvchi", "Rol", "Faol vaqt", "Kirishlar", "Birinchi", "Oxirgi"], s.top.map((u) => [u.name, ROLE[u.role], fmtMinutes(u.minutes), u.logins, fmtDT(u.first_at).slice(11), fmtDT(u.last_at).slice(11)]), "")] : h("p", { class: "muted", text: "Bu kunda faollik qayd etilmagan." })),
      seriesView(r));
  }
  fRole.addEventListener("change", () => load().catch(fail)); fDate.addEventListener("change", () => load().catch(fail));
  const prev = h("button", { class: "btn ghost sm", type: "button", text: "←", "aria-label": "Oldingi kun", onclick: () => { const d = new Date(fDate.value + "T00:00:00Z"); d.setUTCDate(d.getUTCDate() - 1); fDate.value = d.toISOString().slice(0, 10); load().catch(fail); } });
  const next = h("button", { class: "btn ghost sm", type: "button", text: "→", "aria-label": "Keyingi kun", onclick: () => { const d = new Date(fDate.value + "T00:00:00Z"); d.setUTCDate(d.getUTCDate() + 1); const v = d.toISOString().slice(0, 10); if (v <= todayStr) { fDate.value = v; load().catch(fail); } } });
  root.append(h("div", { class: "usage-bar" }, field("Sana", h("div", { class: "date-nav" }, prev, fDate, next)), field("Kim bo'yicha", fRole),
    h("button", { class: "btn ghost", type: "button", text: "Yangilash", onclick: () => load().catch(fail) })), onlineBox, body);
  await load();
  const t = setInterval(() => { if (!root.isConnected) clearInterval(t); else if (!document.hidden) refreshOnline(); }, 30000);
  return root;
}
