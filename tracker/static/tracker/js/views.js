/* Renders server-calculated data and saves ticks. No statistics are computed here. */
"use strict";

(() => {
  const { $ } = App;
  const source = $("#payload");
  if (!source) return;
  let data = JSON.parse(source.textContent);
  const charts = {};

  const pct = (v) => (v === null || v === undefined ? "–" : `${v}%`);
  const el = (tag, className, text) => {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text; // textContent keeps user text inert
    return node;
  };
  const bar = (value, colour) => {
    const outer = el("div", "bar");
    const inner = el("span");
    inner.style.width = `${Math.min(value || 0, 100)}%`;
    if (colour) inner.style.background = colour;
    outer.append(inner);
    return outer;
  };
  /* ---------- KPI cards and today's checklist ---------- */
  function renderKpis() {
    const box = $("#kpis");
    if (!box) return;
    const m = data.month, t = m.totals, s = m.streaks;
    const items = [
      ["Scheduled so far", t.elapsed, `${t.scheduled} this month`, "calendar"],
      ["Completed", t.completed, "activity ticks", "check-check"],
      ["Missed", t.missed, `${t.pending} still open today`, "x"],
      ["Monthly completion", pct(t.percentage), m.grade, "percent"],
      ["Current streak", s.current_perfect, "perfect days in a row", "flame"],
      ["Longest streak", s.longest_perfect, "perfect days, all time", "trophy"],
      ["Perfect days", s.perfect_days, `${s.total_perfect_days} all time`, "star"],
      ["Best activity", m.best ? m.best.name : "–", m.best ? pct(m.best.percentage) : "", "trending-up"],
      ["Lowest activity", m.worst ? m.worst.name : "–", m.worst ? pct(m.worst.percentage) : "", "trending-down"],
      ["Remaining days", m.remaining_days, "after today", "hourglass"],
    ];
    const highlights = $("#highlights");
    const featured = highlights ? ["flame", "star", "percent", "hourglass"] : [];
    if (highlights) {
      highlights.replaceChildren(...featured.map(key => {
        const [label, value] = items.find(item => item[3] === key);
        const card = el("article", "card highlight");
        const icon = el("i");
        icon.dataset.lucide = key === "percent" ? "trending-up" : key;
        const text = el("div");
        text.append(el("strong", "", value), el("span", "", label));
        if (key === "hourglass") {
          const countdown = el("div", "countdown", value);
          countdown.style.setProperty("--remaining", 100 * value / m.days.length + "%");
          text.firstChild.remove();
          card.append(countdown, text);
        } else {
          card.append(icon, text);
        }
        return card;
      }));
    }
    box.replaceChildren(...items.filter(item => item[3] !== "star" && !featured.includes(item[3])).map(([label, value, note, icon]) => {
      const card = el("article", "card kpi");
      const symbol = el("i");
      symbol.dataset.lucide = icon;
      const strong = el("strong", typeof value === "string" && value.length > 8 ? "long" : "", value);
      strong.title = value;
      card.append(symbol, el("span", "label", label), strong, el("small", "", note));
      return card;
    }));
    lucide.createIcons();
  }

  function renderToday() {
    const list = $("#checklist");
    if (!list) return;
    const t = data.today;
    const m = data.month;
    const totals = m.totals;
    const full = totals.scheduled ? Math.round(100 * totals.completed / totals.scheduled) : null;
    const circles = document.querySelectorAll(".activity-rings circle[pathLength]");
    $("#ring-value").textContent = t.completed + "/" + t.scheduled;
    $("#phone-percent").textContent = Math.round(t.percentage || 0) + "%";
    $("#phone-total").textContent = t.completed + " of " + t.scheduled + " done";
    $("#phone-remaining").textContent = !t.scheduled ? "No habits planned" :
      t.remaining ? t.remaining + " left today" : "All done for today!";
    $("#ring-key").replaceChildren(...[t.percentage, totals.percentage, full].map((value, i) => {
      const circle = circles[i];
      circle.style.strokeDashoffset = 100 - (value || 0);
      circle.style.opacity = value ? 1 : 0;
      const key = el("span", "", ["Today", "Month so far", "Full month"][i] + " " + pct(value));
      key.style.setProperty("--dot", circle.getAttribute("stroke"));
      return key;
    }));
    $("#today-scheduled").textContent = t.scheduled;
    $("#today-completed").textContent = t.completed;
    $("#today-remaining").textContent = t.remaining;
    $("#celebrate").hidden = !(t.scheduled && !t.remaining);
    $("#daily-count").textContent = t.completed + " of " + t.scheduled + " done";
    const focused = list.contains(document.activeElement) ? document.activeElement.dataset.entry : null;
    list.replaceChildren(...t.items.map((item) => {
      const li = el("li", item.done ? "done" : "");
      const label = el("label");
      const box = el("input", "cell " + (item.done ? "done" : "open"));
      box.type = "checkbox";
      box.checked = item.done;
      box.dataset.entry = item.entry_id;
      box.dataset.date = t.date;
      const activity = data.month.activities.find(a => a.entry_id === item.entry_id);
      const detail = activity?.current_streak ? `${activity.current_streak}-day streak` : item.category;
      const dot = el("span", "activity-dot");
      dot.style.backgroundColor = item.colour;
      dot.setAttribute("aria-hidden", "true");
      const symbol = el("i");
      const icons = {Routine:"sunrise", Health:"heart-pulse", Study:"graduation-cap",
        Growth:"book-open", Focus:"target", Sleep:"moon", Fitness:"dumbbell"};
      symbol.dataset.lucide = Object.hasOwn(icons, item.category) ? icons[item.category] : "leaf";
      dot.append(symbol);
      label.append(box, dot, el("span", "title", item.name), el("small", "muted", detail));
      li.append(label);
      return li;
    }));
    lucide.createIcons();
    if (focused) list.querySelector(`[data-entry="${focused}"]`)?.focus({preventScroll:true});
    if (!t.items.length) list.append(el("li", "muted", "Nothing is scheduled for today."));
  }

  /* ---------- Monthly sheet ---------- */
  function renderSheet() {
    const foot = $("#sheet-foot");
    if (!foot) return;
    const m = data.month;
    m.activities.forEach((a) => {
      const row = document.querySelector(`tr[data-entry="${a.entry_id}"]`);
      if (!row) return;
      row.querySelector(".done-count").textContent = a.completed;
      row.querySelector(".progress-col .bar span").style.width = `${a.target_percentage}%`;
      row.querySelector(".progress-col small").textContent = pct(a.target_percentage);
    });
    const footRow = (title, values) => {
      const tr = el("tr");
      tr.append(el("th", "name", title), ...values.map((v) => el("td", "", v)));
      return tr;
    };
    const weekRow = (title, key) => {
      const tr = el("tr", "week-total");
      tr.append(el("th", "name", title), ...m.weeks.map((w) => {
        const td = el("td", `w${w.number}`, key === "percentage" ? pct(w.percentage) : w[key]);
        td.colSpan = w.end - w.start + 1;
        return td;
      }));
      return tr;
    };
    foot.replaceChildren(
      footRow("Completed", m.days.map((d) => (d.future ? "" : d.completed))),
      footRow("Incomplete", m.days.map((d) => (d.future ? "" : d.incomplete))),
      weekRow("Weekly completed", "completed"),
      weekRow("Weekly missed", "missed"),
      weekRow("% complete per week", "percentage"),
    );
    const donut = (title, value, colourClass, note) => {
      const card = el("article", `card donut ${colourClass}`);
      const ring = el("div", "ring small");
      ring.style.setProperty("--value", value || 0);
      ring.append(el("span", "", pct(value)));
      card.append(el("h3", "", title), ring, el("small", "muted", note));
      return card;
    };
    $("#week-donuts").replaceChildren(
      ...m.weeks.map((w) => donut(`Week ${w.number}`, w.percentage, `w${w.number}`, `${w.completed} of ${w.elapsed}`)),
      donut("Month", m.totals.percentage, "total", `${m.totals.completed} of ${m.totals.elapsed}`),
    );
  }

  /* ---------- Analytics panels ---------- */
  function renderHeatmap() {
    const box = $("#heatmap");
    if (!box) return;
    const cells = data.heatmap;
    const offset = (new Date(`${cells[0].date}T00:00:00`).getDay() + 6) % 7; // Monday first
    const blanks = Array.from({ length: offset }, () => el("span", "blank"));
    box.replaceChildren(...blanks, ...cells.map((c) => {
      const v = c.percentage;
      const level = v === null ? "none" : v === 0 ? "h0" : v < 40 ? "h1" : v < 70 ? "h2" : v < 100 ? "h3" : "h4";
      const node = el("span", level);
      node.title = v === null ? `${c.date}: no data` : `${c.date}: ${c.completed}/${c.scheduled} (${v}%)`;
      return node;
    }));
    box.parentElement.scrollLeft = box.parentElement.scrollWidth;
  }

  function renderWeekCards() {
    const box = $("#week-cards");
    if (!box) return;
    box.replaceChildren(...data.month.weeks.map((w) => {
      const card = el("div", `week-card w${w.number}`);
      const change = w.change === null ? "" : ` · ${w.change > 0 ? "▲" : w.change < 0 ? "▼" : "="} ${Math.abs(w.change)} pts`;
      card.append(el("h4", "", `Week ${w.number} (days ${w.start}–${w.end})`),
        el("strong", "", pct(w.percentage) + change), bar(w.percentage),
        el("p", "muted", `Scheduled ${w.scheduled} · Completed ${w.completed} · Missed ${w.missed}`),
        el("p", "muted", `Best: ${w.best ? w.best.name : "–"}`));
      return card;
    }));
  }

  /* ---------- Charts ---------- */
  const centreText = {
    id: "centreText",
    afterDraw(chart) {
      if (chart.config.type !== "doughnut") return;
      const { ctx, chartArea: a } = chart;
      ctx.save();
      ctx.font = "700 26px Inter, sans-serif";
      ctx.fillStyle = Chart.defaults.color;
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      ctx.fillText(pct(data.month.totals.percentage), (a.left + a.right) / 2, (a.top + a.bottom) / 2);
      ctx.restore();
    },
  };

  function draw(id, config) {
    const canvas = document.getElementById(id);
    if (!canvas) return;
    if (id !== "doughnut") {
      const values = config.data.datasets[0].data;
      canvas.setAttribute("aria-label", config.data.labels.map((label, i) => label + ": " + pct(values[i])).join(", "));
    }
    if (charts[id]) {
      charts[id].data = config.data;
      charts[id].update();
    } else {
      config.options = { responsive: true, maintainAspectRatio: false, ...config.options };
      if (matchMedia("(prefers-reduced-motion: reduce)").matches) config.options.animation = false;
      if (canvas.closest(".plot")) {
        const css = getComputedStyle(canvas);
        const color = css.getPropertyValue("--muted").trim();
        for (const axis of Object.values(config.options.scales)) {
          axis.ticks = { ...axis.ticks, color };
          axis.grid = { ...axis.grid, color: css.getPropertyValue("--border").trim() };
        }
      }
      canvas.setAttribute("role", "img");
      charts[id] = new Chart(canvas, config);
    }
  }

  function renderGauges(totals) {
    const panel = $("#gauges");
    if (!panel) return;
    const { percentage, completed, scheduled, missed, pending } = totals;
    const fraction = scheduled ? completed / scheduled : 0;
    $("#needle").style.transform = "rotate(" + ((percentage || 0) * 2.7 - 135) + "deg)";
    $("#needle").style.visibility = percentage == null ? "hidden" : "visible";
    $("#dial-fill").style.strokeDasharray = (percentage || 0) + " 100";
    $("#dial-value").textContent = pct(percentage);
    $("#water").style.transform = "translateY(" + (180 - 160 * fraction) + "px)";
    $("#water").style.opacity = fraction ? 1 : 0;
    $("#water-value").textContent = scheduled ? `${completed} / ${scheduled}` : "\u2013";
    $("#meter-counts").textContent = `${completed} completed   \u00b7   ${missed} missed   \u00b7   ${pending} open today`;
  }

  function renderLevels(box, rows, weekly) {
    rows.forEach((row, i) => {
      const value = row.percentage;
      const column = box.children[i] || el("div", "level");
      if (!column.children.length) {
        const tube = el("div", "tube");
        tube.append(el("div", "liquid"));
        column.append(el("strong"), tube, el("span"), el("small"));
        box.append(column);
      }
      const date = weekly ? null : new Date(row.date + "T12:00:00");
      column.children[0].textContent = value == null ? "\u2013" : Math.round(value) + "%";
      column.children[2].textContent = weekly ? "W" + row.number : date.toLocaleDateString("en", {weekday:"short"});
      column.children[3].textContent = weekly ? row.start + "\u2013" + row.end : "";
      const period = weekly ? data.month.label + ", days " + row.start + "\u2013" + row.end : row.date;
      column.title = period + ": " + row.completed + " of " + row.scheduled + " completed";
      column.style.setProperty("--accent", value == null ? "#a69f98" : value >= 80 ? "#76f1ad" : value >= 60 ? "#ffc05c" : "#c1a0ff");
      column.style.setProperty("--fill", (value || 0) + "%");
    });
    while (box.children.length > rows.length) box.lastChild.remove();
  }

  function renderCharts() {
    if (data.month) renderGauges(data.month.totals);
    if (!window.Chart) return;

    Chart.defaults.color = "#eee8df";
    Chart.defaults.borderColor = "#ffffff1c";
    Chart.defaults.font.family = "Inter, sans-serif";
    const amber = ({chart}) => {
      const area = chart.chartArea;
      if (!area) return "#ffb34d";
      const gradient = chart.ctx.createLinearGradient(0, area.top, 0, area.bottom);
      gradient.addColorStop(0, "#a9eb96");
      gradient.addColorStop(.5, "#ffcf77");
      gradient.addColorStop(1, "#f59339");
      return gradient;
    };
    const percentScale = () => ({ x: { grid: { display: false } }, y: { min: 0, max: 100, ticks: { callback: (v) => `${v}%` } } });
    const noLegend = { legend: { display: false } };

    const fade = rgb => ({chart}) => {
      const area = chart.chartArea;
      if (!area) return "transparent";
      const gradient = chart.ctx.createLinearGradient(0, area.top, 0, area.bottom);
      gradient.addColorStop(0, "rgba(" + rgb + ",.55)");
      gradient.addColorStop(1, "rgba(" + rgb + ",.03)");
      return gradient;
    };
    const recent = $("#recent");
    if (recent) {
      const end = data.heatmap.findIndex(day => day.date === data.today.date);
      const days = data.heatmap.slice(Math.max(0, end - 6), end + 1);
      recent.closest("section").hidden = days.length !== 7;
      renderLevels(recent, days, false);
    }
    if ($("#temperatures")) renderLevels($("#temperatures"), data.month.weeks, true);
    if (data.history) {
      draw("history", { type: "line", data: { labels: data.history.map((h) => h.label), datasets: [{
        label: "Completion %", data: data.history.map((h) => h.percentage), borderColor: "#a678f6", fill: true,
        backgroundColor: fade("157,100,253"), pointBackgroundColor: "#b08bff", cubicInterpolationMode:"monotone", pointRadius: 4, pointHoverRadius:7 }] },
        options: { scales: percentScale(), plugins: noLegend } });
    }
    const m = data.month;
    if (!m) return;
    draw("doughnut", { type: "doughnut", plugins: [centreText], data: {
      labels: ["Completed", "Missed", "Open today"],
      datasets: [{ data: [m.totals.completed, m.totals.missed, m.totals.pending],
        backgroundColor: ["#ff5919", "#f7aba7", "#f2c45e"], borderWidth: 0 }] },
      options: { cutout: "70%", plugins: { legend: { position: "bottom" } } } });
    draw("weekly", { type: "bar", data: { labels: m.weeks.map((w) => `Week ${w.number}`), datasets: [{
      label: "Completion %", data: m.weeks.map((w) => w.percentage),
      backgroundColor: amber, borderRadius: 10, borderSkipped: false, maxBarThickness: 44 }] },
      options: { scales: percentScale(), plugins: noLegend } });
    draw("daily", { type: "line", data: { labels: m.days.map((d) => d.day), datasets: [{
      label: "Completion %", data: m.days.map((d) => d.percentage), borderColor: "#ff9824", pointBackgroundColor: "#ff9824",
      backgroundColor: fade("255,151,39"), fill: true, cubicInterpolationMode:"monotone", pointRadius:2, pointHoverRadius:6 }] },
      options: { scales: percentScale(), plugins: noLegend, interaction: { intersect: false, mode: "index" } } });
    draw("radar", { type: "radar", data: {
      labels: m.activities.map((a) => (a.name.length > 18 ? `${a.name.slice(0, 17)}…` : a.name)),
      datasets: [{ label: "Completion %", data: m.activities.map((a) => a.percentage || 0),
        borderColor: "#aff2a2", backgroundColor: "#aff2a229", pointBackgroundColor: "#ffbf66" }] },
      options: { scales: { r: { min: 0, max: 100, ticks: { backdropColor: "transparent" },
        grid: { color: Chart.defaults.borderColor } } }, plugins: noLegend } });
  }

  function render() {
    renderKpis(); renderToday(); renderSheet();
    renderWeekCards(); renderCharts();
  }

  /* ---------- Saving ticks ---------- */
  function paint(box, state) {
    box.classList.remove("done", "missed", "open");
    box.classList.add(state);
    box.checked = state === "done";
  }

  // Requests run one at a time so an older reply can never overwrite a newer one.
  let queue = Promise.resolve();

  document.addEventListener("change", (event) => {
    const box = event.target;
    if (!box.matches("input.cell")) return;
    const completed = box.checked;
    const weekly = box.classList.contains("weekly-cell");
    queue = queue.then(async () => {
      try {
        if (weekly) {
          await App.post("/api/weekly-toggle/", { task_id: Number(box.dataset.task), week: Number(box.dataset.week), completed });
          paint(box, completed ? "done" : "open");
        } else {
          const result = await App.post("/api/toggle/", { entry_id: Number(box.dataset.entry), date: box.dataset.date, completed });
          paint(box, result.state);
          const viewed = data.month;
          // The reply describes the ticked entry's month. If another month is on
          // screen (today's list on the dashboard), reload to refresh it.
          if (result.data.month.year !== viewed.year || result.data.month.month !== viewed.month) {
            location.reload();
            return;
          }
          data = result.data;
          render();
        }
        App.toast("Saved");
      } catch (error) {
        box.checked = !completed;
        App.toast(error.message, "error");
      }
    });
  });

  document.addEventListener("themechange", () => {
    Object.keys(charts).forEach((key) => { charts[key].destroy(); delete charts[key]; });
    renderCharts();
  });

  render();
  renderHeatmap();

  // Bring today's column into view on narrow screens.
  document.querySelectorAll(".sheet-scroll").forEach((scroller) => {
    const todayHead = scroller.querySelector("th.is-today");
    if (!todayHead) return;
    // Scroll only if today is off screen, keeping earlier days in view where possible.
    const overflow = todayHead.offsetLeft + todayHead.offsetWidth * 2 - scroller.clientWidth;
    scroller.scrollLeft = Math.max(0, overflow);
  });
})();
