/* Site-wide Light/Dark theme controller backed by localStorage (atlas_theme). */
(function () {
  const KEY = "atlas_theme";
  const root = document.documentElement;

  function readSaved() {
    try {
      return localStorage.getItem(KEY) === "dark" ? "dark" : "light";
    } catch (_) {
      return "light";
    }
  }

  function syncButtons(mode) {
    const dark = mode === "dark";
    document.querySelectorAll("[data-theme-toggle]").forEach(btn => {
      btn.setAttribute("aria-pressed", String(dark));
      btn.textContent = dark ? "☀ Light" : "☾ Dark";
      btn.setAttribute("aria-label", dark ? "Switch site to light mode" : "Switch site to dark mode");
    });
  }

  function apply(mode, persist) {
    if (mode === "dark") {
      root.setAttribute("data-theme", "dark");
      root.setAttribute("data-studio", "dark");
    } else {
      root.removeAttribute("data-theme");
      root.removeAttribute("data-studio");
    }
    if (persist) {
      try { localStorage.setItem(KEY, mode); } catch (_) {}
    }
    syncButtons(mode);
  }

  apply(readSaved(), false);

  window.AtlasTheme = {
    get: () => (root.getAttribute("data-theme") === "dark" ? "dark" : "light"),
    toggle: () => apply(root.getAttribute("data-theme") === "dark" ? "light" : "dark", true),
    sync: () => syncButtons(root.getAttribute("data-theme") === "dark" ? "dark" : "light"),
  };

  document.addEventListener("click", e => {
    if (e.target.closest?.("[data-theme-toggle]")) window.AtlasTheme.toggle();
  });
  document.addEventListener("DOMContentLoaded", () => window.AtlasTheme.sync());
})();
