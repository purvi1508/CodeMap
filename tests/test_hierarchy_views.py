import copy
import json
import shutil
import tempfile
import unittest
from collections import Counter
from pathlib import Path
from types import SimpleNamespace as NS

from src.ai.architecture_evidence import build_architecture_evidence
from src.ai.system_profiler import build_system_profile
from src.ai.component_model import build_component_model
from src.ai.hierarchy_views import (
    build_hierarchy, validate_hierarchy, paginate, select_pages, render_hierarchy,
    node, edge, MAX_NODES, MAX_EDGES,
)


def models():
    sources = {
        "app/urls.py": 'from django.urls import path, include\nfrom app.views import ping\nurlpatterns = [path("ping/", ping), path("other/", ping), path("sub/", include("other.urls"))]\n',
        "app/views.py": 'from app.work import process\ndef ping(request):\n    print(request)\n    return process()\n',
        "app/work.py": 'def process():\n    return helper()\ndef helper():\n    return 1\n',
        "app/wsgi.py": 'from django.core.wsgi import get_wsgi_application\napplication = get_wsgi_application()\n',
    }
    files = [NS(relative_path=p, content=s, file_type=NS(name="PYTHON")) for p, s in sources.items()]
    ingestion = NS(files=files, metadata=NS(git_info={"commit": "abc"}), get_python_files=lambda: files)
    evidence = build_architecture_evidence(ingestion)
    profile = build_system_profile(evidence)
    component = build_component_model(evidence, profile, offline=True)
    return evidence, profile, component


class HierarchyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.e, cls.p, cls.c = models()

    def plan(self):
        return build_hierarchy(self.e, self.p, self.c, project_name="Test", focus="app/views.py::ping")

    def test_source_coverage_and_determinism(self):
        plan = self.plan()
        self.assertEqual(plan, self.plan())
        self.assertEqual(plan, json.loads(json.dumps(plan)))
        self.assertTrue(validate_hierarchy(plan, self.e))
        self.assertEqual(plan["coverage"]["modules"], len(self.e["modules"]))
        self.assertEqual(plan["coverage"]["entry_declarations"], len(self.e["entry_points"]))
        self.assertEqual(plan["coverage"]["resolved_call_sites"], 2)
        self.assertEqual(plan["coverage"]["focal_unresolved_call_sites"], 1)

    def test_focus_and_entry_declarations(self):
        plan = self.plan()
        focus = next(v for v in plan["views"] if v["hierarchy"]["level"] == "focus")
        self.assertEqual({n["title"] for n in focus["nodes"]}, {"ping", "process"})
        self.assertEqual(len(focus["edges"]), 1)
        ping = [n for v in plan["views"] if v["hierarchy"]["level"] == "entries" for n in v["nodes"] if n["title"] == "ping"]
        self.assertEqual(len(ping), 1)
        self.assertEqual(len(ping[0]["details"]["declarations"]), 2)

    def test_dense_373_nodes_no_relationship_loss(self):
        ns = [node(f"N{i}", str(i), "component") for i in range(373)]
        es = [edge(f"N{i}", f"N{(i+j)%373}", "static_call_candidate", "calls")
              for i in range(373) for j in (1, 2, 17, 91)]
        graph, pages = paginate("dense", "Dense", ns, es, level="modules")
        self.assertEqual(len(graph["node_ids"]), 373)
        self.assertEqual(sum(len(p["edges"]) for p in pages), 1492)
        self.assertEqual(Counter((e["source"], e["target"]) for e in es),
                         Counter((e["source"], e["target"]) for p in pages for e in p["edges"]))
        self.assertTrue(all(len(p["nodes"]) <= MAX_NODES and len(p["edges"]) <= MAX_EDGES for p in pages))
        self.assertTrue(any(p["hierarchy"]["page_type"] == "relationship" for p in pages))

    def test_reject_tampering_and_wrong_snapshot(self):
        plan = self.plan()
        page = next(v for v in plan["views"] if v["edges"])
        page["edges"].pop()
        page["counts"]["edges"] -= 1
        with self.assertRaises(ValueError):
            validate_hierarchy(plan, self.e)
        bad = copy.deepcopy(self.p)
        bad["evidence_snapshot"]["ingested_file_digest"] = "wrong"
        with self.assertRaises(ValueError):
            build_hierarchy(self.e, bad, self.c, project_name="Test")
        with self.assertRaises(ValueError):
            build_hierarchy(self.e, self.p, self.c, project_name="Test", focus="missing")

    def test_reject_missing_source_inventory(self):
        plan = self.plan()
        plan["observations"].pop()
        with self.assertRaises(ValueError):
            validate_hierarchy(plan, self.e)

    def test_render_budget_and_plan_only(self):
        plan = self.plan()
        selected = select_pages(plan, 5)
        kinds = {v["hierarchy"]["level"] for v in plan["views"] if v["id"] in selected}
        self.assertEqual(kinds, {"project", "focus", "packages", "modules"})
        self.assertTrue(all(v["edges"] for v in plan["views"] if v["id"] in selected))
        self.assertEqual(select_pages(plan, 0), [])
        with tempfile.TemporaryDirectory() as d:
            quality = render_hierarchy(plan, d, limit=0)
            self.assertEqual(quality["status"], "plan_only")
            self.assertTrue((Path(d)/"architecture_index.html").is_file())
            self.assertFalse((Path(d)/"rendered").exists())

    def test_connected_pages_before_inventory(self):
        ns = [node(f"N{i}", str(i), "component") for i in range(60)]
        es = [edge("N54", "N59", "static_call_candidate", "calls")]
        g, pages = paginate("sparse", "Sparse", ns, es, level="modules")
        self.assertEqual(pages[0]["counts"], {"nodes": 2, "edges": 1, "groups": 0})
        self.assertEqual(select_pages({"graphs":[g], "views":pages}, 24), [pages[0]["id"]])
        self.assertEqual(sum(len(p["nodes"]) for p in pages), 60)
        self.assertEqual(sum(len(p["edges"]) for p in pages), 1)

    def test_unselected_pages_are_browsable_and_escape_source(self):
        plan = self.plan()
        plan["project_name"] = "<script>alert(1)</script>"
        with tempfile.TemporaryDirectory() as d:
            render_hierarchy(plan, d, limit=0)
            contents = (Path(d)/"architecture_index.html").read_text()
            self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", contents)
            self.assertNotIn("<script>alert(1)</script>", contents)
            self.assertIn("ping/", contents)
            self.assertIn("app/views.py", contents)
            self.assertIn("Unresolved lexical calls", contents)
            self.assertIn("Source inventory", contents)
            self.assertIn("id='search'", contents)
            for v in plan["views"]:
                self.assertIn(f"id='{v['id']}'", contents)

    @unittest.skipUnless(shutil.which("dot"), "Graphviz required")
    def test_explicit_inventory_image(self):
        plan = self.plan()
        pid = next(v["id"] for v in plan["views"] if v["hierarchy"]["level"] == "entries")
        with tempfile.TemporaryDirectory() as d:
            report = render_hierarchy(plan, d, only_views=[pid], dpi=90)
            self.assertEqual(report["selection"]["selected"], [pid])
            self.assertEqual(report["metrics"]["render_artifacts"]["verified_pngs"], 1)

    @unittest.skipUnless(shutil.which("dot"), "Graphviz required")
    def test_real_png_svg_and_artifact_audit(self):
        with tempfile.TemporaryDirectory() as d:
            quality = render_hierarchy(self.plan(), d, limit=5, dpi=90)
            self.assertEqual(quality["status"], "passed", quality["issues"])
            self.assertEqual(quality["metrics"]["render_artifacts"]["verified_pngs"], 5)
            self.assertIn(".png", (Path(d)/"architecture_index.html").read_text())


if __name__ == "__main__":
    unittest.main()
