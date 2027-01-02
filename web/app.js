const $ = id => document.getElementById(id);
let token = sessionStorage.getItem("token") || "", conversation = null;
async function api(path, body, method) {
  const r = await fetch(API_URL + "/api/v1" + path, {method: method || (body ? "POST" : "GET"),
    headers: {"Content-Type": "application/json", ...(token && {Authorization: "Bearer " + token})}, body: body && JSON.stringify(body)});
  const d = r.status === 204 ? {} : await r.json().catch(() => ({}));
  if (!r.ok) throw Error(typeof d.detail === "string" ? d.detail : "Check your input (" + r.status + ")");
  return d;
}
const org = () => { if (!$("org").value) throw Error("Create an organization first (Workspace)"); return "/organizations/" + $("org").value; };
const agent = () => { if (!$("agent").value) throw Error("Select an agent first"); return org() + "/agents/" + $("agent").value; };
const fill = (el, items, label) => el.replaceChildren(...items.map(i => new Option(label(i), i.id)));
async function guard(fn, button) {
  $("msg").textContent = "Working…"; if (button) button.disabled = true;
  try { await fn(); $("msg").textContent = ""; } catch (e) { $("msg").textContent = e.message; }
  finally { if (button) button.disabled = false; }
}
function on(id, event, fn) {
  $(id).addEventListener(event, e => { e.preventDefault(); guard(() => fn(e.target.tagName === "FORM" ? Object.fromEntries(new FormData(e.target)) : {}, e), e.submitter); });
}
function list(el, items, label, remove) {
  el.replaceChildren(...items.map(i => {
    const li = document.createElement("li"), b = document.createElement("button");
    li.textContent = label(i); b.textContent = "Remove"; b.className = "ghost";
    b.onclick = () => guard(async () => { await remove(i); await refresh(); }, b);
    li.append(b); return li;
  }));
}
const show = e => e ? `Version ${e.version}: ${e.passed}/${e.total} passed\n\n` + e.results.map(x => `${x.passed ? "✓" : "✗"} ${x.input}\n  ${x.output}`).join("\n") : "";
async function refresh() {
  conversation = null; $("out").textContent = $("secret").textContent = $("report").textContent = "";
  $("docList").replaceChildren(); $("keyList").replaceChildren();
  $("editAgent").reset(); $("editTools").replaceChildren(); $("versions").textContent = "";
  if (!$("agent").value) return;
  await editor();
  list($("docList"), await api(agent() + "/documents"), d => d.name, d => api(agent() + "/documents/" + d.id, null, "DELETE"));
  $("report").textContent = show((await api(agent() + "/evaluations"))[0]);
  const past = await api(agent() + "/conversations").catch(() => []);
  $("past").replaceChildren(new Option("Past conversations…", ""), ...past.map(c => new Option(c.title, c.id)));
  saved = await api(agent() + "/evaluations/sets");
  $("sets").replaceChildren(new Option("Saved test sets…", ""), ...saved.map(d => new Option(d.name, d.id)));
  const u = (await api(org() + "/usage")).find(x => x.agent_id === $("agent").value);
  $("usage").textContent = u ? `${u.runs} runs · ${u.tokens} tokens · ${u.failed} failed · ${u.avg_ms} ms average` : "No runs yet.";
  const keys = await api(agent() + "/keys").catch(() => []);
  list($("keyList"), keys.filter(k => !k.revoked), k => k.name + " · " + k.created_at.slice(0, 10), k => api(org() + "/keys/" + k.id, null, "DELETE"));
}
function bubble(text, mine, trace) {
  const d = document.createElement("div"); d.className = "bubble" + (mine ? " me" : ""); d.textContent = text;
  if (trace) { const t = document.createElement("details"); t.className = "trace"; const h = document.createElement("summary"); h.textContent = trace[0]; t.append(h, trace[1]); d.append(t); }
  $("out").append(d); $("out").scrollTop = $("out").scrollHeight;
}
function cards(items) {
  $("cards").replaceChildren(...items.map(a => {
    const b = document.createElement("button"), m = document.createElement("small");
    b.textContent = a.name; m.textContent = a.model; b.append(m); b.className = a.id === $("agent").value ? "on" : "";
    b.onclick = () => guard(async () => { $("agent").value = a.id; cards(items); await refresh(); });
    return b;
  }));
}
async function tools() {
  if (!$("org").value) return;
  toolList = await api(org() + "/tools");
  $("toolChoices").replaceChildren(...toolList.map(t => {
    const l = document.createElement("label"), c = document.createElement("input"); c.type = "checkbox"; c.name = "tool"; c.value = t.id; l.append(c, ({calculator: "Calculator", current_time: "Clock"})[t.label] || t.label); return l;
  }));
  const servers = await api(org() + "/mcp").catch(() => []);
  $("servers").replaceChildren(...servers.map(v => {
    const box = document.createElement("div"), h = document.createElement("h4"), find = document.createElement("button");
    h.textContent = v.name + " · " + v.url; find.textContent = "Discover tools"; find.className = "ghost";
    find.onclick = () => guard(async () => { await api(org() + "/mcp/" + v.id + "/discover", {}); await tools(); }, find);
    const sign = document.createElement("button"); sign.textContent = "Sign in with OAuth"; sign.className = "ghost";
    sign.onclick = () => guard(async () => { location.href = (await api(org() + "/mcp/" + v.id + "/oauth", {})).url; }, sign);
    box.append(h, sign, find, ...v.tools.map(t => {
      const l = document.createElement("label"), c = document.createElement("input"); c.type = "checkbox"; c.checked = t.approved;
      c.onchange = () => guard(async () => { await api(org() + "/mcp/tools/" + t.id, {approved: c.checked}, "PUT"); await tools(); });
      l.style.display = "block"; l.append(c, t.name + ": " + t.description);
      const q = document.createElement("input"); q.type = "checkbox"; q.checked = t.confirm;
      q.onchange = () => guard(async () => { await api(org() + "/mcp/tools/" + t.id, {approved: t.approved, confirm: q.checked}, "PUT"); await tools(); });
      const ask = document.createElement("label"); ask.style.display = "block"; ask.className = "trace"; ask.append(q, "Ask me before each use"); l.append(ask); return l;
    }));
    return box;
  }));
}
async function actions() {
  const items = await api(org() + "/actions").catch(() => []);
  $("actions").replaceChildren(...items.map(a => {
    const d = document.createElement("div"); d.textContent = `${a.tool} ${JSON.stringify(a.arguments)} · ${a.status} ${a.result}`;
    if (a.status === "pending") for (const [label, approved] of [["Approve", true], ["Reject", false]]) {
      const b = document.createElement("button"); b.textContent = label; b.className = "ghost";
      b.onclick = () => guard(async () => { await api(org() + "/actions/" + a.id, {approved}); await actions(); }, b); d.append(b);
    }
    return d;
  }));
}
async function agents(selected) {
  const all = $("org").value ? await api(org() + "/agents") : [];
  const items = current = all.filter(a => !a.archived), old = all.filter(a => a.archived);
  $("archived").hidden = !old.length;
  $("archived").replaceChildren(new Option("Restore an archived agent…", ""), ...old.map(a => new Option(a.name, a.id)));
  spaces = $("org").value ? await api(org() + "/workspaces") : [];
  const chosen = $("space").value;
  $("space").replaceChildren(new Option("All workspaces", ""), ...spaces.map(w => new Option(w.name, w.id)));
  $("space").value = spaces.some(w => w.id === chosen) ? chosen : "";
  const shown = items.filter(a => !$("space").value || a.workspace_id === $("space").value);
  fill($("agent"), shown, a => a.name);
  $("agent").value = selected || $("agent").options[0]?.value || ""; cards(shown); await tools(); await refresh(); await team();
}
async function load(selected) {
  const me = await api("/me");
  $("who").textContent = me.email; $("me").elements.name.value = me.name;
  fill($("org"), me.organizations, o => o.slug); if (selected) $("org").value = selected;
  $("auth-wrap").hidden = true; $("app").hidden = $("org").hidden = $("logout").hidden = false;
  await agents();
  const q = new URLSearchParams(location.search);
  if (q.get("code") && q.get("state")) {
    history.replaceState(null, "", location.pathname);
    const done = await api("/oauth/finish", {code: q.get("code"), state: q.get("state")});
    notice("Connected to " + done.connected + ". Now discover its tools.");
  }
}
function tab(name) {
  for (const b of document.querySelectorAll("nav button")) { b.classList.toggle("on", b.dataset.tab === name); $(b.dataset.tab).hidden = b.dataset.tab !== name; }
}
document.querySelectorAll("nav button").forEach(b => b.onclick = () => tab(b.dataset.tab)); tab("chat");
let supa = null;
const store = d => { token = d.access_token; sessionStorage.setItem("token", token); sessionStorage.setItem("refresh", d.refresh_token || ""); };
async function auth(path, body, method = "POST", bearer) {
  const r = await fetch(supa.supabase_url + "/auth/v1/" + path, {method, body: JSON.stringify(body),
    headers: {apikey: supa.supabase_key, "Content-Type": "application/json", ...(bearer && {Authorization: "Bearer " + bearer})}});
  const d = await r.json().catch(() => ({}));
  if (!r.ok) throw Error(d.msg || d.error_description || d.message || "Sign-in failed (" + r.status + ")");
  return d;
}
const notice = text => setTimeout(() => $("msg").textContent = text, 50);
on("auth", "submit", async (f, e) => {
  const action = e.submitter.value, here = encodeURIComponent(location.origin + location.pathname);
  if (action === "forgot") { await auth("recover?redirect_to=" + here, {email: f.email}); return notice("Check your email for the reset link."); }
  if (!f.password) throw Error("Enter your password");
  if (supa && action === "register") { await auth("signup?redirect_to=" + here, f); return notice("Check your email to confirm your account, then log in."); }
  if (supa) store(await auth("token?grant_type=password", f));
  else {
    if (action === "register") await api("/auth/register", f);
    token = (await api("/auth/login", f)).token; sessionStorage.setItem("token", token);
  }
  await load();
});
on("reset", "submit", async f => { await auth("user", f, "PUT", token); $("reset").hidden = true; await load(); });
async function team() {
  if (!$("org").value) return;
  const log = await api(org() + "/audit").catch(() => []);
  $("audit").textContent = log.slice(-30).reverse().map(a => a.at.slice(0, 16).replace("T", " ") + "  " + a.action).join("\n") || "Visible to owners and admins.";
  list($("members"), await api(org() + "/members"), m => m.email + " · " + m.role, m => api(org() + "/members/" + m.id, null, "DELETE"));
}
on("invite", "submit", async f => { $("inviteToken").textContent = "Send this to " + f.email + " (shown once):\n" + (await api(org() + "/invitations", f)).token; });
on("join", "submit", async f => { const r = await api("/invitations/accept", f); $("join").reset(); await load(r.organization_id); });
async function start() {
  supa = await api("/config"); if (!supa.supabase_url) supa = null;
  $("forgot").hidden = !supa;
  const link = new URLSearchParams(location.hash.slice(1));
  if (supa && link.get("access_token")) {
    store(Object.fromEntries(link)); history.replaceState(null, "", location.pathname);
    if (link.get("type") === "recovery") { $("auth-wrap").hidden = true; $("reset").hidden = false; return; }
  } else if (supa && sessionStorage.getItem("refresh")) {
    store(await auth("token?grant_type=refresh_token", {refresh_token: sessionStorage.getItem("refresh")}));
  }
  if (token) await load();
}
on("newOrg", "submit", async f => {
  const slug = f.name.toLowerCase().replace(/[^a-z0-9]+/g, "-").slice(0, 30) + "-" + Date.now().toString(36).slice(-5);
  const o = await api("/organizations", {name: f.name, slug}); $("newOrg").reset(); await load(o.id);
});
on("org", "change", () => agents());
on("agent", "change", refresh);
on("key", "submit", async f => { await api(org() + "/providers/" + f.provider, {api_key: f.api_key}, "PUT"); $("key").reset(); });
on("newAgent", "submit", async f => {
  const a = await api(org() + "/agents", {...f, tools: [...document.querySelectorAll("[name=tool]:checked")].map(c => c.value)});
  await api(org() + "/agents/" + a.id + "/publish", {}); $("newAgent").reset(); await agents(a.id);
});
let abort = null, runId = null;
on("run", "submit", async f => {
  const path = agent() + "/stream";
  last = f.message; bubble(f.message, true); $("run").reset(); bubble("…");
  const box = $("out").lastChild; abort = new AbortController(); $("stop").hidden = false;
  let text = "", buffer = "", done = null;
  try {
    const res = await fetch(API_URL + "/api/v1" + path, {method: "POST", signal: abort.signal, body: JSON.stringify({...f, conversation_id: conversation}),
      headers: {"Content-Type": "application/json", Authorization: "Bearer " + token}});
    if (!res.ok) { const d = await res.json().catch(() => ({})); box.remove(); throw Error(d.detail || "Request failed (" + res.status + ")"); }
    const reader = res.body.pipeThrough(new TextDecoderStream()).getReader();
    for (let part = await reader.read(); !part.done; part = await reader.read()) {
      const events = (buffer += part.value).split("\n\n"); buffer = events.pop();
      for (const line of events) {
        const d = JSON.parse(line.slice(6));
        if (d.run_id) { runId = d.run_id; conversation = d.conversation_id; }
        if (d.delta) { box.textContent = text += d.delta; $("out").scrollTop = $("out").scrollHeight; }
        if (d.done) done = d.done;
      }
    }
  } catch (e) { if (e.name !== "AbortError") throw e; box.textContent = text + " (stopped)"; return; }
  finally { $("stop").hidden = true; }
  box.remove();
  const detail = [...done.tool_calls.map(c => `Tool ${c.tool}: ${c.result.slice(0, 200)}`), done.sources.length ? "Searched: " + done.sources.join(", ") : ""].filter(Boolean).join("\n");
  bubble(done.status === "failed" ? "Error: " + done.error : done.output, false,
    [`v${done.version} · ${done.latency_ms} ms · ${done.input_tokens + done.output_tokens} tokens · ${done.tool_calls.length} tool calls`, detail || "No tools or documents used."]);
});
on("stop", "click", async () => { abort.abort(); if (runId) await api(org() + "/runs/" + runId + "/cancel", {}); });
on("newServer", "submit", async f => { await api(org() + "/mcp", f); $("newServer").reset(); await tools(); });
on("fresh", "click", async () => { conversation = null; $("out").textContent = ""; });
on("doc", "change", async () => {
  const file = $("doc").files[0];
  const name = file.name.slice(0, 120);
  if (name.toLowerCase().endsWith(".pdf")) {
    const data = await new Promise((ok, fail) => { const r = new FileReader(); r.onload = () => ok(r.result.split(",")[1]); r.onerror = fail; r.readAsDataURL(file); });
    await api(agent() + "/documents/pdf", {name, data});
  } else await api(agent() + "/documents", {name, text: await file.text(), shared: $("shared").checked}); $("doc").value = ""; await refresh();
});
on("suite", "submit", async f => {
  const cases = f.cases.split("\n").filter(l => l.trim()).map(l => {
    const [input, expect] = l.split("|").map(x => x.trim());
    if (!input || !expect) throw Error("Each line needs: question | expected text");
    return {input, expect};
  });
  $("report").textContent = show(await api(agent() + "/evaluations", {cases, judge: $("judge").checked}));
});
on("apiKey", "click", async () => {
  const k = await api(agent() + "/keys", {name: "web", allow_tools: $("keyTools").checked, expires_days: Number($("expiry").value) || null}); await refresh(); $("secret").textContent = "Copy now, shown once:\n" + k.key;
});
on("logout", "click", async () => { await (supa ? auth("logout", {}, "POST", token) : api("/auth/logout", {})).catch(() => {}); sessionStorage.clear(); location.reload(); });
if (supa === null) guard(() => start().catch(e => { sessionStorage.clear(); token = ""; throw e; }));
setInterval(async () => { const r = sessionStorage.getItem("refresh"); if (supa && r) store(await auth("token?grant_type=refresh_token", {refresh_token: r})); }, 45 * 60 * 1000);

