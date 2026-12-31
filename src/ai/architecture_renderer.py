"""CodeMap Stage 12: render validated architecture plans using Graphviz.

Produces portable SVGs, high-resolution PNGs, editable DOT, and source-backed
node/edge explanations. No LLM, external icon URLs, or repository execution.
"""
from __future__ import annotations

import argparse
import base64
from collections import Counter
import html
import json
import math
from pathlib import Path
import re
import shutil
import subprocess
import textwrap
import xml.etree.ElementTree as ET

from PIL import Image
from .architecture_icons import IconStore

FONT="Helvetica"
SVG_NS="http://www.w3.org/2000/svg"
XLINK_NS="http://www.w3.org/1999/xlink"
SAFE_VIEW=re.compile(r"[a-z][a-z0-9_]{0,63}\Z")
SAFE_NODE=re.compile(r"[A-Z][A-Z0-9]*\Z")
NODE_STYLES={
    # background, border, accent, title
    "system":("#EEF2FF","#6366F1","#4338CA","#1E1B4B"),
    "entry":("#EFF6FF","#93C5FD","#2563EB","#172554"),
    "input":("#EFF6FF","#93C5FD","#2563EB","#172554"),
    "output":("#ECFDF5","#6EE7B7","#059669","#064E3B"),
    "component":("#FFFFFF","#A5B4FC","#4F46E5","#172554"),
    "module_group":("#EEF2FF","#A5B4FC","#4F46E5","#172554"),
    "process":("#FFFFFF","#A5B4FC","#4F46E5","#172554"),
    "decision":("#FFFBEB","#FBBF24","#B45309","#78350F"),
    "loop":("#FFFBEB","#FBBF24","#B45309","#78350F"),
    "terminal":("#F1F5F9","#94A3B8","#475569","#0F172A"),
    "boundary":("#F1F5F9","#94A3B8","#64748B","#334155"),
    "integration":("#FAF5FF","#D8B4FE","#7E22CE","#581C87"),
    "technology":("#FFFFFF","#CBD5E1","#475569","#0F172A"),
    "resource":("#EFF6FF","#93C5FD","#2563EB","#172554"),
    "network":("#F0F9FF","#7DD3FC","#0369A1","#0C4A6E"),
    "build_recipe":("#F1F5F9","#CBD5E1","#475569","#0F172A"),
}
GROUP_STYLES={
    "system_boundary":("#F5F7FF","#A5B4FC"),
    "logical_layer":("#F8FAFC","#CBD5E1"),
    "logical_boundary":("#F5F7FF","#C7D2FE"),
    "boundary":("#F8FAFC","#CBD5E1"),
    "configuration_boundary":("#F0F9FF","#BAE6FD"),
    "category":("#F8FAFC","#CBD5E1"),
}
EDGE_STYLES={
    "lexical_definition":("#64748B","dashed","Definition"),
    "callback_candidate":("#9333EA","dashed","Possible callback path"),
    "declared_entry":("#2563EB","solid","Entry"),
    "io_read_candidate":("#2563EB","solid","Input candidate"),
    "io_write_candidate":("#059669","solid","Output candidate"),
    "integration_call_candidate":("#9333EA","dashed","Integration candidate"),
    "static_call_candidate":("#4F46E5","solid","Static code call"),
    "static_import_candidate":("#64748B","dashed","Static import"),
    "data_dependency":("#4F46E5","solid","Data dependency"),
    "destination_path":("#64748B","dashed","Destination path"),
    "static_control_transfer":("#475569","solid","Static control transfer"),
    "declared_build_recipe":("#64748B","dashed","Build declaration"),
    "declared_startup_dependency":("#4F46E5","solid","Startup dependency"),
    "declared_network_membership":("#0284C7","dashed","Network membership"),
    "service_selector_match_candidate":("#0284C7","dashed","Selector match candidate"),
    "declared_ingress_backend":("#2563EB","solid","Ingress backend"),
}
DEFAULT_EDGE=("#64748B","solid","Static relationship")
MAX_RASTER_DIM=6500
MAX_RASTER_PIXELS=26_000_000
MAX_RENDER_NODES=180
MAX_RENDER_EDGES=400


def dotquote(value):
    # All dynamic DOT attributes are quoted and escaped.
    return json.dumps(str(value).replace("\x00",""),ensure_ascii=False)


