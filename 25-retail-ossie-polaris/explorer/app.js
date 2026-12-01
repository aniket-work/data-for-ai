const $ = (id) => document.getElementById(id);

const state = {
  token: null,
  models: [],
  selected: null,
  loaded: null,
  packageModel: null,
  packageOntology: null,
};

function log(kind, msg) {
  const el = $("log");
  const line = document.createElement("div");
  line.className = kind;
  line.textContent = `${new Date().toLocaleTimeString()}  ${msg}`;
  el.prepend(line);
}

function val(id) { return $(id).value.trim(); }

function modelsUrl(name) {
  const base = `${val("polarisUrl")}/api/catalog/polaris/v1/${encodeURIComponent(val("catalog"))}/namespaces/${encodeURIComponent(val("namespace"))}/semantic-models`;
  return name ? `${base}/${encodeURIComponent(name)}` : base;
}

async function http(method, url, body) {
  const headers = { Accept: "application/json", "Polaris-Realm": "POLARIS" };
  if (state.token) headers.Authorization = `Bearer ${state.token}`;
  if (body !== undefined) headers["Content-Type"] = "application/json";
  const resp = await fetch(url, { method, headers, body: body !== undefined ? JSON.stringify(body) : undefined });
  const text = await resp.text();
  let data = null;
  if (text) {
    try { data = JSON.parse(text); } catch { data = { raw: text }; }
  }
  const short = url.replace(val("polarisUrl"), "");
  log(resp.ok ? "ok" : "bad", `${method} ${short}  →  ${resp.status}`);
  return { ok: resp.ok, status: resp.status, data };
}

async function connect() {
  const url = `${val("polarisUrl")}/api/catalog/v1/oauth/tokens`;
  const body = new URLSearchParams({
    grant_type: "client_credentials",
    client_id: val("clientId"),
    client_secret: val("clientSecret"),
    scope: "PRINCIPAL_ROLE:ALL",
  });
  const resp = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/x-www-form-urlencoded", "Polaris-Realm": "POLARIS" },
    body,
  });
  const data = await resp.json().catch(() => ({}));
  if (!resp.ok || !data.access_token) {
    log("bad", `Connect failed HTTP ${resp.status}`);
    alert("Could not connect to Polaris. Is the stack running?");
    return;
  }
  state.token = data.access_token;
  $("registerBtn").disabled = false;
  $("refreshBtn").disabled = false;
  log("ok", "Connected to Apache Polaris 1.9.1");
  await refresh();
  await loadPackage();
}

async function loadPackage() {
  const [sm, ont] = await Promise.all([
    fetch("ossie/semantic_model.json").then((r) => r.json()),
    fetch("ossie/ontology.json").then((r) => r.json()),
  ]);
  state.packageModel = sm;
  state.packageOntology = ont;
  renderOntology(ont);
}

async function refresh() {
  const { ok, status, data } = await http("GET", modelsUrl());
  if (!ok) {
    $("modelList").innerHTML = `<div class="empty">List failed (HTTP ${status}).</div>`;
    return;
  }
  state.models = data.identifiers || [];
  $("modelCount").textContent = `${state.models.length} model${state.models.length === 1 ? "" : "s"}`;
  if (!state.models.length) {
    $("modelList").innerHTML = `<div class="empty">No semantic models in this namespace yet. Register the Ashgrove package to add one.</div>`;
    state.selected = null;
    state.loaded = null;
    $("updateBtn").disabled = true;
    $("deleteBtn").disabled = true;
    return;
  }
  renderList();
  if (state.selected && state.models.some((m) => m.name === state.selected)) {
    await selectModel(state.selected);
  }
}

function renderList() {
  $("modelList").innerHTML = "";
  for (const m of state.models) {
    const el = document.createElement("div");
    el.className = "model-item" + (m.name === state.selected ? " active" : "");
    el.innerHTML = `<b>${m.name}</b><span>${(m.namespace || []).join(".")}</span>`;
    el.onclick = () => selectModel(m.name);
    $("modelList").appendChild(el);
  }
}

async function selectModel(name) {
  state.selected = name;
  renderList();
  const { ok, status, data } = await http("GET", modelsUrl(name));
  if (!ok) {
    $("modelPane").innerHTML = `<div class="empty">Load failed (HTTP ${status}).</div>`;
    return;
  }
  state.loaded = data;
  $("updateBtn").disabled = false;
  $("deleteBtn").disabled = false;
  renderModel(data);
}

