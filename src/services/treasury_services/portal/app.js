/* Valeron Treasury Control Tower: presentation only. All data and decisions go through the Control API
   with the signed-in user's Entra token (ADR 0007). Nothing of record is stored in the browser. */
"use strict";

let config;
let pca;
let account;
let me = { roles: [] };

const $ = (sel) => document.querySelector(sel);
const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const num = (v, d = 0) => (v === null || v === undefined || v === "" ? "" : Number(v).toLocaleString("en-GB", { maximumFractionDigits: d, minimumFractionDigits: d }));
const pct = (v) => (v === null || v === undefined ? "" : `${(Number(v) * 100).toFixed(1)}%`);
const BAD = /shortfall|breach|overdue|under-hedged|over-hedged|over limit|rejected|blocked|expired|lapsed|fail/i;
const WARN = /watch|warning|pending|routed|stale|above|renew|review/i;
const GOOD = /healthy|compliant|within|submitted|approved|ok|pass|accepted/i;

function pill(v) {
  const s = String(v ?? "");
  const cls = BAD.test(s) ? "bad" : WARN.test(s) ? "warn" : GOOD.test(s) ? "good" : "";
  return `<span class="pill ${cls}">${esc(s)}</span>`;
}

function table(rows, columns, opts = {}) {
  if (!rows || !rows.length) return `<p class="muted">No rows.</p>`;
  const head = columns.map((c) => `<th>${esc(c.label || c.key)}</th>`).join("");
  const body = rows.map((r, i) => {
    const cells = columns.map((c) => {
      const raw = r[c.key];
      const html = c.fmt ? c.fmt(raw, r) : esc(raw);
      return `<td class="${c.num ? "num" : ""}">${html}</td>`;
    }).join("");
    return `<tr ${opts.onClick ? `class="click" data-i="${i}"` : ""}>${cells}</tr>`;
  }).join("");
  return `<div class="scroll"><table><thead><tr>${head}</tr></thead><tbody>${body}</tbody></table></div>`;
}

function bindRows(container, rows, handler) {
  container.querySelectorAll("tr.click").forEach((tr) => tr.addEventListener("click", () => handler(rows[Number(tr.dataset.i)])));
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

async function api(path, options = {}) {
  const response = await fetch(`${config.apiBase}${path}`, {
    ...options,
    headers: { Authorization: `Bearer ${await token()}`, "Content-Type": "application/json", ...(options.headers || {}) },
  });
  const text = await response.text();
  const body = text ? JSON.parse(text) : null;
  if (!response.ok) throw new Error(body?.detail ? (typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail)) : `HTTP ${response.status}`);
  return body;
}

const gold = (product, params = {}) => api(`/gold/${product}?${new URLSearchParams({ top: 200, ...params })}`);
const isApprover = () => me.roles.includes("Treasury.Approver");

// ---------- pages ----------

