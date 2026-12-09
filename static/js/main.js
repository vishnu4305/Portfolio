(function () {
  "use strict";
  var root = document.documentElement;

  /* ---- Theme toggle: <html data-theme="light|dark">, saved in localStorage ---- */
  var themeBtn = document.getElementById("theme-toggle");
  var reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)");
  var switching = false;

  function isDark() { return root.getAttribute("data-theme") === "dark"; }
  function paintThemeBtn() {
    if (!themeBtn) return;
    themeBtn.textContent = isDark() ? "\u2600" : "\u263E";
    themeBtn.setAttribute("aria-label", isDark() ? "Switch to light theme" : "Switch to dark theme");
  }
  function applyTheme(next) {
    root.setAttribute("data-theme", next);
    try { localStorage.setItem("theme", next); } catch (e) {}
    paintThemeBtn();
  }

  /* Circle grows from the button until it covers the whole page. */
  function switchTheme(next, x, y) {
    if (switching) return;
    var radius = Math.hypot(Math.max(x, window.innerWidth - x), Math.max(y, window.innerHeight - y));
    var from = "circle(0px at " + x + "px " + y + "px)";
    var to = "circle(" + radius + "px at " + x + "px " + y + "px)";
    var options = { duration: 700, easing: "ease-in-out" };

    if (reduceMotion.matches) { applyTheme(next); return; }
    switching = true;

    if (document.startViewTransition) {
      /* Modern browsers: the NEW theme is revealed inside the growing circle. */
      root.classList.add("theme-switching");
      var vt = document.startViewTransition(function () { applyTheme(next); });
      vt.ready.then(function () {
        options.pseudoElement = "::view-transition-new(root)";
        root.animate({ clipPath: [from, to] }, options);
      }).catch(function () {});
      vt.finished.then(done, done);
    } else {
      /* Fallback: a circle in the new theme's background color expands, then the theme swaps. */
      var wipe = document.createElement("div");
      wipe.className = "theme-wipe";
      wipe.setAttribute("data-theme", next);
      document.body.appendChild(wipe);
      var anim = wipe.animate({ clipPath: [from, to] }, options);
      anim.onfinish = function () {
        applyTheme(next);
        wipe.remove();
        done();
      };
    }
    function done() { root.classList.remove("theme-switching"); switching = false; }
  }

  paintThemeBtn();
  if (themeBtn) {
    themeBtn.addEventListener("click", function () {
      var box = themeBtn.getBoundingClientRect();
      switchTheme(isDark() ? "light" : "dark", box.left + box.width / 2, box.top + box.height / 2);
    });
  }
  var mq = window.matchMedia("(prefers-color-scheme: dark)");
  if (mq.addEventListener) {
    mq.addEventListener("change", function (e) {
      var saved = null;
      try { saved = localStorage.getItem("theme"); } catch (err) {}
      if (!saved) { root.setAttribute("data-theme", e.matches ? "dark" : "light"); paintThemeBtn(); }
    });
  }

  /* ---- Ask before destructive admin actions (forms with data-confirm) ---- */
  document.addEventListener("submit", function (e) {
    var message = e.target.getAttribute && e.target.getAttribute("data-confirm");
    if (message && !window.confirm(message)) e.preventDefault();
  });

  /* ---- Mobile menu ---- */
  var menuBtn = document.getElementById("menu-btn");
  var menu = document.getElementById("nav-menu");
  function setMenu(open) {
    if (!menu || !menuBtn) return;
    menu.classList.toggle("open", open);
    menuBtn.setAttribute("aria-expanded", String(open));
    menuBtn.setAttribute("aria-label", open ? "Close menu" : "Open menu");
  }
  if (menuBtn && menu) {
    menuBtn.addEventListener("click", function () { setMenu(!menu.classList.contains("open")); });
    menu.addEventListener("click", function (e) { if (e.target.closest("a")) setMenu(false); });
    document.addEventListener("keydown", function (e) { if (e.key === "Escape") setMenu(false); });
  }

  /* ---- Project filters ---- */
  var filters = document.querySelectorAll(".filter");
  filters.forEach(function (btn) {
    btn.addEventListener("click", function () {
      var f = btn.getAttribute("data-filter");
      filters.forEach(function (b) {
        var on = b === btn;
        b.classList.toggle("active", on);
        b.setAttribute("aria-pressed", String(on));
      });
      document.querySelectorAll(".card[data-category]").forEach(function (card) {
        card.hidden = !(f === "all" || card.getAttribute("data-category") === f);
      });
    });
  });

  /* ---- Fade-in on scroll ---- */
  var items = document.querySelectorAll(".reveal");
  if ("IntersectionObserver" in window) {
    var io = new IntersectionObserver(function (entries) {
      entries.forEach(function (en) {
        if (en.isIntersecting) { en.target.classList.add("in"); io.unobserve(en.target); }
      });
    }, { threshold: 0.12 });
    items.forEach(function (el) { io.observe(el); });
  } else {
    items.forEach(function (el) { el.classList.add("in"); });
  }
})();
