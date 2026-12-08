// Undercurrent front end. Reads data/dashboard.json and data/briefs.json,
// asks two questions on each visit (pre-filled with last answers), and orders
// the page around the visitor's sectors and goal. Answers stay in localStorage.

const PREFS_KEY = "undercurrent.prefs.v1";

// Each goal changes which part of a brief is shown first.
const GOALS = {
  opportunities: { label: "Find growth opportunities", order: ["opportunities", "summary", "watch", "risks"] },
  risk: { label: "Monitor regulatory risk", order: ["risks", "watch", "summary", "opportunities"] },
  prep: { label: "Prepare for a client meeting or interview", order: ["summary", "watch", "opportunities", "risks"] },
  explore: { label: "Explore the data", order: ["summary", "opportunities", "risks", "watch"] },
};
const PART_TITLES = { summary: "Summary", opportunities: "Opportunities", risks: "Risks", watch: "What to watch" };

let DATA = null, BRIEFS = null, prefs = { sectors: [], goal: "explore" };
const charts = {};
const $ = (id) => document.getElementById(id);

// ---------- helpers ----------
function loadPrefs() {
  try { const raw = localStorage.getItem(PREFS_KEY); return raw ? JSON.parse(raw) : null; }
  catch { return null; }
}
function savePrefs(p) {
  try { localStorage.setItem(PREFS_KEY, JSON.stringify(p)); } catch { /* private mode: keep in memory */ }
}
function money(x) {
  if (x >= 1e9) return `$${(x / 1e9).toFixed(1)}B`;
  if (x >= 1e6) return `$${Math.round(x / 1e6)}M`;
  if (x >= 1e3) return `$${Math.round(x / 1e3)}K`;
  return `$${Math.round(x)}`;
}
function pct(g) {
  if (g === null || g === undefined) return "n/a";
  return `${g > 0 ? "+" : g < 0 ? "−" : ""}${Math.abs(g).toFixed(1)}%`;
}
function quarterName(label) { // "2026Q3" -> "Q3 2026"
  return label ? `Q${label.slice(5)} ${label.slice(0, 4)}` : "";
}
function el(tag, attrs = {}, ...kids) {
  const n = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === "class") n.className = v; else n.setAttribute(k, v);
  }
  for (const k of kids) if (k !== null && k !== undefined) n.append(k);
  return n;
}
function css(name) { return getComputedStyle(document.documentElement).getPropertyValue(name).trim(); }

// ---------- questionnaire ----------
function buildPrefsForm() {
  const box = $("sector-options");
  box.replaceChildren(...DATA.sectors.filter((s) => s.name !== "Other").map((s) =>
    el("label", {}, el("input", { type: "checkbox", name: "sector", value: s.name }), el("span", {}, s.name))));
  $("goal-options").replaceChildren(...Object.entries(GOALS).map(([key, g]) =>
    el("label", {}, el("input", { type: "radio", name: "goal", value: key }), el("span", {}, g.label))));
}
function openPrefs() {
  for (const i of document.querySelectorAll('input[name="sector"]')) i.checked = prefs.sectors.includes(i.value);
  for (const i of document.querySelectorAll('input[name="goal"]')) i.checked = i.value === prefs.goal;
  const d = $("prefs");
  if (typeof d.showModal === "function") d.showModal();
}
function bindPrefs() {
  $("prefs-form").addEventListener("submit", () => {
    prefs = {
      sectors: [...document.querySelectorAll('input[name="sector"]:checked')].map((i) => i.value),
      goal: (document.querySelector('input[name="goal"]:checked') || {}).value || "explore",
    };
    savePrefs(prefs);
    render();
  });
  $("prefs-skip").addEventListener("click", () => $("prefs").close());
  $("edit-prefs").addEventListener("click", openPrefs);
}

// ---------- page ----------
function focusSectors() {
  const chosen = DATA.sectors.filter((s) => prefs.sectors.includes(s.name));
  return chosen.length ? chosen : DATA.sectors.filter((s) => s.name !== "Other").slice(0, 5);
}