def escape(value):
    # DOT HTML label syntax is distinct from SVG/HTML. Only escaped text
    # enters labels; all markup itself is authored by this renderer.
    return html.escape(str(value).replace("\x00",""),quote=True)


def wrap_lines(value,width,max_lines):
    text=" ".join(str(value or "").split())
    if not text:
        return []
    lines=textwrap.wrap(text,width=width,break_long_words=True,break_on_hyphens=False)
    if len(lines)>max_lines:
        lines=lines[:max_lines]
        lines[-1]=lines[-1].rstrip(" .…")+"…"
    return lines


def html_lines(value,width,max_lines,*,align="LEFT"):
    return f'<BR ALIGN="{align}"/>'.join(escape(s) for s in wrap_lines(value,width,max_lines))


def choose_technologies(n):
    # Prefer recognizable non-generic library roles over bookkeeping
    # imports in compact cards; all original imports remain in explanations.
    badges=n.get("details",{}).get("all_technology_imports",[]) or n.get("technology_badges",[])
    dedup={}
    for t in badges:
        if isinstance(t,dict) and t.get("name"):
            dedup[t["name"]]=t
    weak={"file","logs","cli","python-package","code"}
    priority=lambda t:(2 if t.get("icon_key") in weak else 1 if t.get("icon_key")=="python" else 0,
                        str(t["name"]).casefold())
    return sorted(dedup.values(),key=priority)[:3]


def technology_row(badges,icons):
    if not badges:
        return ""
    cells=[]
    for t in badges:
        name=escape(str(t["name"])[:18])
        path=escape(icons.get(t.get("icon_key")))
        cells.append(f'<TD WIDTH="19" HEIGHT="19" FIXEDSIZE="TRUE"><IMG SRC="{path}" SCALE="TRUE"/></TD>'
                     f'<TD ALIGN="LEFT"><FONT POINT-SIZE="9" COLOR="#334155">{name}</FONT></TD>')
    return ('<TR><TD COLSPAN="2" ALIGN="LEFT" CELLPADDING="5" BGCOLOR="#F8FAFC">'
            '<TABLE BORDER="0" CELLBORDER="0" CELLSPACING="2" CELLPADDING="2"><TR>'
            +"".join(cells)+'</TR></TABLE></TD></TR>')


def node_label(n,icons,view_kind):
    bg,border,accent,ink=NODE_STYLES.get(n["kind"],NODE_STYLES["component"])
    workflow=view_kind=="control_flow"
    compact=workflow or view_kind=="inventory"
    title=html_lines(n["title"],25 if compact else 30,3)
    if n["kind"]=="component":
        subtitle=n.get("description") or n.get("subtitle","")
    elif n["kind"]=="technology" and view_kind=="inventory":
        # The diagram's header already explains what the inventory means.
        subtitle=""
    else:
        subtitle=n.get("subtitle","")
        if n["kind"] in {"input","output"} and "." in subtitle and len(subtitle)>30:
            subtitle=subtitle.split(".")[-1]  # full qualified API in sidecar
    desc=html_lines(subtitle,36 if not compact else 30,4 if n["kind"]=="component" else 2)
    iconpath=escape(icons.get(n.get("icon_key")))
    icon_size=30 if compact else 37
    title_size=12 if compact else 14
    content=f'<FONT FACE="{FONT}" COLOR="{ink}" POINT-SIZE="{title_size}"><B>{title}</B></FONT>'
    if desc:
        content+=f'<BR ALIGN="LEFT"/><FONT FACE="{FONT}" POINT-SIZE="10" COLOR="#475569">{desc}</FONT>'
    badges=technology_row(choose_technologies(n),icons)
    # A simple rounded card with semantic colour, icon and readable text.
    return ('<TABLE BORDER="1" CELLBORDER="0" CELLSPACING="0" CELLPADDING="0" '
            f'COLOR="{border}" BGCOLOR="{bg}" STYLE="ROUNDED">'
            '<TR><TD BGCOLOR="'+bg+'" CELLPADDING="8" VALIGN="TOP">'
            f'<TABLE BORDER="0" CELLBORDER="0" CELLSPACING="0" CELLPADDING="0"><TR>'
            f'<TD WIDTH="{icon_size}" HEIGHT="{icon_size}" FIXEDSIZE="TRUE"><IMG SRC="{iconpath}" SCALE="TRUE"/></TD>'
            '</TR></TABLE></TD>'
            f'<TD ALIGN="LEFT" BALIGN="LEFT" CELLPADDING="9">{content}</TD></TR>'
            +badges+'</TABLE>')


