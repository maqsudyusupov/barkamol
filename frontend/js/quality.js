/* Moslashuvchan sifat: qurilma kuchiga qarab html.q-high / q-mid / q-low (q-low = yengil rejim `lite`).
   Avval qurilma xususiyatlari bo'yicha taxmin, so'ng kadr tezligi o'lchanadi; sekin bo'lsa daraja avtomatik pasayadi va eslab qolinadi.
   Qo'lda: localStorage bam_q = "high" | "mid" | "low" va bam_q_lock = "1" (o'lchashsiz); bam_lite = "1" (majburan yengil). */
(function () {
  var d = document.documentElement, nav = navigator, LS = {};
  function get(k) { try { return localStorage.getItem(k); } catch (e) { return null; } }
  function set(k, v) { try { localStorage.setItem(k, v); } catch (e) {} }
  var ORDER = ["low", "mid", "high"];
  var con = nav.connection || {}, mem = nav.deviceMemory, cores = nav.hardwareConcurrency || 4, droid = /Android/i.test(nav.userAgent);
  var reduced = window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches;
  function estimate() {
    if (get("bam_lite") === "1" || con.saveData || /(^|-)2g|3g/.test(con.effectiveType || "")) return "low";
    if ((mem && mem <= 2) || cores <= 2 || (droid && ((mem && mem <= 3) || cores <= 4))) return "low";
    if (cores >= 8 && (!mem || mem >= 6)) return "high";
    return "mid";
  }
  function apply(t) {
    d.classList.remove("q-low", "q-mid", "q-high");
    d.classList.add("q-" + t);
    var lite = t === "low" && get("bam_lite") !== "0";
    d.classList.toggle("lite", lite);
    d.classList.toggle("rm", !!reduced);
    d.dataset.q = t;
  }
  var tier = estimate(), saved = get("bam_q"), locked = get("bam_q_lock") === "1";
  if (saved && ORDER.indexOf(saved) >= 0) tier = locked ? saved : ORDER[Math.min(ORDER.indexOf(tier), ORDER.indexOf(saved))];
  apply(tier);
  if (get("bam_big") === "1") d.classList.add("big-text");
  window.BAM_Q = function () { return tier; };

  /* kadr vaqti o'lchovi: median dt */
  function sample(done) {
    var last = 0, dts = [], n = 0;
    function f(t) {
      if (last) dts.push(t - last);
      last = t;
      if (++n < 40) requestAnimationFrame(f); else { dts.sort(function (a, b) { return a - b; }); done(dts[dts.length >> 1] || 16); }
    }
    requestAnimationFrame(f);
  }
  function judge(med) {
    var i = ORDER.indexOf(tier), nt = tier;
    if (tier === "high" && med > 22) nt = "mid"; else if (tier === "mid" && med > 30) nt = "low";
    if (nt !== tier) { tier = nt; apply(tier); set("bam_q", tier); }
  }
  if (!locked && !reduced) {
    var run = function () { setTimeout(function () { sample(judge); }, 700); };
    if (document.readyState === "complete") run(); else window.addEventListener("load", run, { once: true });
    var once = function () { removeEventListener("scroll", once, true); setTimeout(function () { sample(judge); }, 120); };
    addEventListener("scroll", once, { passive: true, capture: true });
  }

  /* yuqori daraja: yorug'lik kursor ortidan yuradi, chuqurlik (scroll) o'zgaruvchisi, haqiqiy sinish filtri */
  function fx() {
    if (d.dataset.fx || tier !== "high" || reduced || !(window.matchMedia && matchMedia("(hover: hover)").matches)) return;
    d.dataset.fx = "1";
    var tgt = null, px = 0, py = 0, busy = false;
    var SEL = ".card,.stat,.item,.btn,.feat,.cat,.mode,.person,.tabbar a,.drawer-nav a,.chip";
    addEventListener("pointermove", function (e) {
      tgt = e.target.closest ? e.target.closest(SEL) : null; px = e.clientX; py = e.clientY;
      if (!busy && tgt) { busy = true; requestAnimationFrame(function () { busy = false; if (!tgt) return; var r = tgt.getBoundingClientRect(); tgt.style.setProperty("--mx", (px - r.left) + "px"); tgt.style.setProperty("--my", (py - r.top) + "px"); }); }
    }, { passive: true });
    var sb = false;
    addEventListener("scroll", function () { if (sb) return; sb = true; requestAnimationFrame(function () { sb = false; d.style.setProperty("--sy", String(Math.min(scrollY, 1200))); }); }, { passive: true });
    /* sinish (refraction): faqat Chromium; SVG xarita chet qismlarda yorug'likni "egadi" */
    var chromium = /Chrome\//.test(nav.userAgent) && !/Firefox/.test(nav.userAgent);
    if (chromium) {
      var map = "data:image/svg+xml;utf8," + encodeURIComponent('<svg xmlns="http://www.w3.org/2000/svg" width="200" height="200"><defs><linearGradient id="x" x1="0" x2="1"><stop offset="0" stop-color="#f00"/><stop offset=".16" stop-color="#800"/><stop offset=".84" stop-color="#800"/><stop offset="1" stop-color="#000"/></linearGradient><linearGradient id="y" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#0f0"/><stop offset=".22" stop-color="#080"/><stop offset=".78" stop-color="#080"/><stop offset="1" stop-color="#000"/></linearGradient></defs><rect width="200" height="200" fill="#008"/><rect width="200" height="200" fill="url(#x)" style="mix-blend-mode:screen"/><rect width="200" height="200" fill="url(#y)" style="mix-blend-mode:screen"/></svg>');
      var s = document.createElementNS("http://www.w3.org/2000/svg", "svg");
      s.setAttribute("width", "0"); s.setAttribute("height", "0"); s.setAttribute("aria-hidden", "true"); s.style.cssText = "position:absolute;pointer-events:none";
      s.innerHTML = '<filter id="lg-refract" x="0" y="0" width="100%" height="100%" color-interpolation-filters="sRGB"><feImage href="' + map + '" preserveAspectRatio="none" result="m"/><feDisplacementMap in="SourceGraphic" in2="m" scale="26" xChannelSelector="R" yChannelSelector="G"/></filter>';
      document.body.appendChild(s);
      d.classList.add("has-refract");
    }
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", fx); else fx();
})();
