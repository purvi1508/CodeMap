"""Offline gallery. Render generated diagrams as isolated images, escape source text."""
from base64 import b64encode
from html import escape
from pathlib import Path


import json
from . import rlm_case
from .reading_guide import ROOT, RLM_DIGEST, index_source


def explanation(extra, key):
    item = extra["accepted"].get(key)
    if not item:
        return ""
    html = '<div class="box"><small>ONLINE INTERPRETATION · UNVERIFIED</small>'
    for k,title in (("what","Mechanism"),("why","Reasoning"),("effect","Consequence")):
        html += f'<b>{title}</b><p>{escape(item[k])}</p>'
    return html + "Referenced nodes · " + escape(", ".join(item["anchors"])) + "</div>"


def gallery(plan, folder, report, evidence, extra):
    focus = plan["focal_function_id"]
    rows = index_source(evidence,focus)
    pinned = (evidence["snapshot"]["ingested_file_digest"] == RLM_DIGEST and focus == ROOT)
    base = rlm_case.BASE.split("src/rlm/core.py")[0] if pinned else ""
    payload = json.dumps(dict(rows=rows, focus=focus, base=base)).replace("<", r"\u003c")
    intro = rlm_case.lesson() if pinned else (
        "<small>ENTRY POINT</small><h2>" + escape(rows[focus]["name"]) + "</h2><p>" +
        escape(rows[focus]["summary"].get("purpose") or "Start with the selected operation.") +
        "</p><p>Explore its direct callers, follow a dependency and check which outputs reach the caller. "
        "Source links describe possible calls. A branch can prevent an individual call from running.</p>")
    intro += explanation(extra,"overview")
    intro += f'<p>{sum("parent" in r for r in rows.values())} functions including the entry are reachable by resolved calls. The explorer also includes functions outside this path.</p>'
    explorer = f"""<small>FUNCTION EXPLORER &nbsp; / &nbsp; {len(rows)} SYMBOLS</small>
<h2>Follow a function</h2><input id="search" type="search" placeholder="Search by name or file" aria-label="Find function">
<select id="functions" aria-label="Choose function"></select><div id="functionInfo"></div>"""
    out = Path(folder)
    tabs = ['<button>Start here</button>', '<button>Function explorer</button>']
    sections = [f"<article>{intro}</article>", f"<article hidden>{explorer}</article>"]
    for i, tab in enumerate(tabs):
        tabs[i] = tab.replace("<button>", f'<button data-i="{i}">')
    for view in plan["views"]:
        path = out / "architecture_rendered" / (view["id"] + ".svg")
        if not path.is_file():
            continue
        i = len(tabs)
        title = escape(view["title"])
        tabs.append(f'<button data-i="{i}">{i-1:02} &nbsp;{title}</button>')
        image = b64encode(path.read_bytes()).decode()
        rows = []
        for n in view["nodes"]:
            loc = n["source_refs"]
            source = ", ".join(dict.fromkeys(x["file"] + (":"+str(x["start_line"]) if x.get("start_line") else "") for x in loc))
            detail = n.get("description") or n.get("subtitle") or ""
            rows.append(f'<tr><th>{escape(n["title"])}</th><td>{escape(detail)}</td><td>{escape(source)}</td></tr>')
        tip = escape(rlm_case.NOTES.get(view["id"],"") if pinned else view["purpose"])
        insight = explanation(extra, view["id"])
        sections.append(f"""<article hidden><small>VIEW {i-1:02} &nbsp; / &nbsp; {len(rows)} NODES &nbsp; / &nbsp; {len(view['edges'])} EDGES</small>
<h2>{title}</h2><p>{escape(view["note"])}</p>
<p class="impact">{tip}</p>{insight}
<div class="scroll"><img alt="{title}" src="data:image/svg+xml;base64,{image}"></div>
<details><summary>Inspect nodes and source locations ({len(rows)})</summary><table>
<thead><tr><th>Node</th><th>Description</th><th>Source</th></tr></thead><tbody>{''.join(rows)}</tbody></table></details></article>""")
    html = """<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>CodeMap · Evidence replay</title><style>
*{box-sizing:border-box}body{margin:0;font:15px/1.5 system-ui;color:#132c40;background:#f4f7f9}
header{background:#102e40;color:white;padding:24px 4vw}main{display:grid;grid-template-columns:260px minmax(0,1fr);gap:22px;padding:24px 4vw}
small{font-weight:700;letter-spacing:.1em;color:#087065}header small{color:#80e4d6}
h1,h2{line-height:1.2;margin:8px 0}header p{color:#cce1eb}p{margin:6px 0 15px}
button{border:0;color:inherit;display:block;text-align:left;padding:12px;width:100%;border-radius:8px;font:inherit;background:transparent;cursor:pointer}
button:hover{background:#dae8ef}button.active{background:#086960;color:white}
article{background:white;border-radius:14px;padding:24px;min-width:0}img{max-height:66vh;width:100%;object-fit:contain;cursor:zoom-in}
img.big{width:auto;max-height:none;cursor:zoom-out}.scroll{overflow:auto}
summary{cursor:pointer;padding:12px 0;color:#086960;font-weight:600}table{font-size:14px;table-layout:fixed;width:100%;border-collapse:collapse}
th,td{overflow-wrap:anywhere;text-align:left;vertical-align:top;border-top:1px solid #dae4ea;padding:10px}th:first-child{width:25%}
@media(max-width:800px){main{display:block}nav{display:flex;overflow:auto;margin-bottom:12px}button{min-width:175px}article{padding:12px}}
section{min-width:0}.box,.stage{border:1px solid #d9e4eb;padding:19px;border-radius:12px;margin:16px 0}
.box{background:#eff9f6}.box b,#functionInfo b{display:block;margin-top:10px}h3{margin:10px 0;font-size:19px}
.impact{border-left:3px solid #0a817a;padding:6px 14px;background:#f5fafb}
.inline{display:inline-block;width:auto;padding:5px 9px;font-size:14px;color:#00675c;background:#e5f4f1;margin:4px}
a{color:#155a96}#search,select{width:100%;border:1px solid #bccecf;padding:12px;background:white;border-radius:8px;margin:6px 0;font:inherit}
pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#f2f5fa;padding:12px}article{overflow-wrap:anywhere}
@media(min-width:801px){nav{position:sticky;top:12px;align-self:start;max-height:96vh;overflow:auto}}
@media(max-width:800px){button.inline{min-width:0}nav{position:sticky;top:0;background:#eef4f7}}
</style>"""
    usage = extra.get("usage", {})
    mode = (f"Online · {len(extra['accepted'])} explanations accepted" if extra["online"] and extra["accepted"]
            else "Online requested · no accepted explanations" if extra["online"] else "Saved evidence")
    stats = f"{usage.get('attempted_calls',0)} new API attempts · {usage.get('total_tokens',0):,} reported tokens"
    html += f"""<header><small>CODEMAP &nbsp; / &nbsp; {mode}</small><h1>{escape(plan['project_name'])} · Repository guide</h1>
<p>{len(tabs)-2} diagrams · {stats} · Static checks {escape(report['status'])}</p>
Saved AI summaries and labels are unverified. Click a diagram to zoom.</header>
<main><nav>{''.join(tabs)}</nav><section>{''.join(sections)}</section></main>"""
    html += f'<script type="application/json" id="records">{payload}</script>'
    html += """<script>
const tabs=[...document.querySelectorAll('nav button')],pages=[...document.querySelectorAll('article')];
function show(i){tabs.forEach((t,j)=>{t.classList.toggle('active',i===j);pages[j].hidden=i!==j})}
tabs.forEach((t,i)=>t.onclick=()=>{show(i);window.scrollTo(0,0)});document.querySelectorAll('img').forEach(el=>el.onclick=()=>el.classList.toggle('big'));show(0);
</script></body></html>"""
    html = html.replace("</body>", "<script>" + Path(__file__).with_name("guide_ui.js").read_text(encoding="utf-8") + "</script></body>")
    (out / "CodeMap_Replay.html").write_text(html,encoding="utf-8")