var saved = [], last = "";
const parseCases = text => text.split("\n").filter(l => l.trim()).map(l => { const [input, expect] = l.split("|").map(x => x.trim()); return {input, expect}; });
on("past", "change", async () => {
  if (!$("past").value) return;
  conversation = $("past").value; $("out").textContent = "";
  for (const r of await api(agent() + "/conversations/" + conversation)) { bubble(r.input, true); bubble(r.output || "Error: " + r.error); }
});
on("retry", "click", async () => { if (!last) throw Error("Nothing to retry yet"); $("run").elements.message.value = last; $("run").requestSubmit(); });
on("sets", "change", async () => {
  const d = saved.find(x => x.id === $("sets").value);
  if (d) { $("suite").elements.cases.value = d.cases.map(c => c.input + " | " + c.expect).join("\n"); $("setName").value = d.name; }
});
on("saveSet", "click", async () => {
  await api(agent() + "/evaluations/sets", {name: $("setName").value, cases: parseCases($("suite").elements.cases.value)}, "PUT"); await refresh();
});
$("run").elements.message.addEventListener("keydown", e => {
  if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); $("run").requestSubmit(); }
});
var current = [], toolList = [];
async function editor() {
  const a = current.find(x => x.id === $("agent").value); if (!a) return;
  const f = $("editAgent").elements;
  $("moveTo").replaceChildren(new Option("No workspace", ""), ...spaces.map(w => new Option(w.name, w.id))); $("moveTo").value = a.workspace_id || "";
  for (const k of ["name", "model", "instructions"]) f[k].value = a[k];
  $("editTools").replaceChildren(...toolList.map(t => {
    const l = document.createElement("label"), c = document.createElement("input"); c.type = "checkbox"; c.name = "editTool"; c.value = t.id; c.checked = a.tools.includes(t.id); l.append(c, t.label); return l;
  }));
  $("versions").replaceChildren(...(await api(agent() + "/versions")).reverse().map(v => {
    const d = document.createElement("details"), h = document.createElement("summary"), p = document.createElement("pre"), b = document.createElement("button");
    h.textContent = `Version ${v.number} · ${v.model}`; p.textContent = v.instructions; b.textContent = "Load into the form"; b.className = "ghost";
    b.onclick = () => {
      f.instructions.value = v.instructions; f.model.value = v.model;
      document.querySelectorAll("[name=editTool]").forEach(c => c.checked = v.tools.includes(c.value));
      $("msg").textContent = "Loaded. Save and publish to make it live.";
    };
    d.append(h, p, b); return d;
  }));
}
on("editAgent", "submit", async f => {
  const id = $("agent").value, a = current.find(x => x.id === id);
  await api(agent(), {name: f.name, model: f.model, instructions: f.instructions, temperature: a.temperature,
    tools: [...document.querySelectorAll("[name=editTool]:checked")].map(c => c.value)}, "PUT");
  await api(agent() + "/publish", {}); await agents(id);
});
on("archive", "click", async () => {
  if (!confirm("Archive this agent? It will stop answering, including through API keys.")) return;
  await api(agent() + "/archive", {}); await agents();
});
on("me", "submit", async f => api("/me", f, "PATCH"));
document.querySelector("[data-tab=tools]").addEventListener("click", () => { if ($("org").value) guard(actions); });
var spaces = [];
on("space", "change", () => agents());
on("newSpace", "submit", async f => { await api(org() + "/workspaces", f); $("newSpace").reset(); await agents($("agent").value); });
on("moveTo", "change", async () => { await api(agent() + "/workspace", {workspace_id: $("moveTo").value || null}, "PUT"); await agents(); });
const PRESETS = [
  ["DeepWiki", "https://mcp.deepwiki.com/mcp", "No token needed. Ask about public GitHub projects."],
  ["Context7", "https://mcp.context7.com/mcp", "Paste your Context7 API key as the token."],
  ["GitHub", "https://api.githubcopilot.com/mcp/", "Paste a GitHub token with only the access you need."],
  ["n8n", "", "In n8n add an MCP Server Trigger with Bearer auth, attach tools, activate it, then paste the Production URL and token here."],
  ["WhatsApp (local)", "http://127.0.0.1:9001/mcp", "Run examples/whatsapp_mcp.py and start the API with MCP_ALLOW_PRIVATE=1."],
  ["Demo shop (local)", "http://127.0.0.1:9000/mcp", "Run examples/mcp_server.py and start the API with MCP_ALLOW_PRIVATE=1."]];
