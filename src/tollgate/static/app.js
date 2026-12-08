/* Tollgate dashboard client. No framework, no build step, no external requests:
   the CSP allows only 'self', so this file is the entire client. */

const $ = (selector, root = document) => root.querySelector(selector);
const $$ = (selector, root = document) => Array.from(root.querySelectorAll(selector));

const state = {
  theme: localStorage.getItem("tollgate.theme") || "light",
  environment: "production",
  flags: [],
  selectedKey: null,
  filtered: [],
  selectedIndex: -1,
  environments: [],
  authMode: "open-dev",
  loading: true,
};

document.documentElement.dataset.theme = state.theme;

const api = {
  async request(path, options = {}) {
    const headers = { "content-type": "application/json", ...(options.headers || {}) };
    const response = await fetch(path, { ...options, headers });
    if (!response.ok) {
      let message = response.statusText;
      try {
        const body = await response.json();
        message = body?.error?.message || message;
      } catch (error) {
        /* ignore */
      }
      const err = new Error(message);
      err.status = response.status;
      throw err;
    }
    if (response.status === 204) return null;
    return response.json();
  },
  health() { return this.request("/api/v1/health"); },
  meta() { return this.request("/api/v1/meta"); },
  environments() { return this.request("/api/v1/environments"); },
  flags(q = "", includeArchived = false) {
    const params = new URLSearchParams();
    if (q) params.set("q", q);
    if (includeArchived) params.set("includeArchived", "true");
    return this.request(`/api/v1/flags?${params.toString()}`);
  },
  flag(key) { return this.request(`/api/v1/flags/${encodeURIComponent(key)}`); },
  createFlag(payload) { return this.request("/api/v1/flags", { method: "POST", body: JSON.stringify(payload) }); },
  patchFlag(key, payload) { return this.request(`/api/v1/flags/${encodeURIComponent(key)}`, { method: "PATCH", body: JSON.stringify(payload) }); },
  putState(key, environment, payload) {
    return this.request(`/api/v1/flags/${encodeURIComponent(key)}/environments/${encodeURIComponent(environment)}`, {
      method: "PUT", body: JSON.stringify(payload),
    });
  },
  toggle(key, environment, enabled) {
    return this.request(`/api/v1/flags/${encodeURIComponent(key)}/toggle`, {
      method: "POST", body: JSON.stringify({ environment, enabled }),
    });
  },
  archive(key) { return this.request(`/api/v1/flags/${encodeURIComponent(key)}/archive`, { method: "POST" }); },
  restore(key) { return this.request(`/api/v1/flags/${encodeURIComponent(key)}/restore`, { method: "POST" }); },
  audit(key, limit = 30) { return this.request(`/api/v1/flags/${encodeURIComponent(key)}/audit?limit=${limit}`); },
  evaluate(flag, context, environment) {
    return this.request("/api/v1/evaluate", {
      method: "POST", body: JSON.stringify({ flag, context, environment }),
    });
  },
  evaluateAll(context, environment) {
    return this.request("/api/v1/evaluate-all", {
      method: "POST", body: JSON.stringify({ context, environment }),
    });
  },
};

/* ---------- toast ---------- */
let toastTimer = null;
function toast(message, kind = "info") {
  const node = $("#toast");
  node.textContent = message;
  node.classList.toggle("is-error", kind === "error");
  node.classList.add("is-visible");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => node.classList.remove("is-visible"), 2600);
}

/* ---------- theme ---------- */
function applyTheme(theme) {
  state.theme = theme;
  document.documentElement.dataset.theme = theme;
  localStorage.setItem("tollgate.theme", theme);
}
function toggleTheme() {
  applyTheme(state.theme === "light" ? "dark" : "light");
}

/* ---------- skeletons ---------- */
function skeletonRows(count = 6) {
  const ul = $("#flag-list");
  ul.innerHTML = "";
  for (let index = 0; index < count; index += 1) {
    const li = document.createElement("li");
    li.className = "skeleton";
    li.style.height = "42px";
    li.style.animationDelay = `${index * 60}ms`;
    ul.appendChild(li);
  }
}

/* ---------- flag list ---------- */
function environmentState(flag, environment) {
  return flag.states?.[environment] || { enabled: false };
}

