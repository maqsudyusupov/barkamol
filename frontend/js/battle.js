"use strict";
/* Student Battle: lobbilar, yaratish, lobby, arena, natijalar va tarix.
   Hamma hisob-kitob (ball, o'rin, vaqt) serverda; bu fayl faqat ko'rsatadi. To'g'ri javob klientga faqat javob berilgandan keyin keladi. */

const BMODE = {
  accuracy: ["🎯", "Accuracy", "Kim ko'proq to'g'ri javob bersa, shu g'olib."],
  kahoot: ["⚡", "Kahoot", "To'g'ri javob va tezlik: qanchalik tez javob bersangiz, shunchalik ko'p ball."],
};
const B_REASON = { inactive: "Nofaol bo'lgani uchun yakunlandi", creator_inactive: "Yaratuvchi nofaol bo'lgani uchun yakunlandi", quit: "Battle'dan chiqdi", time_expired: "Vaqt tugadi", timeout: "Vaqt tugadi" };
const medalOf = (r) => (r === 1 ? "🥇" : r === 2 ? "🥈" : r === 3 ? "🥉" : String(r));
const fmtMs = (ms) => { const s = Math.round((ms || 0) / 1000); return `${Math.floor(s / 60)}:${pad(s % 60)}`; };
const topicText = (b) => (b.source === "test" ? `Test: ${b.test_title || "—"}` : b.categories && b.categories.length ? b.categories.join(", ") : "Barcha mavzular");

function bChips(b) {
  const [ic, name] = BMODE[b.game_mode];
  return h("div", { class: "bt-chips" },
    h("span", { class: "bt-chip mode-" + b.game_mode, text: `${ic} ${name}` }),
    h("span", { class: "bt-chip", text: `❓ ${b.question_count} savol` }),
    h("span", { class: "bt-chip", text: b.timed ? `⏱ ${Math.round(b.time_limit_seconds / 60 * 10) / 10} daqiqa` : "∞ Vaqtsiz" }),
    h("span", { class: "bt-chip wide", text: `📚 ${topicText(b)}` }));
}

/* ================= Battle sahifasi: ochiq lobbilar ================= */
route("/battles", async (_, onLeave) => {
  const root = h("div", { class: "bt" }), box = h("div"), note = h("p", { class: "bt-offline", role: "status", hidden: true, text: "Aloqa uzildi. Qayta ulanmoqda…" });
  let alive = true, busyJoin = false;
  const [cats, tests] = await Promise.all([api("GET", "/student/categories"), api("GET", "/student/tests")]);
  const join = async (id) => {
    if (busyJoin) return;
    busyJoin = true;
    try { await api("POST", `/battles/${id}/join`); go(`/battle/${id}`); } catch (e) { fail(e); load(); } finally { busyJoin = false; }
  };
  const lobbyItem = (b, locked) => h("li", { class: "bt-lobby" },
    h("div", { class: "bt-lobby-top" }, avatarEl(b.creator && b.creator.avatar, b.creator ? b.creator.name : "?", "md"),
      h("div", { class: "bt-lobby-who" }, h("strong", { text: b.title }), h("small", { text: `${b.creator ? b.creator.name : ""}${b.creator && b.creator.group ? " · " + b.creator.group : ""}` })),
      h("span", { class: "bt-count", "aria-label": `${b.players} / ${b.max_players} ishtirokchi`, text: `👥 ${b.players}/${b.max_players}` })),
    bChips(b),
    h("div", { class: "row end", style: "margin:8px 0 0" },
      b.joined ? h("a", { class: "btn", href: `#/battle/${b.id}`, text: "Lobbyga qaytish" })
        : h("button", { class: "btn", type: "button", disabled: !b.joinable || locked, text: !b.joinable ? "To'lgan" : "Qo'shilish", onclick: () => join(b.id) })));
  async function load(first) {
    let r;
    try { r = await api("GET", "/battles"); note.hidden = true; } catch (e) { if (first) throw e; note.hidden = false; return; }
    if (!alive) return;
    clear(box);
    if (r.mine) {
      const inLobby = r.mine.status === "lobby";
      box.append(h("section", { class: "card bt-mine" }, h("div", { class: "row between", style: "margin:0" },
        h("div", null, h("strong", { text: inLobby ? "Siz lobbydasiz" : "Battle davom etmoqda" }), h("div", { class: "muted", text: `«${r.mine.title}»` })),
        h("a", { class: "btn", href: inLobby ? `#/battle/${r.mine.id}` : `#/battle/${r.mine.id}/play`, text: inLobby ? "Lobbyga o'tish" : "Davom etish" }))));
    }
    if (r.waiting.length) box.append(card("Natijalar kutilmoqda", h("ul", { class: "list" }, r.waiting.map((w) => h("li", { class: "item" }, h("div", { class: "row between", style: "margin:0" },
      h("div", null, h("strong", { text: w.title }), h("div", { class: "muted small", text: "Siz yakunladingiz. Boshqalar tugatgach natijalar ochiladi." })),
      h("a", { class: "btn ghost sm", href: `#/battle/${w.id}/play`, text: "Ko'rish" })))))));
    box.append(card("Ochiq Battle'lar",
      r.items.length ? h("ul", { class: "bt-list" }, r.items.map((b) => lobbyItem(b, !!r.mine)))
        : h("div", { class: "bt-empty" }, h("div", { class: "bt-empty-i", "aria-hidden": "true", text: "⚔️" }), h("strong", { text: "Hozircha ochiq Battle yo'q — o'zingiz boshlang 😏" }),
          h("p", { class: "muted", text: "Birinchi bo'ling: yangi Battle yarating va do'stlaringizni chaqiring." }))));
  }
  const create = () => createBattleModal(cats.items, (tests.public || []));
  root.append(h("div", { class: "row between" }, h("h1", { text: "⚔️ Battle" }), h("div", { class: "row", style: "margin:0" },
    h("a", { class: "btn ghost", href: "#/battles/history", text: "Tarix" }), h("button", { class: "btn", type: "button", text: "+ Yangi Battle", onclick: create }))),
    h("p", { class: "muted", text: "O'quvchilar bilan bir xil savollarda bellashing. Natijalar hamma tugatgach ochiladi." }), note, box);
  await load(true);
  const timer = setInterval(() => { if (!document.hidden) load(); }, 5000);
  onLeave(() => { alive = false; clearInterval(timer); });
  return root;
});

