/* Ochiq sahifa: data-ic="nom" bo'lgan elementlarga ikonka qo'shadi (data-f — to'ldirilgan), joriy bo'lim menyuda belgilanadi. */
(function () {
  document.querySelectorAll("[data-ic]").forEach(function (el) {
    var svg = icon(el.getAttribute("data-ic"), { fill: el.hasAttribute("data-f") });
    el.insertBefore(svg, el.firstChild);
  });
  var links = [].slice.call(document.querySelectorAll("nav a[href^='#']"));
  if (!links.length || !("IntersectionObserver" in window)) return;
  var map = {};
  links.forEach(function (a) { map[a.getAttribute("href").slice(1)] = a; });
  var io = new IntersectionObserver(function (es) {
    es.forEach(function (e) {
      if (!e.isIntersecting) return;
      links.forEach(function (a) { a.classList.remove("on"); });
      var a = map[e.target.id]; if (a) a.classList.add("on");
    });
  }, { rootMargin: "-40% 0px -55% 0px" });
  Object.keys(map).forEach(function (id) { var s = document.getElementById(id); if (s) io.observe(s); });
})();

/* yorug'lik zarralari: faqat yuqori daraja (CSS boshqa darajalarda yashiradi) */
(function () {
  var hero = document.querySelector(".hero");
  if (!hero || !document.documentElement.classList.contains("q-high")) return;
  for (var i = 0; i < 10; i++) {
    var s = document.createElement("i"); s.className = "spark";
    s.style.setProperty("left", (6 + Math.random() * 88).toFixed(1) + "%"); s.style.setProperty("top", (30 + Math.random() * 60).toFixed(1) + "%");
    s.style.setProperty("animation-delay", (Math.random() * 11).toFixed(1) + "s"); s.style.setProperty("--dx", (Math.random() * 40 - 20).toFixed(0) + "px");
    hero.appendChild(s);
  }
})();
