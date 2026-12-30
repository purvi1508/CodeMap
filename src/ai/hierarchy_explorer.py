"""Offline, self-contained HTML navigator for all saved hierarchy pages."""
import html

def esc(value):
    return html.escape(str(value), quote=True)


def loc(ref):
    file = str(ref.get("file", "Unknown source"))
    if ref.get("start_line") is not None:
        file += ":" + str(ref["start_line"])
        if ref.get("end_line") not in (None, ref["start_line"]):
            file += "-" + str(ref["end_line"])
    if ref.get("section"):
        file += " (" + str(ref["section"]) + ")"
    return esc(file)


def ref_list(refs):
    return "<ul class='refs'>" + "".join(f"<li>{loc(r)}</li>" for r in refs) + "</ul>" if refs else ""


def node_row(n):
    details = n.get("details", {})
    title = esc(n["title"])
    subtitle = esc(n.get("subtitle") or "")
    rows = [f"<li><details class='node'><summary><b>{title}</b> <span>{subtitle}</span></summary>"]
    if n.get("description") and n["description"] != n.get("subtitle"):
        rows.append(f"<p>{esc(n['description'])}</p>")
    for label, key in (("Modules", "module_ids"), ("Functions", "function_ids"),
                       ("Classes", "class_ids"), ("Matched patterns", "pattern_ids"),
                       ("Entry declarations", "entry_declaration_ids")):
        ids = details.get(key, [])
        if ids:
            rows.append(f"<details><summary>{label} ({len(ids)})</summary><ul>" +
                        "".join(f"<li>{esc(i)}</li>" for i in ids) + "</ul></details>")
    if details.get("declarations"):
        rows.append("<ul>")
        for item in details["declarations"]:
            r = item["declaration"]
            label = r.get("route") or r.get("target") or r.get("kind") or "Declaration"
            rows.append(f"<li>{esc(label)} · {esc(r.get('kind', ''))} — {loc(r.get('source', {}))}</li>")
        rows.append("</ul>")
    if details.get("unresolved_lexical_calls"):
        rows.append("<details><summary>Unresolved lexical calls (not graph edges)</summary><ul>")
        for call in details["unresolved_lexical_calls"]:
            rows.append(f"<li>{esc(call.get('callee_expression', 'Unknown'))} — {loc(call.get('source', {}))}</li>")
        rows.append("</ul></details>")
    rows.append(ref_list(n.get("source_refs", [])))
    rows.append("</details></li>")
    return "".join(rows)


def relations(v):
    names = {n["id"]: n["title"] for n in v["nodes"]}
    if not v["edges"]:
        return "<p class='muted'>No inter-node relationships on this page. This is a source inventory, not evidence that these files are unused.</p>"
    rows = ["<ul class='relations'>"]
    for e in v["edges"]:
        rows.append(f"<li><details><summary>{esc(names[e['source']])} → {esc(names[e['target']])} <span>{esc(e.get('label') or e['kind'])}</span></summary>")
        rows.append(ref_list(e.get("source_refs", [])))
        if e.get("details", {}).get("call_names"):
            rows.append("<p>Observed names: " + esc(", ".join(e["details"]["call_names"])) + "</p>")
        rows.append("</details></li>")
    return "".join(rows) + "</ul>"