function parseModel(doc) {
  if (!doc || !doc.semantic_model) return null;
  if (typeof doc.semantic_model === "string") return JSON.parse(doc.semantic_model);
  return doc.semantic_model;
}

function renderModel(payload) {
  const model = parseModel(payload.document);
  const ev = payload["entity-version"] || payload.entityVersion || "";
  $("modelMeta").innerHTML = ev ? `<span class="chip">entity-version ${ev}</span>` : "";
  if (!model) {
    $("modelPane").innerHTML = `<div class="empty">The catalog returned no semantic_model document.</div>`;
    return;
  }
  const metrics = model.metrics || [];
  const datasets = model.datasets || [];
  const rels = model.relationships || [];
  const metricRows = metrics.map((m) => {
    const expr = (m.expression && m.expression.dialects && m.expression.dialects[0] && m.expression.dialects[0].expression) || (m.expression && m.expression.sql) || "";
    return `<tr><td class="mono">${m.name}</td><td>${m.description || ""}</td><td class="mono">${expr}</td></tr>`;
  }).join("");
  const dsRows = datasets.map((d) => `<tr><td class="mono">${d.name}</td><td class="mono">${d.source || ""}</td><td>${d.description || ""}</td></tr>`).join("");
  const relRows = rels.map((r) => `<tr><td class="mono">${r.name}</td><td class="mono">${r.from} → ${r.to}</td></tr>`).join("");
  $("modelPane").innerHTML = `
    <dl class="kv">
      <dt>Name</dt><dd>${model.name || ""}</dd>
      <dt>Ossie version</dt><dd>${(payload.document && payload.document.version) || model.version || ""}</dd>
      <dt>Metrics</dt><dd>${metrics.length}</dd>
      <dt>Datasets</dt><dd>${datasets.length}</dd>
      <dt>Relationships</dt><dd>${rels.length}</dd>
    </dl>
    <p>${model.description || ""}</p>
    <h3 style="margin:16px 0 8px;font-size:13px;letter-spacing:.06em;text-transform:uppercase;color:#94a3b8">Metrics</h3>
    <table><thead><tr><th>Metric</th><th>Meaning</th><th>Expression</th></tr></thead><tbody>${metricRows}</tbody></table>
    <h3 style="margin:16px 0 8px;font-size:13px;letter-spacing:.06em;text-transform:uppercase;color:#94a3b8">Datasets and catalog sources</h3>
    <table><thead><tr><th>Dataset</th><th>source (namespace.table)</th><th>Description</th></tr></thead><tbody>${dsRows}</tbody></table>
    <h3 style="margin:16px 0 8px;font-size:13px;letter-spacing:.06em;text-transform:uppercase;color:#94a3b8">Relationships</h3>
    <table><thead><tr><th>Name</th><th>From → to</th></tr></thead><tbody>${relRows}</tbody></table>
  `;
}

function renderOntology(ont) {
  const concepts = ont.ontology || [];
  $("ontCount").textContent = `${concepts.length} concepts in package`;
  const html = concepts.map((c) => {
    const ext = (c.extends || []).length ? `<span class="ext">extends ${(c.extends || []).join(", ")}</span>` : "";
    const rels = (c.relationships || []).filter((r) => (r.roles || []).some((x) => x.concept && x.concept !== "String" && x.concept !== "Decimal" && x.concept !== "Integer" && x.concept !== "Date"));
    const items = rels.map((r) => `<li>${(r.verbalizes && r.verbalizes[0]) || r.name}</li>`).join("");
    return `<div class="concept"><b>${c.concept}</b>${ext}<p>${c.description || ""}</p>${items ? `<ul>${items}</ul>` : ""}</div>`;
  }).join("");
  $("ontPane").innerHTML = `<p style="margin-top:0;color:#94a3b8">${ont.description || ""}</p>${html}`;
}

async function registerPackage() {
  if (!state.packageModel) await loadPackage();
  const sm = state.packageModel;
  const body = {
    name: sm.name,
    document: {
      version: sm.version || "0.3.0.dev0",
      semantic_model: JSON.stringify(sm),
    },
  };
  const { ok, status, data } = await http("POST", modelsUrl(), body);
  if (!ok) {
    alert(`Register failed (HTTP ${status}). ${data && data.error && data.error.message ? data.error.message : ""}`);
    return;
  }
  log("info", `Registered ${sm.name}; ontology stays in the package.`);
  state.selected = sm.name;
  await refresh();
}