function createBattleModal(cats, tests) {
  const st = { timed: false, mode: "accuracy", all: true, picked: new Set() };
  const title = input("text", "", { maxlength: 60, placeholder: "Masalan: Yo'l belgilari jangi" });
  const source = select([{ value: "bank", label: "Savollar bazasi (mavzular bo'yicha)" }, ...(tests.length ? [{ value: "test", label: "Tayyor ochiq test" }] : [])], "bank");
  const testSel = select(tests.map((t) => ({ value: t.id, label: `${t.title} (${t.question_count})` })), tests[0] ? tests[0].id : "");
  const count = select([5, 10, 15, 20, 30, 40].map((n) => ({ value: n, label: n + " ta savol" })), "10");
  const players = select([2, 3, 4, 5, 6, 8, 10, 15, 20, 30, 50].map((n) => ({ value: n, label: n + " kishigacha" })), "10");
  const hint = h("small", { class: "muted" });
  const catBox = h("div", { class: "bt-cats", role: "group", "aria-label": "Mavzular" });
  const allBox = h("input", { type: "checkbox", checked: true });
  const total = () => (st.all ? cats.reduce((a, c) => a + c.published_questions, 0) : cats.filter((c) => st.picked.has(c.id)).reduce((a, c) => a + c.published_questions, 0));
  const refresh = () => {
    catBox.hidden = testWrap.hidden = true;
    clear(catBox);
    if (source.value === "bank") {
      catBox.hidden = false;
      catBox.append(h("label", { class: "bt-check" }, allBox, h("span", { text: `Barcha mavzular (${cats.reduce((a, c) => a + c.published_questions, 0)})` })),
        cats.map((c) => { const cb = h("input", { type: "checkbox", checked: !st.all && st.picked.has(c.id), disabled: st.all || !c.published_questions });
          cb.addEventListener("change", () => { cb.checked ? st.picked.add(c.id) : st.picked.delete(c.id); refresh(); });
          return h("label", { class: "bt-check" }, cb, h("span", { text: `${c.name} (${c.published_questions})` })); }));
      hint.textContent = `Tanlangan mavzularda taxminan ${total()} ta savol bor.`;
    } else { testWrap.hidden = false; hint.textContent = ""; }
  };
  allBox.addEventListener("change", () => { st.all = allBox.checked; refresh(); });
  source.addEventListener("change", refresh);
  const testWrap = h("div", { hidden: true }, field("Test", testSel));
  const segBtn = (key, val, label) => h("button", { class: "btn ghost sm" + (st[key] === val ? " on" : ""), type: "button", text: label, "aria-pressed": String(st[key] === val),
    onclick: (e) => { st[key] = val; e.currentTarget.parentNode.querySelectorAll("button").forEach((b) => { const on = b === e.currentTarget; b.classList.toggle("on", on); b.setAttribute("aria-pressed", String(on)); }); } });
  const timeSeg = h("div", { class: "seg" }, segBtn("timed", false, "∞ Vaqtsiz"), segBtn("timed", true, "⏱ Vaqtli"));
  const modeCards = h("div", { class: "bt-modes" }, Object.entries(BMODE).map(([k, [ic, name, desc]]) => h("button", { type: "button", class: "bt-mode" + (st.mode === k ? " on" : ""), "aria-pressed": String(st.mode === k),
    onclick: (e) => { st.mode = k; modeCards.querySelectorAll(".bt-mode").forEach((b) => { b.classList.toggle("on", b === e.currentTarget); b.setAttribute("aria-pressed", String(b === e.currentTarget)); }); } },
  h("strong", { text: `${ic} ${name}` }), h("small", { text: desc }))));
  refresh();
  const body = h("div", { class: "bt-form" }, field("Battle nomi", title), field("Test turi", source), testWrap,
    h("div", { class: "field" }, h("span", { class: "lbl", text: "Savollar kategoriyasi" }), catBox, hint),
    h("div", { class: "grid two", style: "margin:0" }, field("Savollar soni", count), field("Maksimal ishtirokchilar", players)),
    h("div", { class: "field" }, h("span", { class: "lbl", text: "Vaqt rejimi" }), timeSeg, h("small", { text: "Vaqtli rejimda umumiy taymer ishlaydi (har savolga 30 soniya hisobida). Vaqt tugasa qolgan savollar javobsiz hisoblanadi." })),
    h("div", { class: "field" }, h("span", { class: "lbl", text: "O'yin rejimi" }), modeCards));
  return modal("Yangi Battle", body, [
    { label: "Bekor qilish", kind: "ghost", onClick: () => {} },
    { label: "Yaratish", onClick: async ({ setError }) => {
      const name = title.value.trim();
      if (name.length < 3) { setError("Battle nomini kiriting (kamida 3 belgi)."); return false; }
      if (source.value === "bank" && !st.all && !st.picked.size) { setError("Kamida bitta mavzuni tanlang yoki «Barcha mavzular»ni belgilang."); return false; }
      const payload = { title: name, source: source.value, question_count: +count.value, timed: st.timed, game_mode: st.mode, max_players: +players.value,
        category_ids: source.value === "bank" && !st.all ? [...st.picked] : null, test_id: source.value === "test" ? +testSel.value : null };
      const r = await api("POST", "/battles", payload);
      toast("Battle yaratildi. Ishtirokchilarni kuting.", "ok");
      go(`/battle/${r.id}`);
    } },
  ]);
}