def validate_render_input(plan):
    if plan.get("schema_version")!="1.0" or not isinstance(plan.get("views"),list):
        raise ValueError("Unsupported architecture view plan")
    seen=set()
    for v in plan["views"]:
        ident=v.get("id","")
        if not isinstance(ident,str) or not SAFE_VIEW.fullmatch(ident) or ident in seen:
            raise ValueError("Invalid or duplicate view ID")
        seen.add(ident)
        ids=set()
        for n in v["nodes"]:
            key=n["id"]
            if not isinstance(key,str) or not SAFE_NODE.fullmatch(key) or key in ids or n.get("kind") not in NODE_STYLES:
                raise ValueError("Invalid or duplicate node ID or kind")
            ids.add(key)
        group_ids=set(); grouped=set()
        for g in v.get("groups",[]):
            gid=g["id"]
            if not isinstance(gid,str) or not SAFE_NODE.fullmatch(gid) or gid in group_ids:
                raise ValueError("Invalid or duplicate group ID")
            group_ids.add(gid)
            members=g["node_ids"]
            if len(members)!=len(set(members)) or not set(members)<=ids or set(members)&grouped:
                raise ValueError("Invalid or overlapping logical boundary")
            grouped.update(members)
        for e in v["edges"]:
            if e["source"] not in ids or e["target"] not in ids:
                raise ValueError("Unknown graph edge endpoint")
        if v.get("counts")!={"nodes":len(v["nodes"]),"edges":len(v["edges"]),"groups":len(v["groups"])}:
            raise ValueError("Inconsistent view counts")
    return True


def edge_legend(view):
    kinds=list(dict.fromkeys(e["kind"] for e in view["edges"]))
    if not kinds:
        return '<FONT POINT-SIZE="10" COLOR="#64748B">Observed source imports · not a verified installed dependency list</FONT>'
    pieces=[]
    for k in kinds:
        color,style,label=EDGE_STYLES.get(k,DEFAULT_EDGE)
        symbol="—" if style=="solid" else "– –"
        pieces.append(f'<FONT COLOR="{color}" POINT-SIZE="10"><B>{symbol} {escape(label)}</B></FONT>')
    # Limit each legend row width while still explaining every relationship type.
    return '<BR ALIGN="LEFT"/>'.join("  ·  ".join(pieces[i:i+3]) for i in range(0,len(pieces),3))


def graph_header(plan,view):
    title=html_lines(view["title"],50,2)
    project=html_lines(plan.get("project_name","CodeMap"),70,2)
    status=("Static control-flow candidates · not a runtime trace" if view["kind"]=="control_flow" else
            "Configuration declarations · live deployment not verified" if view["kind"] in {"deployment","container_build"} else
            "Static dependency candidates · not chronological execution" if view["kind"]=="data_lineage" else
            "Observed source evidence · runtime not verified")
    return ('<TABLE BORDER="0" CELLBORDER="0" CELLSPACING="0" CELLPADDING="3">'
            f'<TR><TD ALIGN="LEFT"><FONT FACE="{FONT}" POINT-SIZE="12" COLOR="#475569">{project}</FONT></TD></TR>'
            f'<TR><TD ALIGN="LEFT"><FONT FACE="{FONT}" POINT-SIZE="23" COLOR="#0F172A"><B>{title}</B></FONT></TD></TR>'
            f'<TR><TD ALIGN="LEFT"><FONT FACE="{FONT}" POINT-SIZE="10" COLOR="#64748B">{escape(status)}</FONT></TD></TR>'
            f'<TR><TD ALIGN="LEFT">{edge_legend(view)}</TD></TR></TABLE>')