function renderFlagList() {
  const ul = $("#flag-list");
  ul.innerHTML = "";
  const query = $("#search").value.trim().toLowerCase();
  state.filtered = state.flags.filter((flag) => {
    if (!query) return true;
    return flag.key.toLowerCase().includes(query)
      || flag.name.toLowerCase().includes(query)
      || (flag.tags || []).some((tag) => tag.toLowerCase().includes(query));
  });
  state.selectedIndex = state.filtered.findIndex((flag) => flag.key === state.selectedKey);
  if (state.selectedIndex === -1 && state.filtered.length) state.selectedIndex = 0;
  state.filtered.forEach((flag, index) => {
    const li = document.createElement("li");
    li.className = "flag-row";
    li.dataset.key = flag.key;
    li.style.setProperty("--i", index);
    if (flag.key === state.selectedKey) li.classList.add("is-selected");
    const stateForEnv = environmentState(flag, state.environment);
    li.innerHTML = `
      <span class="dot ${stateForEnv.enabled ? "is-on" : ""}" aria-hidden="true"></span>
      <div class="meta">
        <div class="name">${escapeHtml(flag.name)}</div>
        <div class="key">${escapeHtml(flag.key)}</div>
      </div>
      ${flag.archived ? '<span class="archived">archived</span>' : ""}
    `;
    li.addEventListener("click", () => selectFlag(flag.key));
    ul.appendChild(li);
  });
  $("#flag-count").textContent = `${state.filtered.length} / ${state.flags.length}`;
}