/* ================= Lobby ================= */
function participantsBox(list, max) {
  return h("div", { class: "bt-people" }, list.map((p) => h("div", { class: "bt-person" + (p.me ? " me" : "") },
    avatarEl(p.avatar, p.name, "lg"), h("strong", { text: p.name + (p.me ? " (siz)" : "") }), h("small", { text: p.is_creator ? "👑 Yaratuvchi" : p.group || "" }))),
  Array.from({ length: Math.max(0, Math.min(max - list.length, 3)) }, () => h("div", { class: "bt-person empty", "aria-hidden": "true" }, h("span", { class: "ava ava-lg", text: "?" }), h("small", { text: "Bo'sh joy" }))));
}

route("/battle/:id", async ({ id }, onLeave) => {
  let st = await api("GET", `/battles/${id}`);
  const next = (s) => {
    if (s.me && s.status === "active") { go(`/battle/${id}/play`); return true; }
    if (s.status === "finished") { go(`/battle/${id}/results`); return true; }
    return false;
  };
  if (next(st)) return null;
  const root = h("div", { class: "bt" }), body = h("div"), note = h("p", { class: "bt-offline", role: "status", hidden: true, text: "Aloqa uzildi. Qayta ulanmoqda…" });
  let alive = true, busy = false;
  const act = async (fn) => { if (busy) return; busy = true; try { await fn(); } catch (e) { fail(e); refresh(); } finally { busy = false; } };
  function draw() {
    clear(body);
    if (st.status === "cancelled") {
      body.append(card(null, h("div", { class: "bt-empty" }, h("div", { class: "bt-empty-i", "aria-hidden": "true", text: "🚫" }), h("strong", { text: "Battle bekor qilindi" }),
        h("p", { class: "muted", text: st.end_reason === "creator_inactive" ? "Yaratuvchi uzoq vaqt faol bo'lmagani uchun Battle yopildi." : "Yaratuvchi Battle'ni bekor qildi." }),
        h("a", { class: "btn", href: "#/battles", text: "Battle'lar ro'yxati" }))));
      return;
    }
    const mine = !!st.me;
    body.append(card(null,
      h("div", { class: "bt-head" }, h("h1", { text: st.title }), bChips(st)),
      h("div", { class: "bt-creator" }, avatarEl(st.creator && st.creator.avatar, st.creator ? st.creator.name : "?", "md"),
        h("div", null, h("small", { text: "Yaratuvchi" }), h("div", null, h("strong", { text: st.creator ? st.creator.name : "—" }), st.creator && st.creator.group ? h("small", { text: " · " + st.creator.group }) : null)))),
    card(`Ishtirokchilar (${st.players}/${st.max_players})`, participantsBox(st.participants, st.max_players)));
    const actions = h("div", { class: "bt-actions" });
    if (!mine) {
      actions.append(h("button", { class: "btn lg", type: "button", disabled: !st.joinable, text: st.joinable ? "Qo'shilish" : "Qo'shilib bo'lmaydi",
        onclick: () => act(async () => { await api("POST", `/battles/${id}/join`); st = await api("GET", `/battles/${id}`); draw(); }) }),
      h("a", { class: "btn ghost", href: "#/battles", text: "Orqaga" }));
    } else if (st.is_creator) {
      actions.append(h("button", { class: "btn ok lg", type: "button", disabled: !st.can_start, text: "▶ Boshlash",
        onclick: () => act(async () => { await api("POST", `/battles/${id}/start`); go(`/battle/${id}/play`); }) }),
      h("button", { class: "btn ghost danger", type: "button", text: "Bekor qilish", onclick: () => confirmBox("Battle'ni bekor qilasizmi?", "Lobby yopiladi va ishtirokchilar chiqarib yuboriladi.", "Bekor qilish",
        async () => { await api("POST", `/battles/${id}/cancel`); go("/battles"); }) }),
      h("p", { class: "muted small", text: st.can_start ? "Hammasi tayyor bo'lsa, boshlang. Boshlangach yangi ishtirokchi qo'shila olmaydi." : `Boshlash uchun kamida ${st.min_players} nafar ishtirokchi kerak.` }));
    } else {
      actions.append(h("div", { class: "bt-wait" }, h("span", { class: "bt-spin", "aria-hidden": "true" }), h("span", { text: "Yaratuvchi Battle'ni boshlashini kuting…" })),
        h("button", { class: "btn ghost", type: "button", text: "Lobbydan chiqish", onclick: () => act(async () => { await api("POST", `/battles/${id}/leave`); go("/battles"); }) }));
    }
    body.append(actions);
  }
  async function refresh() {
    try {
      const s = await api("GET", `/battles/${id}`);
      note.hidden = true;
      if (!alive) return;
      if (next(s)) return;
      const sig = JSON.stringify([s.status, s.players, s.can_start, s.participants.map((p) => p.id)]);
      const was = JSON.stringify([st.status, st.players, st.can_start, st.participants.map((p) => p.id)]);
      st = s;
      if (sig !== was && !busy) draw();
    } catch (e) { if (e.status === 404 || e.status === 403) { go("/battles"); return; } note.hidden = false; }
  }
  const timer = setInterval(refresh, 3000);
  const vis = () => { if (!document.hidden) refresh(); };
  document.addEventListener("visibilitychange", vis);
  onLeave(() => { alive = false; clearInterval(timer); document.removeEventListener("visibilitychange", vis); });
  root.append(h("div", { class: "row" }, h("a", { class: "btn ghost sm", href: "#/battles" }, icon("arrow-left"), h("span", { class: "lbl-t", text: "Battle'lar" }))), note, body);
  draw();
  return root;
});

