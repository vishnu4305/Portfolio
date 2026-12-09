// Mobile menu
const menuBtn = document.querySelector(".menu-btn");
const navRight = document.getElementById("nav-links");
if (menuBtn && navRight) {
  menuBtn.addEventListener("click", () => {
    const open = navRight.classList.toggle("open");
    menuBtn.setAttribute("aria-expanded", String(open));
  });
}

// Project filter
document.querySelectorAll(".filter[data-filter]").forEach((btn) => {
  btn.addEventListener("click", () => {
    const key = btn.dataset.filter;
    document.querySelectorAll(".filter[data-filter]").forEach((b) => b.classList.toggle("active", b === btn));
    document.querySelectorAll(".card[data-category]").forEach((card) => {
      card.hidden = key !== "all" && card.dataset.category !== key;
    });
  });
});