function escapeHtml(value) {
  return String(value)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

async function loadFlags() {
  state.loading = true;
  skeletonRows();
  try {
    const result = await api.flags($("#search").value.trim());
    state.flags = result.results || [];
    state.loading = false;
    renderFlagList();
    if (state.selectedKey && state.flags.some((flag) => flag.key === state.selectedKey)) {
      await renderDetail(state.selectedKey);
    } else if (state.flags.length) {
      await selectFlag(state.flags[0].key, { quiet: true });
    } else {
      showEmpty();
    }
  } catch (error) {
    toast(error.message, "error");
    state.loading = false;
  }
}

async function selectFlag(key, options = {}) {
  state.selectedKey = key;
  renderFlagList();
  await renderDetail(key);
  if (!options.quiet) $("#main").focus();
}

function showEmpty() {
  $("#empty-state").hidden = false;
  $("#flag-detail").hidden = true;
}

/* ---------- detail ---------- */
async function renderDetail(key) {
  let flag;
  try {
    flag = await api.flag(key);
  } catch (error) {
    toast(error.message, "error");
    return;
  }
  $("#empty-state").hidden = true;
  $("#flag-detail").hidden = false;
  $("#flag-name").textContent = flag.name;
  $("#flag-key").textContent = flag.key;
  $("#flag-description").textContent = flag.description || "No description.";
  $("#enabled-env").textContent = state.environment;
  const stateForEnv = flag.states?.[state.environment] || { enabled: false };
  $("#enabled-toggle").checked = !!stateForEnv.enabled;
  $("#enabled-toggle").dataset.key = flag.key;

  const tags = $("#flag-tags");
  tags.innerHTML = (flag.tags || []).map((tag) => `<span class="tag">${escapeHtml(tag)}</span>`).join("");

  const archiveBtn = $("#archive-btn");
  archiveBtn.textContent = flag.archived ? "Restore" : "Archive";
  archiveBtn.onclick = async () => {
    try {
      if (flag.archived) await api.restore(flag.key); else await api.archive(flag.key);
      toast(flag.archived ? "Restored" : "Archived");
      await loadFlags();
    } catch (error) { toast(error.message, "error"); }
  };

  // variations
  const variations = $("#variations");
  variations.innerHTML = "";
  (flag.variations || []).forEach((variation) => {
    const row = document.createElement("div");
    row.className = "variation-row";
    row.innerHTML = `
      <span class="idx">${variation.index}</span>
      <span class="name">${escapeHtml(variation.name || "—")}</span>
      <span class="val">${escapeHtml(stringify(variation.value))}</span>
    `;
    variations.appendChild(row);
  });

  // targeting form
  $("#state-env").textContent = state.environment;
  const current = flag.states?.[state.environment] || {
    enabled: false, defaultVariation: 0, fallthrough: {}, rules: [], overrides: {},
  };
  $("#default-variation").innerHTML = (flag.variations || [])
    .map((variation) => `<option value="${variation.index}">${variation.index} — ${escapeHtml(variation.name || stringify(variation.value))}</option>`)
    .join("");
  $("#default-variation").value = String(current.defaultVariation ?? 0);
  $("#fallthrough").value = JSON.stringify(current.fallthrough || {}, null, 2);
  $("#rules").value = JSON.stringify(current.rules || [], null, 2);
  $("#overrides").value = JSON.stringify(current.overrides || {}, null, 2);

  $("#save-state-btn").onclick = async () => {
    let fallthrough, rules, overrides;
    try {
      fallthrough = JSON.parse($("#fallthrough").value || "{}");
      rules = JSON.parse($("#rules").value || "[]");
      overrides = JSON.parse($("#overrides").value || "{}");
    } catch (error) {
      toast("Invalid JSON in targeting form", "error");
      return;
    }
    const payload = {
      enabled: $("#enabled-toggle").checked,
      defaultVariation: Number($("#default-variation").value),
      fallthrough,
      rules,
      overrides,
    };
    try {
      await api.putState(flag.key, state.environment, payload);
      toast("Targeting saved");
      await loadFlags();
      await renderDetail(flag.key);
      await loadAudit(flag.key);
    } catch (error) { toast(error.message, "error"); }
  };

  $("#enabled-toggle").onchange = async (event) => {
    try {
      await api.toggle(flag.key, state.environment, event.target.checked);
      toast(event.target.checked ? "Flag enabled" : "Flag disabled");
      await loadFlags();
    } catch (error) {
      event.target.checked = !event.target.checked;
      toast(error.message, "error");
    }
  };

  // evaluation
  $("#context-input").value = JSON.stringify({ key: "user-1" }, null, 2);
  $("#eval-btn").onclick = runEvaluation;
  $("#eval-all-btn").onclick = runEvaluateAll;

  await loadAudit(flag.key);
}

function stringify(value) {
  if (value === null) return "null";
  if (typeof value === "string") return value;
  return JSON.stringify(value);
}

/* ---------- evaluation ---------- */
async function runEvaluation() {
  if (!state.selectedKey) return;
  let context;
  try {
    context = JSON.parse($("#context-input").value || "{}");
  } catch (error) {
    toast("Context is not valid JSON", "error");
    return;
  }
  try {
    const result = await api.evaluate(state.selectedKey, context, state.environment);
    renderEvalResult(result);
    renderTrace(result);
  } catch (error) { toast(error.message, "error"); }
}

function renderEvalResult(result) {
  const node = $("#eval-result");
  node.innerHTML = `
    <div class="eval-card">
      <span class="reason reason-${result.reason}">${result.reason}</span>
      <div class="eval-meta">
        <dt>variation</dt><dd>${result.variation} — ${escapeHtml(stringify(result.value))}</dd>
        <dt>environment</dt><dd>${escapeHtml(result.environment)}</dd>
        <dt>rule</dt><dd>${escapeHtml(result.ruleId || "—")}</dd>
        <dt>bucket</dt><dd>${result.bucket === null ? "—" : result.bucket}</dd>
        <dt>bucketing key</dt><dd>${escapeHtml(result.bucketingKey || "—")}</dd>
        <dt>detail</dt><dd>${escapeHtml(result.detail)}</dd>
      </div>
    </div>
  `;
  // trace panel ladder
  const trace = $("#trace");
  const ladder = result.bucket === null ? "" : `
    <div class="trace-ladder" aria-hidden="true">
      <div class="fill" style="width: ${(result.bucket / 100000) * 100}%"></div>
    </div>
    <p class="audit-item meta">bucket ${result.bucket} of 99,999</p>
  `;
  trace.innerHTML = ladder + renderTraceSteps(result);
}

function renderTraceSteps(result) {
  const steps = [
    { label: "flag exists", active: result.reason !== "FLAG_NOT_FOUND" },
    { label: `enabled in ${result.environment}`, active: result.reason !== "FLAG_OFF" && result.reason !== "FLAG_NOT_FOUND" },
    { label: "individual override", active: result.reason === "TARGET_MATCH" },
    { label: "targeting rule", active: result.reason === "RULE_MATCH" },
    { label: "fallthrough / rollout", active: result.reason === "FALLTHROUGH" || result.reason === "RULE_MATCH" },
  ];
  return steps.map((step, index) => `
    <div class="trace-step ${step.active ? "is-active" : ""}">
      <span class="num">${index + 1}</span>
      <span class="label">${escapeHtml(step.label)}</span>
    </div>
  `).join("");
}

function renderTrace(result) {
  // already rendered into #trace by renderEvalResult
}

async function runEvaluateAll() {
  if (!state.selectedKey) return;
  let context;
  try { context = JSON.parse($("#context-input").value || "{}"); }
  catch (error) { toast("Context is not valid JSON", "error"); return; }
  try {
    const result = await api.evaluateAll(context, state.environment);
    const entries = Object.entries(result.evaluations || {});
    $("#eval-result").innerHTML = `
      <div class="eval-card">
        <strong>${entries.length} flags evaluated</strong>
        <div class="eval-meta">
          ${entries.map(([key, value]) => `
            <dt>${escapeHtml(key)}</dt>
            <dd>${value.reason} → ${escapeHtml(stringify(value.value))}</dd>
          `).join("")}
        </div>
      </div>
    `;
  } catch (error) { toast(error.message, "error"); }
}

/* ---------- audit ---------- */
async function loadAudit(key) {
  try {
    const result = await api.audit(key, 25);
    const list = $("#audit-list");
    list.innerHTML = "";
    (result.results || []).forEach((entry, index) => {
      const item = document.createElement("li");
      item.className = "audit-item";
      item.style.setProperty("--i", index);
      item.innerHTML = `
        <div><span class="action">${escapeHtml(entry.action)}</span></div>
        <div class="meta">${new Date(entry.ts * 1000).toLocaleString()} · ${escapeHtml(entry.actor)}</div>
      `;
      list.appendChild(item);
    });
    if (!result.results || !result.results.length) {
      list.innerHTML = '<li class="audit-item meta">No audit entries yet.</li>';
    }
  } catch (error) {
    /* audit is optional for the UI */
  }
}

/* ---------- environments ---------- */
async function loadEnvironments() {
  try {
    const result = await api.environments();
    state.environments = result.results || [];
    const select = $("#environment");
    select.innerHTML = state.environments
      .map((env) => `<option value="${escapeHtml(env.key)}">${escapeHtml(env.name || env.key)}</option>`)
      .join("");
    if (state.environments.some((env) => env.key === state.environment)) {
      select.value = state.environment;
    } else if (state.environments.length) {
      state.environment = state.environments[0].key;
      select.value = state.environment;
    }
  } catch (error) { toast(error.message, "error"); }
}

/* ---------- new flag dialog ---------- */
function setupNewFlagDialog() {
  const dialog = $("#new-flag-dialog");
  const form = $("#new-flag-form");
  $("#new-flag-btn").addEventListener("click", () => {
    form.reset();
    $("#nf-variations").value = '[{"index":0,"value":false,"name":"off"},{"index":1,"value":true,"name":"on"}]';
    dialog.showModal();
  });
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    let variations;
    try { variations = JSON.parse($("#nf-variations").value || "[]"); }
    catch (error) { toast("Variations must be valid JSON", "error"); return; }
    try {
      await api.createFlag({
        key: $("#nf-key").value.trim(),
        name: $("#nf-name").value.trim(),
        description: $("#nf-description").value.trim(),
        variations,
      });
      toast("Flag created");
      dialog.close();
      form.reset();
      await loadFlags();
    } catch (error) { toast(error.message, "error"); }
  });
  // cancel button uses value="cancel" but we want explicit close without validation
  form.querySelector('[value="cancel"]').addEventListener("click", (event) => {
    event.preventDefault();
    dialog.close();
  });
}

