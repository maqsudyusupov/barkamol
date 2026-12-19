"use strict";
/* Yordam sahifasi (tahrir: faqat Dasturchi), popup xabarlar boshqaruvi va ko'rsatish. */

const FREQ = { once: "Har bir akkauntga faqat bir marta", always: "Platformaga har safar kirganda" };

route("/help", async () => {
  const d = await api("GET", "/help");
  const root = h("div");
  const draw = (d) => {
    clear(root);
    root.append(h("div", { class: "row between" }, h("h1", { text: "Yordam" }),
      d.can_edit ? h("button", { class: "btn", type: "button", text: "✏️ Tahrirlash", onclick: () => editHelp(d, async (nd) => draw(nd)) }) : null));
    root.append(d.telegram
      ? h("div", { class: "help-contact" }, h("span", { text: "Savol yoki muammo bo'lsa, administratorga yozing:" }),
        h("a", { class: "btn ok lg", href: d.telegram_url, target: "_blank", rel: "noopener noreferrer", text: "✈ Telegram: @" + d.telegram }))
      : h("p", { class: "muted", text: "Aloqa uchun Telegram hali ko'rsatilmagan." }));
    root.append(card(null, d.blocks.length ? blockView(d.blocks) : h("p", { class: "muted", text: "Yordam matni hali kiritilmagan." })));
    const meta = h("dl", { class: "help-meta" }, h("dt", { text: "Platforma" }), h("dd", { text: d.app_name }), h("dt", { text: "Versiya" }), h("dd", { text: d.version }));
    root.append(card("Platforma haqida", d.about ? h("div", { class: "about-text", text: d.about }) : null, meta,
      d.history.length ? h("details", { class: "help" }, h("summary", { text: "Yangilanishlar tarixi" }), h("ul", null, d.history.map((x) => h("li", { text: `${x.version} — ${fmtD(x.applied_at.slice(0, 10))}` })))) : null));
  };
  draw(d);
  return root;
});

function editHelp(d, done) {
  const tg = input("text", d.telegram ? "@" + d.telegram : "", { maxlength: 80, placeholder: "@admin_nomi yoki https://t.me/admin_nomi" });
  const about = h("textarea", { rows: "5", maxlength: "4000", placeholder: "Platforma haqida qisqacha ma'lumot…" }); about.value = d.about || "";
  const ed = blockEditor(d.blocks);
  modal("Yordam sahifasini tahrirlash", h("div", null,
    h("p", { class: "muted", text: "Bu sahifani faqat Dasturchi akkaunti o'zgartira oladi." }),
    field("Administratorning Telegram akkaunti", tg), field("«Platforma haqida» matni", about),
    h("div", { class: "field" }, h("span", { class: "lbl", text: "Yordam matni (matn, havola, rasm, video…)" }), ed.el)),
    [cancelBtn, { label: "Saqlash", onClick: async () => {
      if (ed.busy()) throw new Error("Fayllar yuklanmoqda — tugashini kuting.");
      const nd = await api("PUT", "/help", { telegram: tg.value.trim(), about: about.value.trim(), blocks: ed.value() });
      toast("Saqlandi.", "ok"); nd.can_edit = true; done(nd); } }], { wide: true });
}