$("preset").append(...PRESETS.map((p, i) => new Option(p[0], i)));
$("preset").addEventListener("change", () => {
  const p = PRESETS[$("preset").value]; $("hint").textContent = p ? p[2] : "";
  if (p) { const f = $("newServer").elements; f.name.value = p[0]; f.url.value = p[1]; f.token.value = ""; }
});
on("later", "click", async () => {
  const message = $("run").elements.message.value.trim(); if (!message) throw Error("Write a message first");
  const path = org() + "/jobs/", job = await api(agent() + "/jobs", {message}); $("run").reset();
  bubble(message, true); bubble("Queued…"); const box = $("out").lastChild;
  const timer = setInterval(async () => {
    const j = await api(path + job.id).catch(() => null);
    if (!j) return clearInterval(timer);
    if (j.status === "done" || j.status === "failed") { box.textContent = j.result.output || "Error: " + j.result.error; clearInterval(timer); }
    else box.textContent = j.status === "queued" ? "Queued… (is the worker running?)" : "Working…";
  }, 2000);
});
on("archived", "change", async () => {
  const id = $("archived").value; if (!id) return;
  await api(org() + "/agents/" + id + "/unarchive", {}); await agents(id);
});
document.querySelector("[data-tab=activity]").addEventListener("click", () => guard(async () => {
  const runs = await api(agent() + "/runs");
  $("runs").replaceChildren(...runs.map(r => {
    const d = document.createElement("details"), h = document.createElement("summary"), p = document.createElement("pre");
    h.textContent = `${r.created_at.slice(0, 16).replace("T", " ")} · ${r.status} · ${r.latency_ms} ms · ${r.input.slice(0, 40)}`;
    p.textContent = [`Question: ${r.input}`, ...r.tool_calls.map(c => `Tool ${c.tool} (${c.ms} ms): ${c.result.slice(0, 300)}`),
      r.sources.length ? "Documents: " + r.sources.join(", ") : "", "Answer: " + (r.output || r.error),
      `Version ${r.version} · ${r.input_tokens} tokens in, ${r.output_tokens} out`].filter(Boolean).join("\n");
    d.append(h, p); return d;
  }));
  if (!runs.length) $("runs").textContent = "No runs yet.";
}));
