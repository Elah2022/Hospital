(() => {
  function showToast() {
    const list = document.querySelector(".messagelist");
    if (!list) return;
    list.classList.add("toast");
    setTimeout(() => list.classList.add("fadeout"), 2500);
    setTimeout(() => list.remove(), 3000);
  }

  document.addEventListener("DOMContentLoaded", showToast);
})();
