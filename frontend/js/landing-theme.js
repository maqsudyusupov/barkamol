/* Kun/tun rejimi: o'quv platformasi bilan bitta kalit (bam-theme). Sahifa chizilishidan oldin qo'llanadi. */
(function () {
  var root = document.documentElement;
  var KEY = "bam-theme";
  function stored() {
    try { var t = localStorage.getItem(KEY) || localStorage.getItem("theme"); return t === "dark" || t === "light" ? t : null; } catch (e) { return null; }
  }
  function current() {
    var t = root.getAttribute("data-theme");
    if (t === "dark" || t === "light") return t;
    return "dark";
  }
  root.setAttribute("data-theme", stored() || "dark");   // tun rejimi — asosiy
  function meta(t) { var m = document.querySelector('meta[name="theme-color"]'); if (m) m.content = t === "dark" ? "#0b0824" : "#f6f2fb"; }
  document.addEventListener("DOMContentLoaded", function () { meta(current()); });
  document.addEventListener("DOMContentLoaded", function () {
    var btn = document.getElementById("theme-btn");
    if (btn) btn.addEventListener("click", function () {
      var next = current() === "dark" ? "light" : "dark";
      root.setAttribute("data-theme", next);
      meta(next);
      try { localStorage.setItem(KEY, next); } catch (e) {}
    });
  });
})();
