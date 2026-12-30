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
async function agents(selected) {
  fill($("agent"), $("org").value ? (await api(org() + "/agents")).filter(a => !a.archived) : [], a => a.name);
  $("agent").value = selected || $("agent").options[0]?.value || ""; await refresh();
}
async function load(selected) {
  const me = await api("/me");
  fill($("org"), me.organizations, o => o.slug); if (selected) $("org").value = selected;
  $("auth").hidden = true; $("app").hidden = $("org").hidden = $("logout").hidden = false;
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
  const a = await api(org() + "/agents", {...f, tools: f.useTools ? ["calculator", "current_time"] : []});
  await api(org() + "/agents/" + a.id + "/publish", {}); $("newAgent").reset(); await agents(a.id);
});
on("run", "submit", async f => {
  const r = await api(agent() + "/run", {...f, conversation_id: conversation});
  conversation = r.conversation_id;
  const used = r.tool_calls.length ? "Used: " + r.tool_calls.map(c => c.tool).join(", ") + "\n" : "";
  const from = r.sources.length ? "\nSources searched: " + r.sources.join(", ") : "";
  $("out").textContent += "You: " + f.message + "\n" + used + (r.status === "completed" ? "Agent: " + r.output : "Error: " + r.error) + from + "\n\n";
  $("run").reset();
});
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