/* ---------- shortcuts dialog ---------- */
function setupShortcuts() {
  const dialog = $("#shortcuts-dialog");
  $("#shortcuts-btn").addEventListener("click", () => dialog.showModal());
  document.addEventListener("keydown", (event) => {
    const target = event.target;
    const typing = target && (target.tagName === "INPUT" || target.tagName === "TEXTAREA" || target.isContentEditable);
    if (event.key === "?" && !typing) { dialog.showModal(); event.preventDefault(); return; }
    if (event.key === "Escape") { dialog.close(); $("#new-flag-dialog").close(); return; }
    if (typing) return;
    if (event.key === "/") { $("#search").focus(); event.preventDefault(); return; }
    if (event.key === "t") { toggleTheme(); return; }
    if (event.key === "e") { runEvaluation(); return; }
    if (event.key === "j" || event.key === "ArrowDown") {
      moveSelection(1); event.preventDefault(); return;
    }
    if (event.key === "k" || event.key === "ArrowUp") {
      moveSelection(-1); event.preventDefault(); return;
    }
    if (event.key === "Enter") {
      if (state.filtered[state.selectedIndex]) selectFlag(state.filtered[state.selectedIndex].key);
    }
  });
}

function moveSelection(delta) {
  if (!state.filtered.length) return;
  state.selectedIndex = (state.selectedIndex + delta + state.filtered.length) % state.filtered.length;
  renderFlagList();
}

/* ---------- boot ---------- */
async function boot() {
  applyTheme(state.theme);
  $("#theme-toggle").addEventListener("click", toggleTheme);
  $("#search").addEventListener("input", () => renderFlagList());
  $("#environment").addEventListener("change", async (event) => {
    state.environment = event.target.value;
    if (state.selectedKey) {
      await renderDetail(state.selectedKey);
      await loadFlags();
    }
  });
  $("#refresh-audit").addEventListener("click", () => {
    if (state.selectedKey) loadAudit(state.selectedKey);
  });
  setupNewFlagDialog();
  setupShortcuts();

  try {
    const meta = await api.meta();
    state.authMode = meta.authMode;
    $("#auth-badge").textContent = meta.authMode;
  } catch (error) { /* ignore */ }
  await loadEnvironments();
  await loadFlags();
}

boot();