def display_edge_label(edge,view_kind):
    value=edge.get("label","")
    if view_kind=="control_flow":
        value={"condition true":"True","condition false":"False","iterable exhausted":"Done",
               "next item":"Next item","normal completion":"Normal completion"}.get(value,value)
    # These are abbreviations only; the full source names and relationship
    # explanations remain in the corresponding metadata and tooltip.
    return "\n".join(wrap_lines(value,24 if view_kind=="data_lineage" else 30,2))


def render_dot(plan,view,icons):
    kind=view["kind"]
    direction="TB" if kind in {"control_flow","inventory","data_lineage"} else view.get("direction","LR")
    if direction not in {"TB","LR"}:
        direction="LR"
    # Graphviz's cluster packing can omit cluster borders on older versions.
    # Inventory rows instead use invisible layout-only anchors (not source edges).
    inventory_attr=""
    gutter="0.44" if kind!="control_flow" else "0.30"
    ranksep="0.83" if kind not in {"control_flow","inventory"} else "0.50"
    lines=["digraph CodeMap {",
           f'  graph [rankdir={direction}, bgcolor="#FFFFFF", pad="0.22", nodesep="{gutter}", ranksep="{ranksep}", '
           f'fontname="{FONT}", fontcolor="#0F172A", labelloc="t", labeljust="l", '
           f'splines=polyline, newrank=true, outputorder=edgesfirst{inventory_attr}, label=<{graph_header(plan,view)}>];',
           f'  node [shape=plain, fontname="{FONT}", margin=0];',
           f'  edge [fontname="{FONT}", fontsize=10, arrowsize=0.7, penwidth=1.55];']
    nodes={n["id"]:n for n in view["nodes"]}
    def declaration(n):
        tooltip=(n.get("description") or n["title"]).replace("\n"," ")[:300]
        attrs=f'id={dotquote("node_"+n["id"])}, tooltip={dotquote(tooltip)}, label=<{node_label(n,icons,kind)}>'
        return f'{n["id"]} [{attrs}];'
    grouped=set()
    for g in view["groups"]:
        if not g["node_ids"]:
            continue
        fill,border=GROUP_STYLES.get(g["kind"],("#F8FAFC","#CBD5E1"))
        label=html_lines(g["title"],36,2)
        lines += [f'  subgraph cluster_{g["id"]} {{',
                  f'    graph [id={dotquote("group_"+g["id"])}, label=<<FONT FACE="{FONT}" POINT-SIZE="11" COLOR="#334155"><B>{label}</B></FONT>>, '
                  f'labeljust="l", labelloc="t", style="rounded,filled", color="{border}", fillcolor="{fill}", '
                  'penwidth=1.1, margin=16];']
        for ident in g["node_ids"]:
            lines.append("    "+declaration(nodes[ident])); grouped.add(ident)
        lines.append("  }")
    for n in view["nodes"]:
        if n["id"] not in grouped:
            lines.append("  "+declaration(n))
    if kind in {"context","data_lineage"}:
        incoming=[n["id"] for n in view["nodes"] if n["kind"] in {"entry","input"}]
        outgoing=[n["id"] for n in view["nodes"] if n["kind"] in {"output","integration"}]
        for members in (incoming,outgoing):
            if len(members)>1:
                lines.append("  {rank=same; "+"; ".join(members)+";}")
    if kind=="inventory" and view["groups"]:
        # Invisible edges only control placement of otherwise disconnected
        # categories. They cannot appear as rendered relationships or in the
        # evidence manifest.
        categories=[g["node_ids"] for g in view["groups"] if g["node_ids"]]
        rows=[categories[i:i+3] for i in range(0,len(categories),3)]
        lines.append("  // Layout-only, invisible inventory anchors.")
        for row in rows:
            row_members=[ident for category in row for ident in category]
            lines.append("  {rank=same; "+"; ".join(row_members)+";}")
            for a,b in zip(row_members,row_members[1:]):
                lines.append(f"  {a} -> {b} [style=invis, weight=30];")
        for upper,lower in zip(rows,rows[1:]):
            for a,b in zip(upper,lower):
                lines.append(f"  {a[0]} -> {b[0]} [style=invis, weight=30];")
    for index,e in enumerate(view["edges"],1):
        color,style,_=EDGE_STYLES.get(e["kind"],DEFAULT_EDGE)
        label=display_edge_label(e,kind)
        # DOT's label strings are escaped via JSON, with explicit newlines
        # Graphviz can lay out. The full edge label is retained in the tooltip.
        attrs=(f'id={dotquote(f"edge_{index}")}, color="{color}", fontcolor="{color}", style={style}, '
               f'label={dotquote(label)}, tooltip={dotquote(e.get("label") or e["kind"])}')
        lines.append(f'  {e["source"]} -> {e["target"]} [{attrs}];')
    lines.append("}")
    return "\n".join(lines)+"\n"