function renderLead() {
  const chosen = new Set(prefs.sectors);
  const min = DATA.min_base_for_growth || 0;
  let issues = DATA.sectors.filter((s) => chosen.has(s.name)).flatMap((s) => s.top_issues)
    .filter((r) => r.growth !== null && r.ttm_prior >= min);
  if (!issues.length) issues = DATA.rising_issues;
  issues = [...issues].sort((a, b) => b.growth - a.growth);
  const top = issues[0];
  const asOf = quarterName(DATA.as_of);

  $("lead-context").textContent = chosen.size
    ? `Your briefing for ${asOf}, focused on ${prefs.sectors.length === 1 ? prefs.sectors[0] : `${prefs.sectors.length} sectors`}.`
    : `Briefing for ${asOf}, across all sectors.`;
  if (!top) {
    $("lead-title").textContent = `Federal lobbying spend reached ${money(DATA.totals.ttm)} in the last 12 months.`;
    $("lead-sub").textContent = "Growth figures appear once two full years of quarters are loaded.";
    return;
  }
  const verb = top.growth >= 0 ? "rose" : "fell";
  $("lead-title").textContent = `Lobbying on ${top.name.toLowerCase()} ${verb} ${Math.abs(top.growth).toFixed(0)}% over the past year.`;
  $("lead-sub").textContent =
    `${money(top.ttm)} was reported on this issue area in the 12 months to ${asOf}, compared with ${money(top.ttm_prior)} the year before. ` +
    `It sits in ${top.sector}. Across all sectors, reported spend was ${money(DATA.totals.ttm)} (${pct(DATA.totals.growth)}).`;
}

function renderExhibit1() {
  const sectors = focusSectors();
  const palette = [css("--accent"), css("--rise"), css("--ink"), css("--fall"), "#3c8d7a", "#8b5fbf", "#c2417a"];
  const withGrowth = sectors.filter((s) => s.growth !== null).sort((a, b) => b.growth - a.growth);
  $("ex1-title").textContent = withGrowth.length
    ? `${withGrowth[0].name} grew fastest of the sectors shown, ${pct(withGrowth[0].growth)} year on year`
    : "Quarterly lobbying spend by sector";
  $("ex1-note").textContent = `Reported spend per quarter, ${quarterName(DATA.quarters[0])} to ${quarterName(DATA.as_of)}. ` +
    (prefs.sectors.length ? "Showing your sectors." : "Showing the five largest sectors.");

  charts.ex1?.destroy();
  charts.ex1 = new Chart($("ex1"), {
    type: "line",
    data: {
      labels: DATA.quarters.map(quarterName),
      datasets: sectors.map((s, i) => ({
        label: s.name, data: s.series, borderColor: palette[i % palette.length],
        backgroundColor: palette[i % palette.length], borderWidth: 2, pointRadius: 0, tension: 0.25,
      })),
    },
    options: chartBase({
      scales: {
        x: { ticks: { color: css("--ink-soft"), maxTicksLimit: 8 }, grid: { display: false } },
        y: { ticks: { color: css("--ink-soft"), callback: (v) => money(v) }, grid: { color: css("--rule") } },
      },
    }),
  });
}

function renderExhibit2() {
  const chosen = new Set(prefs.sectors);
  const rows = DATA.rising_issues.slice(0, 10);
  if (!rows.length) {
    $("ex2-title").textContent = "Growth rankings need two full years of data";
    $("ex2-note").textContent = "";
    charts.ex2?.destroy();
    return;
  }
  $("ex2-title").textContent = `${rows[0].name} leads this year’s increases at ${pct(rows[0].growth)}`;
  $("ex2-note").textContent = `Change in reported spend, last 12 months vs the prior 12. Issue areas under ${money(DATA.min_base_for_growth)} in prior-year spend are excluded.` +
    (chosen.size ? " Your sectors are highlighted." : "");
  charts.ex2?.destroy();
  charts.ex2 = new Chart($("ex2"), {
    type: "bar",
    data: {
      labels: rows.map((r) => r.name),
      datasets: [{
        data: rows.map((r) => r.growth),
        backgroundColor: rows.map((r) => (!chosen.size || chosen.has(r.sector)) ? css("--accent") : css("--rule")),
        borderRadius: 2,
      }],
    },
    options: chartBase({
      indexAxis: "y",
      plugins: { legend: { display: false }, tooltip: { callbacks: { label: (c) => `${pct(c.raw)} (${rows[c.dataIndex].sector})` } } },
      scales: {
        x: { ticks: { color: css("--ink-soft"), callback: (v) => `${v}%` }, grid: { color: css("--rule") } },
        y: { ticks: { color: css("--ink") }, grid: { display: false } },
      },
    }),
  });
}

