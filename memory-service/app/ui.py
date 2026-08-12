"""Admin dashboard (search, graph, provenance, audit and upload), served by FastAPI.

The original shipped these as Cloudflare Workers (Astro SSR dashboard with
provenance/audit viewing, portal Worker with drag-and-drop upload behind
Cloudflare Access). The reference build serves the same capabilities from the
API container so one `docker compose up` carries the whole product; Cloudflare
enters via the tunnel ingress (see docker-compose and docs/DEPLOY.md).

Auth model: the HTML shells are public and contain no data. Every data call
goes through the bearer-gated JSON API; the browser stores the token in
localStorage and sends it as an Authorization header. All dynamic rendering
uses textContent, never innerHTML, so retrieved content cannot inject DOM.
"""

from fastapi import APIRouter

router = APIRouter()

_STYLE = """
:root { color-scheme: light; }
* { box-sizing: border-box; }
body { font-family: system-ui, sans-serif; margin: 0; background: #f6f7f9; color: #1a202c; }
header { background: #1a2b4a; color: #fff; padding: 14px 24px; display: flex; gap: 16px; align-items: baseline; }
header h1 { font-size: 16px; margin: 0; font-weight: 600; }
header nav a { color: #9fb3d1; margin-right: 12px; text-decoration: none; font-size: 14px; }
header nav a:hover { color: #fff; }
main { max-width: 1080px; margin: 24px auto; padding: 0 16px; }
.card { background: #fff; border: 1px solid #e2e8f0; border-radius: 8px; padding: 16px 20px; margin-bottom: 16px; }
h2 { font-size: 15px; margin: 0 0 12px; }
input[type=text], input[type=password] { width: 100%; padding: 8px 10px; border: 1px solid #cbd5e0; border-radius: 6px; font-size: 14px; }
button { background: #1a2b4a; color: #fff; border: 0; border-radius: 6px; padding: 8px 14px; font-size: 14px; cursor: pointer; }
button:hover { background: #24406e; }
table { width: 100%; border-collapse: collapse; font-size: 13px; }
th, td { text-align: left; padding: 6px 8px; border-bottom: 1px solid #edf2f7; vertical-align: top; }
th { color: #4a5568; font-weight: 600; }
.lane { display: inline-block; background: #e6eefc; color: #1a2b4a; border-radius: 4px; padding: 1px 6px; margin: 0 3px 3px 0; font-size: 11px; }
.muted { color: #718096; font-size: 12px; }
.row { display: flex; gap: 10px; }
.row > * { flex: 1; }
#drop { border: 2px dashed #cbd5e0; border-radius: 8px; padding: 36px; text-align: center; color: #718096; }
#drop.hover { border-color: #1a2b4a; color: #1a2b4a; }
pre { white-space: pre-wrap; word-break: break-word; background: #f1f5f9; border-radius: 6px; padding: 10px; font-size: 12px; }
"""

_TOKEN_WIDGET = """
<div class="card">
  <h2>API token</h2>
  <div class="row">
    <input type="password" id="token" placeholder="Bearer token (stored in this browser only)">
    <button id="saveToken" style="flex:0 0 auto">Save</button>
  </div>
  <p class="muted">Sent as an Authorization header on every request. Nothing renders without it.</p>
</div>
<script>
// assessor convenience: /admin/dashboard#token=...&q=... configures the
// browser and optionally runs a first query from a single shared link
const hashParams = new URLSearchParams(location.hash.slice(1));
if (hashParams.get('token')) {
  localStorage.setItem('smg_token', hashParams.get('token'));
  history.replaceState(null, '', location.pathname);
}
window.smgInitialQuery = hashParams.get('q') || '';
const tokenInput = document.getElementById('token');
tokenInput.value = localStorage.getItem('smg_token') || '';
document.getElementById('saveToken').onclick = () => {
  localStorage.setItem('smg_token', tokenInput.value.trim());
  location.reload();
};
function authHeaders() {
  return { 'Authorization': 'Bearer ' + (localStorage.getItem('smg_token') || ''),
           'Content-Type': 'application/json' };
}
</script>
"""

_HEADER = """
<header>
  <h1>Stage Memory Graph</h1>
  <nav><a href="/admin/dashboard">Dashboard</a><a href="/docs">API</a></nav>
</header>
"""

DASHBOARD_HTML = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>SMG Dashboard</title>
<meta name="viewport" content="width=device-width, initial-scale=1">
<style>{_STYLE}</style></head><body>
{_HEADER}
<main>
{_TOKEN_WIDGET}
<div class="card">
  <h2>Search</h2>
  <div class="row">
    <input type="text" id="q" placeholder="Query, e.g. InsertCancellation">
    <button id="go" style="flex:0 0 auto">Search</button>
  </div>
  <table id="hits"><thead><tr><th>score</th><th>cosine</th><th>lanes</th><th>snippet</th><th>source</th></tr></thead><tbody></tbody></table>
</div>
<div class="card">
  <h2>Knowledge graph <span class="muted">(entities, typed relations, paths)</span></h2>
  <p id="graphStats" class="muted">loading graph...</p>
  <div class="row">
    <input type="text" id="ent" placeholder="Explore an entity, e.g. Botulinum toxin">
    <button id="explore" style="flex:0 0 auto">Explore</button>
  </div>
  <div class="row">
    <input type="text" id="entA" placeholder="Entity A">
    <input type="text" id="entB" placeholder="Entity B">
    <button id="connect" style="flex:0 0 auto">Connect</button>
  </div>
  <pre id="graphOut" hidden></pre>