def run_dot(command,root,timeout=90):
    completed=subprocess.run(command,cwd=root,capture_output=True,text=True,timeout=timeout,check=False)
    if completed.returncode:
        # Keep local Graphviz diagnostics useful without dumping entire source.
        raise RuntimeError(f"Graphviz exited {completed.returncode}: {completed.stderr.strip()[:350]}")
    return completed.stderr.strip()


def inspect_svg(path,view,icons):
    """Validate all planned SVG graph elements and inline local icon images."""
    ET.register_namespace("",SVG_NS)
    ET.register_namespace("xlink",XLINK_NS)
    tree=ET.parse(path)
    root=tree.getroot()
    if root.tag!=f"{{{SVG_NS}}}svg":
        raise ValueError("Graphviz did not produce an SVG document")
    svg_ids={element.get("id") for element in root.iter()}
    required={"node_"+n["id"] for n in view["nodes"]}
    required|={f"edge_{i}" for i in range(1,len(view["edges"])+1)}
    required|={"group_"+g["id"] for g in view["groups"] if g["node_ids"]}
    if not required<=svg_ids:
        raise ValueError("Rendered SVG is missing planned nodes, edges or boundaries")
    actual=Counter(e.get("class") for e in root.iter(f"{{{SVG_NS}}}g"))
    expected={"node":len(view["nodes"]),"edge":len(view["edges"]),
              "cluster":sum(bool(g["node_ids"]) for g in view["groups"])}
    if any(actual[k]!=count for k,count in expected.items()):
        raise ValueError("Rendered SVG graph element counts differ from the plan")
    rendered_groups={e.get("id"):e for e in root.iter(f"{{{SVG_NS}}}g")}
    for index,edge in enumerate(view["edges"],1):
        element=rendered_groups[f"edge_{index}"]
        title=element.find(f"{{{SVG_NS}}}title")
        if title is None or title.text!=f'{edge["source"]}->{edge["target"]}':
            raise ValueError("Rendered edge endpoints differ from the plan")
    embedded=0
    approved=set(icons.cache.values())
    for element in root.iter(f"{{{SVG_NS}}}image"):
        attr=f"{{{XLINK_NS}}}href"
        href=element.get(attr) or element.get("href")
        if href not in approved:
            raise ValueError(f"Unexpected icon reference in rendered SVG: {href}")
        source=(icons.root/href).resolve()
        if not source.is_relative_to(icons.icon_dir.resolve()):
            raise ValueError("Icon outside render directory")
        element.set(attr,"data:image/png;base64,"+base64.b64encode(source.read_bytes()).decode("ascii"))
        if "href" in element.attrib:
            del element.attrib["href"]
        embedded+=1
    root.set("role","img")
    root.set("aria-label",view["title"])
    root.set("preserveAspectRatio","xMidYMid meet")
    temp=path.with_suffix(".svg.tmp")
    tree.write(temp,encoding="utf-8",xml_declaration=True)
    temp.replace(path)
    # Graphviz SVG dimensions are in points. Use the viewBox to compute a
    # bounded, legible raster export without blindly requesting enormous PNGs.
    fields=root.get("viewBox","").split()
    if len(fields)!=4:
        raise ValueError("Missing Graphviz SVG viewBox")
    width,height=float(fields[2]),float(fields[3])
    if not math.isfinite(width) or not math.isfinite(height) or width<=0 or height<=0:
        raise ValueError("Invalid SVG dimensions")
    return width,height,embedded


def raster_dpi(width,height,requested):
    scale=min(MAX_RASTER_DIM/max(width,height),math.sqrt(MAX_RASTER_PIXELS/(width*height)))
    return min(requested,math.floor(72*scale))