function chartBase(extra) {
  return {
    responsive: true, maintainAspectRatio: false, animation: false,
    interaction: { mode: "index", intersect: false },
    plugins: {
      legend: { position: "bottom", labels: { color: css("--ink"), boxWidth: 12, boxHeight: 2 } },
      tooltip: { callbacks: { label: (c) => `${c.dataset.label}: ${money(c.raw)}` } },
      ...(extra.plugins || {}),
    },
    ...Object.fromEntries(Object.entries(extra).filter(([k]) => k !== "plugins")),
  };
}

function briefRow(sector) {
  const b = BRIEFS?.briefs?.[sector.name];
  const growthClass = sector.growth > 0 ? "up" : sector.growth < 0 ? "down" : "";
  const side = el("div", { class: "brief-side" },
    el("h3", {}, sector.name),
    el("p", { class: "metric" }, el("strong", {}, money(sector.ttm)), "spent, last 12 months"),
    el("p", { class: "metric" }, el("strong", { class: growthClass }, pct(sector.growth)), "vs prior 12 months"));

  const body = el("div", { class: "brief-body" });
  if (b) {
    body.append(el("p", { class: "brief-headline" }, b.headline));
    for (const part of GOALS[prefs.goal]?.order || GOALS.explore.order) {
      const v = b[part];
      if (!v || (Array.isArray(v) && !v.length)) continue;
      const content = Array.isArray(v) ? el("ul", {}, ...v.map((t) => el("li", {}, t))) : el("p", {}, v);
      body.append(el("div", { class: "brief-part" }, el("h4", {}, PART_TITLES[part]), content));
    }
  } else {
    body.append(el("p", { class: "brief-part" }, "No brief for this sector yet."));
  }
  const issues = sector.top_issues.slice(0, 3).map((r) => `${r.name} (${money(r.ttm)})`).join(", ");
  const clients = sector.top_clients.slice(0, 4).map((c) => c.name).join(", ");
  if (issues) body.append(el("p", { class: "clients" }, `Largest issue areas: ${issues}.`));
  if (clients) body.append(el("p", { class: "clients" }, `Largest reported clients: ${clients}.`));
  return el("article", { class: "brief" }, side, body);
}

function renderBriefs() {
  const chosen = new Set(prefs.sectors);
  const mine = DATA.sectors.filter((s) => chosen.has(s.name));
  const rest = DATA.sectors.filter((s) => !chosen.has(s.name) && s.ttm > 0);
  const goal = GOALS[prefs.goal] || GOALS.explore;
  $("briefs-note").textContent = (mine.length ? "Your sectors first. " : "") +
    `Each brief leads with ${PART_TITLES[goal.order[0]].toLowerCase()}, based on your goal: ${goal.label.toLowerCase()}.` +
    (BRIEFS?.model && !BRIEFS.sample ? ` Written by ${BRIEFS.model} from the figures on this page.` : "");
  $("briefs-list").replaceChildren(...(mine.length ? mine : rest).map(briefRow));
  $("other-list").replaceChildren(...(mine.length ? rest : []).map(briefRow));
  $("other-sectors").hidden = !mine.length;
}

function render() {
  renderLead();
  renderExhibit1();
  renderExhibit2();
  renderBriefs();
  $("footer-meta").textContent = `Data through ${quarterName(DATA.as_of)}. Last updated ${(DATA.generated || "").slice(0, 10)}.`;
}

async function init() {
  try {
    const d = await fetch("data/dashboard.json", { cache: "no-cache" });
    if (!d.ok) throw new Error(`dashboard.json: ${d.status}`);
    DATA = await d.json();
    const b = await fetch("data/briefs.json", { cache: "no-cache" }).catch(() => null);
    BRIEFS = b && b.ok ? await b.json() : null;
  } catch (e) {
    $("lead-title").textContent = "The data file couldn’t be loaded.";
    $("lead-sub").textContent = "Check that docs/data/dashboard.json exists, then reload. If you opened index.html straight from your computer, use the GitHub Pages link instead.";
    console.error(e);
    return;
  }
  $("sample-banner").hidden = !(DATA.sample || BRIEFS?.sample);
  prefs = loadPrefs() || prefs;
  if (!GOALS[prefs.goal]) prefs.goal = "explore";
  prefs.sectors = (prefs.sectors || []).filter((n) => DATA.sectors.some((s) => s.name === n));
  buildPrefsForm();
  bindPrefs();
  render();
  openPrefs(); // asked on every visit, pre-filled with the last answers
}

if (window.Chart) init();
else window.addEventListener("load", () => window.Chart ? init() : ($("lead-title").textContent = "The chart library didn’t load. Reload the page."));
