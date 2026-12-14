/* Valeron Treasury Control Tower: presentation only. All data and decisions go through the Control API
   with the signed-in user's Entra token (ADR 0007). Nothing of record is stored in the browser.
   The CSP forbids inline styles, so bar widths are applied through the CSSOM (data-w) and charts are SVG with classes. */
"use strict";

let config;
let pca;
let account;
let me = { roles: [] };
let entityDirectory = {};

const $ = (sel) => document.querySelector(sel);
const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const num = (v, d = 0) => (v === null || v === undefined || v === "" || Number.isNaN(Number(v)) ? "" : Number(v).toLocaleString("en-GB", { maximumFractionDigits: d, minimumFractionDigits: d }));
const pct = (v, d = 1) => (v === null || v === undefined || v === "" ? "" : `${(Number(v) * 100).toFixed(d)}%`);
const sum = (rows, k) => rows.reduce((a, r) => a + (Number(typeof k === "function" ? k(r) : r[k]) || 0), 0);
const groupBy = (rows, k) => rows.reduce((m, r) => { const g = typeof k === "function" ? k(r) : r[k]; (m[g] = m[g] || []).push(r); return m; }, {});
const day = (v) => String(v ?? "").slice(0, 10);
const daysBetween = (a, b) => Math.round((new Date(b) - new Date(a)) / 864e5);
const is = (v, re) => re.test(String(v ?? ""));
const ofList = (v) => (Array.isArray(v) ? v : typeof v === "string" && v.startsWith("[") ? JSON.parse(v) : v ? [v] : []);
const PLAIN_RULES = {
  "RC-SCHEMA-01": "The proposal is complete, correctly structured and clearly labelled as AI-generated.",
  "RC-TP-01": "The interest rate between group companies is what an outside bank would charge, within a narrow band. This keeps tax authorities satisfied.",
  "RC-TP-02": "The loan is flagged if it pushes a Swedish company's interest cost close to the amount it can deduct for tax.",
  "RC-MIF-02": "Every step (request, approval, execution) is time-stamped accurately, so there is a reliable audit trail.",
  "RC-GDPR-01": "No names, emails or bank account numbers appear in what the AI produces.",
  "RC-AI-02": "The AI must never score, rank or make decisions about individual people.",
};

function sek(v, signed = false) {
  const n = Number(v) || 0;
  const a = Math.abs(n);
  const s = n < 0 ? "−" : signed && n > 0 ? "+" : "";
  if (a >= 1e9) return `${s}SEK ${(a / 1e9).toFixed(2)} bn`;
  if (a >= 1e6) return `${s}SEK ${(a / 1e6).toFixed(1)} m`;
  if (a >= 1e3) return `${s}SEK ${(a / 1e3).toFixed(0)} k`;
  return `${s}SEK ${a.toFixed(0)}`;
}
const short = (v) => sek(v).replace("SEK ", "");

const BAD = /shortfall|breach|overdue|under-hedged|over-hedged|over limit|rejected|blocked|expired|lapsed|fail|renew now|break\b|reconciliationbreak/i;
const WARN = /watch|warning|pending|routed|stale|reduced|above|renew|review|open|disput|escalat|partial|awaiting|executing|submitting/i;
const GOOD = /healthy|compliant|within|submitted|approved|cleared|passed|pass\b|high|ok\b|accepted|no action|validated|executed|matched/i;
// Every status a proposal can reach after a treasurer approved it (the execution lane moves it on from Approved).
const APPROVED_PATH = /^(Approved|Validated|ExecutionBlocked|Executing|Executed|PartiallyExecuted|ReconciliationBreak)$/;
const approvedish = (p) => APPROVED_PATH.test(p.status);
const tone = (v) => (BAD.test(String(v ?? "")) ? "bad" : WARN.test(String(v ?? "")) ? "warn" : GOOD.test(String(v ?? "")) ? "ok" : "");
const badge = (v, cls) => `<span class="badge ${cls ?? tone(v)}">${esc(v)}</span>`;
const emirValidationState = (r) => is(r.validation_status, /^passed$/i) ? "Validated" :
  Number(r.days_since_execution) >= 1 ? "Unvalidated (1+ days)" : "Pending validation";

function emirReportDetail(r) {
  const fields = [
    ["Trade", r.trade_id], ["UTI", r.uti], ["Contract", r.contract_type], ["Asset class", r.asset_class],
    ["Notional amount", num(r.notional_amount, 2)], ["Notional currency", r.notional_currency],
    ["Valuation (SEK)", num(r.valuation_amount_sek, 2)],
    ["Execution time (UTC)", String(r.execution_timestamp_utc ?? "").slice(0, 19).replace("T", " ")],
    ["Action", r.action_type], ["Event", r.event_type], ["Report status", r.report_status],
    ["Validation result", r.validation_status], ["Validation state", emirValidationState(r)],
    ["Data as of", day(r.as_of_date)],
  ];
  return `<h4 id="emir-report-heading">EMIR report ${esc(r.report_id)}</h4><dl class="kv">${
    fields.map(([label, value]) => `<dt>${label}</dt><dd class="wrap">${esc(value || "Not recorded")}</dd>`).join("")
  }</dl><p class="muted">Repository submission and acceptance are not tracked in this PoV.</p>`;
}
const pill = badge;
const aiTag = (text = "AI") => `<span class="ai">${esc(text)}</span>`;

function table(rows, columns, opts = {}) {
  if (!rows || !rows.length) return `<p class="muted">${esc(opts.empty || "No rows.")}</p>`;
  const head = columns.map((c) => `<th class="${c.num ? "num" : ""}">${esc(c.label ?? c.key)}</th>`).join("");
  const body = rows.map((r, i) => {
    const cells = columns.map((c) => `<td class="${[c.num ? "num" : "", c.cls || ""].join(" ").trim()}">${c.fmt ? c.fmt(r[c.key], r) : esc(r[c.key])}</td>`).join("");
    return `<tr${opts.onClick ? ` class="click" data-i="${i}"` : ""}>${cells}</tr>`;
  }).join("");
  return `<div class="${opts.noScroll ? "" : "scroll"}"><table><thead><tr>${head}</tr></thead><tbody>${body}</tbody></table></div>`;
}

function bindRows(container, rows, handler) {
  container.querySelectorAll("tr.click").forEach((tr) => tr.addEventListener("click", () => {
    container.querySelectorAll("tr.selected").forEach((t) => t.classList.remove("selected"));
    tr.classList.add("selected");
    handler(rows[Number(tr.dataset.i)]);
  }));
}

const kpi = (label, value, delta = "", cls = "") => `<div class="card kpi"><div class="lbl">${esc(label)}</div><div class="val" title="${esc(value)}">${esc(value)}</div><div class="delta ${cls}">${delta}</div></div>`;
const card = (title, body, extra = "", cls = "") => `<div class="card ${cls}"><h3><span>${title}</span>${extra}</h3>${body}</div>`;
const topbar = (title, sub, meta = "") => `<div class="topbar"><div><h1>${title}</h1>${sub ? `<div class="muted">${sub}</div>` : ""}</div><div class="meta">${meta}</div></div>`;
const asOf = (wm) => (wm ? `<span class="pill">Data as of ${esc(day(wm.as_of_date))}</span>` : "");
const bar = (fraction, cls = "") => `<div class="bar ${cls}"><span data-w="${Math.min(100, Math.max(0, (Number(fraction) || 0) * 100)).toFixed(1)}"></span></div>`;
const sev = (level) => `<span class="sev ${level}" title="${level === "high" ? "High" : level === "med" ? "Medium" : "Low"}"></span>`;
const legend = (items) => `<ul class="legend">${items.map((i) => `<li><span class="sw ${i.cls}"></span>${esc(i.label)}</li>`).join("")}</ul>`;

function applyWidths(root = document) {
  root.querySelectorAll("[data-w]").forEach((el) => { el.style.width = `${el.dataset.w}%`; el.removeAttribute("data-w"); });
}

// ---------- charts (inline SVG; CSP-safe) ----------

const W = 760;
function lineChart({ series, hlines = [], xTicks = [], height = 260, yFmt = short, caption = "" }) {
  const pad = { l: 64, r: 16, t: 14, b: 28 };
  const pts = series.flatMap((s) => s.points);
  if (!pts.length) return `<p class="muted">No data.</p>`;
  const xs = pts.map((p) => p[0]);
  const ys = pts.map((p) => p[1]).concat(hlines.map((h) => h.y));
  let lo = Math.min(...ys);
  let hi = Math.max(...ys);
  const span = hi - lo || Math.abs(hi) || 1;
  lo = lo >= 0 && lo - span * 0.1 < 0 ? 0 : lo - span * 0.1;
  hi += span * 0.08;
  const x0 = Math.min(...xs);
  const x1 = Math.max(...xs) === x0 ? x0 + 1 : Math.max(...xs);
  const X = (x) => pad.l + ((x - x0) / (x1 - x0)) * (W - pad.l - pad.r);
  const Y = (y) => pad.t + (1 - (y - lo) / (hi - lo)) * (height - pad.t - pad.b);
  const grid = [0, 1, 2, 3, 4].map((i) => {
    const v = lo + ((hi - lo) * i) / 4;
    return `<line class="grid-line" x1="${pad.l}" x2="${W - pad.r}" y1="${Y(v)}" y2="${Y(v)}"/><text class="axis" x="${pad.l - 6}" y="${Y(v) + 4}" text-anchor="end">${esc(yFmt(v))}</text>`;
  }).join("");
  const ticks = xTicks.map((t, i) => {
    const anchor = i === 0 ? "start" : i === xTicks.length - 1 ? "end" : "middle";
    const label = `<text class="axis" x="${X(t.x)}" y="${height - 8}" text-anchor="${anchor}">${esc(t.label)}</text>`;
    if (t.y == null) return label;
    return `<line class="guide" x1="${X(t.x)}" x2="${X(t.x)}" y1="${Y(t.y)}" y2="${height - pad.b}"/>`
      + `<line class="guide" x1="${pad.l}" x2="${X(t.x)}" y1="${Y(t.y)}" y2="${Y(t.y)}"/>`
      + `<circle class="guide-dot" cx="${X(t.x)}" cy="${Y(t.y)}" r="3"/>${label}`;
  }).join("");
  const paths = series.map((s) => {
    if (!s.points.length) return "";
    const d = s.points.map((p, i) => `${i ? "L" : "M"}${X(p[0]).toFixed(1)},${Y(p[1]).toFixed(1)}`).join("");
    const area = s.area ? `<path class="area ${s.cls}" d="${d}L${X(s.points.at(-1)[0]).toFixed(1)},${Y(lo)}L${X(s.points[0][0]).toFixed(1)},${Y(lo)}Z"/>` : "";
    const dot = s.dot ? `<circle class="${s.cls}" cx="${X(s.points.at(-1)[0])}" cy="${Y(s.points.at(-1)[1])}" r="4"/>` : "";
    return `${area}<path class="line ${s.cls}${s.dashed ? " dashed" : ""}" d="${d}"/>${dot}`;
  }).join("");
  const hl = hlines.map((h) => `<line class="hline ${h.cls}" x1="${pad.l}" x2="${W - pad.r}" y1="${Y(h.y)}" y2="${Y(h.y)}"/><text class="axis" x="${W - pad.r - 4}" y="${Y(h.y) - 5}" text-anchor="end">${esc(h.label)}</text>`).join("");
  return `<div class="chart"><svg viewBox="0 0 ${W} ${height}" role="img">${grid}${paths}${hl}${ticks}</svg>${caption ? `<div class="cap">${caption}</div>` : ""}</div>`;
}

function hbarChart(items, { fmt = short, caption = "" } = {}) {
  if (!items.length) return `<p class="muted">No data.</p>`;
  const rowH = 24;
  const lo = Math.min(0, ...items.map((i) => i.value));
  const pad = { l: lo < 0 ? 280 : 210, r: 70, t: 6 };
  const height = pad.t * 2 + items.length * rowH;
  const hi = Math.max(0, ...items.map((i) => i.value)) || 1;
  const X = (v) => pad.l + ((v - lo) / (hi - lo || 1)) * (W - pad.l - pad.r);
  const rows = items.map((it, i) => {
    const y = pad.t + i * rowH;
    const a = X(Math.min(0, it.value));
    const w = Math.max(1, Math.abs(X(it.value) - X(0)));
    return `<text class="axis" x="${pad.l - (lo < 0 ? 78 : 8)}" y="${y + 16}" text-anchor="end">${esc(it.label)}</text>
      <rect class="hbar ${it.cls || (it.value < 0 ? "neg" : "pos")}" x="${a}" y="${y + 5}" width="${w}" height="${rowH - 9}" rx="3"/>
      <text class="axis" x="${it.value < 0 ? a - 4 : a + w + 4}" y="${y + 16}" text-anchor="${it.value < 0 ? "end" : "start"}">${esc(fmt(it.value))}</text>`;
  }).join("");
  return `<div class="chart"><svg viewBox="0 0 ${W} ${height}" role="img">${rows}<line class="zero" x1="${X(0)}" x2="${X(0)}" y1="0" y2="${height}"/></svg>${caption ? `<div class="cap">${caption}</div>` : ""}</div>`;
}

function pairBars(items, { caption = "" } = {}) {
  if (!items.length) return `<p class="muted">No data.</p>`;
  const rowH = 30;
  const pad = { l: 60, r: 120, t: 6 };
  const height = pad.t * 2 + items.length * rowH;
  const hi = Math.max(...items.map((i) => Math.max(i.a, i.b))) || 1;
  const X = (v) => pad.l + (v / hi) * (W - pad.l - pad.r);
  const rows = items.map((it, i) => {
    const y = pad.t + i * rowH;
    return `<text class="axis" x="${pad.l - 8}" y="${y + 19}" text-anchor="end">${esc(it.label)}</text>
      <rect class="hbar exp" x="${pad.l}" y="${y + 4}" width="${Math.max(1, X(it.a) - pad.l)}" height="${rowH - 8}" rx="3"/>
      <rect class="hbar hedged" x="${pad.l}" y="${y + 9}" width="${Math.max(1, X(it.b) - pad.l)}" height="${rowH - 18}" rx="2"/>
      <text class="axis" x="${X(it.a) + 6}" y="${y + 19}">${esc(it.note ?? "")}</text>`;
  }).join("");
  return `<div class="chart"><svg viewBox="0 0 ${W} ${height}" role="img">${rows}</svg>${legend([{ cls: "exp", label: "Gross exposure" }, { cls: "hedged", label: "Hedged" }])}${caption ? `<div class="cap">${caption}</div>` : ""}</div>`;
}