const pages = {
  async cockpit(main) {
    const [liq, pending, cov, emir] = await Promise.all([
      gold("liquidity_position_entity"), api("/proposals?status=PendingApproval"),
      gold("covenant_headroom"), gold("emir_submission_status"),
    ]);
    const count = (rows, f, v) => rows.filter((r) => String(r[f]).toLowerCase().startsWith(v)).length;
    main.innerHTML = `
      <h1>Cockpit</h1><p class="muted">Data as of ${esc(liq.watermark.as_of_date)} (Gold run ${esc(liq.watermark.gold_run_id)})</p>
      <div class="cards">
        <div class="card"><div class="k">Entities in shortfall</div><div class="v">${count(liq.rows, "liquidity_status", "shortfall")}</div></div>
        <div class="card"><div class="k">Entities on watch</div><div class="v">${count(liq.rows, "liquidity_status", "watch")}</div></div>
        <div class="card"><div class="k">Proposals awaiting approval</div><div class="v">${pending.length}</div></div>
        <div class="card"><div class="k">Covenants in early warning or breach</div><div class="v">${cov.rows.filter((r) => !/compliant/i.test(r.derived_status)).length}</div></div>
        <div class="card"><div class="k">EMIR reports overdue</div><div class="v">${count(emir.rows, "submission_state", "overdue")}</div></div>
      </div>
      <h2>Liquidity by entity</h2>
      ${table(liq.rows, [
        { key: "entity_id" }, { key: "legal_name", label: "Entity" }, { key: "region" },
        { key: "projected_cash_sek", label: "Projected cash (SEK)", num: 1, fmt: (v) => num(v) },
        { key: "headroom_to_buffer_sek", label: "Headroom to buffer (SEK)", num: 1, fmt: (v) => num(v) },
        { key: "liquidity_status", label: "Status", fmt: pill }, { key: "data_confidence", label: "Data confidence", fmt: pill },
      ])}
      ${config.powerBiReportUrl ? `<h2>Control tower report <span class="muted">(Power BI, user-owns-data)</span></h2>
        <iframe class="report" title="Treasury control tower" src="${esc(config.powerBiReportUrl)}" allowfullscreen></iframe>` : ""}`;
  },

  async approvals(main) {
    const rows = await api("/proposals?status=PendingApproval");
    main.innerHTML = `<h1>Approvals</h1>
      <p class="muted">Proposals that passed deterministic policy checks. Approving writes the ledger and immutable evidence, then hands off to the workflow. ${isApprover() ? "" : "<b>You have read-only access.</b>"}</p>
      <div id="list"></div><div id="detail"></div>`;
    $("#list").innerHTML = proposalTable(rows);
    bindRows($("#list"), rows, (r) => showProposal(r.proposal_id, $("#detail")));
  },

  async agents(main) {
    const agents = await api("/agents");
    main.innerHTML = `<h1>Agents</h1><p class="muted">Each agent reads only its allowlisted Gold products and can only submit proposals. Runs take up to three minutes.</p>
      ${agents.map((a) => `<div class="panel"><div class="row"><b>${esc(a.name)}</b><span class="ai">AI</span><span class="muted">${esc(a.model)}</span></div>
        <p>${esc(a.description)}</p><p class="muted">Reads: ${a.products.map(esc).join(", ")} &middot; Proposes: ${a.proposalTypes.map(esc).join(", ")}</p>
        <div class="row"><input id="task-${esc(a.name)}" placeholder="Optional instruction, e.g. focus on ENT007"><button class="primary" data-run="${esc(a.name)}">Run</button></div>
        <div id="out-${esc(a.name)}"></div></div>`).join("")}`;
    main.querySelectorAll("button[data-run]").forEach((b) => b.addEventListener("click", async () => {
      const name = b.dataset.run;
      const out = $(`#out-${CSS.escape(name)}`);
      b.disabled = true;
      out.innerHTML = `<p class="muted">Running&hellip;</p>`;
      try {
        const r = await api(`/agents/${encodeURIComponent(name)}/runs`, { method: "POST", body: JSON.stringify({ task: $(`#task-${CSS.escape(name)}`).value }) });
        out.innerHTML = `<p><span class="ai">AI-generated</span> ${esc(r.agent)} v${esc(r.agentVersion)} &middot; data as of ${esc(r.dataAsOf)} &middot; read ${r.tablesRead.map(esc).join(", ")}</p>
          <p>${esc(r.summary)}</p>${table(r.proposals, [{ key: "proposalId" }, { key: "proposalType" }, { key: "abstained" }])}
          <p class="muted">Policy results appear in Governance &amp; Audit within a few seconds.</p>`;
      } catch (e) { out.innerHTML = `<p class="error">${esc(e.message)}</p>`; }
      b.disabled = false;
    }));
  },

  async "cash-forecast"(main) {
    const [models, detail] = await Promise.all([gold("agg_forecast_model_accuracy"), gold("fact_cash_forecast_accuracy")]);
    main.innerHTML = `<h1>Cash Forecast</h1><h2>Model accuracy</h2>
      ${table(models.rows, [{ key: "model_version" }, { key: "category" }, { key: "observations", num: 1 },
        { key: "wape", label: "WAPE", num: 1, fmt: pct }, { key: "mape", label: "MAPE", num: 1, fmt: pct }, { key: "bias", num: 1, fmt: pct }])}
      <h2>Forecast versus actual (latest 200)</h2>
      ${table(detail.rows, [{ key: "entity_id" }, { key: "week_start" }, { key: "category" }, { key: "currency" },
        { key: "forecast_amount_local", label: "Forecast", num: 1, fmt: (v) => num(v) }, { key: "actual_amount_local", label: "Actual", num: 1, fmt: (v) => num(v) },
        { key: "abs_pct_error", label: "Abs % error", num: 1, fmt: pct }, { key: "confidence", fmt: pill }])}`;
  },

  async intercompany(main) {
    const liq = await gold("liquidity_position_entity");
    main.innerHTML = `<h1>Intercompany</h1><p class="muted">Funding needs against each entity's minimum buffer over a ${esc(liq.rows[0]?.horizon_days)}-day horizon.</p>
      ${table(liq.rows, [{ key: "entity_id" }, { key: "legal_name", label: "Entity" }, { key: "functional_currency", label: "Ccy" },
        { key: "cash_sek", label: "Cash", num: 1, fmt: (v) => num(v) }, { key: "ar_expected_sek", label: "AR expected", num: 1, fmt: (v) => num(v) },
        { key: "ap_due_sek", label: "AP due", num: 1, fmt: (v) => num(v) }, { key: "minimum_buffer_sek", label: "Min buffer", num: 1, fmt: (v) => num(v) },
        { key: "headroom_to_buffer_sek", label: "Headroom", num: 1, fmt: (v) => num(v) }, { key: "liquidity_status", label: "Status", fmt: pill },
        { key: "stale_accounts", label: "Stale accounts", num: 1 }])}`;
  },

  async fx(main) {
    const [cov, cp] = await Promise.all([gold("fx_hedge_coverage"), gold("counterparty_exposure")]);
    main.innerHTML = `<h1>FX</h1><h2>Hedge coverage versus policy</h2>
      ${table(cov.rows, [{ key: "entity_id" }, { key: "currency" }, { key: "direction" },
        { key: "gross_exposure_sek", label: "Exposure (SEK)", num: 1, fmt: (v) => num(v) }, { key: "hedged_sek", label: "Hedged (SEK)", num: 1, fmt: (v) => num(v) },
        { key: "hedge_ratio", label: "Ratio", num: 1, fmt: pct }, { key: "policy_min", label: "Min", num: 1, fmt: pct }, { key: "policy_max", label: "Max", num: 1, fmt: pct },
        { key: "policy_status", label: "Status", fmt: pill }])}
      <h2>Counterparty exposure</h2>
      ${table(cp.rows, [{ key: "bank_name", label: "Bank" }, { key: "relationship_tier", label: "Tier" },
        { key: "total_exposure_sek", label: "Exposure (SEK)", num: 1, fmt: (v) => num(v) }, { key: "limit_sek", label: "Limit (SEK)", num: 1, fmt: (v) => num(v) },
        { key: "utilisation", num: 1, fmt: pct }, { key: "limit_status", label: "Status", fmt: pill }])}`;
  },

  async "covenants-fees"(main) {
    const [cov, fees, gte] = await Promise.all([gold("covenant_headroom"), gold("bank_fee_exceptions"), gold("guarantee_expiry")]);
    main.innerHTML = `<h1>Covenants &amp; Fees</h1>
      <p class="muted">Covenant warnings may be inside information (MAR): agent alerts route to the Disclosure Committee only.</p>
      <h2>Covenant headroom</h2>
      ${table(cov.rows, [{ key: "covenant_id" }, { key: "facility_id" }, { key: "entity_id" }, { key: "covenant_type", label: "Type" },
        { key: "threshold", num: 1, fmt: (v) => num(v, 2) }, { key: "actual", num: 1, fmt: (v) => num(v, 2) }, { key: "headroom_pct", label: "Headroom", num: 1, fmt: (v) => num(v, 1) + "%" },
        { key: "derived_status", label: "Status", fmt: pill }, { key: "days_to_next_test", label: "Days to test", num: 1 }])}
      <h2>Bank fee exceptions</h2>
      ${table(fees.rows, [{ key: "fee_id" }, { key: "bank_id" }, { key: "entity_id" }, { key: "fee_type" }, { key: "currency" },
        { key: "expected_fee", num: 1, fmt: (v) => num(v, 2) }, { key: "charged_fee", num: 1, fmt: (v) => num(v, 2) },
        { key: "overcharge_local", label: "Overcharge", num: 1, fmt: (v) => num(v, 2) }, { key: "review_status", label: "Review", fmt: pill }])}
      <h2>Guarantee expiry</h2>
      ${table(gte.rows, [{ key: "guarantee_id" }, { key: "entity_id" }, { key: "issuing_bank_id", label: "Bank" }, { key: "guarantee_type", label: "Type" },
        { key: "amount_sek", label: "Amount (SEK)", num: 1, fmt: (v) => num(v) }, { key: "expiry_date" }, { key: "days_to_expiry", num: 1 }, { key: "expiry_bucket", label: "Bucket", fmt: pill }])}`;
  },

  async regulatory(main) {
    const emir = await gold("emir_submission_status");
    main.innerHTML = `<h1>Regulatory</h1><h2>EMIR reporting against T+1</h2>
      ${table(emir.rows, [{ key: "report_id" }, { key: "trade_id" }, { key: "uti", label: "UTI" }, { key: "asset_class" }, { key: "contract_type" },
        { key: "notional_currency", label: "Ccy" }, { key: "notional_amount", label: "Notional", num: 1, fmt: (v) => num(v) },
        { key: "report_status", fmt: pill }, { key: "validation_status", fmt: pill }, { key: "days_since_execution", label: "Days", num: 1 },
        { key: "submission_state", label: "State", fmt: pill }])}`;
  },

  async governance(main) {
    const [rows, checks] = await Promise.all([api("/proposals?limit=200"), api("/policy/checks")]);
    main.innerHTML = `<h1>Governance &amp; Audit</h1>
      <p class="muted">Every agent proposal, its deterministic policy outcome and any human decision. Evidence is written to WORM storage.</p>
      <h2>Proposal ledger</h2><div id="list"></div><div id="detail"></div>
      <h2>Policy rules (${esc(checks.version || "")})</h2>
      ${table(checks.checks, [{ key: "ruleId" }, { key: "appliesTo", fmt: (v) => esc((v || []).join(", ")) }, { key: "failAction" }, { key: "check", fmt: (v) => `<span class="wrap">${esc(v)}</span>` }])}`;
    $("#list").innerHTML = proposalTable(rows);
    bindRows($("#list"), rows, (r) => showProposal(r.proposal_id, $("#detail")));
  },
};