/* ================= Arena ================= */
route("/battle/:id/play", async ({ id }, onLeave) => {
  const PKEY = `bam-battle-pending-${id}`;
  const loadPending = () => { try { return JSON.parse(localStorage.getItem(PKEY) || "null"); } catch (_) { return null; } };
  const savePending = (v) => { try { v ? localStorage.setItem(PKEY, JSON.stringify(v)) : localStorage.removeItem(PKEY); } catch (_) {} };
  let info = await api("GET", `/battles/${id}`);
  if (!info.me) { go(`/battle/${id}`); return null; }
  if (info.status === "finished") { go(`/battle/${id}/results`); return null; }
  if (info.status !== "active") { go(`/battle/${id}`); return null; }
  const root = h("div", { class: "bt bt-arena" }), view = h("div"), offline = h("div", { class: "bt-offline", role: "status", hidden: true });
  const numEl = h("strong", { class: "qcount" }), timerEl = h("span", { class: "timer" }), bar = h("div", { class: "pbar-fill" });
  const timerWrap = h("span", { class: "timer-wrap", role: "timer", hidden: info.me.remaining_seconds == null }, h("span", { "aria-hidden": "true", text: "⏱" }), timerEl);
  root.append(h("div", { class: "exam-head" }, h("div", { class: "exam-line" }, h("div", null, h("span", { class: "muted", text: `${BMODE[info.game_mode][0]} ${info.title} · ` }), numEl), timerWrap),
    h("div", { class: "pbar", role: "progressbar", "aria-valuemin": "0", "aria-valuemax": String(info.question_count) }, bar)), offline, view);
  const pbar = root.querySelector(".pbar");
  let q = null, fb = null, phase = "loading", alive = true, busy = false, selected = null, baseLeft = info.me.remaining_seconds, baseAt = performance.now();
  let answered = info.me.answered, qShown = 0, qElapsed0 = 0, goTimer = null, offlineTimer = null;
  const left = () => (baseLeft == null ? null : Math.max(0, baseLeft - Math.floor((performance.now() - baseAt) / 1000)));
  const setLeft = (s) => { baseLeft = s; baseAt = performance.now(); timerWrap.hidden = s == null; };
  const kahootNow = () => Math.round(500 + 500 * Math.max(0, 1 - (qElapsed0 + performance.now() - qShown) / 30000));

  focusMode(true);
  window.onbeforeunload = () => (phase === "waiting" || phase === "over" ? null : "Battle davom etmoqda.");
  const tickTimer = setInterval(() => {
    const l = left();
    if (l != null) { timerEl.textContent = mmss(l); timerEl.classList.toggle("low", l <= 30); if (l === 0 && phase === "question") sync(); }
    const kb = view.querySelector(".bt-speed-fill");
    if (kb && phase === "question") { const f = Math.max(0, 1 - (qElapsed0 + performance.now() - qShown) / 30000); kb.style.width = Math.round(f * 100) + "%"; const lab = view.querySelector(".bt-speed-pts"); if (lab) lab.textContent = `≈ ${kahootNow()} ball`; }
  }, 250);
  const heart = setInterval(() => { if (!document.hidden && !busy) sync(); }, 8000);
  const onVis = () => { if (!document.hidden) sync(); };
  document.addEventListener("visibilitychange", onVis);
  onLeave(() => { alive = false; clearInterval(tickTimer); clearInterval(heart); clearTimeout(goTimer); clearTimeout(offlineTimer); document.removeEventListener("visibilitychange", onVis); focusMode(false); window.onbeforeunload = null; });

  function head() {
    numEl.textContent = phase === "waiting" || phase === "over" ? `${info.question_count}/${info.question_count}` : `${Math.min(info.question_count, answered + (fb ? 0 : 1))}/${info.question_count}`;
    bar.style.width = Math.round(100 * answered / info.question_count) + "%";
    pbar.setAttribute("aria-valuenow", String(answered));
  }
  async function sync() {   // serverdagi holatni olish: taymer, boshqalar tugatganmi, Battle yopildimi
    try {
      const s = await api("GET", `/battles/${id}`);
      offline.hidden = true;
      if (!alive) return;
      info = s;
      if (s.status === "finished") { go(`/battle/${id}/results`); return; }
      if (s.me) setLeft(s.me.remaining_seconds);
      if (s.me && s.me.waiting && phase !== "waiting" && !(phase === "feedback" && fb && !fb.finished && false)) {
        if (phase === "feedback" && q && fb) { /* oxirgi javob natijasini ko'rsatib bo'lamiz; «Davom» bosilganda kutish ekraniga o'tadi */ if (!fb.finished) fb.finished = true; }
        else { phase = "waiting"; draw(); }
      }
      if (phase === "waiting") draw();
    } catch (e) { if (e.status === 0) { offline.textContent = "Aloqa uzildi. Javoblaringiz saqlanadi, aloqa tiklangach davom etasiz."; offline.hidden = false; } else if (e.status === 404) go("/battles"); }
  }
  /* Savollar battle boshlanganda BIR MARTA (to'g'ri javobsiz) xotiraga yuklanadi, rasmlar ham oldindan keshlanadi. Keyingi savollar tarmoqsiz,
     darhol ochiladi: sekin internet savollar orasida kechikish yaratmaydi. Javob vaqti serverda hisoblanadi ("served" xabari bilan boshlanadi). */
  let cache = null, servePromise = Promise.resolve(), unservedOrder = null;
  const prefetch = (list) => list.forEach((x) => { const m = x.media; if (m && m.url && m.kind !== "video" && m.kind !== "pdf") { const i = new Image(); i.src = m.url; } });
  const markServed = (order) => {
    unservedOrder = order;
    servePromise = api("POST", `/battles/${id}/served`, { order_number: order })
      .then(() => { if (unservedOrder === order) unservedOrder = null; })
      .catch(() => { /* oflayn bo'lsa javob yuborishdan oldin qayta uriniladi */ });
  };
  function showCached(elapsed) {
    const nq = cache && cache[answered];
    if (!nq) { cache = null; return loadQuestion(); }
    q = nq; fb = null; selected = null; qShown = performance.now(); qElapsed0 = elapsed || 0; phase = "question"; draw();
    const pend = loadPending();      // aloqa uzilganda yuborilmay qolgan javob bo'lsa, shu savolga tegishli bo'lsa yuboramiz
    if (pend && pend.order === q.order_number) { selected = pend.selected[0]; flush(pend); }
  }
  async function loadQuestion(fromNext) {
    if (cache && fromNext === true && cache[answered]) { markServed(answered + 1); showCached(0); return; }   // tarmoqsiz: xotiradan
    phase = "loading"; draw();
    try {
      const r = await api("GET", `/battles/${id}/questions`);
      if (!alive) return;
      offline.hidden = true;
      setLeft(r.remaining_seconds);
      cache = r.questions; prefetch(cache); answered = r.answered;
      if (r.starts_in_ms > 0 || r.starts_in > 0) {
        const goAt = performance.now() + (r.starts_in_ms != null ? r.starts_in_ms : r.starts_in * 1000);
        phase = "countdown"; q = { starts_in: Math.max(1, Math.ceil((goAt - performance.now()) / 1000)) };
        const tickGo = () => {
          if (!alive) return;
          const rem = Math.ceil((goAt - performance.now()) / 1000);
          if (rem > 0) { q.starts_in = rem; draw(); goTimer = setTimeout(tickGo, 150); } else showCached(Math.max(0, performance.now() - goAt));
        };
        clearTimeout(goTimer); draw(); goTimer = setTimeout(tickGo, 150); return;
      }
      showCached(r.elapsed_ms);
    } catch (e) {
      if (e.status === 0) { offline.textContent = "Aloqa uzildi. Qayta ulanmoqda…"; offline.hidden = false; clearTimeout(goTimer); goTimer = setTimeout(loadQuestion, 3000); return; }
      if (e.code === "not_playing" || e.status === 404) { await sync(); if (phase === "loading") { phase = "waiting"; draw(); } return; }
      fail(e); phase = "waiting"; draw();
    }
  }
  async function flush(pend) {
    if (busy) return;
    busy = true; phase = "sending"; draw();
    try {
      await servePromise;   // savol "ko'rsatildi" xabari serverga yetgan bo'lishi kerak
      if (unservedOrder === pend.order) { await api("POST", `/battles/${id}/served`, { order_number: pend.order }); unservedOrder = null; }
      const r = await api("POST", `/battles/${id}/answer`, { order_number: pend.order, selected: pend.selected });
      savePending(null); offline.hidden = true; fb = r; answered = r.answered; phase = "feedback";
    } catch (e) {
      if (e.status === 0) {       // internet uzildi: javob telefonda saqlanadi va aloqa tiklanguncha qayta yuboriladi
        offline.textContent = "Aloqa uzildi. Javobingiz saqlandi, aloqa tiklanishi bilan yuboriladi…"; offline.hidden = false;
        busy = false; clearTimeout(offlineTimer); offlineTimer = setTimeout(() => alive && flush(pend), 3000); return;
      }
      savePending(null);
      if (e.code === "time_expired") { toast(e.message, "bad"); busy = false; await sync(); phase = "waiting"; draw(); return; }
      if (["already_answered", "out_of_order", "not_served", "not_playing"].includes(e.code)) { busy = false; await sync(); if (phase !== "waiting") { cache = null; loadQuestion(); } return; }
      fail(e); phase = "question"; selected = null;
    } finally { if (phase !== "sending") busy = false; }
    busy = false; draw();
  }
  function choose(key) {
    if (busy || phase !== "question") return;
    selected = key;
    const pend = { order: q.order_number, selected: [key] };
    savePending(pend);        // avval telefonda saqlaymiz, keyin yuboramiz: sahifa yopilsa ham javob yo'qolmaydi
    flush(pend);
  }
  async function next() {
    if (fb && fb.finished) { await sync(); if (phase !== "waiting" && alive) { phase = "waiting"; draw(); } return; }
    loadQuestion(true);
  }
  function quit() {
    confirmBox("Battle'dan chiqasizmi?", "Hozirgacha bergan javoblaringiz saqlanadi, qolgan savollar javobsiz hisoblanadi. Qaytib kirib bo'lmaydi.", "Chiqish",
      async () => { await api("POST", `/battles/${id}/leave`); await sync(); phase = "waiting"; draw(); });
  }

  function draw() {
    if (!alive) return;
    head();
    clear(view);
    if (phase === "loading") { view.append(h("div", { class: "bt-center" }, h("span", { class: "bt-spin lg", "aria-hidden": "true" }), h("p", { class: "muted", text: "Savol yuklanmoqda…" }))); return; }
    if (phase === "countdown") {
      view.append(h("div", { class: "bt-center bt-count-wrap" }, h("p", { class: "muted", text: "Battle boshlanmoqda. Tayyor bo'ling!" }), h("div", { class: "bt-countdown", "aria-live": "assertive", text: String(q.starts_in) }),
        h("p", { class: "muted small", text: "Savollar hammaga bir vaqtda ochiladi." })));
      return;
    }
    if (phase === "waiting") {
      const others = info.players - info.finished_players;
      view.append(h("section", { class: "card bt-waiting" }, h("div", { class: "bt-center" }, h("span", { class: "bt-spin lg", "aria-hidden": "true" }),
        h("h2", { text: "Battle davom etmoqda" }), h("p", { class: "bt-wait-msg", text: "Boshqa ishtirokchilar yakunlashini kuting" }),
        h("div", { class: "bt-wait-prog" }, h("div", { class: "pbar" }, h("div", { class: "pbar-fill", style: `width:${Math.round(100 * info.finished_players / Math.max(1, info.players))}%` })),
          h("small", { class: "muted", text: `${info.finished_players} / ${info.players} ishtirokchi yakunladi${others > 0 ? ` · kutilmoqda: ${others}` : ""}` })),
        h("p", { class: "muted small", text: "Natijangiz saqlandi. Bu sahifadan chiqib ketishingiz mumkin: yakuniy natijalar hamma tugatgach ochiladi va sizga xabar keladi. Vaqtli Battle'da vaqt tugasa yoki ishtirokchi nofaol bo'lsa, Battle o'zi yakunlanadi." }),
        h("div", { class: "row", style: "justify-content:center" }, h("a", { class: "btn", href: "#/battles", text: "Battle sahifasiga chiqish" }), h("a", { class: "btn ghost", href: "#/", text: "Bosh sahifa" })))));
      return;
    }
    // savol / javob yuborilmoqda / natija
    const locked = phase === "feedback" || phase === "sending";
    const right = fb ? new Set(fb.correct) : new Set();
    view.append(h("section", { class: "card bt-q" },
      info.game_mode === "kahoot" && phase === "question" ? h("div", { class: "bt-speed" }, h("div", { class: "bt-speed-bar" }, h("div", { class: "bt-speed-fill" })), h("span", { class: "bt-speed-pts", text: "≈ 1000 ball" })) : null,
      h("p", { class: "qtext", text: q.text }), mediaView(q.media),
      q.needs_image ? h("div", { class: "explain bad", role: "note", text: "Bu savolning rasmi hali yuklanmagan. Javobni taxmin qilib belgilashingiz mumkin." }) : null,
      h("div", { class: "opts", role: "radiogroup", "aria-label": "Javob variantlari" }, q.options.map((o, i) => {
        const isSel = selected === o.key, isRight = fb && right.has(o.key);
        return h("button", { type: "button", class: ["opt", isSel ? "sel" : "", isRight ? "right" : "", fb && isSel && !isRight ? "wrong" : ""].join(" "), disabled: locked, role: "radio", "aria-checked": isSel, onclick: () => choose(o.key) },
          h("span", { class: "mark", text: isRight ? "✓" : fb && isSel ? "✗" : String.fromCharCode(65 + i) }), h("span", { text: o.text }));
      })),
      phase === "sending" ? h("div", { class: "explain", role: "status", text: "Javob yuborilmoqda…" }) : null,
      fb ? h("div", { class: "explain " + (fb.is_correct ? "ok" : "bad"), role: "status" }, h("strong", { text: fb.is_correct ? "To'g'ri! " : "Noto'g'ri. " }),
        info.game_mode === "kahoot" && fb.is_correct ? h("span", { class: "bt-gain", text: `+${fb.points} ball ` }) : null, fb.explanation || "") : null));
    if (fb) {
      view.append(h("div", { class: "row end" }, fb.finished ? h("button", { class: "btn ok", type: "button", text: "Yakunlash", onclick: next }) : h("button", { class: "btn", type: "button", text: "Keyingi →", onclick: next })));
    } else {
      view.append(h("div", { class: "row between bt-foot" }, h("small", { class: "muted", text: "Javobni o'zgartirib bo'lmaydi" }), h("button", { class: "btn ghost sm", type: "button", text: "Chiqish", onclick: quit })));
    }
  }

  if (info.me.waiting) { phase = "waiting"; draw(); } else loadQuestion();
  return root;
});