function donut(items, centre = "") {
  const total = items.reduce((a, i) => a + i.value, 0);
  if (!total) return `<p class="muted">No data.</p>`;
  const r = 50;
  const C = 2 * Math.PI * r;
  let offset = 0;
  const arcs = items.map((it, i) => {
    const len = (it.value / total) * C;
    const s = `<circle class="arc ${it.cls || `c${i % 6}`}" cx="70" cy="70" r="${r}" stroke-dasharray="${len.toFixed(2)} ${(C - len).toFixed(2)}" stroke-dashoffset="${(-offset).toFixed(2)}" transform="rotate(-90 70 70)"/>`;
    offset += len;
    return s;
  }).join("");
  return `<div class="chart donut"><svg viewBox="0 0 140 140" role="img">${arcs}<text class="centre" x="70" y="75" text-anchor="middle">${esc(centre)}</text></svg>
    ${legend(items.map((it, i) => ({ cls: it.cls || `c${i % 6}`, label: `${it.label} · ${it.display ?? num(it.value)}` })))}</div>`;
}

// ---------- agents ----------

const AGENTS = {
  "cash-forecast": { route: "cash-forecast", title: "Cash Forecast", level: "L4", mode: "Explains and flags; no action taken", icon: "📈" },
  "intercompany-funding": { route: "intercompany", title: "Intercompany Funding", level: "L3", mode: "Auto-approved ≤ SEK 5m; Treasurer above", icon: "⇄" },
  "fx-hedging": { route: "fx", title: "FX Hedging", level: "L3", mode: "Auto-approved ≤ SEK 100m; Treasurer above", icon: "💱" },
  "covenant-fee": { route: "covenants-fees", title: "Covenants & Fees", level: "L4", mode: "Monitors and raises alerts", icon: "🛡" },
  "regulatory-reporting": { route: "regulatory", title: "Regulatory Reporting", level: "L4", mode: "Drafts only; a person submits", icon: "📄" },
  "treasury-supervisor": { route: "approvals", title: "Treasury Supervisor", level: "Orch.", mode: "Summarises priorities and deadlines", icon: "✦" },
};
const AGENT_PROMPTS = {
  "cash-forecast": [
    "Which entities have the weakest 30-day cash outlook, and why?",
    "Explain the largest forecast variances and whether the data is reliable enough to act on.",
    "What should I challenge in today's cash forecast?",
  ],
  "intercompany-funding": [
    "Which entity shortfalls can be covered from group surplus?",
    "Recommend funding actions to restore minimum cash buffers.",
    "Which entities are on watch even though they are not yet in shortfall?",
  ],
  "fx-hedging": [
    "Which currency exposures are outside policy and need attention first?",
    "Where do we have enough counterparty capacity for the required hedges?",
    "Recommend a hedge for the largest under-hedged exposure.",
  ],
  "covenant-fee": [
    "Which covenants or guarantees need attention in the next 60 days?",
    "Which bank fees should we investigate or dispute?",
    "Summarise today's most urgent covenant, fee and guarantee exceptions.",
  ],
  "regulatory-reporting": [
    "Which EMIR reports need action today?",
    "Explain the validation failures and what needs to be corrected.",
    "Draft the next steps for overdue or unreconciled reports.",
  ],
  "treasury-supervisor": [
    "Summarise the top treasury risks and decisions for today.",
    "Which approvals need attention first, and why?",
    "Give me an end-of-day summary of unresolved exceptions and deadlines.",
  ],
};
const PROPOSAL_LABELS = {
  Alert: "Alert", Escalation: "Escalation", ForecastReview: "Forecast review", Funding: "Funding recommendation",
  Hedge: "Hedge recommendation", RegulatoryDraft: "Regulatory draft", BankReportReconciliation: "Report reconciliation",
};
const agentTitle = (name) => AGENTS[name]?.title || name;
const TITLES = {
  cockpit: "Liquidity Cockpit", approvals: "Approvals", agents: "Agent Console", governance: "Governance & Audit",
  "cash-forecast": "Cash Forecast", intercompany: "Intercompany Funding", fx: "FX Hedging",
  "covenants-fees": "Covenants & Fees", regulatory: "Regulatory Reporting", analytics: "Advanced Analytics",
};

// ---------- guided walkthrough ----------

const TOUR_KEY = "valeron-treasury-guided-tour-v4";
const TOUR_STEPS = [
  {
    route: "cockpit", selector: "#nav-cockpit", title: "Liquidity Cockpit · your daily starting point",
    copy: "Use this group-wide view to assess cash, projected liquidity, forecast quality and urgent exceptions. Headroom is projected cash (latest received balances + probability-weighted receivables due − payables due) less each entity's minimum operating buffer. Investigate Shortfall and Watch entities before relying on the positive group total, because cash may be trapped in another legal entity or currency. Always check the Data as of indicator before acting.",
  },
  {
    route: "approvals", selector: "#nav-approvals", title: "Approvals · the human decision point",
    copy: "This queue solves the control problem of AI recommendations becoming actions without accountable review. Select a proposal to inspect its rationale, cited Gold records, confidence, deterministic policy decisions and any execution or reconciliation trail. Approve only when the amount, entities, evidence, freshness and policy outcome agree; rejection requires a reason. Agents cannot approve their own proposals or move money.",
  },
  {
    route: "cash-forecast", selector: "#nav-cash-forecast", title: "Cash Forecast · understand forecast reliability",
    copy: "Use this page to compare forecast models, explain variance and identify entities whose bank feeds reduce confidence. Accuracy is shown as 1 − weighted absolute percentage error (WAPE); bias shows systematic over- or under-forecasting. The entity table combines current cash with expected receivables and payables over the forecast horizon. Use the page to challenge weak forecasts before funding or hedging decisions—the agent explains and flags; it does not alter source data.",
  },
  {
    route: "intercompany", selector: "#nav-intercompany", title: "Intercompany Funding · put cash where it is needed",
    copy: "This page solves the mismatch between group surplus and entity-level shortfalls. Projected cash is compared with the sum of each entity's account-level minimum buffers, converted to SEK. A negative result is a Shortfall; positive headroom below 25% of the buffer is Watch. The agent can propose a loan or sweep from a surplus entity, but transfer-pricing, mandate, liquidity and approval checks remain deterministic. Review legal-entity, currency and trapped-cash constraints before approval.",
  },
  {
    route: "fx", selector: "#nav-fx", title: "FX Hedging · control currency exposure",
    copy: "Use this page to find under- or over-hedged entity/currency positions and see counterparty concentration. Hedge ratio is executed hedges divided by gross exposure; policy status compares that ratio, including pending hedges, with the configured minimum and maximum coverage bands. Bank utilisation is total exposure divided by its approved counterparty limit. The agent may propose an exposure-linked hedge, but current exposure, mandate, policy band, available bank capacity and human approval are rechecked before execution.",
  },
  {
    route: "covenants-fees", selector: "#nav-covenants-fees", title: "Covenants & Fees · detect avoidable financial risk",
    copy: "This page brings together covenant headroom, bank-fee variances and guarantee expiries so deadlines and leakage are not hidden across systems. Covenant headroom compares the latest actual with the facility threshold using the direction appropriate to that covenant; statuses distinguish compliant, early warning and breach. Fee variance compares expected tariff with charged fee, while guarantees are bucketed by days to expiry. Use the evidence to investigate or dispute—alerts never amend facilities or pay fees.",
  },
  {
    route: "regulatory", selector: "#nav-regulatory", title: "Regulatory Reporting · manage EMIR completeness",
    copy: "Select a report to check its trade identifiers, economics and validation result. The oldest validation issues appear first; the age of an issue is not evidence that filing is overdue. The agent can flag inconsistencies and draft self-reports, but this PoV does not track filing or trade repository acknowledgements.",
  },
  {
    route: "analytics", selector: "#nav-analytics", title: "Advanced Analytics · explore the governed data",
    copy: "Use the embedded Power BI control tower for deeper filtering, drill-down, historical analysis and export. It uses the governed reporting semantic model but remains read-only: proposals, approvals and execution stay in the operational portal.",
  },
  {
    route: "agents", selector: "#nav-agents", title: "Agent Console · ask a specialist treasury question",
    copy: "Choose a specialist, start from a suggested treasury question or enter your own focus using a legal entity name. The result is organised into findings, why they matter and recommended next steps. Check the data date and review any recommendation before acting. Technical information about the model, approved data and controls is available under Data & controls, but kept out of the main decision view.",
  },
  {
    route: "governance", selector: "#nav-governance", title: "Governance & Audit · prove how every action was controlled",
    copy: "Use this page to understand autonomy boundaries and reconstruct the complete record from AI proposal through policy, approval (automatic within limits, human above), pre-execution validation, bank submission and reconciliation. Filter the audit trail by agent or status, then open a record to inspect evidence and decisions. The autonomy matrix shows who can read, propose, approve and execute. Use this view for control testing, incident investigation and audit evidence—not just after something fails.",
  },
];
let tourIndex = -1;
let tourTarget;

const tourStorageKey = () => `${TOUR_KEY}:${account?.homeAccountId || account?.username || "anonymous"}`;
const tourSeen = () => {
  try { return localStorage.getItem(tourStorageKey()) === "complete"; } catch { return false; }
};
const markTourSeen = () => {
  try { localStorage.setItem(tourStorageKey(), "complete"); } catch { /* preferences are best-effort */ }
};

function waitForElement(selector, timeout = 8000) {
  return new Promise((resolve, reject) => {
    const started = Date.now();
    const find = () => {
      const el = document.querySelector(selector);
      if (el) resolve(el);
      else if (Date.now() - started >= timeout) reject(new Error(`Tour target not found: ${selector}`));
      else setTimeout(find, 100);
    };
    find();
  });
}

function waitForPage(routeName, timeout = 8000) {
  return new Promise((resolve, reject) => {
    const started = Date.now();
    const find = () => {
      if ($("#main").dataset.route === routeName) resolve();
      else if (Date.now() - started >= timeout) reject(new Error(`Tour page did not load: ${routeName}`));
      else setTimeout(find, 100);
    };
    find();
  });
}

function placeTour(target) {
  const spotlight = $("#tour-spotlight");
  const card = $("#tour-card");
  target.scrollIntoView({ block: "center", behavior: "smooth" });
  setTimeout(() => {
    const r = target.getBoundingClientRect();
    const gap = 12;
    spotlight.style.left = `${Math.max(6, r.left - 6)}px`;
    spotlight.style.top = `${Math.max(6, r.top - 6)}px`;
    spotlight.style.width = `${Math.min(innerWidth - 12, r.width + 12)}px`;
    spotlight.style.height = `${Math.min(innerHeight - 12, r.height + 12)}px`;
    const cardWidth = Math.min(390, innerWidth - 24);
    let left = r.right + 18;
    if (left + cardWidth > innerWidth - 12) left = Math.max(12, r.left - cardWidth - 18);
    let top = Math.max(12, Math.min(r.top, innerHeight - card.offsetHeight - 12));
    if (innerWidth < 760) {
      left = 12;
      top = Math.max(12, innerHeight - card.offsetHeight - 12);
    }
    card.style.left = `${left}px`;
    card.style.top = `${top}px`;
  }, 180);
}

async function showTourStep(index) {
  tourIndex = index;
  const step = TOUR_STEPS[index];
  const hash = `#/${step.route}`;
  if (location.hash !== hash) location.hash = hash;
  await waitForPage(step.route);
  const target = await waitForElement(step.selector);
  tourTarget = target;
  $("#tour-progress").textContent = `Step ${index + 1} of ${TOUR_STEPS.length}`;
  $("#tour-title").textContent = step.title;
  $("#tour-copy").textContent = step.copy;
  $("#tour-back").disabled = index === 0;
  $("#tour-next").textContent = index === TOUR_STEPS.length - 1 ? "Finish" : "Next";
  placeTour(target);
}

function endTour(completed = true) {
  $("#tour-layer").hidden = true;
  tourIndex = -1;
  tourTarget = null;
  if (completed) markTourSeen();
  $("#guided-tour").focus();
}

async function startTour() {
  $("#tour-layer").hidden = false;
  try { await showTourStep(0); } catch (e) {
    endTour(false);
    console.error(e);
  }
}

function wireTour() {
  $("#guided-tour").addEventListener("click", startTour);
  $("#tour-skip").addEventListener("click", () => endTour(true));
  $("#tour-back").addEventListener("click", () => showTourStep(Math.max(0, tourIndex - 1)));
  $("#tour-next").addEventListener("click", () => {
    if (tourIndex === TOUR_STEPS.length - 1) endTour(true);
    else showTourStep(tourIndex + 1);
  });
  window.addEventListener("resize", () => { if (tourTarget) placeTour(tourTarget); });
  window.addEventListener("keydown", (event) => {
    if ($("#tour-layer").hidden) return;
    if (event.key === "Escape") endTour(true);
    if (event.key === "ArrowLeft" && tourIndex > 0) showTourStep(tourIndex - 1);
    if (event.key === "ArrowRight") {
      if (tourIndex === TOUR_STEPS.length - 1) endTour(true);
      else showTourStep(tourIndex + 1);
    }
  });
}

// ---------- auth & API ----------

async function token() {
  const request = { scopes: [config.apiScope], account };
  try {
    return (await pca.acquireTokenSilent(request)).accessToken;
  } catch (e) {
    await pca.acquireTokenRedirect(request);
    throw e;
  }
}

async function api(path, { rawText = false, ...options } = {}) {
  const response = await fetch(`${config.apiBase}${path}`, {
    ...options,
    headers: { Authorization: `Bearer ${await token()}`, "Content-Type": "application/json", ...(options.headers || {}) },
  });
  const text = await response.text();
  if (rawText && response.ok) return text;
  let body = null;
  if (text) {
    try {
      body = JSON.parse(text);
    } catch {
      body = {
        detail: response.status >= 500
          ? "The service is temporarily unavailable. Please try again shortly."
          : text,
      };
    }
  }
  if (!response.ok) throw new Error(body?.detail ? (typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail)) : `HTTP ${response.status}`);
  return body;
}