function proposalTable(rows) {
  return table(rows, [
    { key: "proposal_id", label: "Proposal" }, { key: "proposal_type", label: "Type" }, { key: "agent_name", label: "Agent", fmt: (v) => `${esc(v)} <span class="ai">AI</span>` },
    { key: "entity_ids", label: "Entities" }, { key: "status", fmt: pill }, { key: "confidence", num: 1, fmt: (v) => num(v, 2) },
    { key: "data_as_of", label: "Data as of", fmt: (v) => esc(String(v).slice(0, 10)) }, { key: "received_at", label: "Received", fmt: (v) => esc(String(v).slice(0, 19)) },
  ], { onClick: true });
}

async function showProposal(id, target) {
  target.innerHTML = `<p class="muted">Loading ${esc(id)}&hellip;</p>`;
  try {
    const p = await api(`/proposals/${encodeURIComponent(id)}`);
    const canDecide = isApprover() && p.status === "PendingApproval";
    target.innerHTML = `<div class="panel">
      <div class="row"><h2 class="flush">${esc(p.proposal_id)}</h2>${pill(p.status)}<span class="ai">AI-generated by ${esc(p.payload?.provenance?.agentName)} v${esc(p.payload?.provenance?.agentVersion)} (${esc(p.payload?.provenance?.modelDeployment)})</span></div>
      <p>${esc(p.rationale)}</p>
      <div class="grid2"><div><h2>Policy decisions</h2>${table(p.policyDecisions, [{ key: "rule_id", label: "Rule" }, { key: "outcome", fmt: pill }, { key: "detail", fmt: (v) => `<span class="wrap">${esc(v)}</span>` }])}</div>
      <div><h2>Evidence cited</h2>${table(p.payload?.evidenceReferences || [], [{ key: "table" }, { key: "recordId" }, { key: "watermark" }])}
      ${p.approval ? `<h2>Decision</h2><p>${pill(p.approval.decision)} by ${esc(p.approval.approver_pseudonym)} at ${esc(p.approval.decided_at)}</p><p class="muted">Evidence: ${esc(p.approval.evidence_uri)}</p>` : ""}</div></div>
      ${canDecide ? `<h2>Your decision</h2><textarea id="comment" rows="2" placeholder="Comment (required to reject)"></textarea>
        <div class="row spaced"><button class="primary" id="approve">Approve</button><button class="danger" id="reject">Reject</button><span id="msg"></span></div>` : ""}
      <details><summary>Full proposal JSON</summary><pre>${esc(JSON.stringify(p.payload, null, 2))}</pre></details></div>`;
    if (canDecide) {
      const decide = async (decision) => {
        const comment = $("#comment").value.trim();
        if (decision === "Rejected" && !comment) { $("#msg").innerHTML = `<span class="error">Add a comment to reject.</span>`; return; }
        $("#approve").disabled = $("#reject").disabled = true;
        try {
          await api(`/proposals/${encodeURIComponent(id)}/decision`, { method: "POST", body: JSON.stringify({ decision, comment }) });
          await showProposal(id, target);
          refreshBadge();
        } catch (e) { $("#msg").innerHTML = `<span class="error">${esc(e.message)}</span>`; $("#approve").disabled = $("#reject").disabled = false; }
      };
      $("#approve").addEventListener("click", () => decide("Approved"));
      $("#reject").addEventListener("click", () => decide("Rejected"));
    }
  } catch (e) { target.innerHTML = `<p class="error">${esc(e.message)}</p>`; }
}