/* ================= Natijalar (Kahoot uslubi) ================= */
function podium(items) {
  const top = items.slice(0, 3), order = top.length === 3 ? [top[1], top[0], top[2]] : top.length === 2 ? [top[1], top[0]] : top;
  return h("div", { class: "bt-podium", role: "list", "aria-label": "Eng yaxshi uchtalik" }, order.map((p) => h("div", { class: `bt-pod p${Math.min(3, p.rank)}` + (p.me ? " me" : ""), role: "listitem" },
    h("div", { class: "bt-pod-medal", "aria-hidden": "true", text: medalOf(p.rank) }), avatarEl(p.avatar, p.name, p.rank === 1 ? "xl" : "lg"),
    h("strong", { class: "bt-pod-name", text: p.name + (p.me ? " (siz)" : "") }), h("div", { class: "bt-pod-score", text: `${p.score} ball` }),
    h("div", { class: "bt-pod-block" }, h("span", { text: p.rank })))));
}
function rankRow(p) {
  return h("li", { class: "bt-row" + (p.me ? " me" : "") + (p.rank <= 3 ? " top" : "") },
    h("span", { class: "bt-rank", "aria-label": `${p.rank}-o'rin`, text: medalOf(p.rank) }), avatarEl(p.avatar, p.name, "md"),
    h("span", { class: "bt-rname" }, h("strong", { text: p.name + (p.me ? " (siz)" : "") }),
      h("small", { text: `✓ ${p.correct} · ✗ ${p.wrong}${p.unanswered ? ` · javobsiz ${p.unanswered}` : ""} · ⏱ ${fmtMs(p.total_ms)}` }),
      B_REASON[p.reason] ? h("small", { class: "bt-reason", text: B_REASON[p.reason] }) : null),
    h("span", { class: "bt-score", text: `${p.score}` }));
}
route("/battle/:id/results", async ({ id }) => {
  let r;
  try { r = await api("GET", `/battles/${id}/results`); } catch (e) { if (e.code === "not_finished" || e.status === 404) { go(`/battle/${id}`); return null; } throw e; }
  const me = r.me, root = h("div", { class: "bt bt-results" });
  if (me && me.rank <= 3) { const conf = h("div", { class: "confetti", "aria-hidden": "true" }, ["🎉", "⭐", "🎊", "✨", "🏆", "🎉", "⭐", "🎊"].map((e, i) => h("i", { style: `left:${8 + i * 12}%;animation-delay:${(i % 4) * .15}s`, text: e }))); root.append(conf); setTimeout(() => conf.remove(), 3500); }
  root.append(h("div", { class: "row between" }, h("div", null, h("h1", { text: r.title }), h("p", { class: "muted", style: "margin:0", text: `${BMODE[r.game_mode][0]} ${BMODE[r.game_mode][1]} · ${r.question_count} savol · ${r.players} ishtirokchi · ${fmtDT(r.finished_at)}` })),
    h("a", { class: "btn ghost sm", href: "#/battles" }, icon("arrow-left"), h("span", { class: "lbl-t", text: "Battle'lar" }))));
  root.append(h("section", { class: "bt-stage" }, h("div", { class: "bt-stars", "aria-hidden": "true" }), podium(r.items)));
  if (me) root.append(h("section", { class: "card bt-me" }, h("div", { class: "row between", style: "margin:0 0 10px" }, h("strong", { text: `Sizning o'rningiz: ${me.rank} / ${r.players}` }),
    me.rank === 1 ? badge("🏆 G'olib", "ok") : me.rank <= 3 ? badge("Sovrindor", "ok") : null),
  h("div", { class: "res-grid four" }, h("div", { class: "res-box ok" }, h("b", { text: me.correct }), h("span", { text: "To'g'ri" })), h("div", { class: "res-box bad" }, h("b", { text: me.wrong + me.unanswered }), h("span", { text: me.unanswered ? `Noto'g'ri (${me.unanswered} javobsiz)` : "Noto'g'ri" })),
    h("div", { class: "res-box" }, h("b", { text: me.score }), h("span", { text: "Ball" })), h("div", { class: "res-box" }, h("b", { text: fmtMs(me.total_ms) }), h("span", { text: "Vaqt" })))));
  root.append(card("Yakuniy reyting", h("ol", { class: "bt-board" }, r.items.map(rankRow)),
    h("p", { class: "muted small", text: r.game_mode === "kahoot" ? "Kahoot: avval ball, teng bo'lsa to'g'ri javoblar, keyin kamroq vaqt." : "Accuracy: avval to'g'ri javoblar soni, teng bo'lsa kamroq vaqt sarflagan yuqori." })));
  root.append(h("div", { class: "row" }, h("a", { class: "btn", href: "#/battles", text: "Yangi Battle" }), h("a", { class: "btn ghost", href: "#/battles/history", text: "Battle tarixi" })));
  return root;
});