async function updateDescription() {
  if (!state.loaded || !state.selected) return;
  const model = parseModel(state.loaded.document);
  const ev = state.loaded["entity-version"];
  const next = { ...model, description: `${model.description || ""}  [catalog update at entity-version ${ev}]`.trim() };
  const body = {
    document: { version: (state.loaded.document && state.loaded.document.version) || next.version, semantic_model: JSON.stringify(next) },
    "entity-version": ev,
  };
  const { ok, status, data } = await http("PUT", modelsUrl(state.selected), body);
  if (!ok) {
    alert(`Update failed (HTTP ${status}). ${data && data.error && data.error.message ? data.error.message : ""}`);
    return;
  }
  log("info", `Updated ${state.selected}; entity-version ${ev} → ${data["entity-version"]}`);
  await selectModel(state.selected);
}

async function deleteModel() {
  if (!state.selected) return;
  const banner = document.createElement("div");
  banner.className = "notice";
  banner.id = "confirmDel";
  banner.innerHTML = `Delete <span class="mono">${state.selected}</span> from the Polaris catalog? The OSSIE package on disk is not removed. <button id="confirmDelYes" class="danger" type="button">Delete</button> <button id="confirmDelNo" class="secondary" type="button">Cancel</button>`;
  $("honestNote").after(banner);
  const okClick = await new Promise((resolve) => {
    $("confirmDelYes").onclick = () => resolve(true);
    $("confirmDelNo").onclick = () => resolve(false);
  });
  banner.remove();
  if (!okClick) return;
  const { ok, status, data } = await http("DELETE", modelsUrl(state.selected));
  if (!ok && status !== 204) {
    alert(`Delete failed (HTTP ${status}). ${data && data.error && data.error.message ? data.error.message : ""}`);
    return;
  }
  log("info", `Deleted ${state.selected} from the catalog`);
  state.selected = null;
  state.loaded = null;
  $("modelPane").innerHTML = `<div class="empty">Model removed from the catalog. Register the package again to put it back. The ontology file is unchanged.</div>`;
  $("modelMeta").innerHTML = "";
  $("updateBtn").disabled = true;
  $("deleteBtn").disabled = true;
  await refresh();
}

$("connectBtn").onclick = () => connect().catch((err) => log("bad", String(err)));
$("refreshBtn").onclick = () => refresh().catch((err) => log("bad", String(err)));
$("registerBtn").onclick = () => registerPackage().catch((err) => log("bad", String(err)));
$("updateBtn").onclick = () => updateDescription().catch((err) => log("bad", String(err)));
$("deleteBtn").onclick = () => deleteModel().catch((err) => log("bad", String(err)));

loadPackage().catch((err) => log("bad", `Package load: ${err}`));


function sleep(ms) { return new Promise((r) => setTimeout(r, ms)); }

async function runDemo(kind) {
  log("info", `Demo mode: ${kind}`);
  await connect();
  await sleep(1000);
  const name = (state.packageModel && state.packageModel.name) || "ashgrove_retail";

  if (kind === "cold" || kind === "register" || kind === "full") {
    await http("DELETE", modelsUrl(name));
    await refresh();
    await sleep(1200);
    await registerPackage();
  }

  if (kind === "inspect" || kind === "cold" || kind === "full" || kind === "register") {
    if (state.packageModel) state.selected = state.packageModel.name;
    if (state.selected) await selectModel(state.selected);
    const hold = kind === "inspect" ? 12000 : kind === "cold" ? 10000 : kind === "register" ? 6000 : 5000;
    await sleep(hold);
  }

  if (kind === "update" || kind === "full") {
    await updateDescription();
    await sleep(4000);
  }

  if (kind === "delete" || kind === "cold" || kind === "full") {
    const pdel = deleteModel();
    await sleep(1800);
    const yes = document.getElementById("confirmDelYes");
    if (yes) yes.click();
    await pdel;
    await sleep(kind === "cold" ? 5000 : 2500);
  }

  if (kind === "full") {
    await registerPackage();
    await sleep(4000);
  }
}

function sleep(ms) { return new Promise((r) => setTimeout(r, ms)); }

const demo = new URLSearchParams(location.search).get("demo");
if (demo) {
  window.addEventListener("load", () => {
    setTimeout(() => runDemo(demo).catch((err) => log("bad", String(err))), 400);
  });
}
