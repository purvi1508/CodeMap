"""Offline renderer regression tests. Graphviz tests skip if dot is unavailable."""
from copy import deepcopy
import json
from pathlib import Path
import shutil
import tempfile
import unittest
import xml.etree.ElementTree as ET

from PIL import Image
from src.ai import architecture_renderer as renderer
from src.ai.architecture_icons import IconStore


def node(ident,title,kind,icon,subtitle="",details=None):
    return {"id":ident,"title":title,"subtitle":subtitle,"kind":kind,"icon_key":icon,
            "description":subtitle,"source_refs":[{"file":"main.py","start_line":1,"end_line":1}],
            "source_ids":[ident],"evidence_status":"static_candidate",
            "details":details or {},"technology_badges":[]}


def group(ident,title,members,kind="boundary"):
    return {"id":ident,"title":title,"kind":kind,"node_ids":members}


def view(ident,title,kind,nodes,edges,groups):
    return {"id":ident,"title":title,"kind":kind,"purpose":"Understand source structure",
            "note":"Static analysis, not a runtime trace.","direction":"LR","detail_level":"overview",
            "render_policy":"overview","nodes":nodes,"edges":edges,"groups":groups,
            "counts":{"nodes":len(nodes),"edges":len(edges),"groups":len(groups)}}


def edge(a,b,kind,label):
    return {"source":a,"target":b,"kind":kind,"label":label,"source_refs":[],
            "source_ids":[],"details":{},"runtime_observed":False}


def fixture():
    context=view("system_context","System context","context",
                 [node("N1","Video input","input","video","cv2.VideoCapture"),
                  node("N2","Processor","system","application","CLI"),
                  node("N3","Image output","output","image","cv2.imwrite")],
                 [edge("N1","N2","io_read_candidate","Input"),edge("N2","N3","io_write_candidate","Output candidate")],
                 [group("G1","Inputs",["N1"]),group("G2","System",["N2"]),group("G3","Outputs",["N3"])])
    tech=view("technology_stack","Technology stack","inventory",
              [node("T1","OpenCV","technology","opencv"),node("T2","NumPy","technology","numpy"),
               node("T3","Logging","technology","logs"),node("T4","CSV","technology","file")],
              [],[group("G1","Images",["T1"],"category"),group("G2","Numerical",["T2"],"category"),
                   group("G3","Observability",["T3"],"category"),group("G4","Serialization",["T4"],"category")])
    return {"schema_version":"1.0","project_name":"Example <Demo>","evidence_snapshot":{"ingested_file_digest":"test"},
            "runtime_verified":False,"views":[context,tech],"omitted_views":[]}


class RendererTests(unittest.TestCase):
    def test_plan_validation_rejects_unknown_endpoint_and_overlap(self):
        plan=fixture()
        self.assertTrue(renderer.validate_render_input(plan))
        bad=deepcopy(plan); bad["views"][0]["edges"][0]["target"]="BAD"
        with self.assertRaisesRegex(ValueError,"endpoint"):
            renderer.validate_render_input(bad)
        bad=deepcopy(plan); bad["views"][0]["groups"][1]["node_ids"].append("N1")
        with self.assertRaisesRegex(ValueError,"overlapping"):
            renderer.validate_render_input(bad)

    def test_icons_are_bounded_local_png(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            store=IconStore(root)
            relative=store.get("../outside")
            self.assertEqual(relative,"icons/component.png")
            with Image.open(root/relative) as im:
                self.assertEqual(im.size,(96,96))
                self.assertEqual(im.format,"PNG")
            self.assertEqual(store.get("../outside"),relative)

    def test_user_icon_is_reencoded_locally(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); supplied=root/"custom"; supplied.mkdir()
            Image.new("RGBA",(32,24),"#AABBCC").save(supplied/"opencv.png")
            store=IconStore(root/"render",supplied)
            relative=store.get("opencv")
            self.assertEqual(store.manifest["opencv"]["origin"],"user_supplied_local_png")
            with Image.open(store.root/relative) as im:
                self.assertEqual(im.size,(96,96))

    def test_dot_escapes_untrusted_labels(self):
        plan=fixture()
        plan["views"][0]["nodes"][0]["title"]='<IMG SRC="https://invalid.example"> & Hello'
        with tempfile.TemporaryDirectory() as tmp:
            dot=renderer.render_dot(plan,plan["views"][0],IconStore(tmp))
            self.assertIn("&lt;IMG",dot)
            self.assertNotIn('<IMG SRC="https://invalid.example">',dot)
            self.assertIn("node_N1",dot)

    def test_raster_budget(self):
        self.assertEqual(renderer.raster_dpi(500,400,144),144)
        self.assertLess(renderer.raster_dpi(50000,1000,144),48)

    @unittest.skipUnless(shutil.which("dot"),"Graphviz dot not installed")
    def test_render_portable_svg_and_png(self):
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)
            manifest=renderer.render_architecture(fixture(),out)
            self.assertEqual(len(manifest["views"]),2)
            self.assertTrue(all(v["status"]=="rendered" for v in manifest["views"]),manifest)
            for result in manifest["views"]:
                self.assertTrue(result["graph_elements_verified"])
                self.assertGreater(result["embedded_icons"],0)
                svg=out/result["files"]["svg"]
                root=ET.parse(svg).getroot()
                for img in root.iter(f"{{{renderer.SVG_NS}}}image"):
                    self.assertTrue(img.get(f"{{{renderer.XLINK_NS}}}href").startswith("data:image/png;base64,"))
                self.assertTrue((out/result["files"]["png"]).is_file())
                renderer.verify_png(out/result["files"]["png"])
            self.assertEqual(json.loads((out/"render_manifest.json").read_text()),manifest)
            self.assertTrue((out/"node_explanations.md").is_file())
            self.assertEqual(len(json.loads((out/"node_explanations.json").read_text())["views"]),2)

    @unittest.skipUnless(shutil.which("dot"),"Graphviz dot not installed")
    def test_view_selection_svg_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)
            manifest=renderer.render_architecture(fixture(),out,views=["system_context"],format="svg")
            self.assertEqual(len(manifest["views"]),1)
            self.assertEqual(manifest["views"][0]["status"],"rendered")
            self.assertTrue((out/"system_context.svg").exists())
            self.assertFalse((out/"system_context.png").exists())


if __name__=="__main__":
    unittest.main()