/* ================= Tarix (profilda va alohida sahifada) ================= */
function historyRow(x) {
  return h("a", { class: "bt-hrow", href: `#/battle/${x.id}/results`, "aria-label": `${x.title}: ${x.rank}-o'rin` },
    h("span", { class: "bt-rank", text: medalOf(x.rank) }),
    h("span", { class: "bt-hmain" }, h("strong", { text: x.title }), h("small", { text: `${fmtDT(x.finished_at)} · ${BMODE[x.game_mode][0]} ${BMODE[x.game_mode][1]} · 👥 ${x.players}` })),
    h("span", { class: "bt-hnums" }, h("b", { text: `${x.score}` }), h("small", { text: `✓ ${x.correct}/${x.question_count}` })));
}
async function battleHistoryList() {
  const r = await api("GET", "/battles/history");
  return r.items.length ? h("div", { class: "bt-hist" }, r.items.map(historyRow))
    : h("div", { class: "bt-empty" }, h("div", { class: "bt-empty-i", "aria-hidden": "true", text: "🏁" }), h("strong", { text: "Hali Battle'da bo'lmagansiz — birinchisini yoqing 🔥" }),
      h("p", { class: "muted", text: "Birinchi Battle'ingizdan keyin natijalar shu yerda ko'rinadi." }), h("a", { class: "btn", href: "#/battles", text: "Battle'larga o'tish" }));
}
async function battleHistorySection() {
  const box = h("div");
  const load = async () => {
    clear(box).append(loading());
    try { clear(box).append(await battleHistoryList()); }
    catch (e) { clear(box).append(h("p", { class: "error", text: e.message || "Tarix yuklanmadi." }), h("button", { class: "btn ghost sm", type: "button", text: "Qayta urinish", onclick: load })); }
  };
  await load();
  return card("⚔️ Battle tarixi (oxirgi 20 ta)", box);
}
route("/battles/history", async () => h("div", { class: "bt" }, h("div", { class: "row between" }, h("h1", { text: "Battle tarixi" }), h("a", { class: "btn ghost sm", href: "#/battles" }, icon("arrow-left"), h("span", { class: "lbl-t", text: "Battle'lar" }))),
  card("Oxirgi 20 ta Battle", await battleHistoryList())));