CSS = """
:root{color-scheme:light;--ink:#17283e;--muted:#52647a;--line:#dce4ef;--blue:#1554a0}
*{box-sizing:border-box}body{margin:0;background:#f4f7fb;color:var(--ink);font:15px/1.55 system-ui,sans-serif}
header{background:#fff;border-bottom:1px solid var(--line);padding:24px max(22px,calc((100vw - 1420px)/2));}
h1{font-size:32px;line-height:1.2;margin:0 0 8px}h2{font-size:21px;line-height:1.3;margin:0 0 10px}p{margin:8px 0}
a{color:var(--blue)}.muted{color:var(--muted)}.metrics{display:flex;gap:12px;flex-wrap:wrap;margin:18px 0}
.metric{padding:10px 15px;background:#eef3fb;border-radius:8px;min-width:110px}.metric b{display:block;font-size:24px;line-height:1.2}
main{max-width:1420px;margin:auto;padding:18px 22px 60px}.toolbar{display:flex;gap:12px;flex-wrap:wrap;align-items:center;margin:0 0 20px}
input,select,button{font:inherit;border:1px solid #b9c8dc;border-radius:6px;padding:8px 12px;background:white;color:var(--ink)}
input{flex:1;min-width:220px}button{cursor:pointer}button:hover{background:#ebf3ff}label{font-weight:600}
section{background:#fff;border:1px solid var(--line);border-radius:12px;margin:0 0 20px;padding:18px}
.page{border:1px solid var(--line);border-radius:8px;margin:10px 0;padding:12px 15px}.page>summary{font-weight:650;cursor:pointer}
summary{cursor:pointer;overflow-wrap:anywhere}summary span{font-size:13px;font-weight:400;color:var(--muted)}
.viewer{max-height:72vh;overflow:auto;border:1px solid var(--line);border-radius:8px;background:white;margin:10px 0}
.viewer img{display:block;width:100%;height:auto;max-width:none}.actions{display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin:12px 0}
.actions output{min-width:50px;text-align:center}.nodes,.relations{list-style:none;padding:0;margin:8px 0}.nodes>li,.relations>li{padding:7px 0;border-bottom:1px solid #e7edf4}
.node{overflow-wrap:anywhere}.refs{font:12px/1.5 ui-monospace,monospace;overflow-wrap:anywhere}
.page[hidden],section[hidden]{display:none}.source-details{margin-top:12px;padding:8px 0}.badge{display:inline-block;background:#e9f0f8;border-radius:4px;padding:1px 7px;font-size:12px;margin-left:7px}
@media(max-width:700px){h1{font-size:25px}header{padding:18px}main{padding:12px}section{padding:12px}.metric{min-width:90px}.toolbar{display:block}.toolbar>*{margin:4px 0;width:100%}}
"""
JS = """
const search=document.getElementById('search'),level=document.getElementById('level'),status=document.getElementById('status');
function filter(){
 const query=search.value.toLowerCase().trim(),type=level.value;let count=0;
 document.querySelectorAll('section.graph').forEach(section=>{
  let shown=0;
  section.querySelectorAll('.page').forEach(page=>{
   const match=(!type||section.dataset.level===type)&&(!query||page.textContent.toLowerCase().includes(query)||section.dataset.title.toLowerCase().includes(query));
   page.hidden=!match;if(match){shown++;count++;if(query)page.open=true;}
  });section.hidden=shown===0;
 });status.textContent=count+' pages shown';
}
search.addEventListener('input',filter);level.addEventListener('change',filter);
document.querySelectorAll('.zoom').forEach(button=>button.addEventListener('click',()=>{
 const page=button.closest('.page'),img=page.querySelector('img'),out=page.querySelector('output');
 let zoom=Number(img.dataset.zoom||100);
 zoom=button.dataset.action==='reset'?100:Math.max(50,Math.min(300,zoom+Number(button.dataset.action)));
 img.style.width=zoom+'%';img.dataset.zoom=zoom;out.textContent=zoom+'%';
}));
filter();
"""