/* ---------- popup boshqaruvi (Boshqaruvchi / Dasturchi) ---------- */
route("/f/popups", async () => {
  const box = h("div");
  const load = async () => {
    const r = await api("GET", "/founder/popups");
    clear(box).append(table(["Sarlavha", "Kimlarga", "Qachon ko'rsatiladi", "Muddat", "Holat", "Ko'rganlar", ""], r.items.map((p) => [
      h("strong", { text: p.title }), p.roles.map((x) => r.roles[x]).join(", "), FREQ[p.frequency],
      p.starts_on || p.ends_on ? `${p.starts_on ? fmtD(p.starts_on) : "…"} — ${p.ends_on ? fmtD(p.ends_on) : "…"}` : "cheklanmagan",
      p.is_active ? h("span", { class: "badge ok", text: "Faol" }) : h("span", { class: "badge", text: "O'chirilgan" }), String(p.seen_count),
      h("div", null, h("button", { class: "btn ghost sm", type: "button", text: "Tahrir", onclick: () => edit(p, r.roles) }),
        p.frequency === "once" ? h("button", { class: "btn ghost sm", type: "button", text: "Qayta ko'rsatish", title: "Hamma uchun yana ko'rsatiladi",
          onclick: () => confirmBox("Qayta ko'rsatish", "Bu xabar barcha foydalanuvchilarga yana bir marta ko'rsatiladi. Davom etasizmi?", "Ha", async () => { await api("POST", `/founder/popups/${p.id}/reset`); toast("Tayyor.", "ok"); load(); }, "") }) : null,
        h("button", { class: "btn ghost sm", type: "button", text: "O'chirish", onclick: () => confirmBox("Popupni o'chirish", `«${p.title}» o'chirilsinmi?`, "O'chirish", async () => { await api("DELETE", `/founder/popups/${p.id}`); toast("O'chirildi.", "ok"); load(); }) }))]),
      "Popup xabar yo'q. «Yangi xabar» tugmasi bilan qo'shing."));
    box._roles = r.roles;
  };
  const edit = (p, roles) => {
    const isNew = !p;
    p = p || { title: "", body: "", roles: ["student"], frequency: "once", is_active: true, media: null };
    const title = input("text", p.title, { maxlength: 120, placeholder: "Masalan: Yangi darslar qo'shildi!" });
    const body = h("textarea", { rows: "5", maxlength: "2000", placeholder: "Xabar matni…" }); body.value = p.body || "";
    const checks = Object.entries(roles).map(([k, l]) => { const c = h("input", { type: "checkbox", value: k, checked: p.roles.includes(k) }); return { k, c, el: h("label", null, c, h("span", { text: l })) }; });
    const freq = select(Object.entries(FREQ).map(([v, l]) => ({ value: v, label: l })), p.frequency);
    const lbl = input("text", p.link_label || "", { maxlength: 40, placeholder: "Tugma yozuvi (masalan: Batafsil)" }), url = input("text", p.link_url || "", { maxlength: 500, placeholder: "https://…" });
    const from = input("date", p.starts_on || ""), to = input("date", p.ends_on || "");
    const act = h("input", { type: "checkbox", checked: p.is_active });
    let media = p.media; const prev = h("div"), file = h("input", { type: "file", accept: "image/jpeg,image/png,image/webp,image/gif" });
    const showImg = () => { clear(prev); if (media) prev.append(mediaView(media, { small: true }), h("button", { class: "btn ghost sm", type: "button", text: "Rasmni olib tashlash", onclick: () => { media = null; showImg(); } })); };
    file.addEventListener("change", async () => { if (!file.files[0]) return; try { const m = await uploadMedia(file.files[0]); media = { id: m.id, url: m.url, kind: m.kind, alt: m.alt }; showImg(); } catch (e) { fail(e); } file.value = ""; });
    showImg();
    modal(isNew ? "Yangi popup xabar" : "Popupni tahrirlash", h("div", null, field("Sarlavha", title), field("Matn", body), field("Rasm (ixtiyoriy)", file), prev,
      h("div", { class: "field" }, h("span", { class: "lbl", text: "Kimlarga ko'rsatiladi" }), h("div", { class: "chk-row" }, checks.map((x) => x.el))),
      field("Qachon ko'rsatiladi", freq), field("Tugma yozuvi", lbl), field("Tugma havolasi", url, "Ixtiyoriy. Bosilganda yangi oynada ochiladi."),
      h("div", { class: "row" }, field("Boshlanish sanasi", from), field("Tugash sanasi", to)),
      h("label", { class: "inline" }, act, h("span", { text: "Faol (o'chirilsa ko'rsatilmaydi)" }))),
      [cancelBtn, { label: "Saqlash", onClick: async () => {
        const data = { title: title.value.trim(), body: body.value.trim(), media_id: media ? media.id : null, link_label: lbl.value.trim() || null, link_url: url.value.trim() || null,
          roles: checks.filter((x) => x.c.checked).map((x) => x.k), frequency: freq.value, is_active: act.checked, starts_on: from.value || null, ends_on: to.value || null };
        if (isNew) await api("POST", "/founder/popups", data); else await api("PUT", `/founder/popups/${p.id}`, data);
        toast("Saqlandi.", "ok"); load(); } }], { wide: true });
  };
  await load();
  return h("div", null, h("div", { class: "row between" }, h("h1", { text: "Popup xabarlar" }), h("button", { class: "btn", type: "button", text: "+ Yangi xabar", onclick: () => edit(null, box._roles) })),
    h("p", { class: "muted", text: "Tizimga kirgan foydalanuvchilarga oynacha ko'rinishida chiqadigan xabarlar. Kimlarga va necha marta ko'rsatilishini o'zingiz tanlaysiz." }), card(null, box));
});

/* ---------- popup ko'rsatish (kirgandan keyin) ---------- */
async function showPopups() {
  if (!state.user || state.user.must_change_password) return;
  let items;
  try { items = (await api("GET", "/popups/pending", undefined, { quiet401: true })).items; } catch (_) { return; }
  const key = "bam-popups-" + String(state.csrf || "").slice(0, 16);   // har bir sessiya uchun alohida
  let shown = [];
  try { shown = JSON.parse(sessionStorage.getItem(key) || "[]"); } catch (_) {}
  const queue = items.filter((p) => !shown.includes(p.id));
  const next = () => {
    const p = queue.shift(); if (!p) return;
    shown.push(p.id); try { sessionStorage.setItem(key, JSON.stringify(shown)); } catch (_) {}
    if (p.frequency === "once") api("POST", `/popups/${p.id}/seen`).catch(() => {});
    const actions = [];
    if (p.link_url) actions.push({ label: p.link_label || "Batafsil", kind: "ghost", close: false, onClick: () => { window.open(p.link_url, "_blank", "noopener,noreferrer"); } });
    actions.push({ label: queue.length ? "Keyingisi" : "Tushunarli", kind: "ok", onClick: () => { setTimeout(next, 150); } });
    modal(p.title, h("div", null, p.media ? mediaView(p.media) : null, p.body ? h("div", { class: "popup-body", text: p.body }) : null), actions);
  };
  next();
}
