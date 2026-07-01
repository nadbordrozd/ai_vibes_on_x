/* Renders all charts from window.VIBE with Plotly.js, and wires the hero->side-panel link. */
const V = window.VIBE;
const ACCENT = "#1565C0";
const FONT = { family: "-apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif", color: "#1a1a2e" };
const BASE_LAYOUT = { font: FONT, margin: { l: 56, r: 18, t: 12, b: 40 }, paper_bgcolor: "#fff",
  plot_bgcolor: "#fff", hovermode: "x unified", showlegend: true,
  legend: { orientation: "h", y: -0.18, font: { size: 11 } } };
const CONFIG = { displayModeBar: false, responsive: true };

// consistent topic palette (order matches data labels)
const TOPIC_COLORS = {
  "Capabilities & products": "#1f77b4", "Jobs & economy": "#ff7f0e", "Geopolitics & policy": "#2ca02c",
  "Skepticism & hype": "#d62728", "Existential / safety": "#9467bd", "Everyday tool use": "#8c564b",
  "Creativity & media": "#e377c2", "Research & science": "#7f7f7f", "Other": "#bcbd22" };
const SENT = { pos: ["Positive", "#2E7D32"], neu: ["Neutral", "#9E9E9E"], neg: ["Negative", "#C62828"] };

function vlineShapes(ymax) {
  return V.milestones.map(([_, d]) => ({ type: "line", x0: d, x1: d, y0: 0, y1: ymax,
    line: { color: "#bbb", width: 1, dash: "dot" } }));
}
function vlineAnnos(ymax) {
  return V.milestones.map(([lab, d]) => ({ x: d, y: ymax, text: lab, showarrow: false,
    font: { size: 10, color: "#999" }, xanchor: "right", yanchor: "top" }));
}

/* ---- 1. HERO volume (weekly), customdata = month for the side panel ---- */
function renderHero() {
  const x = V.volume_weekly.map(r => r.week), y = V.volume_weekly.map(r => r.share);
  const cd = V.volume_weekly.map(r => r.month);
  const ymax = Math.max(...y) * 1.08;
  const trace = { x, y, customdata: cd, type: "scatter", mode: "lines", fill: "tozeroy",
    line: { color: ACCENT, width: 1.6 }, fillcolor: "rgba(21,101,192,.12)",
    hovertemplate: "%{customdata}: <b>%{y:.2f}%</b> of tweets about AI<extra></extra>" };
  const layout = Object.assign({}, BASE_LAYOUT, { showlegend: false,
    yaxis: { title: "% of tweets about AI", ticksuffix: "%", rangemode: "tozero" },
    xaxis: { type: "date" }, shapes: vlineShapes(ymax), annotations: vlineAnnos(ymax) });
  Plotly.newPlot("hero", [trace], layout, CONFIG);
  const div = document.getElementById("hero");
  div.on("plotly_hover", e => updatePanel(e.points[0].customdata));
  updatePanel("2026-05"); // default
}

function bar(pct, color) { return `<span style="flex:0 0 ${pct}%;background:${color}"></span>`; }
function panelHTML(label, m) {
  if (!m) return `<h3>${label}</h3><p class="vlab">No data.</p>`;
  let html = `<h3>${label}</h3><div class="big">${m.share.toFixed(2)}%</div>
    <div class="vlab">of the commentators' tweets mention AI</div>`;
  if (m.sent) {
    html += `<div class="seg">${bar(m.sent.pos, SENT.pos[1])}${bar(m.sent.neu, SENT.neu[1])}${bar(m.sent.neg, SENT.neg[1])}</div>
      <div class="vlab">mood: ${m.sent.pos}% + / ${m.sent.neu}% &middot; / ${m.sent.neg}% &minus; &nbsp;·&nbsp; ${m.imm7}% "it's happening"</div>`;
  }
  if (m.topics) html += `<div class="vlab" style="margin-top:8px">top topics: ` +
    m.topics.map(t => `${t[0]} (${t[1]}%)`).join(" &middot; ") + `</div>`;
  if (m.sum_cohort) html += `<p class="summary"><span class="lab">what the pundits discussed</span>${m.sum_cohort}</p>`;
  if (m.sum_viral) html += `<p class="summary"><span class="lab">what went viral</span>${m.sum_viral}</p>`;
  if (!m.sum_cohort && !m.topics) html += `<p class="vlab" style="margin-top:10px">(limited sample this period &mdash; volume only)</p>`;
  return html;
}
function updatePanel(month) { document.getElementById("panel").innerHTML = panelHTML(month, V.months[month]); }
function updatePanelZoom(week) { document.getElementById("panelzoom").innerHTML = panelHTML("Week of " + week, V.weeks[week]); }

