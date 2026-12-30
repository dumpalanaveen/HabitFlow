/* Shared behaviour: icons, sidebar, theme, toasts, confirm dialog and fetch helper. */
"use strict";

const App = (() => {
  const $ = (selector) => document.querySelector(selector);
  const token = () => $("input[name=csrfmiddlewaretoken]").value;
  let pending = 0;

  function toast(text, type = "success") {
    const node = document.createElement("div");
    node.className = `toast ${type}`;
    node.textContent = text;
    $("#toasts").append(node);
    setTimeout(() => node.remove(), 4000);
  }

  async function post(url, body) {
    pending += 1;
    $("#loader").hidden = false;
    try {
      const response = await fetch(url, {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-CSRFToken": token() },
        body: JSON.stringify(body),
      });
      const result = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(result.error || "Could not save. Reload the page and try again.");
      return result;
    } finally {
      pending -= 1;
      $("#loader").hidden = pending === 0;
    }
  }

  function isDark() {
    const theme = document.documentElement.dataset.theme;
    return theme === "dark" || (theme === "system" && matchMedia("(prefers-color-scheme: dark)").matches);
  }

  lucide.createIcons();
  document.querySelectorAll(".toast").forEach((node) => setTimeout(() => node.remove(), 4000));
  document.querySelectorAll(".month-nav select").forEach((s) => s.addEventListener("change", () => s.form.submit()));

  const menu = $("#menu");
  if (menu) {
    function toggleMenu(open) {
      document.body.classList.toggle("drawer", open);
      menu.setAttribute("aria-expanded", String(open));
      $("#scrim").hidden = !open;
    }
    menu.onclick = () => toggleMenu($("#scrim").hidden);
    $("#scrim").onclick = () => toggleMenu(false);
    matchMedia("(max-width: 1050px)").onchange = () => toggleMenu(false);
    document.addEventListener("keydown", event => {
      if (event.key === "Escape" && !$("#scrim").hidden) {
        toggleMenu(false);
        menu.focus();
      }
    });
  }

  $("#theme")?.addEventListener("click", async () => {
    const theme = isDark() ? "light" : "dark";
    document.documentElement.dataset.theme = theme;
    document.dispatchEvent(new Event("themechange"));
    try { await post("/api/theme/", { theme }); } catch (error) { toast(error.message, "error"); }
  });

  // Destructive forms ask first.
  document.querySelectorAll("form[data-confirm]").forEach((form) => {
    form.addEventListener("submit", (event) => {
      event.preventDefault();
      const dialog = $("#confirm");
      $("#confirm-text").textContent = form.dataset.confirm;
      dialog.returnValue = "";
      dialog.showModal();
      dialog.addEventListener("close", () => { if (dialog.returnValue === "yes") form.submit(); }, { once: true });
    });
  });

  const page = $("main[data-midnight]");
  if (page) {
    const midnight = Number(page.dataset.midnight);
    let timer;
    function checkDay() {
      clearTimeout(timer);
      const remaining = midnight - Date.now();
      if (remaining > 0 || pending) {
        timer = setTimeout(checkDay, remaining > 0 ? remaining + 250 : 1000);
        return;
      }
      // Leave unsaved notes, weekly tasks and activity edits intact.
      const dirty = Array.from(page.querySelectorAll("form[method=post]")).some(form =>
        Array.from(form.elements).some(field => {
          if (field.type === "hidden" || field.type === "submit") return false;
          if (field.options) return Array.from(field.options).some(o => o.selected !== o.defaultSelected);
          if (["checkbox", "radio"].includes(field.type)) return field.checked !== field.defaultChecked;
          return field.defaultValue !== undefined && field.value !== field.defaultValue;
        })
      );
      if (dirty) {
        timer = setTimeout(checkDay, 10000);
        return;
      }
      const url = new URL(location.href);
      if (page.dataset.followCurrent === "yes") {
        url.searchParams.delete("year");
        url.searchParams.delete("month");
      }
      if (url.href === location.href) location.reload();
      else location.replace(url.href);
    }
    checkDay();
    window.addEventListener("pageshow", checkDay);
    document.addEventListener("visibilitychange", () => {
      if (!document.hidden) checkDay();
    });
  }

  return { $, post, toast, isDark };
})();