const gold = (product, params = {}) => api(`/gold/${product}?${new URLSearchParams({ top: 200, ...params })}`);

// Starts an agent run and polls until it finishes. A repeat question on the same data date returns at once.
async function runAgent(name, payload, onProgress = () => {}) {
  let run = await api(`/agents/${encodeURIComponent(name)}/runs`, { method: "POST", body: JSON.stringify(payload) });
  const started = Date.now();
  const limitMs = 6 * 60 * 1000;
  while (run.status === "Queued" || run.status === "Running") {
    onProgress(run.progress || "Queued", Math.round((Date.now() - started) / 1000));
    if (Date.now() - started > limitMs) throw new Error("The analysis is taking longer than expected. Check Recent recommendations shortly, or ask again.");
    await new Promise((resolve) => setTimeout(resolve, 2500));
    run = await api(`/agents/runs/${encodeURIComponent(run.runId)}`);
  }
  if (run.status === "Failed") throw new Error(run.error || "The analysis could not be completed.");
  return { ...run.result, cached: run.cached, completedAt: run.completedAt };
}
const progressText = (stage, seconds) => `${esc(stage)}&hellip; <span class="muted">${seconds}s</span>`;
const cachedNote = (r) => (r.cached ? `<div class="note">Reused the briefing prepared at ${esc(String(r.completedAt || "").slice(11, 16))} UTC for the same question and data date. Any recommendations were sent when it was first prepared. <button type="button" class="btn" data-refresh>Run a fresh analysis</button></div>` : "");
const isApprover = () => me.roles.includes("Treasury.Approver");

const view = (name) => api(`/views/${encodeURIComponent(name)}`);
const proposals = (params = {}) => api(`/proposals?${new URLSearchParams({ limit: 500, ...params })}`);
const autoApprovals = (params = {}) => api(`/approvals/auto?${new URLSearchParams({ limit: 100, ...params })}`).catch(() => null);