def verify_png(path):
    with Image.open(path) as image:
        if image.format!="PNG":
            raise ValueError("Expected PNG artifact")
        w,h=image.size
        image.verify()
    if not w or not h or max(w,h)>MAX_RASTER_DIM+20 or w*h>MAX_RASTER_PIXELS*1.03:
        raise ValueError("Unexpected PNG size")
    return w,h


def atomic_text(path,value):
    temp=path.with_suffix(path.suffix+".tmp")
    if temp.is_symlink():
        temp.unlink()
    temp.write_text(value,encoding="utf-8")
    temp.replace(path)


def source_location(r):
    suffix=f":{r['start_line']}" if r.get("start_line") else ""
    if r.get("end_line") and r.get("end_line")!=r.get("start_line"):
        suffix+=f"–{r['end_line']}"
    if r.get("section"):
        suffix+=f" ({r['section']})"
    return r["file"]+suffix


def write_explanations(plan,views,out):
    doc={"schema_version":"1.0","project_name":plan["project_name"],
         "evidence_snapshot":plan["evidence_snapshot"],"runtime_verified":False,
         "views":[{"id":v["id"],"title":v["title"],"note":v["note"],
                   "nodes":v["nodes"],"edges":v["edges"],"groups":v["groups"]} for v in views],
         "omitted_views":plan.get("omitted_views",[]),"analysis_notes":plan.get("analysis_notes",{})}
    atomic_text(out/"node_explanations.json",json.dumps(doc,indent=2,ensure_ascii=False))
    lines=[f"# {plan['project_name']} — architecture explanations","",
           "Source-backed static architecture; no live runtime was verified.",""]
    for v in views:
        lines += [f"## {v['title']}","",v["note"],""]
        for n in v["nodes"]:
            lines += [f"### {n['title']}","",n.get("description") or n.get("subtitle",""),"",
                      f"Evidence status: {n['evidence_status']}",""]
            variables=n.get("details",{}).get("data_items",[])
            if variables:
                lines += ["Data items: "+", ".join(i["name"] for i in variables),""]
            badges=n.get("details",{}).get("all_technology_imports",[]) or n.get("technology_badges",[])
            if badges:
                lines += ["Observed technologies: "+", ".join(t["name"] for t in badges),""]
            lines += ["- "+source_location(r) for r in n["source_refs"]]
            lines.append("")
        names={n["id"]:n["title"] for n in v["nodes"]}
        if v["edges"]:
            lines += ["### Relationships",""]
            for e in v["edges"]:
                lines += [f"- **{names[e['source']]} → {names[e['target']]}**: {e['label'] or e['kind']}"]
                lines += ["  - "+source_location(r) for r in e["source_refs"][:12]]
                if len(e["source_refs"])>12:
                    lines.append("  - Additional source references are retained in node_explanations.json.")
            lines.append("")
    if plan.get("omitted_views"):
        lines += ["## Views not generated",""]
        lines += [f"- {v['view']}: {v['reason']}" for v in plan["omitted_views"]]
    atomic_text(out/"node_explanations.md","\n".join(lines)+"\n")