async function refreshBadge() {
  try {
    const n = (await api("/proposals?status=PendingApproval")).length;
    const badge = $("#pending-badge");
    badge.hidden = n === 0;
    badge.textContent = n;
  } catch { /* badge is best-effort */ }
}

async function route() {
  const name = (location.hash.replace(/^#\//, "") || "cockpit").split("?")[0];
  document.querySelectorAll("nav a").forEach((a) => a.classList.toggle("active", a.getAttribute("href") === `#/${name}`));
  const main = $("#main");
  if (!account) return;
  const page = pages[name] || pages.cockpit;
  main.innerHTML = `<p class="muted">Loading&hellip;</p>`;
  try { await page(main); } catch (e) {
    main.innerHTML = `<p class="error">${esc(e.message)}</p>${/503|unavailable/i.test(e.message) ? `<p class="muted">Gold is served from Fabric; the PoV capacity is paused outside demo windows.</p>` : ""}`;
  }
}

async function start() {
  config = await (await fetch("config.json")).json();
  $("#env").textContent = config.environment || "PoV";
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
    $("#user").innerHTML = `<span>${esc(account.name)} &middot; ${esc(me.pseudonym)} &middot; ${esc(me.roles.join(", ").replace(/Treasury\./g, ""))}</span><button id="signout">Sign out</button>`;
    $("#signout").addEventListener("click", () => pca.logoutRedirect({ account }));
    refreshBadge();
  }
  window.addEventListener("hashchange", route);
  route();
}

start().catch((e) => { $("#main").innerHTML = `<p class="error">${esc(e.message)}</p>`; });
