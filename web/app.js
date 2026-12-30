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
  if (!$("agent").value) return;
  list($("docList"), await api(agent() + "/documents"), d => d.name, d => api(agent() + "/documents/" + d.id, null, "DELETE"));
  $("report").textContent = show((await api(agent() + "/evaluations"))[0]);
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
  $("toolChoices").replaceChildren(...(await api(org() + "/tools")).map(t => {
    const l = document.createElement("label"), c = document.createElement("input"); c.type = "checkbox"; c.name = "tool"; c.value = t.id; l.append(c, t.label); return l;
  }));
  const servers = await api(org() + "/mcp").catch(() => []);
  $("servers").replaceChildren(...servers.map(v => {
    const box = document.createElement("div"), h = document.createElement("h4"), find = document.createElement("button");
    h.textContent = v.name + " · " + v.url; find.textContent = "Discover tools"; find.className = "ghost";
    find.onclick = () => guard(async () => { await api(org() + "/mcp/" + v.id + "/discover", {}); await tools(); }, find);
    box.append(h, find, ...v.tools.map(t => {
      const l = document.createElement("label"), c = document.createElement("input"); c.type = "checkbox"; c.checked = t.approved;
      c.onchange = () => guard(async () => { await api(org() + "/mcp/tools/" + t.id, {approved: c.checked}, "PUT"); await tools(); });
      l.style.display = "block"; l.append(c, t.name + ": " + t.description); return l;
    }));
    return box;
  }));
}
async function agents(selected) {
  const items = $("org").value ? (await api(org() + "/agents")).filter(a => !a.archived) : [];
  fill($("agent"), items, a => a.name);
  $("agent").value = selected || $("agent").options[0]?.value || ""; cards(items); await refresh(); await tools();
}
async function load(selected) {
  const me = await api("/me");
  fill($("org"), me.organizations, o => o.slug); if (selected) $("org").value = selected;
  $("auth-wrap").hidden = true; $("app").hidden = $("org").hidden = $("logout").hidden = false;
  await agents();
}
function tab(name) {
  for (const b of document.querySelectorAll("nav button")) { b.classList.toggle("on", b.dataset.tab === name); $(b.dataset.tab).hidden = b.dataset.tab !== name; }
}
document.querySelectorAll("nav button").forEach(b => b.onclick = () => tab(b.dataset.tab)); tab("chat");
on("auth", "submit", async (f, e) => {
  if (e.submitter.value === "register") await api("/auth/register", f);
  token = (await api("/auth/login", f)).token; sessionStorage.setItem("token", token); await load();
});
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
on("run", "submit", async f => {
  const path = agent() + "/run";
  bubble(f.message, true); $("run").reset();
  const r = await api(path, {...f, conversation_id: conversation});
  conversation = r.conversation_id;
  const detail = [...r.tool_calls.map(c => `Tool ${c.tool}: ${c.result.slice(0, 200)}`), r.sources.length ? "Searched: " + r.sources.join(", ") : ""].filter(Boolean).join("\n");
  bubble(r.status === "completed" ? r.output : "Error: " + r.error, false,
    [`v${r.version} · ${r.latency_ms} ms · ${r.input_tokens + r.output_tokens} tokens · ${r.tool_calls.length} tool calls`, detail || "No tools or documents used."]);
});
on("newServer", "submit", async f => { await api(org() + "/mcp", f); $("newServer").reset(); await tools(); });
on("fresh", "click", async () => { conversation = null; $("out").textContent = ""; });
on("doc", "change", async () => {
  const file = $("doc").files[0];
  await api(agent() + "/documents", {name: file.name.slice(0, 120), text: await file.text()}); $("doc").value = ""; await refresh();
});
on("suite", "submit", async f => {
  const cases = f.cases.split("\n").filter(l => l.trim()).map(l => {
    const [input, expect] = l.split("|").map(x => x.trim());
    if (!input || !expect) throw Error("Each line needs: question | expected text");
    return {input, expect};
  });
  $("report").textContent = show(await api(agent() + "/evaluations", {cases}));
});
on("apiKey", "click", async () => {
  const k = await api(agent() + "/keys", {name: "web"}); await refresh(); $("secret").textContent = "Copy now, shown once:\n" + k.key;
});
on("logout", "click", async () => { await api("/auth/logout", {}).catch(() => {}); sessionStorage.clear(); location.reload(); });
if (token) load().catch(() => { sessionStorage.clear(); token = ""; });
