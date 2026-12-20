"use strict";
// Loaded in <head> before the page paints, so a dark page never flashes white.
// Follows the system until the user picks a mode with the button.
(() => {
  const KEY = "theme";
  const system = matchMedia("(prefers-color-scheme: dark)");
  const saved = () => {
    try { return localStorage.getItem(KEY); } catch { return null; }
  };
  const apply = () => {
    const mode = saved();
    const dark = mode ? mode === "dark" : system.matches;
    document.documentElement.classList.toggle("dark", dark);
    const label = dark ? "تفعيل الوضع الفاتح" : "تفعيل الوضع الداكن";
    const button = document.getElementById("theme");
    button?.setAttribute("aria-label", label);
    button?.setAttribute("title", label);
  };

  apply();
  system.addEventListener("change", apply);
  addEventListener("storage", apply);  // keep other open tabs in step
  addEventListener("DOMContentLoaded", () => {
    apply();
    document.getElementById("theme").addEventListener("click", () => {
      const next = document.documentElement.classList.contains("dark") ? "light" : "dark";
      try { localStorage.setItem(KEY, next); } catch { /* the choice lasts for this page only */ }
      document.documentElement.classList.toggle("dark", next === "dark");
      if (saved()) apply();
    });
  });
})();