def write_index(plan, root, quality, selected):
    verified = {(r["view_id"], r["kind"]) for r in quality.get("verified_artifacts", []) if r.get("view_id")}
    if quality["status"] == "failed":
        verified = set()
    views = {v["id"]: v for v in plan["views"]}
    metrics = plan["coverage"]
    imgs = len({pid for pid, kind in verified if kind in {"png", "svg"}})
    chunks = ["<!doctype html><html lang='en'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'>",
              f"<title>{esc(plan['project_name'])} · CodeMap</title><style>{CSS}</style></head><body>",
              f"<header><h1>{esc(plan['project_name'])} · Architecture explorer</h1>",
              "<p class='muted'>Source-backed static analysis; not a verified runtime trace.</p><div class='metrics'>"]
    for label, value in (("Components", metrics["components"]), ("Modules", metrics["modules"]),
                         ("Entries", metrics["entry_declarations"]), ("Planned pages", len(views)),
                         ("Verified images", imgs)):
        chunks.append(f"<div class='metric'><b>{value}</b>{label}</div>")
    chunks.append(f"</div><p>Quality: <b>{esc(quality['status'])}</b> · <a href='hierarchy_view_plan.json'>Full plan</a> · <a href='hierarchy_quality_report.json'>Quality report</a></p></header><main>")
    chunks.append("<div class='toolbar'><label for='search'>Find code</label><input id='search' placeholder='Search functions, files, routes or components' type='search'><label for='level'>View</label><select id='level'><option value=''>All views</option>")
    for level, label in (("project","Project"),("focus","Focal function"),("packages","Packages"),("modules","Modules"),("entries","Entry declarations")):
        chunks.append(f"<option value='{level}'>{label}</option>")
    chunks.append("</select><span id='status' role='status'></span></div>")
    md = [f"# {plan['project_name']} — Architecture explorer", "Static source candidates, not a runtime trace.",
          f"Planned pages: {len(views)}; verified image pages: {imgs}; quality: {quality['status']}."]
    for g in plan["graphs"]:
        # Rendered and relationship-bearing pages first; inventories remain browsable.
        ranked = sorted(g["page_ids"], key=lambda pid: (not any((pid,k) in verified for k in ("png","svg")),
                                                            not bool(views[pid]["edges"]), -len(views[pid]["edges"]),pid))
        chunks.append(f"<section class='graph' data-level='{esc(g['level'])}' data-title='{esc(g['title'])}'><h2>{esc(g['title'])}</h2>")
        md.append(f"\n## {g['title']}")
        for pid in ranked:
            v=views[pid]
            kind = "svg" if (pid,"svg") in verified else "png" if (pid,"png") in verified else None
            tag = "Verified diagram" if kind else "Source inventory" if not v["edges"] else "Relationship details"
            # Only the project and focal graphs are open by default.
            opened = " open" if kind and g["level"] in {"project","focus"} else ""
            chunks.append(f"<details class='page' id='{esc(pid)}'{opened}><summary>{esc(v['title'])}<span class='badge'>{tag}</span> <span>{len(v['nodes'])} nodes · {len(v['edges'])} edges</span></summary>")
            if kind:
                chunks.append("<div class='actions'><button class='zoom' data-action='-25' type='button' aria-label='Zoom out'>−</button><output>100%</output><button class='zoom' data-action='25' type='button' aria-label='Zoom in'>+</button><button class='zoom' data-action='reset' type='button'>Fit</button>")
                for ext in ("svg","png"):
                    if (pid,ext) in verified:
                        chunks.append(f"<a href='rendered/{esc(pid)}.{ext}' target='_blank' rel='noopener'>Open {ext.upper()}</a>")
                chunks.append(f"</div><div class='viewer'><img loading='lazy' src='rendered/{esc(pid)}.{kind}' alt='{esc(v['title'])}'></div>")
            else:
                chunks.append("<p class='muted'>No verified image for this page. All saved nodes and relationships are available below.</p>")
            chunks.append(f"<details class='source-details'{' open' if not kind else ''}><summary>Nodes, source locations and relationships</summary><ul class='nodes'>")
            chunks.extend(node_row(n) for n in v["nodes"])
            chunks.append("</ul>"+relations(v)+"</details></details>")
            md.append(f"- {pid}" + (f" — [{kind.upper()}](rendered/{pid}.{kind})" if kind else " — source details in HTML"))
        chunks.append("</section>")
    if plan.get("unassigned_entries"):
        chunks.append("<section><h2>Unassigned entry declarations</h2><ul>")
        for item in plan["unassigned_entries"]:
            r=item["declaration"]
            chunks.append(f"<li>{esc(r.get('target') or r.get('route') or r.get('kind'))} — {loc(r.get('source', {}))}</li>")
        chunks.append("</ul></section>")
    chunks.append(f"</main><script>{JS}</script></body></html>")
    (root/"architecture_index.html").write_text("\n".join(chunks),encoding="utf-8")
    (root/"architecture_index.md").write_text("\n".join(md)+"\n",encoding="utf-8")