def render_architecture(plan,output_dir,*,custom_icons=None,views=None,format="both",dpi=144,overview_only=False):
    validate_render_input(plan)
    if format not in {"both","svg","png"} or not 72<=dpi<=300:
        raise ValueError("Invalid render format or DPI (72–300)")
    dot=shutil.which("dot")
    if not dot:
        raise EnvironmentError("Graphviz 'dot' not found. Install it (macOS: brew install graphviz).")
    out=Path(output_dir).resolve()
    out.mkdir(parents=True,exist_ok=True)
    icons=IconStore(out,custom_icons)
    selected=[v for v in plan["views"] if not views or v["id"] in views]
    if views and set(views)!={v["id"] for v in selected}:
        raise ValueError("Requested view not present in architecture plan")
    if overview_only:
        selected=[v for v in selected if v["render_policy"]=="overview"]
    results=[]
    for v in selected:
        ident=v["id"]
        print(f"  Rendering {v['title']} ({len(v['nodes'])} nodes, {len(v['edges'])} edges)")
        record={"view_id":ident,"title":v["title"],"counts":v["counts"],"files":{},"warnings":[]}
        if len(v["nodes"])>MAX_RENDER_NODES or len(v["edges"])>MAX_RENDER_EDGES:
            record.update(status="skipped_render_budget",reason="Full view retained in the plan; exceeds automatic rendering budget.")
            results.append(record); continue
        dot_path=out/f"{ident}.dot"; svg=out/f"{ident}.svg"; png=out/f"{ident}.png"
        # Remove stale outputs only for the selected view. Never mark an old
        # PNG as a successful new render.
        for path in (svg,png):
            if path.exists() or path.is_symlink():
                path.unlink()
        try:
            atomic_text(dot_path,render_dot(plan,v,icons))
            record["files"]["dot"]=dot_path.name
            warn=run_dot([dot,"-Tsvg",dot_path.name,"-o",svg.name],out)
            if warn:
                record["warnings"].append(warn[:300])
            width,height,embedded=inspect_svg(svg,v,icons)
            record["files"]["svg"]=svg.name
            record["svg_points"]={"width":width,"height":height}
            record["embedded_icons"]=embedded
            record["graph_elements_verified"]=True
            if format in {"both","png"}:
                effective=raster_dpi(width,height,dpi)
                if effective<48:
                    record["warnings"].append("Raster would be too large; portable SVG retained.")
                    record["status"]="svg_only_raster_budget"
                else:
                    warn=run_dot([dot,"-Tpng",f"-Gdpi={effective}",dot_path.name,"-o",png.name],out)
                    if warn:
                        record["warnings"].append(warn[:300])
                    w,h=verify_png(png)
                    record["files"]["png"]=png.name
                    record["png_pixels"]={"width":w,"height":h,"dpi":effective}
            # A portable SVG is always retained, including png mode.
            record.setdefault("status","rendered")
        except (OSError,ValueError,RuntimeError,subprocess.TimeoutExpired,ET.ParseError) as exc:
            record["status"]="partial" if "svg" in record["files"] else "failed"
            record["reason"]=f"{type(exc).__name__}: {str(exc)[:300]}"
            # Remove unverified artifacts from the output directory.
            for kind,path in (("svg",svg),("png",png)):
                if kind not in record["files"] and path.exists():
                    path.unlink()
        results.append(record)
        print("   ",record["status"],", ".join(record["files"].values()))
        if record.get("reason"):
            print("    ",record["reason"])
    write_explanations(plan,selected,out)
    manifest={"schema_version":"1.0","project_name":plan["project_name"],
              "evidence_snapshot":plan["evidence_snapshot"],"renderer":"Graphviz",
              "graphviz_path":Path(dot).name,"runtime_verified":False,
              "views":results,"icon_inventory":icons.manifest,
              "omitted_views":plan.get("omitted_views",[]),
              "limitations":["Static architecture evidence, not a runtime trace.",
                 "Icons are original generic role pictograms unless supplied locally by the user.",
                 "Card labels are compact; full node descriptions and all refs are retained in node_explanations.json.",
                 "Large graphs may be skipped or exported as SVG only to bound resource usage."]}
    atomic_text(out/"render_manifest.json",json.dumps(manifest,indent=2,ensure_ascii=False))
    print("  Render manifest →",out/"render_manifest.json")
    return manifest


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    source=parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--run-dir",type=Path)
    source.add_argument("--plan",type=Path)
    parser.add_argument("--output-dir",type=Path)
    parser.add_argument("--icons-dir",type=Path)
    parser.add_argument("--format",choices=["both","svg","png"],default="both")
    parser.add_argument("--dpi",type=int,default=144)
    parser.add_argument("--view",action="append",help="Render one view ID; repeat to select several")
    parser.add_argument("--overview-only",action="store_true")
    args=parser.parse_args()
    path=args.plan or args.run_dir/"codemap"/"architecture_view_plan.json"
    output=args.output_dir or (args.run_dir/"codemap"/"architecture_rendered" if args.run_dir else path.parent/"architecture_rendered")
    if not path.exists():
        parser.error(f"Missing {path}; run the architecture view planner first")
    plan=json.loads(path.read_text(encoding="utf-8"))
    manifest=render_architecture(plan,output,custom_icons=args.icons_dir,views=args.view,format=args.format,
                                 dpi=args.dpi,overview_only=args.overview_only)
    if any(v["status"] in {"failed","partial"} for v in manifest["views"]):
        raise SystemExit(1)


if __name__=="__main__":
    main()