/* ---- 1b. zoomed weekly volume (2025+) ---- */
function renderHeroZoom() {
  const z = V.zoom, ymax = Math.max(...z.share) * 1.08;
  const ms = V.milestones.filter(([_, d]) => d >= "2025-01-01");
  const trace = { x: z.weeks, y: z.share, customdata: z.weeks, type: "scatter", mode: "lines",
    fill: "tozeroy", line: { color: ACCENT, width: 1.8 }, fillcolor: "rgba(21,101,192,.12)",
    hovertemplate: "week of %{x}: <b>%{y:.2f}%</b> about AI<extra></extra>" };
  const layout = Object.assign({}, BASE_LAYOUT, { showlegend: false,
    yaxis: { title: "% of tweets about AI", ticksuffix: "%", rangemode: "tozero" }, xaxis: { type: "date" },
    shapes: ms.map(([_, d]) => ({ type: "line", x0: d, x1: d, y0: 0, y1: ymax, line: { color: "#bbb", width: 1, dash: "dot" } })),
    annotations: ms.map(([lab, d]) => ({ x: d, y: ymax, text: lab, showarrow: false, font: { size: 10, color: "#999" }, xanchor: "right", yanchor: "top" })) });
  Plotly.newPlot("herozoom", [trace], layout, CONFIG);
  document.getElementById("herozoom").on("plotly_hover", e => updatePanelZoom(e.points[0].customdata));
  updatePanelZoom(z.weeks[z.weeks.length - 1]);
}

/* ---- global volume ---- */
function renderGlobal() {
  const x = V.global_volume.map(r => r.month), y = V.global_volume.map(r => r.ai / 1e6);
  const ymax = Math.max(...y) * 1.08;
  const trace = { x, y, type: "scatter", mode: "lines", fill: "tozeroy",
    line: { color: "#00796B", width: 2 }, fillcolor: "rgba(0,121,107,.12)",
    hovertemplate: "%{x}: %{y:.1f}M AI tweets<extra></extra>" };
  const layout = Object.assign({}, BASE_LAYOUT, { showlegend: false,
    yaxis: { title: "million AI tweets / month", rangemode: "tozero" }, xaxis: { type: "date" },
    shapes: vlineShapes(ymax), annotations: vlineAnnos(ymax) });
  Plotly.newPlot("global", [trace], layout, CONFIG);
}

/* ---- imminence: pundits vs gen-pop (% scoring >=7) ---- */
function renderImminence() {
  const q = V.imminence.quarters;
  const t1 = { x: q, y: V.imminence.pundits, name: "Pundits (13 commentators)", type: "scatter",
    mode: "lines+markers", connectgaps: false, line: { color: ACCENT, width: 2.5 }, marker: { size: 5 },
    hovertemplate: "pundits: %{y}% ≥imminence-7<extra></extra>" };
  const t2 = { x: q, y: V.imminence.genpop, name: "Gen pop (viral tweets)", type: "scatter",
    mode: "lines+markers", connectgaps: false, line: { color: "#E64A19", width: 2.5 }, marker: { size: 5 },
    hovertemplate: "gen pop: %{y}% ≥imminence-7<extra></extra>" };
  const layout = Object.assign({}, BASE_LAYOUT, { hovermode: "x unified",
    yaxis: { title: "% of AI tweets ‘it’s happening’ (≥7/10)", ticksuffix: "%", rangemode: "tozero" },
    xaxis: { type: "category" }, legend: { orientation: "h", y: -0.18 } });
  Plotly.newPlot("imminence", [t1, t2], layout, CONFIG);
}

renderHero(); renderHeroZoom(); renderGlobal(); renderImminence();