// Decisions taken by delegated authority instead of a person, so the Treasurer can see them without searching.
function autoApprovalCard(rows, scope) {
  if (rows === null) return card("Auto-approved under delegated authority", `<p class="error">Approval history is unavailable.</p>`, "", "");
  const body = table(rows, [
    { key: "decided_at", label: "Approved", fmt: (v) => esc(String(v).slice(0, 16).replace("T", " ")) },
    { key: "proposal_id", label: "Reference" },
    { key: "proposal_type", label: "Type", fmt: (v) => esc(PROPOSAL_LABELS[v] || v) },
    { key: "entity_ids", label: "Entities", fmt: (v, r) => entities(r) },
    { key: "amounts", label: "Amount", fmt: (v, r) => amounts(r) },
    { key: "status", label: "Now", fmt: (v) => badge(v) },
  ], { empty: `No ${scope} auto-approved in the last 7 days.`, noScroll: true });
  const summary = rows.length ? `<span class="muted">${rows.length} in the last 7 days</span>` : "";
  return card("Auto-approved under delegated authority", body, summary, "spaced");
}
const amounts = (p) => ofList(p.amounts).map((a) => `${esc(a.currency)} ${num(a.amount)}`).join(", ");
const entityName = (id) => entityDirectory[id] || "Unknown entity";
const friendlyEntityText = (value) => String(value ?? "")
  .replace(/\s*\(\s*ENT\d{3}\s*\)/g, "")
  .replace(/\s*\[[^\]\n]*\b\d{4}-\d{2}-\d{2}\b[^\]\n]*\]/g, "")
  .replace(/\bENT\d{3}\b/g, (id) => entityName(id))
  .replace(/([^\s(][^()\n]*?)\s+\(\1\)/g, "$1");
const inlineText = (value) => esc(value).replace(/\*\*(.+?)\*\*/g, "<b>$1</b>");
const entities = (p) => ofList(p.entity_ids).flatMap((v) => String(v).split(",")).map((id) => id.trim()).filter(Boolean).map((id) => esc(entityName(id))).join(", ");
const normaliseEntityText = (value) => String(value ?? "").toLowerCase().replace(/[^a-z0-9]+/g, " ").trim();
const mentionedEntityIds = (task) => {
  const normalisedTask = ` ${normaliseEntityText(task)} `;
  return Object.entries(entityDirectory).filter(([, legalName]) => {
    const fullName = normaliseEntityText(legalName);
    const shortName = fullName.replace(/\s+(ltd|ab)$/, "");
    return normalisedTask.includes(` ${fullName} `) || normalisedTask.includes(` ${shortName} `);
  }).map(([entityId]) => entityId);
};

async function ensureEntityDirectory() {
  if (Object.keys(entityDirectory).length) return;
  const directory = await gold("dim_entity");
  entityDirectory = Object.fromEntries(directory.rows.map((row) => [row.entity_id, row.legal_name]));
}

// ---------- shared agent widgets ----------

function renderBriefing(value) {
  const text = friendlyEntityText(value || "No narrative was returned.");
  const lines = text.split(/\r?\n/);
  let html = "";
  let list = "";
  let nested = false;
  let grouping = false;
  const closeNested = () => {
    if (nested) html += "</ul>";
    nested = false;
  };
  const closeList = () => {
    closeNested();
    if (list) html += `</li></${list}>`;
    list = "";
  };
  lines.forEach((raw) => {
    let indented = /^\s{2,}[-*•]\s/.test(raw);
    const line = raw.trim();
    // A bullet ending in a colon opens a group; the bullets after it are its details.
    if (/^[-*•]\s/.test(line) && !indented) {
      if (/:$/.test(line)) grouping = true;
      else if (grouping) indented = true;
    } else if (!/^[-*•]\s/.test(line)) grouping = false;
    if (!line) {
      closeList();
      return;
    }
    const heading = line.match(/^(?:#{1,3}\s*)?(Outcome|What I found|Why it matters|Recommended next steps?|Recommendation status|Proposal status|Caveats|Data limitations)\s*:?\s*(.*)$/i);
    if (heading) {
      closeList();
      html += `<h4>${esc(heading[1])}</h4>${heading[2] ? `<p>${inlineText(heading[2])}</p>` : ""}`;
      return;
    }
    const bullet = line.match(/^[-*•]\s+(.+)$/);
    const numbered = line.match(/^\d+[.)]\s+(.+)$/);
    if (bullet || numbered) {
      const wanted = numbered ? "ol" : "ul";
      const content = inlineText((bullet || numbered)[1]);
      if (indented && list) {
        if (!nested) html += "<ul>";
        nested = true;
        html += `<li>${content}</li>`;
        return;
      }
      closeNested();
      if (list !== wanted) {
        closeList();
        list = wanted;
        html += `<${wanted}><li>${content}`;
      } else {
        html += `</li><li>${content}`;
      }
      return;
    }
    closeList();
    html += `<p>${inlineText(line)}</p>`;
  });
  closeList();
  return `<div class="briefing">${html}</div>`;
}

function runPanel(name, placeholder = "Ask a treasury question or add a specific focus") {
  const prompts = AGENT_PROMPTS[name] || [];
  return `<p class="muted">Ask for a fresh review of the approved treasury data. Any recommendation is sent through policy checks and, where required, waits for a treasurer's approval. A repeat of a recent question on the same data returns immediately; a new analysis can take up to three minutes and shows its progress.</p>
    <div class="prompt-label">Suggested questions</div>
    <div class="prompt-chips">${prompts.map((p) => `<button type="button" class="prompt-chip" data-prompt="${esc(p)}" data-agent="${esc(name)}">${esc(p)}</button>`).join("")}</div>
    <div class="runbox"><input id="task-${esc(name)}" placeholder="${esc(placeholder)}"><button class="btn primary" data-run="${esc(name)}">Ask for analysis</button></div>
    <div id="out-${esc(name)}"></div>`;
}

function wireRuns(root) {
  root.querySelectorAll("[data-prompt]").forEach((b) => b.addEventListener("click", () => {
    const input = root.querySelector(`#task-${CSS.escape(b.dataset.agent)}`);
    input.value = b.dataset.prompt;
    input.focus();
  }));
  root.querySelectorAll("button[data-run]").forEach((b) => b.addEventListener("click", async () => {
    const name = b.dataset.run;
    const out = root.querySelector(`#out-${CSS.escape(name)}`);
    b.disabled = true;
    out.innerHTML = `<p class="muted">Starting the review&hellip;</p>`;
    try {
      const task = root.querySelector(`#task-${CSS.escape(name)}`).value;
      const r = await runAgent(name, { task, entityIds: mentionedEntityIds(task), refresh: b.dataset.fresh === "1" },
        (stage, s) => { out.innerHTML = `<p class="muted">${progressText(stage, s)}</p>`; });
      out.innerHTML = `${cachedNote(r)}<div class="analysis-result">
          <div class="analysis-heading"><b>Treasury briefing</b><span>${aiTag("AI-assisted")} Data as of ${esc(day(r.dataAsOf))}</span></div>
          ${renderBriefing(r.summary)}
        </div>
        ${r.proposals.length ? `<h4 class="result-title">Recommendations sent for review</h4>${table(r.proposals, [
          { key: "proposalId", label: "Reference" },
          { key: "proposalType", label: "Recommendation", fmt: (v) => esc(PROPOSAL_LABELS[v] || v) },
          { key: "abstained", label: "Outcome", fmt: (v) => (v ? badge("No action proposed", "") : badge("Sent for checks", "info")) },
        ], { noScroll: true })}<p class="muted">Policy results will appear in Approvals and Governance &amp; Audit within a few seconds.</p>` : `<div class="note">No recommendation was raised. Review the briefing for the reason and any suggested follow-up.</div>`}
        <details class="technical"><summary>Data &amp; controls</summary><dl class="kv"><dt>Specialist</dt><dd>${esc(agentTitle(name))}</dd><dt>Version</dt><dd>${esc(r.agentVersion)}</dd><dt>Approved data used</dt><dd>${r.tablesRead.map(esc).join(", ")}</dd><dt>Control boundary</dt><dd>Analysis and recommendations only; no approval or execution</dd></dl></details>`;
      refreshBadge();
    } catch (e) { out.innerHTML = `<p class="error">${esc(e.message)}</p>`; }
    b.disabled = false;
    b.dataset.fresh = "";
    out.querySelector("[data-refresh]")?.addEventListener("click", () => { b.dataset.fresh = "1"; b.click(); });
  }));
}

function agentHeader(name, wm, sub) {
  const a = AGENTS[name];
  return topbar(`${a.icon} ${esc(a.title)} ${aiTag("AI-assisted")}`, sub, `${asOf(wm)}<span class="pill dark">${esc(a.mode)}</span>`);
}

const NO_RECENT_PANEL = new Set(["cash-forecast"]);

function agentFooter(name) {
  if (NO_RECENT_PANEL.has(name)) return `${card("Ask for an updated review", runPanel(name), aiTag("AI-assisted"))}<div id="agent-detail"></div>`;
  return `<div class="grid g2">
    ${card("Ask for an updated review", runPanel(name), aiTag("AI-assisted"))}
    ${card("Recent recommendations", `<div id="recent"><p class="muted">Loading&hellip;</p></div>`, `<a href="#/approvals">Approvals →</a>`)}
  </div><div id="agent-detail"></div>`;
}

async function wireAgent(main, name) {
  wireRuns(main);
  if (!main.querySelector("#recent")) return;
  try {
    const rows = (await proposals({ agent: name, limit: 25 }));
    const el = main.querySelector("#recent");
    el.innerHTML = proposalTable(rows, true);
    bindRows(el, rows, (r) => showProposal(r.proposal_id, main.querySelector("#agent-detail"), true));
  } catch (e) { main.querySelector("#recent").innerHTML = `<p class="error">${esc(e.message)}</p>`; }
}

function proposalTable(rows, compact = false) {
  const cols = [
    { key: "proposal_id", label: "Reference" }, { key: "proposal_type", label: "Recommendation", fmt: (v) => esc(PROPOSAL_LABELS[v] || v) },
    ...(compact ? [] : [{ key: "agent_name", label: "Specialist", fmt: (v) => `${esc(agentTitle(v))} ${aiTag("AI-assisted")}` }]),
    { key: "entity_ids", label: "Entities", fmt: (v, r) => entities(r) },
    ...(compact ? [] : [{ key: "amounts", label: "Amount", fmt: (v, r) => amounts(r) }]),
    { key: "status", fmt: (v) => badge(v) }, { key: "confidence", label: "Conf.", num: 1, fmt: (v) => num(v, 2) },
    { key: "received_at", label: "Received", fmt: (v) => esc(String(v).slice(0, 16).replace("T", " ")) },
  ];
  return table(rows, cols, { onClick: true, empty: "No proposals yet." });
}

function activeForecastMetrics(registryRows, accuracyRows) {
  const activeRows = registryRows.filter((r) => r.status === "Active");
  if (activeRows.length > 1) throw new Error("More than one cash forecast model is active.");
  const active = activeRows[0];
  if (!active) return null;
  if (active.model_wape == null || !Number.isFinite(Number(active.model_wape))) {
    throw new Error("The active cash forecast model has no valid WAPE evidence.");
  }
  const rows = accuracyRows.filter((r) => r.model_version === active.model_version);
  const hasWeights = rows.length > 0 && rows.every((r) => r.actual_abs_sek != null && Number.isFinite(Number(r.actual_abs_sek)) && Number(r.actual_abs_sek) > 0 && r.bias != null && Number.isFinite(Number(r.bias)));
  const weight = hasWeights ? sum(rows, "actual_abs_sek") : 0;
  return {
    m: active.model_version,
    wape: Number(active.model_wape),
    legacyWape: active.legacy_wape == null ? null : Number(active.legacy_wape),
    bias: weight > 0 ? sum(rows, (r) => Number(r.bias) * Number(r.actual_abs_sek)) / weight : null,
    decision: active.promotion_reason,
  };
}

// ---------- pages ----------

const pages = {
  async cockpit(main) {
    const [liq, daily, acc, fx, cp, cov, fees, gua, emir, props, autoRows, registry] = await Promise.all([
      gold("liquidity_position_entity"), view("group-liquidity-daily"), gold("agg_forecast_model_accuracy"),
      gold("fx_hedge_coverage"), gold("counterparty_exposure"), gold("covenant_headroom"),
      gold("bank_fee_exceptions"), gold("guarantee_expiry"), gold("emir_submission_status"), proposals(),
      autoApprovals({ since_days: 7 }),
      gold("cash_forecast_model_registry"),
    ]);
    const runsLatest = await api("/agents/runs-latest").catch(() => []);
    const L = liq.rows;
    const asOfDay = day(liq.watermark.as_of_date);
    const pending = props.filter((p) => p.status === "PendingApproval");
    const cash = sum(L, "cash_sek");
    const d = daily.rows;
    const dod = d.length > 1 ? (Number(d.at(-1).closing_balance_sek) - Number(d.at(-2).closing_balance_sek)) / Math.abs(Number(d.at(-2).closing_balance_sek) || 1) : null;
    const headroom = sum(L, "headroom_to_buffer_sek");
    const shortfall = L.filter((r) => is(r.liquidity_status, /shortfall/i));
    const watch = L.filter((r) => is(r.liquidity_status, /watch/i));
    const activeModel = activeForecastMetrics(registry.rows, acc.rows);
    const hedgeRatio = sum(fx.rows, "hedged_sek") / (sum(fx.rows, "gross_exposure_sek") || 1);
    const outside = fx.rows.filter((r) => !is(r.policy_status, /within/i));
    const cpBreach = cp.rows.filter((r) => is(r.limit_status, /breach/i));
    const cpAbove = cp.rows.filter((r) => is(r.limit_status, /above/i));
    const cpInvalid = cp.rows.filter((r) => r.limit_status === "Invalid limit");
    const cpWithin = cp.rows.filter((r) => r.limit_status === "Within limit");
    const covBreach = cov.rows.filter((r) => is(r.derived_status, /breach/i));
    const covWarn = cov.rows.filter((r) => is(r.derived_status, /warning/i));
    const emirOver = emir.rows.filter((r) => emirValidationState(r) === "Unvalidated (1+ days)");
    const emirPend = emir.rows.filter((r) => emirValidationState(r) === "Pending validation");
    const emirValidated = emir.rows.filter((r) => emirValidationState(r) === "Validated");
    const guaExp = gua.rows.filter((r) => is(r.expiry_bucket, /expired/i));
    const guaNow = gua.rows.filter((r) => is(r.expiry_bucket, /renew now/i));
    const feeOpen = fees.rows.filter((r) => !is(r.review_status, /cleared|closed|resolved/i));
    const stale = L.filter((r) => Number(r.stale_accounts) > 0);

    // Daily cycle: a step is done when its agent has proposals against today's Gold watermark.
    const ranToday = (name) => props.some((p) => p.agent_name === name && day(p.data_as_of) === asOfDay)
      || (Array.isArray(runsLatest) ? runsLatest : []).some((r) => r.agent === name && r.dataAsOf && day(r.dataAsOf) === asOfDay);
    const step = (label, sub, state) => `<div class="step ${state}">${esc(label)}<br><small>${esc(sub)}</small></div>`;
    const flow = [step("Ingest → Gold", `${day(liq.watermark.as_of_date)}`, "done"),
      ...["cash-forecast", "intercompany-funding", "fx-hedging", "covenant-fee", "regulatory-reporting"].map((n) => step(AGENTS[n].title, ranToday(n) ? "ran on today's data" : "awaiting run", ranToday(n) ? "done" : "")),
      step("Treasurer review", pending.length ? `${pending.length} pending` : "queue clear", pending.length ? "now" : "done"),
      step("Execution", "deterministic · after approval or delegated auto-approval", "")].join(`<span class="arr">→</span>`);

    // Liquidity trend: actual closing and available cash, then the agent-ready projection to as-of + horizon.
    const t0 = d.length ? d[0].balance_date : asOfDay;
    const x = (v) => daysBetween(t0, v);
    const horizon = Number(L[0]?.horizon_days) || 30;
    const lastX = d.length ? x(d.at(-1).balance_date) : 0;
    const projEnd = new Date(new Date(asOfDay).getTime() + horizon * 864e5).toISOString().slice(0, 10);
    const chart = lineChart({
      series: [
        { cls: "c0", area: true, points: d.map((r) => [x(r.balance_date), Number(r.closing_balance_sek)]) },
        { cls: "c2", points: d.map((r) => [x(r.balance_date), Number(r.available_balance_sek)]) },
        { cls: "c1", dashed: true, dot: true, points: d.length ? [[lastX, Number(d.at(-1).closing_balance_sek)], [lastX + horizon, sum(L, "projected_cash_sek")]] : [] },
      ],
      hlines: [{ y: sum(L, "minimum_buffer_sek"), cls: "cred", label: "Group minimum buffer" }],
      xTicks: d.length ? [{ x: 0, label: day(d[0].balance_date) }, { x: lastX, label: day(d.at(-1).balance_date) }, { x: lastX + horizon, label: projEnd }] : [],
    }) + legend([{ cls: "c0", label: "Closing cash (actual)" }, { cls: "c2", label: "Available cash" }, { cls: "c1", label: `Projected (${horizon} days)` }, { cls: "cred", label: "Minimum buffer" }]);

    const regions = Object.entries(groupBy(L, "region")).map(([region, rows]) => ({
      region, entities: rows.length, cash_sek: sum(rows, "cash_sek"), projected_cash_sek: sum(rows, "projected_cash_sek"),
      headroom_to_buffer_sek: sum(rows, "headroom_to_buffer_sek"), issues: rows.filter((r) => !is(r.liquidity_status, /healthy/i)).length,
    })).sort((a, b) => b.cash_sek - a.cash_sek);

    const agentCards = Object.entries(AGENTS).map(([name, a]) => {
      const mine = props.filter((p) => p.agent_name === name);
      const last = mine[0];
      return `<div class="agent"><b>${esc(a.icon)} ${esc(a.title)}</b><small>${esc(a.level)} · ${esc(a.mode)}</small>
        <p>${mine.filter((p) => p.status === "PendingApproval").length} pending · ${mine.filter(approvedish).length} approved · ${mine.filter((p) => /Rejected|Blocked/.test(p.status)).length} rejected/blocked</p>
        <small>${last ? `Last proposal ${esc(String(last.received_at).slice(0, 16).replace("T", " "))}` : "No proposals yet"}</small>
        <a href="#/${esc(a.route)}">Open →</a></div>`;
    }).join("");

    const alerts = [
      ...shortfall.map((r) => ({ s: "high", area: "Liquidity", text: `${r.legal_name} projected ${sek(r.headroom_to_buffer_sek)} below minimum buffer`, href: "#/intercompany" })),
      ...covBreach.map((r) => ({ s: "high", area: "Covenant", text: `${r.covenant_type} breach on ${r.facility_id} (${entityName(r.entity_id)}) · actual ${num(r.actual, 2)} vs ${num(r.threshold, 2)}`, href: "#/covenants-fees" })),
      ...cpBreach.map((r) => ({ s: "high", area: "Counterparty", text: `${r.bank_name} at ${pct(r.utilisation)} of limit`, href: "#/fx" })),
      ...cpInvalid.map((r) => ({ s: "high", area: "Counterparty", text: `${r.bank_name} has a missing or non-positive limit`, href: "#/fx" })),
      ...(emirOver.length ? [{ s: "high", area: "EMIR", text: `${emirOver.length} trade reports unvalidated after one or more days`, href: "#/regulatory" }] : []),
      ...(guaExp.length ? [{ s: "high", area: "Guarantees", text: `${guaExp.length} guarantees expired`, href: "#/covenants-fees" }] : []),
      ...covWarn.map((r) => ({ s: "med", area: "Covenant", text: `${r.covenant_type} early warning on ${r.facility_id} · ${pct(r.headroom_pct)} headroom, next test in ${num(r.days_to_next_test)} days`, href: "#/covenants-fees" })),
      ...watch.map((r) => ({ s: "med", area: "Liquidity", text: `${r.legal_name} on watch · headroom ${sek(r.headroom_to_buffer_sek)}`, href: "#/intercompany" })),
      ...cpAbove.map((r) => ({ s: "med", area: "Counterparty", text: `${r.bank_name} above policy utilisation (${pct(r.utilisation)})`, href: "#/fx" })),
      ...(outside.length ? [{ s: "med", area: "FX", text: `${outside.length} exposures outside hedge policy (${outside.filter((r) => /under/i.test(r.policy_status)).length} under-hedged)`, href: "#/fx" }] : []),
      ...(guaNow.length ? [{ s: "med", area: "Guarantees", text: `${guaNow.length} guarantees to renew now`, href: "#/covenants-fees" }] : []),
      ...(emirPend.length ? [{ s: "med", area: "EMIR", text: `${emirPend.length} reports pending validation`, href: "#/regulatory" }] : []),
      ...(feeOpen.length ? [{ s: "low", area: "Bank fees", text: `${feeOpen.length} fee exceptions open for review`, href: "#/covenants-fees" }] : []),
      ...(stale.length ? [{ s: "low", area: "Data quality", text: `${stale.length} entities with stale bank feeds · reduced confidence`, href: "#/cash-forecast" }] : []),
    ];
    const alertTable = table(alerts, [
      { key: "s", label: "", fmt: (v) => sev(v) }, { key: "area", label: "Area" }, { key: "text", label: "Exception", fmt: (v) => `<span class="wrap">${esc(v)}</span>` },
      { key: "href", label: "", fmt: (v) => `<a href="${esc(v)}">Open →</a>` },
    ], { empty: "No exceptions." });

    main.innerHTML = `
      ${topbar("Liquidity Cockpit", "Group cash position, agent cycle and exceptions across 60 entities", `${asOf(liq.watermark)}<a class="btn primary" href="#/approvals">Review approvals (${pending.length})</a>`)}
      ${card("Today's agent cycle", `<div class="flow">${flow}</div>`, `<span class="muted">Agents propose · policy auto-approves within limits · Treasurer approves above · deterministic services execute</span>`, "spaced")}
      ${autoApprovalCard(autoRows, "decisions")}
      <div class="grid g4">
        ${kpi("Group cash", sek(cash), dod === null ? "" : `${dod >= 0 ? "▲" : "▼"} ${pct(Math.abs(dod))} vs previous day`, dod !== null && dod < 0 ? "warn" : "")}
        ${kpi("Headroom above buffer", sek(headroom, true), `${shortfall.length} shortfall · ${watch.length} watch`, shortfall.length ? "bad" : watch.length ? "warn" : "")}
        ${kpi("Forecast accuracy", activeModel ? pct(1 - activeModel.wape) : "–", activeModel ? `Active model; legacy ${activeModel.legacyWape == null ? "unknown" : pct(1 - activeModel.legacyWape)}` : "No active model", "neutral")}
        ${kpi("Pending approvals", String(pending.length), pending.length ? `${new Set(pending.map((p) => p.agent_name)).size} agents waiting on you` : "Queue clear", pending.length ? "warn" : "")}
      </div>
      <div class="grid g21">
        ${card("Group liquidity: actual and projected (SEK)", chart, aiTag("Forecast"))}
        ${card("Cash by region", donut(regions.map((r) => ({ label: r.region, value: r.cash_sek, display: short(r.cash_sek) })), short(cash)) +
          table(regions, [{ key: "region" }, { key: "cash_sek", label: "Cash", num: 1, fmt: short }, { key: "headroom_to_buffer_sek", label: "Headroom", num: 1, fmt: (v) => short(v) }, { key: "issues", label: "Issues", num: 1, fmt: (v) => (v ? badge(String(v), "warn") : badge("0", "ok")) }], { noScroll: true }))}
      </div>
      <div class="grid g2">
        ${card("Exceptions &amp; alerts", alertTable, `<span class="muted">${alerts.filter((a) => a.s === "high").length} high · ${alerts.filter((a) => a.s === "med").length} medium</span>`)}
        ${card("Agent status", `<div class="grid g2 flush">${agentCards}</div>`, `<a href="#/agents">Agent console →</a>`)}
      </div>
      <div class="grid g4">
        ${kpi("Group hedge ratio", pct(hedgeRatio), `${outside.length} exposures outside policy`, outside.length ? "warn" : "")}
        ${kpi("Counterparty limits", `${cpWithin.length}/${cp.rows.length} within`, `${cpBreach.length} breach · ${cpAbove.length} above policy${cpInvalid.length ? ` · ${cpInvalid.length} invalid` : ""}`, cpBreach.length || cpInvalid.length ? "bad" : cpAbove.length ? "warn" : "")}
        ${kpi("Covenants", `${cov.rows.length - covBreach.length - covWarn.length}/${cov.rows.length} compliant`, `${covBreach.length} breach · ${covWarn.length} early warning`, covBreach.length ? "bad" : covWarn.length ? "warn" : "")}
        ${kpi("EMIR validation", emir.rows.length ? pct(emirValidated.length / emir.rows.length, 0) : "—", `${emirOver.length} unvalidated (1+ days) · ${emirPend.length} other pending`, emirOver.length ? "bad" : "")}
      </div>
      `;
  },

  async analytics(main) {
    const report = config.powerBiReportUrl
      ? `<iframe class="report" title="Treasury advanced analytics" src="${esc(config.powerBiReportUrl)}" allowfullscreen></iframe>`
      : `<div class="note warn"><b>Advanced Analytics is not configured.</b> Set the Power BI report ID for this environment.</div>`;
    main.innerHTML = `${topbar("Advanced Analytics", "Explore governed treasury data with deeper filtering, drill-down and export.", `<span class="pill">Power BI · read-only</span>`)}
      ${card("Treasury control tower", report, `<span class="muted">Operational decisions, approvals and execution remain in the portal.</span>`, "spaced")}`;
  },

  async approvals(main) {
    main.innerHTML = `${topbar("Approvals", "Recommendations ready for accountable review. Your decision is recorded with the supporting evidence before any action can proceed.", isApprover() ? `<span class="pill ok">Can approve</span>` : `<span class="pill warn">Read-only access</span>`)}
      <div class="grid g4" id="appr-kpis"></div>
      <div class="filters">
        <select id="f-status">${["PendingApproval", "Approved", "Validated", "Executing", "Executed", "PartiallyExecuted", "ReconciliationBreak", "ExecutionBlocked", "Rejected", "PolicyRejected", "Blocked", "Routed", "Abstained", "Informational", ""].map((s) => `<option value="${s}">${s === "Approved" ? "Approved (incl. executed)" : s || "All statuses"}</option>`).join("")}</select>
        <select id="f-agent"><option value="">All specialists</option>${Object.entries(AGENTS).map(([n, a]) => `<option value="${esc(n)}">${esc(a.title)}</option>`).join("")}</select>
        <select id="f-type"><option value="">All recommendation types</option></select>
      </div>
      <div class="grid g21">
        ${card("Queue", `<div id="list"><p class="muted">Loading&hellip;</p></div>`, `<span class="muted" id="count"></span>`)}
        <div class="card" id="detail"><h3>Recommendation</h3><p class="muted">Select a recommendation to see why it was raised, the policy checks and supporting evidence.</p></div>
      </div>
      ${card(`✦ Ask the Treasury Supervisor ${aiTag("AI-assisted")}`, `<div class="chat" id="chat"><div class="msg agentmsg">I can summarise today's priorities, exceptions and deadlines. I cannot approve a recommendation or move money.</div></div>
        <div class="prompt-chips">${AGENT_PROMPTS["treasury-supervisor"].map((p) => `<button type="button" class="prompt-chip supervisor-prompt" data-prompt="${esc(p)}">${esc(p)}</button>`).join("")}</div>
        <div class="ask"><input id="ask" placeholder="e.g. What needs my attention before 14:00 today?"><button class="btn primary" id="ask-go">Ask</button></div>`)}`;
    let all = [];
    const render = () => {
      const agent = $("#f-agent").value;
      const type = $("#f-type").value;
      const rows = all.filter((p) => (!agent || p.agent_name === agent) && (!type || p.proposal_type === type));
      $("#count").textContent = `${rows.length} shown`;
      $("#list").innerHTML = proposalTable(rows);
      bindRows($("#list"), rows, (r) => showProposal(r.proposal_id, $("#detail")));
    };
    const load = async () => {
      $("#list").innerHTML = `<p class="muted">Loading&hellip;</p>`;
      const status = $("#f-status").value;
      const everything = await proposals();
      all = status === "Approved" ? everything.filter(approvedish) : status ? everything.filter((p) => p.status === status) : everything;
      const today = new Date().toISOString().slice(0, 10);
      $("#appr-kpis").innerHTML = kpi("Pending approval", String(everything.filter((p) => p.status === "PendingApproval").length), "awaiting a treasurer", "warn") +
        kpi("Approved", String(everything.filter(approvedish).length), `${everything.filter((p) => ["Executed", "PartiallyExecuted"].includes(p.status)).length} executed · ${everything.filter((p) => approvedish(p) && day(p.received_at) === today).length} received today`, "neutral") +
        kpi("Stopped by policy", String(everything.filter((p) => /PolicyRejected|Blocked/.test(p.status)).length), "deterministic checks, before any human", "neutral") +
        kpi("Agent abstentions", String(everything.filter((p) => p.status === "Abstained").length), "insufficient evidence to propose", "neutral");
      const types = [...new Set(everything.map((p) => p.proposal_type))].sort();
      const current = $("#f-type").value;
      $("#f-type").innerHTML = `<option value="">All recommendation types</option>${types.map((t) => `<option value="${esc(t)}" ${t === current ? "selected" : ""}>${esc(PROPOSAL_LABELS[t] || t)}</option>`).join("")}`;
      render();
    };
    $("#f-status").addEventListener("change", () => load().catch((e) => { $("#list").innerHTML = `<p class="error">${esc(e.message)}</p>`; }));
    $("#f-agent").addEventListener("change", render);
    $("#f-type").addEventListener("change", render);
    const ask = async () => {
      const q = $("#ask").value.trim();
      if (!q) return;
      const chat = $("#chat");
      chat.insertAdjacentHTML("beforeend", `<div class="msg user">${esc(q)}</div><div class="msg agentmsg" id="thinking">Starting the review&hellip;</div>`);
      $("#ask").value = "";
      $("#ask-go").disabled = true;
      chat.scrollTop = chat.scrollHeight;
      try {
        const r = await runAgent("treasury-supervisor", { task: q }, (stage, s) => { $("#thinking").innerHTML = progressText(stage, s); });
        $("#thinking").outerHTML = `<div class="msg agentmsg">${r.cached ? "<small>Reused a recent briefing for the same question and data date.</small>" : ""}${renderBriefing(r.summary)}<small>${aiTag("AI-assisted")} Data as of ${esc(day(r.dataAsOf))}${r.proposals.length ? ` · ${r.proposals.length} recommendation${r.proposals.length === 1 ? "" : "s"} sent for review` : " · no recommendation raised"}</small></div>`;
        refreshBadge();
      } catch (e) { $("#thinking").outerHTML = `<div class="msg agentmsg error">${esc(e.message)}</div>`; }
      $("#ask-go").disabled = false;
      chat.scrollTop = chat.scrollHeight;
    };
    $("#ask-go").addEventListener("click", ask);
    $("#ask").addEventListener("keydown", (e) => { if (e.key === "Enter") ask(); });
    main.querySelectorAll(".supervisor-prompt").forEach((b) => b.addEventListener("click", () => {
      $("#ask").value = b.dataset.prompt;
      $("#ask").focus();
    }));
    await load();
  },

  async "cash-forecast"(main) {
    const [acc, weekly, liq, future, entityFuture, rates, entityWeekly, registry] = await Promise.all([
      gold("agg_forecast_model_accuracy"), view("forecast-accuracy-weekly"),
      gold("liquidity_position_entity"), view("forecast-13-week-group"),
      view("forecast-13-week-entity").catch(() => ({ rows: [] })), gold("fx_rate_latest").catch(() => ({ rows: [] })),
      view("forecast-13-week-entity-weekly").catch(() => ({ rows: [] })),
      gold("cash_forecast_model_registry"),
    ]);
    const entityForecast = Object.fromEntries(entityFuture.rows.map((r) => [r.entity_id, r]));
    const weeklyByEntity = groupBy(entityWeekly.rows, "entity_id");
    const cashPaths = liq.rows.map((r) => {
      let cash = Number(r.cash_sek);
      const minimum = Number(r.minimum_buffer_sek);
      const points = (weeklyByEntity[r.entity_id] || []).slice().sort((a, b) => a.horizon_week - b.horizon_week).map((w) => {
        cash += Number(w.forecast_net_sek);
        return { week_start: w.week_start, horizon_week: w.horizon_week, cash };
      });
      const low = points.length ? points.reduce((m, p) => (p.cash < m.cash ? p : m)) : null;
      const firstBelow = points.find((p) => p.cash < minimum) || null;
      return { entity_id: r.entity_id, name: String(r.legal_name), cash0: Number(r.cash_sek), minimum, points, low, firstBelow, weeksBelow: points.filter((p) => p.cash < minimum).length };
    });
    const atRisk = cashPaths.filter((p) => p.firstBelow).sort((a, b) => a.firstBelow.horizon_week - b.firstBelow.horizon_week || (a.low.cash - a.minimum) - (b.low.cash - b.minimum));
    const pathChart = (id) => {
      const p = cashPaths.find((x) => x.entity_id === id);
      if (!p || !p.points.length) return `<div class="empty">No weekly forecast is published for this location.</div>`;
      const w0 = p.points[0].week_start;
      const pts = [[-7, p.cash0], ...p.points.map((x) => [daysBetween(w0, x.week_start), x.cash])];
      return lineChart({
        series: [{ cls: "c0", dot: true, points: pts }],
        hlines: [{ y: p.minimum, cls: "cred", label: "Minimum cash required" }],
        xTicks: p.points.filter((_, i) => i % 2 === 0).map((x) => ({ x: daysBetween(w0, x.week_start), label: day(x.week_start) })),
      }) + `<p class="muted">${p.firstBelow ? `Falls below the minimum in week ${p.firstBelow.horizon_week} (${esc(day(p.firstBelow.week_start))}); lowest point ${sek(p.low.cash)} in week ${p.low.horizon_week}.` : `Stays above the minimum for all 13 weeks; lowest point ${sek(p.low.cash)} in week ${p.low.horizon_week}.`}</p>`;
    };
    const defaultPath = (atRisk[0] || cashPaths.slice().sort((a, b) => (a.low?.cash - a.minimum) - (b.low?.cash - b.minimum))[0])?.entity_id;
    const models = Object.entries(groupBy(acc.rows, "model_version")).map(([m, rows]) => ({
      m, obs: sum(rows, "observations"),
    }));
    const activeModel = activeForecastMetrics(registry.rows, acc.rows);
    const modelStatus = Object.fromEntries(registry.rows.map((r) => [r.model_version, r.status]));
    const locations = liq.rows.slice().sort((a, b) => a.headroom_to_buffer_sek - b.headroom_to_buffer_sek);
    const shortfalls = locations.filter((r) => Number(r.headroom_to_buffer_sek) < 0);
    const watch = locations.filter((r) => is(r.liquidity_status, /watch/i));
    const reduced = locations.filter((r) => !is(r.data_confidence, /^high/i));
    const fundingGap = -sum(shortfalls, "headroom_to_buffer_sek");
    const availableSurplus = sum(locations.filter((r) => Number(r.headroom_to_buffer_sek) > 0), "headroom_to_buffer_sek");
    const disputedReceipts = sum(locations, "ar_disputed_sek");
    const openingCash = sum(locations, "cash_sek");
    let centralCash = openingCash; let variance = 0;
    const forecastPoints = future.rows.slice().sort((a, b) => a.horizon_week - b.horizon_week).map((r) => {
      centralCash += Number(r.forecast_amount_sek);
      // Category and weekly errors are treated as independent, so they add in quadrature rather than linearly.
      const half = Number(r.uncertainty_sek ?? (Number(r.forecast_upper_sek) - Number(r.forecast_lower_sek)) / 2);
      variance += half * half;
      const width = Math.sqrt(variance);
      return { ...r, centralCash, lowerCash: centralCash - width, upperCash: centralCash + width };
    });
    const finalCash = forecastPoints.at(-1)?.centralCash ?? sum(locations, "projected_cash_sek");
    const f0 = forecastPoints[0]?.week_start;
    const horizonChart = forecastPoints.length ? lineChart({
      series: [
        { cls: "c0", dot: true, points: forecastPoints.map((r) => [daysBetween(f0, r.week_start), r.centralCash]) },
        { cls: "c2", points: forecastPoints.map((r) => [daysBetween(f0, r.week_start), r.lowerCash]) },
        { cls: "c3", points: forecastPoints.map((r) => [daysBetween(f0, r.week_start), r.upperCash]) },
      ],
      xTicks: forecastPoints.filter((_, i) => i % 2 === 0)
        .map((r) => ({ x: daysBetween(f0, r.week_start), label: day(r.week_start), y: r.centralCash })),
      yFmt: short,
    }) + legend([
      { cls: "c0", label: "Most likely" }, { cls: "c2", label: "Lower estimate" }, { cls: "c3", label: "Upper estimate" },
    ]) : `<div class="empty">The 13-week machine-learning forecast has not been published.</div>`;
    const byModel = groupBy(weekly.rows, "model_version");
    const t0 = weekly.rows.length ? weekly.rows.map((r) => r.week_start).sort()[0] : null;
    const names = Object.keys(byModel).sort();
    const weeks = [...new Set(weekly.rows.map((r) => day(r.week_start)))].sort();
    const modelChart = lineChart({
      series: names.map((m, i) => ({ cls: `c${i % 6}`, dot: true, points: byModel[m].map((r) => [daysBetween(t0, r.week_start), Number(r.mape)]).sort((a, b) => a[0] - b[0]) })),
      xTicks: weeks.length ? [weeks[0], weeks[Math.floor(weeks.length / 2)], weeks.at(-1)].map((w) => ({ x: daysBetween(t0, w), label: w })) : [],
      yFmt: (v) => pct(v, 0),
    }) + legend(names.map((m, i) => ({ cls: `c${i % 6}`, label: m })));
    const outlookChart = hbarChart(locations.slice(0, 12).map((r) => ({
      label: String(r.legal_name).replace(/^Valeron\s+/, "").replace(/\s+Ltd$/, ""),
      value: Number(r.headroom_to_buffer_sek),
    })), { caption: "Amount above or below each location's required minimum cash balance. Locations needing the most support appear first." });
    const priorities = [
      shortfalls.length
        ? `<div class="note bad"><b>Fund ${shortfalls.length} location${shortfalls.length === 1 ? "" : "s"}:</b> ${sek(fundingGap)} is needed to restore minimum cash balances. The group has ${sek(availableSurplus)} above minimum balances elsewhere for treasury to assess.</div>`
        : `<div class="note"><b>No immediate funding gap:</b> all locations are projected to remain above their minimum cash balance.</div>`,
      watch.length
        ? `<div class="note warn"><b>Monitor ${watch.length} location${watch.length === 1 ? "" : "s"}:</b> projected cash remains above the minimum, but with limited room for an adverse change.</div>`
        : "",
      reduced.length
        ? `<div class="note warn"><b>Validate ${reduced.length} location${reduced.length === 1 ? "" : "s"}:</b> stale bank information reduces confidence in the cash outlook.</div>`
        : `<div class="note"><b>Bank information is current:</b> no location has reduced confidence because of a stale bank feed.</div>`,
      disputedReceipts
        ? `<div class="note warn"><b>Challenge disputed receipts:</b> ${sek(disputedReceipts)} of customer invoices are disputed and are not included in expected cash receipts.</div>`
        : "",
    ].filter(Boolean).join("");
    main.innerHTML = `${agentHeader("cash-forecast", liq.watermark, "Shows where cash may fall below the required minimum, why it is happening and what treasury should review")}
      <div class="grid g4">
        ${kpi("Projected group cash", sek(finalCash), forecastPoints.length ? "at the end of the 13-week forecast" : `over the next ${num(locations[0]?.horizon_days)} days`, "neutral")}
        ${kpi("Funding needed", sek(fundingGap), `${shortfalls.length} location${shortfalls.length === 1 ? "" : "s"} below minimum cash`, fundingGap ? "bad" : "")}
        ${kpi("Available group surplus", sek(availableSurplus), "cash above minimum balances", "neutral")}
        ${kpi("Customer receipts disputed", sek(disputedReceipts), "excluded from expected receipts", disputedReceipts ? "warn" : "")}
      </div>
      ${card("13-week group cash outlook", horizonChart, forecastPoints.length ? `Approved ${esc(forecastPoints[0].model_version)} forecast; the outer lines show the range seen in backtesting.` : "")}
      <div class="grid g21">
        ${card("Cash above or below the required minimum", outlookChart)}
        ${card("What treasury should review", priorities)}
      </div>
      ${card("30 Day Location Cash Outlook (SEK)", table(locations, [
        { key: "legal_name", label: "Location" }, { key: "region" },
        { key: "cash_sek", label: "Cash Balance", num: 1, fmt: short }, { key: "ar_expected_sek", label: "Account Receivable Expected", num: 1, fmt: short }, { key: "ar_disputed_sek", label: "Account Receivable Disputed", num: 1, fmt: short },
        { key: "ap_due_sek", label: "Account Payable", num: 1, fmt: short }, { key: "projected_cash_sek", label: "Projected Cash Remaining", num: 1, cls: "strong", fmt: short },
        { key: "minimum_buffer_sek", label: "Minimum Cash Required", num: 1, fmt: short },
        { key: "headroom_to_buffer_sek", label: "Above / (Below) Minimum", num: 1, fmt: (v) => sek(v, true).replace("SEK ", "") },
        { key: "entity_id", label: "13-Week Forecast Net Cash Flow", num: 1, fmt: (v) => (entityForecast[v] ? sek(entityForecast[v].forecast_net_sek, true).replace("SEK ", "") : "–") },
        { key: "entity_id", label: "Forecast Cash at Week 13", num: 1, fmt: (v, r) => (entityForecast[v] ? short(Number(r.cash_sek) + Number(entityForecast[v].forecast_net_sek)) : "–") },
        { key: "liquidity_status", label: "Status", fmt: (v) => badge(v) }, { key: "data_confidence", label: "Forecast Reliability", fmt: (v) => badge(v) },
      ]) + `<p class="muted">All amounts are in SEK, the group reporting currency; m = million, k = thousand. Forecast net cash flow is the sum of the approved 13-week forecast for the location; forecast cash at week 13 is the current cash balance plus that flow. Local-currency amounts are converted at the latest validated rate to SEK on or before the data date (${esc(day(liq.watermark.as_of_date))}), held constant across the 13 weeks (no forward rates).</p>
        ${rates.rows.length ? `<details class="technical"><summary>Exchange rates used (to SEK)</summary><p class="muted">${rates.rows.slice().sort((a, b) => a.currency.localeCompare(b.currency)).map((r) => `${esc(r.currency)} ${Number(r.rate_to_sek).toFixed(4)}`).join(" · ")}</p></details>` : ""}`, "", "spaced")}
            ${card("Weekly cash path by location", `<div class="filters"><select id="path-entity">${cashPaths.slice().sort((a, b) => a.name.localeCompare(b.name)).map((p) => `<option value="${esc(p.entity_id)}"${p.entity_id === defaultPath ? " selected" : ""}>${esc(p.name)}</option>`).join("")}</select></div><div id="path-chart">${defaultPath ? pathChart(defaultPath) : ""}</div><p class="muted">Cash path = today's cash balance plus the forecast net cash flow each week, compared with the location's minimum cash required. It differs from the Shortfall status, which uses known receivables and payables only.</p>`, aiTag("Forecast"))}
      <details class="card technical model-performance">
        <summary>Forecast method performance <span>For forecasting and platform owners</span></summary>
        <p class="muted">Accuracy is 1 minus portfolio WAPE: total absolute forecast error divided by total absolute actual cash flow, in SEK. The headline uses the active model, not the best-scoring candidate. The 30-percentage-point legacy uplift is a business target, not a promotion threshold. ${esc(activeModel?.decision || "")}</p>
        <div class="grid g4">
          ${kpi("Forecast reliability", activeModel ? pct(1 - activeModel.wape) : "–", activeModel ? `Active model: ${esc(activeModel.m)}` : "No active model", "neutral")}
          ${kpi("Forecast tendency", activeModel?.bias == null ? "–" : pct(Math.abs(activeModel.bias)), activeModel?.bias == null ? "Cash-weighted bias unavailable" : activeModel.bias > 0 ? "typically forecasts too high" : "typically forecasts too low", Math.abs(activeModel?.bias ?? 0) > 0.05 ? "warn" : "")}
          ${kpi("Methods compared", String(models.length), `${num(sum(models, "obs"))} past results tested`, "neutral")}
          ${kpi("Locations needing data review", String(reduced.length), "stale bank information lowers reliability", reduced.length ? "warn" : "")}
        </div>
        <div class="grid g21 model-grid">
          ${card("Weekly mean percentage error (MAPE)", modelChart, aiTag())}
          ${card("Performance by method and cash-flow type", table(acc.rows.slice().sort((a, b) => a.wape - b.wape), [{ key: "model_version", label: "Method" }, { key: "model_version", label: "Status", fmt: (v) => esc(modelStatus[v] || (v === "Legacy spreadsheet" ? "Baseline" : "Unknown")) }, { key: "category", label: "Cash-flow type" }, { key: "wape", label: "WAPE", num: 1, fmt: (v) => pct(v) }, { key: "bias", label: "Tendency", num: 1, fmt: (v) => pct(v) }]))}
        </div>
      </details>
      ${agentFooter("cash-forecast")}`;
    await wireAgent(main, "cash-forecast");
    main.querySelector("#path-entity")?.addEventListener("change", (e) => { main.querySelector("#path-chart").innerHTML = pathChart(e.target.value); });
  },

  async intercompany(main) {
    const [liq, policy, autoRows] = await Promise.all([gold("liquidity_position_entity"), api("/policy/checks"), autoApprovals({ proposal_type: "Funding", since_days: 7 })]);
    const L = liq.rows.slice().sort((a, b) => a.headroom_to_buffer_sek - b.headroom_to_buffer_sek);
    const short_ = L.filter((r) => Number(r.headroom_to_buffer_sek) < 0);
    const surplus = L.filter((r) => Number(r.headroom_to_buffer_sek) > 0);
    const shown = [...L.slice(0, 10), ...L.slice(-5).filter((r) => !L.slice(0, 10).includes(r))];
    const horizons = [...new Set(L.map((r) => Number(r.horizon_days)))];
    const headroomPeriod = horizons.length === 1 && Number.isInteger(horizons[0]) && horizons[0] > 0
      ? `projected at day ${horizons[0]} from the data date`
      : "projection horizon varies or is unavailable";
    const rules = policy.checks.filter((c) => ofList(c.appliesTo).some((t) => /funding|\*|all/i.test(t)));
    main.innerHTML = `${agentHeader("intercompany-funding", liq.watermark, "Proposes intercompany loans or sweeps to cover minimum-cash shortfalls from entities with surplus")}
      <div class="grid g4">
        ${kpi("Entities with Cash Shortfall", String(short_.length), "projected below minimum buffer", short_.length ? "bad" : "")}
        ${kpi("Funding gap", sek(sum(short_, "headroom_to_buffer_sek")), "to restore all cash buffers", short_.length ? "bad" : "neutral")}
        ${kpi("Surplus available", sek(sum(surplus, "headroom_to_buffer_sek")), `across ${surplus.length} entities`, "")}
        ${kpi("Watch list", String(L.filter((r) => is(r.liquidity_status, /watch/i)).length), "cash headroom under 25% of buffer", "warn")}
      </div>
      <div class="grid g21">
        ${card(`Headroom to minimum buffer (SEK; ${headroomPeriod}): weakest 10 and strongest 5`, `<p class="muted">Headroom = current cash + expected receipts − payments due − minimum cash buffer</p>` + hbarChart(shown.map((r) => ({ label: r.legal_name.slice(0, 34), value: Number(r.headroom_to_buffer_sek) }))), aiTag())}
        ${card("Funding policy rules", `<p class="muted">Why it matters: these fixed checks make sure every group loan is fairly priced, tax-compliant, private and auditable before a person can approve it, so the AI never decides alone.</p>` + table(rules, [{ key: "ruleId", label: "Rule" }, { key: "ruleId", label: "What it checks", cls: "wide", fmt: (v, r) => `<span class="wrap">${esc(PLAIN_RULES[v] || r.check)}</span>` }, { key: "failAction", label: "If it fails", cls: "nowrap", fmt: (v) => badge(v, "warn") }], { empty: "No funding rules returned." }), `<span class="muted">v${esc(policy.version)}</span>`)}
      </div>
      ${autoApprovalCard(autoRows, "funding")}
      ${card("Entity liquidity", table(L, [
        { key: "legal_name", label: "Entity" }, { key: "region" }, { key: "functional_currency", label: "Ccy" },
        { key: "projected_cash_sek", label: "Projected", num: 1, fmt: short }, { key: "minimum_buffer_sek", label: "Buffer", num: 1, fmt: short },
        { key: "headroom_to_buffer_sek", label: "Headroom", num: 1, fmt: (v) => `<span class="${v < 0 ? "error" : ""}">${short(v)}</span>` },
        { key: "liquidity_status", label: "Status", fmt: (v) => badge(v) }, { key: "data_confidence", label: "Bank-feed status", fmt: (v) => badge(v) },
      ]), "", "spaced")}
      ${agentFooter("intercompany-funding")}`;
    await wireAgent(main, "intercompany-funding");
  },

  async fx(main) {
    const [fx, cp] = await Promise.all([gold("fx_hedge_coverage"), gold("counterparty_exposure")]);
    const R = fx.rows;
    const byCcy = Object.entries(groupBy(R, "currency")).map(([c, rows]) => ({ label: c, a: sum(rows, "gross_exposure_sek"), b: sum(rows, "hedged_sek") }))
      .map((i) => ({ ...i, note: pct(i.b / (i.a || 1), 0) })).sort((x, y) => y.a - x.a);
    const under = R.filter((r) => is(r.policy_status, /under/i));
    const over = R.filter((r) => is(r.policy_status, /over/i));
    const order = (r) => (is(r.policy_status, /under/i) ? 0 : is(r.policy_status, /over/i) ? 1 : 2);
    main.innerHTML = `${agentHeader("fx-hedging", fx.watermark, "Proposes exposure-linked hedges to bring coverage inside policy, within counterparty limits")}
      <div class="grid g4">
        ${kpi("Group hedge ratio", pct(sum(R, "hedged_sek") / (sum(R, "gross_exposure_sek") || 1)), `${sek(sum(R, "gross_exposure_sek"))} gross exposure`, "neutral")}
        ${kpi("Under-hedged", String(under.length), `${sek(sum(under, (r) => r.gross_exposure_sek * r.policy_min - r.hedged_sek - r.pending_hedge_sek))} to policy minimum`, under.length ? "bad" : "")}
        ${kpi("Over-hedged", String(over.length), "above policy maximum", over.length ? "warn" : "")}
        ${kpi("Pending hedges", sek(sum(R, "pending_hedge_sek")), "proposed, awaiting approval or execution", "neutral")}
      </div>
      <div class="grid g2">
        ${card("Exposure vs hedged by currency (SEK)", pairBars(byCcy), aiTag())}
        ${card("Counterparty limit utilisation", table(cp.rows.slice().sort((a, b) => b.utilisation - a.utilisation), [
          { key: "bank_name", label: "Bank" }, { key: "relationship_tier", label: "Tier" }, { key: "total_exposure_sek", label: "Exposure", num: 1, fmt: short },
          { key: "utilisation", label: "Utilisation", fmt: (v) => v == null ? "Unavailable" : `${bar(v, v >= 1 ? "bad" : v >= 0.8 ? "warn" : "")}<small>${pct(v)}</small>` },
          { key: "limit_status", label: "Status", fmt: (v) => badge(v, v === "Invalid limit" ? "bad" : undefined) },
        ]))}
      </div>
      ${card("Hedge coverage by entity and currency", table(R.slice().sort((a, b) => order(a) - order(b) || b.gross_exposure_sek - a.gross_exposure_sek), [
        { key: "entity_id", label: "Entity", fmt: (v) => esc(entityName(v)) }, { key: "currency", label: "Ccy" }, { key: "direction" },
        { key: "gross_exposure_sek", label: "Exposure", num: 1, fmt: short }, { key: "hedged_sek", label: "Hedged", num: 1, fmt: short }, { key: "pending_hedge_sek", label: "Pending", num: 1, fmt: short },
        { key: "hedge_ratio", label: "Ratio", num: 1, fmt: (v) => pct(v, 0) }, { key: "policy_min", label: "Policy", fmt: (v, r) => `${pct(r.policy_min, 0)}–${pct(r.policy_max, 0)}` },
        { key: "next_maturity", label: "Next maturity", fmt: (v) => esc(day(v)) }, { key: "policy_status", label: "Status", fmt: (v) => badge(v) },
      ]), "", "spaced")}
      ${agentFooter("fx-hedging")}`;
    await wireAgent(main, "fx-hedging");
  },

  async "covenants-fees"(main) {
    const [cov, fees, gua] = await Promise.all([gold("covenant_headroom"), gold("bank_fee_exceptions"), gold("guarantee_expiry")]);
    const C = cov.rows.slice().sort((a, b) => a.headroom_pct - b.headroom_pct);
    const open = fees.rows.filter((r) => !is(r.review_status, /cleared|closed|resolved/i));
    const buckets = ["Expired", "Renew now", "Plan renewal", "No action"].map((b, i) => ({ label: b, value: gua.rows.filter((r) => r.expiry_bucket === b).length, cls: ["cred", "c3", "c0", "c4"][i] }));
    main.innerHTML = `${agentHeader("covenant-fee", cov.watermark, "Raises covenant headroom, bank fee dispute and guarantee expiry alerts; it cannot amend facilities or pay fees")}
      <div class="grid g4">
        ${kpi("Covenants compliant", `${C.filter((r) => is(r.derived_status, /compliant/i)).length}/${C.length}`, `${C.filter((r) => is(r.derived_status, /breach/i)).length} breach · ${C.filter((r) => is(r.derived_status, /warning/i)).length} early warning`, C.some((r) => is(r.derived_status, /breach/i)) ? "bad" : "")}
        ${kpi("Tightest headroom", C.length ? pct(C[0].headroom_pct) : "–", C.length ? `${esc(C[0].covenant_type)} · ${esc(C[0].facility_id)}` : "", C.length && C[0].headroom_pct < 0.1 ? "warn" : "neutral")}
        ${kpi("Fee exceptions open", String(open.length), `of ${fees.rows.length} exceptions${fees.rowCount >= 200 ? " (first 200)" : ""}`, open.length ? "warn" : "")}
        ${kpi("Guarantees to act on", String(buckets[0].value + buckets[1].value), `${buckets[0].value} expired · ${buckets[1].value} renew now`, buckets[0].value ? "bad" : buckets[1].value ? "warn" : "")}
      </div>
      ${card("Covenant headroom", table(C, [
        { key: "covenant_id", label: "Covenant" }, { key: "facility_id", label: "Facility" }, { key: "entity_id", label: "Entity", fmt: (v) => esc(entityName(v)) }, { key: "bank_id", label: "Bank" },
        { key: "covenant_type", label: "Type" }, { key: "threshold", num: 1, fmt: (v) => num(v, 2) }, { key: "actual", num: 1, fmt: (v) => num(v, 2) },
        { key: "headroom_pct", label: "Headroom", fmt: (v) => `${bar(Math.max(0, v) / 0.5, v < 0 ? "bad" : v < 0.1 ? "warn" : "")}<small>${pct(v)}</small>` },
        { key: "days_to_next_test", label: "Next test (days)", num: 1 }, { key: "derived_status", label: "Status", fmt: (v) => badge(v) },
      ]), aiTag(), "spaced")}
      <div class="grid g21">
        ${card("Bank fee exceptions", table(fees.rows.slice().sort((a, b) => b.variance_pct - a.variance_pct), [
          { key: "fee_id", label: "Fee" }, { key: "entity_id", label: "Entity", fmt: (v) => esc(entityName(v)) }, { key: "bank_id", label: "Bank" }, { key: "fee_type", label: "Type" }, { key: "currency", label: "Ccy" },
          { key: "expected_fee", label: "Expected", num: 1, fmt: (v) => num(v, 2) }, { key: "charged_fee", label: "Charged", num: 1, fmt: (v) => num(v, 2) },
          { key: "variance_pct", label: "Variance", num: 1, fmt: (v) => pct(v) }, { key: "review_status", label: "Review", fmt: (v) => badge(v) },
        ]))}
        ${card("Guarantee expiry", donut(buckets, String(gua.rows.length)) + table(gua.rows.filter((r) => r.expiry_bucket !== "No action").sort((a, b) => a.days_to_expiry - b.days_to_expiry), [
          { key: "guarantee_id", label: "Guarantee" }, { key: "entity_id", label: "Entity", fmt: (v) => esc(entityName(v)) }, { key: "amount_sek", label: "Amount", num: 1, fmt: short },
          { key: "days_to_expiry", label: "Days", num: 1 }, { key: "expiry_bucket", label: "Bucket", fmt: (v) => badge(v) },
        ]))}
      </div>
      ${agentFooter("covenant-fee")}`;
    await wireAgent(main, "covenant-fee");
  },

  async regulatory(main) {
    const [seeded, live] = await Promise.allSettled([
      gold("emir_submission_status"), api("/executions?emir_only=true"),
    ]);
    const emir = seeded.status === "fulfilled" ? seeded.value : null;
    const E = emir?.rows ?? [];
    const fills = live.status === "fulfilled" ? live.value : [];
    const states = ["Validated", "Pending validation", "Unvalidated (1+ days)"].map((s, i) => ({ label: s, value: E.filter((r) => emirValidationState(r) === s).length, cls: ["c4", "c3", "cred"][i] }));
    const issues = E.filter((r) => emirValidationState(r) !== "Validated").sort((a, b) => b.days_since_execution - a.days_since_execution);
    main.innerHTML = `${agentHeader("regulatory-reporting", emir?.watermark, "Review confirmed hedge fills, T+1 preparation records and existing EMIR data")}
      ${card("EMIR T+1 preparation — confirmed PoV hedge fills", `<p class="muted">Internal records from the execution ledger. The bank is the reporting owner in this simulation. The indicative deadline skips weekends; no repository filing or acknowledgement is simulated.</p>
        <div id="emir-fill-list">${live.status === "rejected" ? `<p class="error">Could not load confirmed hedge fills: ${esc(live.reason.message)}</p>` : table(fills, [
          { key: "report_id", label: "Internal report", fmt: (v) => `<button type="button" class="btn" aria-controls="emir-fill-detail">${esc(v)}</button>` },
          { key: "proposal_id", label: "Hedge" },
          { key: "confirmed_amount", label: "Confirmed notional", fmt: (v, r) => `${esc(r.confirmed_currency)} ${num(v, 2)}` },
          { key: "due_date", label: "Indicative T+1" },
          { key: "reconciliation_status", label: "Reconciliation", fmt: (v) => badge(v) },
          { key: "filing_status", label: "Repository evidence" },
        ], { onClick: true, empty: "No confirmed PoV hedge fills found." })}</div>
        <div id="emir-fill-detail" class="spaced" aria-live="polite"></div><div id="emir-fill-audit"></div>`)}
      ${emir ? `<div class="grid g4 spaced">
        ${kpi("Validated", E.length ? pct(states[0].value / E.length, 0) : "—", `${states[0].value} of ${E.length} reports passed validation`, "")}
        ${kpi("Pending validation", String(states[1].value), "less than one day or age unknown", states[1].value ? "warn" : "")}
        ${kpi("Unvalidated (1+ days)", String(states[2].value), "not a filing status", states[2].value ? "bad" : "")}
        ${kpi("Validation issues", String(issues.length), "reports that have not passed validation", issues.length ? "warn" : "")}
      </div>
      <div class="grid g21">
        ${card("Validation issues (oldest first)", table(issues, [
          { key: "report_id", label: "Report" }, { key: "trade_id", label: "Trade" }, { key: "uti", label: "UTI" }, { key: "asset_class", label: "Asset class" },
          { key: "notional_amount", label: "Notional", num: 1, fmt: (v, r) => `${esc(r.notional_currency)} ${num(v)}` }, { key: "validation_status", label: "Validation", fmt: (v) => badge(v) },
          { key: "days_since_execution", label: "Days", num: 1 }, { key: "submission_state", label: "Validation state", fmt: (_, r) => badge(emirValidationState(r)) },
        ], { empty: "No validation issues." }), aiTag())}
        ${card("Validation state", donut(states, String(E.length)) + `<div class="note warn">Validated is not submitted or accepted. Repository submission and acceptance are not tracked in this PoV.</div>`)}
      </div>
      ${card("All EMIR reports (seeded data)", `<div id="emir-report-list">${table(E, [
        { key: "report_id", label: "Report", fmt: (v) => `<button type="button" class="btn" aria-controls="emir-report-detail">${esc(v)}</button>` },
        { key: "trade_id", label: "Trade" }, { key: "contract_type", label: "Contract" }, { key: "report_status", label: "Report status", fmt: (v) => badge(v) },
        { key: "validation_status", label: "Validation", fmt: (v) => badge(v) }, { key: "days_since_execution", label: "Days", num: 1 },
        { key: "submission_state", label: "Validation state", fmt: (_, r) => badge(emirValidationState(r)) },
      ], { onClick: true })}</div><div id="emir-report-detail" class="spaced" aria-live="polite">
        <p class="muted">Select a report to see its trade, notional and validation details.</p></div>`, "", "spaced")}`
        : `<p class="error">Could not load the seeded EMIR reports: ${esc(seeded.reason.message)}</p>`}
      ${agentFooter("regulatory-reporting")}`;
    bindRows(main.querySelector("#emir-fill-list"), fills, (row) => {
      const detail = main.querySelector("#emir-fill-detail");
      const audit = main.querySelector("#emir-fill-audit");
      audit.innerHTML = "";
      const fields = [
        ["Execution", row.execution_id], ["Entity", entityName(row.entity_id)], ["Bank", row.counterparty],
        ["Bank execution reference", row.bank_reference], ["Instrument", row.instrument],
        ["Recorded trade date", row.trade_date], ["Confirmed at (UTC)", row.confirmed_at],
        ["Confirmed value date", row.confirmed_value_date], ["Bank fill status", row.fill_status],
        ["Reporting owner", row.reporting_owner],
        ["UTI", row.xml_download_available ? "Synthetic UTI in the demo XML" : "Not available"],
        ["Reconciliation evidence", row.reconciliation_evidence_uri],
      ];
      detail.innerHTML = `<h4>${esc(row.report_id)}</h4><dl class="kv">${
        fields.map(([label, value]) => `<dt>${label}</dt><dd class="wrap">${esc(value || "Not recorded")}</dd>`).join("")
      }</dl>${row.reconciliation_status === "Break" ? `<p class="note warn">Resolve the reconciliation break before using this record for reporting.</p>` : ""}
        <button type="button" class="btn" data-audit>Show linked audit evidence</button>
        ${row.xml_download_available ? `<button type="button" class="btn" data-emir-xml>Download ISO 20022 XML (simulation)</button>
          <span role="status" data-xml-status></span>` : `<p class="muted">XML is available only for identifiable bank-simulator fills that reconcile without a break.</p>`}`;
      detail.querySelector("[data-audit]").addEventListener("click", () => {
        const target = document.createElement("div");
        audit.replaceChildren(target);
        showProposal(row.proposal_id, target, true);
      });
      detail.querySelector("[data-emir-xml]")?.addEventListener("click", async (event) => {
        const button = event.currentTarget;
        const status = detail.querySelector("[data-xml-status]");
        button.disabled = true;
        status.textContent = "";
        try {
          const xml = await api(`/executions/${encodeURIComponent(row.execution_id)}/emir.xml`, { rawText: true });
          const url = URL.createObjectURL(new Blob([xml], { type: "application/xml" }));
          const link = document.createElement("a");
          link.href = url;
          link.download = `${row.report_id}-SIMULATION-NOT-FOR-FILING.xml`;
          link.click();
          setTimeout(() => URL.revokeObjectURL(url), 1000);
        } catch (error) {
          status.textContent = `XML download failed: ${error.message}`;
        } finally {
          button.disabled = false;
        }
      });
    });
    if (emir) bindRows(main.querySelector("#emir-report-list"), E, (row) => {
      main.querySelector("#emir-report-detail").innerHTML = emirReportDetail(row);
    });
    await wireAgent(main, "regulatory-reporting");
  },

  async agents(main) {
    const agents = await api("/agents");
    main.innerHTML = `${topbar("Agent Console", "Choose a treasury specialist, start from a suggested question and receive a decision-ready briefing. Recommendations still require the normal policy and approval checks.", `<span class="pill dark">${agents.length} specialists</span>`)}
      <div class="grid g2">${agents.map((a) => {
        const meta = AGENTS[a.name] || { icon: "✦", level: "", mode: "", route: "agents", title: a.name };
        return card(`${esc(meta.icon)} ${esc(meta.title)} ${aiTag("AI-assisted")}`, `<p>${esc(a.description)}</p>
          <dl class="kv"><dt>Role</dt><dd>${esc(meta.mode)}</dd><dt>Uses</dt><dd>Approved treasury data</dd><dt>Can act?</dt><dd>${badge("No — review required", "ok")}</dd></dl>
          <details class="technical"><summary>Technical details</summary><dl class="kv"><dt>Model</dt><dd>${esc(a.model)}</dd><dt>Approved data products</dt><dd>${a.products.map(esc).join(", ")}</dd><dt>Permitted record types</dt><dd>${a.proposalTypes.map(esc).join(", ")}</dd><dt>Autonomy class</dt><dd>${esc(meta.level)}</dd></dl></details>
          ${runPanel(a.name)}`, `<a href="#/${esc(meta.route)}">Open →</a>`);
      }).join("")}</div>`;
    main.querySelectorAll(".grid.g2 > .card").forEach((element, index) => {
      if (agents[index]) element.dataset.tourAgent = agents[index].name;
    });
    wireRuns(main);
  },

  async governance(main) {
    const [agents, policy, props] = await Promise.all([api("/agents"), api("/policy/checks"), proposals()]);
    const decided = props.filter((p) => approvedish(p) || p.status === "Rejected");
    main.innerHTML = `${topbar("Governance &amp; Audit", "Autonomy boundaries, segregation of duties, the immutable proposal trail and the deterministic policy rules", `<span class="pill">Policy v${esc(policy.version)}</span><span class="pill ok">Agents moving money: 0</span>`)}
      <div class="grid g4">
        ${kpi("Proposals logged", String(props.length), "every agent output, including abstentions", "neutral")}
        ${kpi("Human decisions", String(decided.length), `${props.filter(approvedish).length} approved · ${props.filter((p) => p.status === "Rejected").length} rejected`, "neutral")}
        ${kpi("Stopped by policy", String(props.filter((p) => /PolicyRejected|Blocked/.test(p.status)).length), "before reaching a person", "neutral")}
        ${kpi("Policy rules", String(policy.checks.length), "deterministic, versioned, outside the model", "neutral")}
      </div>
      <div class="grid g2">
        ${card("Autonomy matrix", table(agents, [
          { key: "name", label: "Agent", fmt: (v) => `${esc(agentTitle(v))} ${aiTag()}` }, { key: "level", label: "Level", fmt: (v, r) => esc(AGENTS[r.name]?.level || "") },
          { key: "mode", label: "May", fmt: (v, r) => esc(AGENTS[r.name]?.mode || "") }, { key: "proposalTypes", label: "Proposes", fmt: (v) => v.map(esc).join(", ") },
          { key: "x", label: "Moves money", fmt: () => badge("Never directly", "ok") },
        ], { noScroll: true }))}
        ${card("Segregation of duties", table([
          { who: "Treasury agents (Foundry, managed identity)", can: "Read allowlisted Gold through the agent gateway; submit proposals", cannot: "Approve, execute, or reach the TMS or banks" },
          { who: "Treasury.Viewer", can: "View cockpit, proposals and evidence", cannot: "Decide on proposals" },
          { who: "Delegated authority (policy engine, DA-LIMIT-01)", can: "Auto-approve Funding up to SEK 5m and Hedges up to SEK 100m once every policy rule and funding guardrail passes (loans above SEK 2.5m also raise a Treasury alert; SEK 10m daily cap per borrower); each decision is written to the immutable archive", cannot: "Approve above the limits, approve anything that was routed, blocked or rejected, or execute" },
          { who: "Treasury.Approver", can: "Approve or reject (a comment is required to reject)", cannot: "Execute directly or edit amounts" },
          { who: "Execution workflow (deterministic)", can: "Send approved instructions to the TMS through the private execution gateway", cannot: "Act on anything not approved, or change the approved instruction" },
          { who: "Reconciliation service", can: "Match TMS and bank confirmations to approvals", cannot: "Approve or initiate payments" },
        ], [{ key: "who", label: "Actor" }, { key: "can", label: "Can", fmt: (v) => `<span class="wrap">${esc(v)}</span>` }, { key: "cannot", label: "Cannot", fmt: (v) => `<span class="wrap">${esc(v)}</span>` }], { noScroll: true }))}
      </div>
      <div class="grid g21">
        ${card("Audit trail", `<div class="filters"><select id="g-agent"><option value="">All agents</option>${Object.entries(AGENTS).map(([n, a]) => `<option value="${esc(n)}">${esc(a.title)}</option>`).join("")}</select>
          <select id="g-status"><option value="">All statuses</option>${[...new Set(props.map((p) => p.status))].sort().map((s) => `<option>${esc(s)}</option>`).join("")}</select></div><div id="trail"></div>`)}
        <div class="card" id="g-detail"><h3>Record</h3><p class="muted">Select a proposal to see its policy decisions, cited evidence and approval record.</p></div>
      </div>
      ${card("Executions &amp; reconciliation", `<p class="muted">Approved Funding and Hedge proposals after deterministic pre-execution checks, the instruction sent to the bank/TMS through the private execution gateway, and the three-way match of the bank confirmation.</p><div id="execs"><p class="muted">Loading&hellip;</p></div>`, "", "spaced")}
      ${card("Deterministic policy rules", table(policy.checks, [
        { key: "ruleId", label: "Rule" }, { key: "appliesTo", label: "Applies to", fmt: (v) => ofList(v).map(esc).join(", ") },
        { key: "check", label: "Check", fmt: (v) => `<span class="wrap">${esc(v)}</span>` }, { key: "failAction", label: "On fail", fmt: (v) => badge(v, /block|reject/i.test(v) ? "bad" : "warn") },
      ]), "", "spaced")}`;
    const render = () => {
      const a = $("#g-agent").value;
      const s = $("#g-status").value;
      const rows = props.filter((p) => (!a || p.agent_name === a) && (!s || p.status === s));
      $("#trail").innerHTML = proposalTable(rows);
      bindRows($("#trail"), rows, (r) => showProposal(r.proposal_id, $("#g-detail")));
    };
    $("#g-agent").addEventListener("change", render);
    $("#g-status").addEventListener("change", render);
    render();
    api("/executions?limit=100").then((rows) => {
      $("#execs").innerHTML = table(rows, [
        { key: "execution_id", label: "Execution" }, { key: "proposal_type", label: "Type" },
        { key: "instruction", label: "Instruction", fmt: (i) => `${esc(i.instrumentType)} ${esc(i.currency)} ${num(i.amount, 0)}` },
        { key: "instruction", label: "Counterparty", fmt: (i) => esc(i.counterpartyName || i.counterparty) },
        { key: "bank_reference", label: "Bank ref" }, { key: "status", fmt: (v) => badge(v) },
        { key: "reconciliation_status", label: "Reconciliation", fmt: (v, r) => (v ? `${badge(v)} <span class="muted">#${esc(r.reconciliation_attempt)}</span>` : "–") },
        { key: "differences", label: "Differences", fmt: (v) => `<span class="wrap">${diffs(v)}</span>` },
      ], { onClick: true, empty: "Nothing executed yet. Approve a Funding or Hedge proposal to start the execution lane." });
      bindRows($("#execs"), rows, (r) => showProposal(r.proposal_id, $("#g-detail")));
    }).catch((e) => { $("#execs").innerHTML = `<p class="error">${esc(e.message)}</p>`; });
  },
};

const ts = (v) => esc(String(v ?? "").slice(0, 19).replace("T", " "));
const diffs = (list) => (list || []).map((d) => `${esc(d.field)}: ${esc(d.instructed)} → ${esc(d.confirmed)}${d.unfilled ? ` (unfilled ${esc(d.unfilled)})` : ""}`).join("; ") || "–";

function executionTrail(p) {
  const v = p.validation;
  if (!v) return approvedish(p) ? `<h4>Execution</h4><p class="muted">Awaiting the deterministic pre-execution checks.</p>` : "";
  const i = p.execution?.instruction || v.instruction || {};
  const parts = [`<h4>Pre-execution checks ${badge(v.outcome)}</h4>
    ${table(v.decisions, [{ key: "rule_id", label: "Rule" }, { key: "outcome", fmt: (x) => badge(x) }, { key: "detail", fmt: (x) => `<span class="wrap">${esc(friendlyEntityText(x))}</span>` }], { noScroll: true })}
    <p class="muted">Checked ${ts(v.checked_at)} · evidence ${esc(v.evidence_uri)}</p>`];
  if (v.instruction) {
    parts.push(`<h4>Instruction (built by code, not the agent)</h4><dl class="kv"><dt>Execution</dt><dd>${esc(i.executionId)}</dd><dt>Instrument</dt><dd>${esc(i.instrumentType)}</dd>
      <dt>Amount</dt><dd>${esc(i.currency)} ${num(i.amount, 2)} (${sek(i.amountSek)})</dd><dt>Counterparty</dt><dd>${esc(i.counterpartyName || i.counterparty)}</dd>
      <dt>Value date</dt><dd>${esc(i.valueDate)}${i.maturityDate ? ` → ${esc(i.maturityDate)}` : ""}</dd><dt>SHA-256</dt><dd class="wrap">${esc(v.instruction_sha256)}</dd></dl>`);
  }
  if (p.execution) {
    const e = p.execution;
    parts.push(`<h4>Bank submission ${badge(e.status)}</h4><p>Bank reference <b>${esc(e.bank_reference || "–")}</b> · submitted ${ts(e.submitted_at)}</p>
      ${table(p.reconciliations, [{ key: "attempt", label: "Check", num: true }, { key: "status", fmt: (x) => badge(x) }, { key: "checked_at", label: "At", fmt: (x) => ts(x) },
        { key: "differences", label: "Differences", fmt: (x) => `<span class="wrap">${diffs(x)}</span>` }], { noScroll: true, empty: "Waiting for the bank confirmation." })}`);
  }
  return parts.join("");
}

async function showProposal(id, target, asCard = false) {
  target.innerHTML = `${asCard ? `<div class="card spaced">` : ""}<p class="muted">Loading ${esc(id)}&hellip;</p>${asCard ? "</div>" : ""}`;
  try {
    const p = await api(`/proposals/${encodeURIComponent(id)}`);
    const prov = p.payload?.provenance || {};
    const canDecide = isApprover() && p.status === "PendingApproval";
    const note = p.status === "Informational";
    const html = `<h3><span>${note ? "Forecast note" : "Recommendation"} ${esc(p.proposal_id)}</span>${badge(note ? "Informational · nothing to approve" : p.status, note ? "" : undefined)}</h3>
      <div class="note"><b>${note ? "Summary" : "Why this was raised"}</b> ${aiTag("AI-assisted")}<p>${esc(friendlyEntityText(p.rationale))}</p></div>
      <dl class="kv"><dt>${note ? "Type" : "Recommendation"}</dt><dd>${esc(PROPOSAL_LABELS[p.proposal_type] || p.proposal_type)}</dd><dt>Entities</dt><dd>${entities(p) || "–"}</dd>${note ? "" : `<dt>Amounts</dt><dd>${amounts(p) || "–"}</dd>
        <dt>Confidence</dt><dd>${num(p.confidence, 2)}</dd>`}<dt>Data as of</dt><dd>${esc(day(p.data_as_of))}</dd><dt>Received</dt><dd>${esc(String(p.received_at).slice(0, 19).replace("T", " "))}</dd></dl>
      <h4>${note ? "Checks run" : "Checks before approval"}</h4>${table(p.policyDecisions, [{ key: "rule_id", label: "Check" }, { key: "outcome", fmt: (v) => badge(v) }, { key: "detail", label: "What was checked", fmt: (v) => `<span class="wrap">${esc(friendlyEntityText(v))}</span>` }], { noScroll: true, empty: "No policy decisions recorded." })}
      <h4>Supporting records</h4>${table(p.payload?.evidenceReferences || [], [{ key: "table", label: "Data source" }, { key: "recordId", label: "Record", fmt: (v) => esc(friendlyEntityText(v)) }, { key: "watermark", label: "Data as of", fmt: (v) => esc(day(v)) }], { noScroll: true, empty: "No evidence cited." })}
      ${p.approval ? `<h4>Decision</h4><p>${badge(p.approval.decision)} by ${p.approval.approver_pseudonym === "SVC-DELEGATED-AUTHORITY" ? "delegated authority (auto-approved within policy limits)" : esc(p.approval.approver_pseudonym)} at ${esc(String(p.approval.decided_at).slice(0, 19).replace("T", " "))}</p><p class="muted">Evidence: ${esc(p.approval.evidence_uri)}</p>` : ""}
      ${executionTrail(p)}
      ${canDecide ? `<h4>Your decision</h4><textarea id="comment" placeholder="Comment (required to reject)"></textarea>
        <div class="actions"><button class="btn primary" id="approve">Approve</button><button class="btn danger" id="reject">Reject</button><span id="msg"></span></div>
        <p class="muted">Approving records your decision and evidence; the controlled execution process then acts on the approved instruction. The specialist cannot move money.</p>` : ""}
      <details class="technical"><summary>Data &amp; controls</summary><dl class="kv"><dt>Specialist</dt><dd>${esc(agentTitle(p.agent_name))}</dd><dt>Agent version</dt><dd>${esc(prov.agentVersion)}</dd><dt>Model deployment</dt><dd>${esc(prov.modelDeployment)}</dd></dl>
        <details><summary>Full technical record</summary><pre>${esc(friendlyEntityText(JSON.stringify(p.payload, null, 2)))}</pre></details></details>`;
    target.innerHTML = asCard ? `<div class="card spaced">${html}</div>` : html;
    if (canDecide) {
      const decide = async (decision) => {
        const comment = target.querySelector("#comment").value.trim();
        if (decision === "Rejected" && !comment) { target.querySelector("#msg").innerHTML = `<span class="error">Add a comment to reject.</span>`; return; }
        target.querySelector("#approve").disabled = target.querySelector("#reject").disabled = true;
        try {
          await api(`/proposals/${encodeURIComponent(id)}/decision`, { method: "POST", body: JSON.stringify({ decision, comment }) });
          await showProposal(id, target, asCard);
          refreshBadge();
        } catch (e) {
          target.querySelector("#msg").innerHTML = `<span class="error">${esc(e.message)}</span>`;
          target.querySelector("#approve").disabled = target.querySelector("#reject").disabled = false;
        }
      };
      target.querySelector("#approve").addEventListener("click", () => decide("Approved"));
      target.querySelector("#reject").addEventListener("click", () => decide("Rejected"));
    }
  } catch (e) { target.innerHTML = `<p class="error">${esc(e.message)}</p>`; }
}

async function refreshBadge() {
  try {
    const n = (await api("/proposals?status=PendingApproval&limit=500")).length;
    $("#pending-badge").hidden = n === 0;
    $("#pending-badge").textContent = n;
    $("#bell-dot").hidden = n === 0;
  } catch { /* badge is best-effort */ }
}

async function route() {
  const name = (location.hash.replace(/^#\//, "") || "cockpit").split("?")[0];
  const key = pages[name] ? name : "cockpit";
  document.querySelectorAll(".sidebar a").forEach((a) => a.classList.toggle("active", a.getAttribute("href") === `#/${key}`));
  $("#crumb").textContent = TITLES[key];
  document.title = `${TITLES[key]} · Valeron Treasury`;
  $("#search").value = "";
  if (!account) return;
  const main = $("#main");
  main.dataset.route = "";
  main.innerHTML = `<p class="muted">Loading&hellip;</p>`;
  try {
    await ensureEntityDirectory();
    await pages[key](main);
  } catch (e) {
    main.innerHTML = `${topbar(esc(TITLES[key]), "")}<div class="note bad"><b>Could not load data.</b> ${esc(e.message)}</div>${/503|unavailable/i.test(e.message) ? `<p class="muted">The treasury data service may be paused outside demo windows.</p>` : ""}`;
  }
  main.dataset.route = key;
}

function filterRows() {
  const q = $("#search").value.trim().toLowerCase();
  $("#main").querySelectorAll("tbody tr").forEach((tr) => { tr.hidden = q !== "" && !tr.textContent.toLowerCase().includes(q); });
}

async function start() {
  new MutationObserver(() => applyWidths($("#main"))).observe($("#main"), { childList: true, subtree: true });
  $("#search").addEventListener("input", filterRows);
  wireTour();
  config = await (await fetch("config.json")).json();
  $("#env").textContent = `● ${config.environment || "PoV"}`;
  pca = new msal.PublicClientApplication({
    auth: { clientId: config.clientId, authority: `https://login.microsoftonline.com/${config.tenantId}`, redirectUri: config.redirectUri },
    cache: { cacheLocation: "sessionStorage" },
  });
  await pca.initialize();
  const result = await pca.handleRedirectPromise();
  account = result?.account || pca.getAllAccounts()[0];
  $("#signin").addEventListener("click", () => pca.loginRedirect({ scopes: [config.apiScope] }));
  if (account) {
    pca.setActiveAccount(account);
    me = await api("/me");
    const initials = String(account.name || account.username || "?").split(/[\s@.]+/).filter(Boolean).slice(0, 2).map((s) => s[0].toUpperCase()).join("");
    const role = isApprover() ? "Treasurer · Approver" : "Treasury · Viewer";
    $("#user").innerHTML = `<div class="avatar">${esc(initials)}</div><div>${esc(account.name || account.username)}<br><small>${esc(role)} · ${esc(me.pseudonym)}</small></div><button class="btn sm" id="signout">Sign out</button>`;
    $("#signout").addEventListener("click", () => pca.logoutRedirect({ account }));
    $("#guided-tour").hidden = false;
    refreshBadge();
  }
  window.addEventListener("hashchange", route);
  await route();
  if (account && !tourSeen()) startTour();
}

start().catch((e) => { $("#main").innerHTML = `<div class="note bad">${esc(e.message)}</div>`; });
