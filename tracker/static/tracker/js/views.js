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
  const table = (headers, rows) => {
    const wrap = el("div", "table-scroll");
    const node = el("table", "data");
    const head = node.createTHead().insertRow();
    headers.forEach((h) => head.append(el("th", "", h)));
    const body = node.createTBody();
    rows.forEach((row) => {
      const tr = body.insertRow();
      row.forEach((value) => tr.insertCell().append(String(value)));
    });
    wrap.append(node);
    return wrap;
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
    box.replaceChildren(...items.map(([label, value, note, icon]) => {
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
    $("#ring").style.setProperty("--value", t.percentage || 0);
    $("#ring-value").textContent = pct(t.percentage || 0);
    $("#today-scheduled").textContent = t.scheduled;
    $("#today-completed").textContent = t.completed;
    $("#today-remaining").textContent = t.remaining;
    $("#celebrate").hidden = !(t.scheduled && !t.remaining);
    list.replaceChildren(...t.items.map((item) => {
      const li = el("li", item.done ? "done" : "");
      const label = el("label");
      const box = el("input", "cell " + (item.done ? "done" : "open"));
      box.type = "checkbox";
      box.checked = item.done;
      box.dataset.entry = item.entry_id;
      box.dataset.date = t.date;
      const dot = el("span", "dot");
      dot.style.background = item.colour;
      label.append(box, dot, el("span", "title", item.name), el("small", "muted", item.category));
      li.append(label);
      return li;
    }));
    if (!t.items.length) list.append(el("li", "muted", "Nothing is scheduled for today."));
  }

  function renderProgress() {
    const box = $("#progress");
    if (!box) return;
    box.replaceChildren(...data.month.activities.map((a) => {
      const row = el("div", "progress-row");
      const head = el("div");
      head.append(el("span", "", a.name), el("strong", "", pct(a.percentage)));
      row.append(head, bar(a.percentage, a.colour),
        el("small", "muted", `Target: ${a.completed} of ${a.target} days (${pct(a.target_percentage)})`),
        bar(a.target_percentage, "#9879a0"));
      return row;
    }));
    if (!data.month.activities.length) box.append(el("p", "muted", "No activities this month."));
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

  function renderStreaks() {
    const box = $("#streaks");
    if (!box) return;
    const s = data.month.streaks;
    const name = (x) => (x ? `${x.name} (${x.percentage}%)` : "–");
    box.replaceChildren(
      el("p", "", `Perfect-day streak: ${s.current_perfect} current, ${s.longest_perfect} longest. Total perfect days: ${s.total_perfect_days}.`),
      el("p", "", `Most consistent: ${name(s.most_consistent)}. Least consistent: ${name(s.least_consistent)}.`),
      table(["Activity", "Current streak", "Longest streak"],
        data.month.activities.map((a) => [a.name, a.current_streak, a.longest_streak])),
    );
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
    if (charts[id]) {
      charts[id].data = config.data;
      charts[id].update();
    } else {
      config.options = { responsive: true, maintainAspectRatio: false, ...config.options };
      charts[id] = new Chart(canvas, config);
    }
  }

  function renderCharts() {
    if (!window.Chart) return;
    const style = getComputedStyle(document.documentElement);
    Chart.defaults.color = style.getPropertyValue("--text").trim();
    Chart.defaults.borderColor = style.getPropertyValue("--border").trim();
    Chart.defaults.font.family = "Inter, sans-serif";
    const percentScale = { y: { min: 0, max: 100, ticks: { callback: (v) => `${v}%` } } };
    const noLegend = { legend: { display: false } };

    if (data.history) {
      draw("history", { type: "line", data: { labels: data.history.map((h) => h.label), datasets: [{
        label: "Completion %", data: data.history.map((h) => h.percentage), borderColor: "#9879a0",
        backgroundColor: "#9879a0", tension: 0.25, pointRadius: 4 }] },
        options: { scales: percentScale, plugins: noLegend } });
    }
    const m = data.month;
    if (!m) return;
    draw("doughnut", { type: "doughnut", plugins: [centreText], data: {
      labels: ["Completed", "Missed", "Open today"],
      datasets: [{ data: [m.totals.completed, m.totals.missed, m.totals.pending],
        backgroundColor: ["#759461", "#c4775f", "#e49e42"], borderWidth: 0 }] },
      options: { cutout: "70%", plugins: { legend: { position: "bottom" } } } });
    draw("weekly", { type: "bar", data: { labels: m.weeks.map((w) => `Week ${w.number}`), datasets: [{
      label: "Completion %", data: m.weeks.map((w) => w.percentage),
      backgroundColor: ["#e49e42", "#53819c", "#c4775f", "#759461", "#9879a0"], borderRadius: 6 }] },
      options: { scales: percentScale, plugins: noLegend } });
    draw("daily", { type: "line", data: { labels: m.days.map((d) => d.day), datasets: [{
      label: "Completion %", data: m.days.map((d) => d.percentage), borderColor: "#759461",
      backgroundColor: "rgba(117,148,97,.15)", fill: true, tension: 0.25 }] },
      options: { scales: percentScale, plugins: noLegend, interaction: { intersect: false, mode: "index" } } });
    draw("radar", { type: "radar", data: {
      labels: m.activities.map((a) => (a.name.length > 18 ? `${a.name.slice(0, 17)}…` : a.name)),
      datasets: [{ label: "Completion %", data: m.activities.map((a) => a.percentage || 0),
        borderColor: "#53819c", backgroundColor: "rgba(59,130,246,.2)" }] },
      options: { scales: { r: { min: 0, max: 100, ticks: { backdropColor: "transparent" },
        grid: { color: Chart.defaults.borderColor } } }, plugins: noLegend } });
  }

  function render() {
    renderKpis(); renderToday(); renderProgress(); renderSheet();
    renderWeekCards(); renderStreaks(); renderCharts();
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
