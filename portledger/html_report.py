"""Interactive self-contained HTML Port Map & Conflict Report for PortLedger."""

from __future__ import annotations

import html
import json
from portledger.ledger import LedgerReport


def render_html_report(report: LedgerReport) -> str:
    """Render an interactive dark-mode HTML port ownership and conflict map."""
    payload = json.dumps(report.to_dict()).replace("</", "<\\/")
    dev_count = sum(1 for b in report.live_bindings if b.is_dev_server)
    conf_color = "#ff5f6d" if report.conflicts else "#2ee59d"

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8"/>
<meta name="viewport" content="width=device-width,initial-scale=1"/>
<title>PortLedger — Local Service & Port Map</title>
<style>
  :root {{
    --bg:#090d18; --surface:#121a2e; --sec:#1a2644; --text:#eef4ff; --muted:#9fb0d0;
    --primary:#22d3ee; --accent:#ff6b4a; --ok:#2ee59d;
  }}
  * {{ box-sizing:border-box; }}
  body {{ margin:0; font-family:Inter, ui-sans-serif, system-ui, sans-serif; background:var(--bg); color:var(--text); }}
  .bg {{ position:fixed; inset:0; z-index:-1; pointer-events:none; }}
  .wrap {{ max-width:1120px; margin:0 auto; padding:38px 24px 72px; }}
  .hero {{ background:linear-gradient(145deg, rgba(18,26,46,0.92), rgba(10,15,28,0.96));
    border:1px solid rgba(34,211,238,0.24); border-radius:22px; padding:30px; box-shadow:0 24px 60px rgba(0,0,0,0.45); }}
  .top {{ display:flex; flex-wrap:wrap; justify-content:space-between; align-items:center; gap:18px; }}
  .pill {{ display:inline-block; padding:5px 12px; border-radius:999px; font-size:12px; font-weight:700;
    background:rgba(34,211,238,0.14); color:var(--primary); border:1px solid rgba(34,211,238,0.35); }}
  h1 {{ margin:10px 0 4px; font-size:30px; }}
  .sub {{ margin:0; color:var(--muted); font-size:14px; }}
  .stat-box {{ padding:14px 22px; border-radius:16px; background:rgba(9,13,24,0.8); border:1px solid rgba(255,255,255,0.1); text-align:center; }}
  .stat-box .v {{ font-size:30px; font-weight:800; color:{conf_color}; }}
  .stat-box .l {{ font-size:11px; color:var(--muted); letter-spacing:0.08em; font-weight:700; }}
  .kpis {{ display:grid; grid-template-columns:repeat(auto-fit, minmax(170px,1fr)); gap:14px; margin-top:22px; }}
  .kpi {{ background:rgba(26,38,68,0.58); border:1px solid rgba(255,255,255,0.08); border-radius:14px; padding:15px; transition:transform .2s; }}
  .kpi:hover {{ transform:translateY(-3px); border-color:rgba(34,211,238,0.45); }}
  .kpi .n {{ font-size:24px; font-weight:800; }}
  .kpi .t {{ font-size:12px; color:var(--muted); }}
  .tabs {{ display:flex; flex-wrap:wrap; gap:8px; margin:24px 0 16px; }}
  .tab {{ border:1px solid rgba(255,255,255,0.1); background:var(--surface); color:var(--muted); padding:8px 14px; border-radius:10px; font-weight:600; cursor:pointer; }}
  .tab.active {{ background:linear-gradient(135deg, var(--primary), #3b82f6); color:#050b16; border-color:transparent; }}
  .grid {{ display:grid; gap:12px; }}
  .card {{ position:relative; background:var(--surface); border:1px solid rgba(255,255,255,0.09); border-radius:15px; padding:18px; overflow:hidden; }}
  .card::before {{ content:""; position:absolute; inset:0; background:radial-gradient(320px circle at var(--mx,50%) var(--my,50%), rgba(34,211,238,0.12), transparent 65%); opacity:0; transition:opacity .2s; pointer-events:none; }}
  .card:hover::before {{ opacity:1; }}
  .mono {{ font-family:ui-monospace, Consolas, monospace; font-size:13px; color:var(--primary); }}
  .tag {{ display:inline-block; padding:3px 9px; border-radius:999px; font-size:11px; font-weight:800; background:rgba(34,211,238,0.16); color:var(--primary); }}
  .tag.warn {{ background:rgba(255,107,74,0.18); color:#ff967f; }}
  .empty {{ padding:28px; text-align:center; border-radius:14px; background:var(--surface); border:1px dashed rgba(46,229,157,0.35); color:var(--ok); }}
</style>
</head>
<body>
<div class="bg">
  <svg viewBox="0 0 1440 900" width="100%" height="100%" preserveAspectRatio="none" xmlns="http://www.w3.org/2000/svg">
    <defs>
      <radialGradient id="l1" cx="15%" cy="15%" r="48%"><stop offset="0%" stop-color="#22d3ee" stop-opacity="0.22"/><stop offset="100%" stop-color="#090d18" stop-opacity="0"/></radialGradient>
      <radialGradient id="l2" cx="85%" cy="24%" r="44%"><stop offset="0%" stop-color="#ff6b4a" stop-opacity="0.16"/><stop offset="100%" stop-color="#090d18" stop-opacity="0"/></radialGradient>
    </defs>
    <rect width="1440" height="900" fill="url(#l1)"/>
    <rect width="1440" height="900" fill="url(#l2)"/>
    <path d="M0,745 C360,670 720,835 1080,730 C1240,685 1350,720 1440,765 L1440,900 L0,900 Z" fill="#121a2e" fill-opacity="0.65"/>
  </svg>
</div>
<div class="wrap">
  <section class="hero">
    <div class="top">
      <div>
        <span class="pill">PORTLEDGER • LIVE SOCKET & CONFLICT MAP</span>
        <h1>Local Ports & Service Ownership</h1>
        <p class="sub">Workspace: <code>{html.escape(report.workspace)}</code></p>
      </div>
      <div class="stat-box"><div class="v">{len(report.conflicts)}</div><div class="l">CONFLICTS</div></div>
    </div>
    <div class="kpis">
      <div class="kpi"><div class="n">{len(report.live_bindings)}</div><div class="t">Listening Ports</div></div>
      <div class="kpi"><div class="n" style="color:#22d3ee">{dev_count}</div><div class="t">Dev Listeners</div></div>
      <div class="kpi"><div class="n">{len(report.declared_ports)}</div><div class="t">Declared Manifest Ports</div></div>
      <div class="kpi"><div class="n" style="color:#2ee59d">{', '.join(map(str, report.free_suggestions[:3])) or '—'}</div><div class="t">Next Free Ports</div></div>
    </div>
  </section>

  <div class="tabs">
    <button class="tab active" data-tab="dev">Dev Servers ({dev_count})</button>
    <button class="tab" data-tab="all">All Listeners ({len(report.live_bindings)})</button>
    <button class="tab" data-tab="conflicts">Conflicts ({len(report.conflicts)})</button>
    <button class="tab" data-tab="declared">Declared ({len(report.declared_ports)})</button>
  </div>
  <div class="grid" id="list"></div>
</div>
<script>
const REPORT = {payload};
let tab = "dev";
const esc = s => String(s||"").replace(/[&<>"]/g, c => ({{"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}}[c]));
function render() {{
  const el = document.getElementById("list");
  let rows = [];
  if (tab === "dev" || tab === "all") {{
    rows = REPORT.live_bindings.filter(b => tab === "all" || b.is_dev_server);
    if (!rows.length) {{ el.innerHTML = '<div class="empty">No matching listening ports found.</div>'; return; }}
    el.innerHTML = rows.map(b => `
      <div class="card">
        <span class="tag">:${{b.port}} • ${{esc(b.protocol)}}</span>
        <span class="mono" style="margin-left:10px">${{esc(b.process_name)}} (PID ${{b.pid}})</span>
        ${{b.git_repo ? `<span class="tag" style="margin-left:8px">repo: ${{esc(b.git_repo)}}</span>` : ""}}
        <div style="margin:8px 0;font-size:13px;color:#9fb0d0">${{esc(b.command_line || b.address)}}</div>
        <div class="mono" style="font-size:12px">Stop cmd: ${{esc(b.kill_command)}}</div>
      </div>`).join("");
  }} else if (tab === "conflicts") {{
    if (!REPORT.conflicts.length) {{ el.innerHTML = '<div class="empty">Zero live or workspace port conflicts!</div>'; return; }}
    el.innerHTML = REPORT.conflicts.map(c => `
      <div class="card">
        <span class="tag warn">${{esc(c.severity)}} • ${{esc(c.kind)}} (:${{c.port}})</span>
        <div style="margin:8px 0">${{esc(c.message)}}</div>
        <div style="font-size:13px;color:#9fb0d0">Fix: ${{esc(c.recommendation)}}</div>
      </div>`).join("");
  }} else {{
    if (!REPORT.declared_ports.length) {{ el.innerHTML = '<div class="empty">No ports declared in .env / docker-compose / package.json.</div>'; return; }}
    el.innerHTML = REPORT.declared_ports.map(d => `
      <div class="card">
        <span class="tag">:${{d.port}} • ${{esc(d.project)}}</span>
        <span class="mono" style="margin-left:10px">${{esc(d.source_file)}}</span>
        <div style="margin-top:6px;font-size:13px;color:#9fb0d0">${{esc(d.detail)}}</div>
      </div>`).join("");
  }}
  document.querySelectorAll(".card").forEach(c => c.addEventListener("mousemove", e => {{
    const r = c.getBoundingClientRect();
    c.style.setProperty("--mx", `${{e.clientX - r.left}}px`);
    c.style.setProperty("--my", `${{e.clientY - r.top}}px`);
  }}));
}}
document.querySelectorAll(".tab").forEach(b => b.addEventListener("click", () => {{
  document.querySelectorAll(".tab").forEach(x => x.classList.remove("active"));
  b.classList.add("active"); tab = b.dataset.tab; render();
}}));
render();
</script>
</body>
</html>
"""
