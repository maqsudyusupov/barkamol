/* Yuklanish ekrani: brauzer sessiyasida birinchi kirishda 1.5 soniya ko'rsatiladi. */
(function () {
  try {
    var m = navigator.deviceMemory, c = navigator.hardwareConcurrency, sd = navigator.connection && navigator.connection.saveData, f = localStorage.getItem("bam_lite");
    var slow = navigator.connection && /(^|-)2g|3g/.test(navigator.connection.effectiveType || ""), wd = /Android/i.test(navigator.userAgent) && ((m && m <= 3) || (c && c <= 4));
    if (f === "1" || (f !== "0" && ((m && m <= 2) || (c && c <= 2) || sd || slow || wd))) document.documentElement.classList.add("lite");
  } catch (e) {}
  var seen = false;
  try { seen = sessionStorage.getItem("bam-seen") === "1"; } catch (e) {}
  if (seen) { document.documentElement.classList.add("seen"); return; }
  document.addEventListener("DOMContentLoaded", function () {
    var el = document.getElementById("loader");
    if (!el) return;
    /* Sun'iy kutish yo'q: sahifa tayyor bo'lishi bilan (kamida qisqa ko'rinib) ekran yopiladi */
    setTimeout(function () {
      el.classList.add("done");
      try { sessionStorage.setItem("bam-seen", "1"); } catch (e) {}
      setTimeout(function () { el.remove(); }, 250);
    }, 350);
  });
})();

/* Yengil animatsiyalar: bo'limlar ekranga kelganda silliq paydo bo'ladi (kam va sokin). */
(function () {
  if (!("IntersectionObserver" in window) || (window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches)) return;
  document.documentElement.classList.add("js");
  document.addEventListener("DOMContentLoaded", function () {
    var items = document.querySelectorAll(".hero-grid > *, .section-head, section > .eyebrow, section > h2, section > .lead, .platform, .feat, .mode, .cat, .steps li, .why > div, .contact");
    var io = new IntersectionObserver(function (entries) {
      entries.forEach(function (e) { if (e.isIntersecting) { e.target.classList.add("in"); io.unobserve(e.target); } });
    }, { threshold: 0.12, rootMargin: "0px 0px -40px 0px" });
    items.forEach(function (el, i) {
      el.classList.add("reveal");
      el.style.transitionDelay = (i % 3) * 70 + "ms";
      io.observe(el);
    });
  });
})();
