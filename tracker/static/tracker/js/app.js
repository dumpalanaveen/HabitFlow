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

  // The sample tracker never submits anything to the activity API.
  const demo = $("#demo");
  if (demo) {
    const updateDemo = () => {
      const score = Math.round(100 * demo.querySelectorAll(":checked").length / demo.querySelectorAll("input").length);
      demo.querySelector(".ring").style.setProperty("--value", score);
      demo.querySelector(".ring span").textContent = score + "%";
    };
    $("#try-demo").onclick = () => demo.showModal();
    demo.addEventListener("change", updateDemo);
    updateDemo();
  }

  document.querySelectorAll('.auth input[type="password"]').forEach(input => {
    const wrap = document.createElement("div");
    wrap.className = "password-wrap";
    const toggle = document.createElement("button");
    toggle.type = "button";
    toggle.setAttribute("aria-label", "Show password");
    toggle.setAttribute("aria-controls", input.id);
    toggle.setAttribute("aria-pressed", "false");
    toggle.innerHTML = '<i data-lucide="eye"></i>';
    toggle.onclick = () => {
      const reveal = input.type === "password";
      input.type = reveal ? "text" : "password";
      toggle.setAttribute("aria-pressed", String(reveal));
      toggle.innerHTML = reveal ? '<i data-lucide="eye-off"></i>' : '<i data-lucide="eye"></i>';
      lucide.createIcons();
    };
    input.before(wrap);
    wrap.append(input, toggle);
  });

  const editor = $(".activity-form");
  if (editor) {
    const fields = editor.elements;
    const start = fields.namedItem("start_date");
    const first = new Date(start.min + "T12:00:00");
    const calendar = $("#preview-month");
    const heading = document.createElement("strong");
    heading.textContent = first.toLocaleDateString("en", {month:"long", year:"numeric"});
    calendar.append(heading);
    for (const weekday of ["Mo","Tu","We","Th","Fr","Sa","Su"]) {
      const label = document.createElement("small");
      label.textContent = weekday;
      calendar.append(label);
    }
    const cells = [];
    for (let day = 1; day <= Number(start.max.slice(-2)); day++) {
      const cell = document.createElement("span");
      cell.textContent = day;
      if (day === 1) cell.style.gridColumnStart = (first.getDay() + 6) % 7 + 1;
      calendar.append(cell);
      cells.push(cell);
    }
    const updatePreview = () => {
      $("#preview-name").textContent = fields.namedItem("name").value.trim() || "Your activity";
      $("#preview-text").textContent = fields.namedItem("description").value;
      const target = fields.namedItem("target_days").value;
      $("#preview-goal").textContent = target ? "Monthly target: " + target + (target === "1" ? " day" : " days") : "";
      const selected = start.validity.valid ? Number(start.value.slice(-2)) : 0;
      cells.forEach((cell, index) => {
        cell.classList.toggle("start", index + 1 === selected);
        cell.classList.toggle("before", index + 1 < selected);
      });
      heading.style.borderBottom = "3px solid " + fields.namedItem("colour").value;
    };
    editor.addEventListener("input", updatePreview);
    updatePreview();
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
