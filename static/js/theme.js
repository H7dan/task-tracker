// Theme: the saved choice in localStorage "theme" ("light" or "dark"), or the system theme
// when nothing is saved. Django Admin shares the key and may write "auto" there: any value
// other than light or dark counts as nothing saved. Loaded in <head> without defer, so the
// theme is set before the first paint and the page never flashes in the wrong colors.
(function () {
  const root = document.documentElement;

  function savedTheme() {
    try {
      return localStorage.getItem("theme");
    } catch {
      return null; // storage can be blocked, for example in some private modes
    }
  }

  const systemTheme = matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
  const saved = savedTheme();
  root.dataset.theme = saved === "light" || saved === "dark" ? saved : systemTheme;

  document.addEventListener("DOMContentLoaded", function () {
    const button = document.querySelector(".theme-toggle");
    if (!button) return;
    button.addEventListener("click", function () {
      const next = root.dataset.theme === "dark" ? "light" : "dark";
      root.dataset.theme = next;
      try {
        localStorage.setItem("theme", next);
      } catch {
        // The switch still works for this page; it is just not remembered.
      }
    });
  });
})();