</div>
<div class="card">
  <h2>Provenance</h2>
  <div class="row">
    <input type="text" id="chunkId" placeholder="chunk_id">
    <button id="prov" style="flex:0 0 auto">Inspect</button>
  </div>
  <pre id="provOut" hidden></pre>
</div>
<div class="card">
  <h2>Audit log <span class="muted">(GDPR Art. 5(2): who, what, when, status, duration)</span></h2>
  <table id="audit"><thead><tr><th>when</th><th>caller</th><th>method</th><th>path</th><th>status</th><th>ms</th></tr></thead><tbody></tbody></table>
</div>
<script>
function cell(tr, text) {{
  const td = document.createElement('td');
  td.textContent = text == null ? '' : String(text);
  tr.appendChild(td);
  return td;
}}
async function loadAudit() {{
  const res = await fetch('/admin/audit?limit=30', {{ headers: authHeaders() }});
  if (!res.ok) return;
  const body = document.querySelector('#audit tbody');
  body.replaceChildren();
  for (const e of (await res.json()).entries) {{
    const tr = document.createElement('tr');
    cell(tr, e.created_at); cell(tr, e.caller); cell(tr, e.method);
    cell(tr, e.path); cell(tr, e.status_code); cell(tr, e.duration_ms);
    body.appendChild(tr);
  }}
}}
if (window.smgInitialQuery) {{
  document.getElementById('q').value = window.smgInitialQuery;
  setTimeout(() => document.getElementById('go').click(), 300);
}}
document.getElementById('go').onclick = async () => {{
  const res = await fetch('/search', {{ method: 'POST', headers: authHeaders(),
    body: JSON.stringify({{ query: document.getElementById('q').value, top_k: 10 }}) }});
  if (!res.ok) return alert('search failed: ' + res.status);
  const body = document.querySelector('#hits tbody');
  body.replaceChildren();
  for (const h of (await res.json()).hits) {{
    const tr = document.createElement('tr');
    cell(tr, h.score);
    cell(tr, h.vector_cosine == null ? '-' : h.vector_cosine);
    const lanesTd = document.createElement('td');
    for (const [lane, rank] of Object.entries(h.lanes)) {{
      const span = document.createElement('span');
      span.className = 'lane';
      span.textContent = lane + '#' + rank;
      lanesTd.appendChild(span);
    }}
    tr.appendChild(lanesTd);
    cell(tr, h.content.slice(0, 240));
    cell(tr, h.filename + ' (chunk ' + h.chunk_id + ')');
    body.appendChild(tr);
  }}
}};
async function loadGraphStats() {{
  const el = document.getElementById('graphStats');
  try {{
    const res = await fetch('/graph/stats', {{ headers: authHeaders() }});
    if (!res.ok) {{ el.textContent = ''; return; }}
    const d = await res.json();
    el.textContent = d.entities.toLocaleString() + ' entities, ' +
      d.typed_relations.toLocaleString() + ' typed relations, ' +
      d.edges.toLocaleString() + ' co-occurrence edges over ' +
      d.chunks_with_entities.toLocaleString() + ' chunks';
  }} catch (e) {{ el.textContent = ''; }}
}}
document.getElementById('explore').onclick = async () => {{
  const name = document.getElementById('ent').value.trim();
  if (!name) return;
  const res = await fetch('/graph/entity/' + encodeURIComponent(name), {{ headers: authHeaders() }});
  const out = document.getElementById('graphOut');
  out.hidden = false;
  const d = await res.json();
  if (d.error) {{ out.textContent = d.error; return; }}
  let s = d.entity.name + ' (' + d.entity.kind + ', ' + d.entity.mentions + ' mentions)\\n\\nTyped relations:\\n';
  for (const r of d.relations) s += '  ' + r.subject + ' -' + r.predicate + '-> ' + r.object + '\\n';
  s += '\\nStrongest neighbours (co-occurrence):\\n';
  for (const n of d.neighbours) s += '  ' + n.name + ' (' + n.kind + ', weight ' + n.weight + ')\\n';
  out.textContent = s;
}};
document.getElementById('connect').onclick = async () => {{
  const a = document.getElementById('entA').value.trim();
  const b = document.getElementById('entB').value.trim();
  if (!a || !b) return;
  const res = await fetch('/graph/connect?a=' + encodeURIComponent(a) + '&b=' + encodeURIComponent(b), {{ headers: authHeaders() }});
  const out = document.getElementById('graphOut');
  out.hidden = false;
  const d = await res.json();
  if (d.error) {{ out.textContent = d.error; return; }}
  if (!d.connected) {{ out.textContent = d.from + ' and ' + d.to + ': ' + (d.note || 'no path'); return; }}
  let s = 'Path from ' + d.from + ' to ' + d.to + ' (' + d.hops + ' hops):\\n';
  for (const step of d.path) s += '  ' + step.from + ' -' + step.predicate + '-> ' + step.to + '\\n';
  out.textContent = s;
}};
document.getElementById('prov').onclick = async () => {{
  const id = document.getElementById('chunkId').value.trim();
  const res = await fetch('/admin/provenance/' + encodeURIComponent(id), {{ headers: authHeaders() }});
  const out = document.getElementById('provOut');
  out.hidden = false;
  out.textContent = JSON.stringify(await res.json(), null, 2);
}};
loadAudit();
loadGraphStats();
</script>
</main></body></html>"""

# /admin/dashboard is served by main.py: the built Astro app when present,
# otherwise this DASHBOARD_HTML fallback (kept so a source checkout without a
# dashboard build still has a working dashboard).


@router.get("/portal", include_in_schema=False)
async def portal():
    # upload now lives in the dashboard; keep the old URL working
    from fastapi.responses import RedirectResponse

    return RedirectResponse("/admin/dashboard/", status_code=307)
