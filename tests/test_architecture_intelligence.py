"""Multi-language architecture intelligence: evidence, classification, and exports."""
from contextlib import redirect_stdout, redirect_stderr
from collections import Counter
from copy import deepcopy
import io
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from src.analyzers.language_registry import build_project_model, default_registry
from src.diagram_generators.unified_graph import build_unified_graphs
from src.ai.architecture_intelligence import (
    VIEW_IDS, build_architecture_intelligence, validate_intelligence,
    build_intelligence_view_plan, main,
)


def model(*rows):
    return build_project_model(SimpleNamespace(files=[
        SimpleNamespace(relative_path=Path(path), content=source) for path, source in rows
    ]))


def mixed():
    return model(
        ("api/main.py", "from fastapi import FastAPI\nimport requests as req\nfrom core.work import execute\ndef main():\n    FastAPI()\n    req.get('url')\n    execute()\n"),
        ("core/work.py", "import sqlite3 as db\ndef execute():\n    db.connect('db')\n"),
        ("web/app.ts", "import axios from 'axios'; function main(){ axios.get('/api'); fetch('/api'); }"),
        ("frontend/index.js", "import {createClient as make} from 'redis'; function main() { make(); }"),
        ("java/src/Api.java", "package demo; import java.net.http.HttpClient; class Api { public static void main(String[] args) { HttpClient.newHttpClient(); } }"),
        ("go.mod", "module example.com/worker\n"),
        ("cmd/worker/main.go", "package main\nimport \"net/http\"\nfunc main(){ http.ListenAndServe(\":8080\", nil) }"),
    )


class ArchitectureIntelligenceTests(unittest.TestCase):
    def test_exact_component_ownership_and_unknown_role(self):
        source = model(("api/routes.py", "def run(): pass"),
                       ("core/services.py", "def run(): pass"),
                       ("db/repository.py", "def run(): pass"),
                       ("client/remote.py", "def run(): pass"),
                       ("misc/odd.py", "def run(): pass"),
                       ("tests/test_x.py", "def main(): pass"))
        doc = build_architecture_intelligence(source)
        self.assertEqual(Counter(mid for c in doc["components"] for mid in c["module_ids"]),
                         Counter(m.id for m in source.modules))
        self.assertEqual(Counter(s for c in doc["components"] for s in c["symbol_ids"]),
                         Counter(s.id for s in source.symbols))
        roles = {m: c["role"] for c in doc["components"] for m in c["module_ids"]}
        self.assertEqual(roles, {"api/routes.py": "interface", "core/services.py": "application",
                                 "db/repository.py": "persistence", "client/remote.py": "integration",
                                 "misc/odd.py": "unknown", "tests/test_x.py": "test"})
        self.assertEqual(doc["entry_points"], [])

    def test_monorepo_components_are_not_merged_across_apps_or_languages(self):
        source = model(("apps/billing/src/api/handler.py", "def run(): pass"),
                       ("apps/orders/src/api/handler.py", "def run(): pass"),
                       ("apps/billing/src/api/handler.ts", "function run(){}"))
        doc = build_architecture_intelligence(source)
        by_module = doc["module_components"]
        self.assertNotEqual(by_module["apps/billing/src/api/handler.py"],
                            by_module["apps/orders/src/api/handler.py"])
        if "typescript" in default_registry().supported_languages:
            self.assertNotEqual(by_module["apps/billing/src/api/handler.py"],
                                by_module["apps/billing/src/api/handler.ts"])
        self.assertFalse(doc["relationships"])

    def test_package_oriented_directory_scopes(self):
        source = model(("src/main/java/a/api/A.java", "package a.api; class A {}"),
                       ("src/main/java/b/api/B.java", "package b.api; class B {}"),
                       ("internal/jobs/a.go", "package jobs\nfunc Run() {}"),
                       ("internal/worker/b.go", "package worker\nfunc Run() {}"))
        doc = build_architecture_intelligence(source)
        scopes = {c["name"] for c in doc["components"]}
        if "java" in default_registry().supported_languages:
            self.assertTrue({"src/main/java/a/api", "src/main/java/b/api"} <= scopes)
        if "go" in default_registry().supported_languages:
            self.assertTrue({"internal/jobs", "internal/worker"} <= scopes)

    def test_component_links_and_internal_observations_conserved(self):
        source = model(("api/main.py", "from service.worker import work\ndef main():\n    work(); work()"),
                       ("service/worker.py", "def work():\n    helper()\ndef helper(): pass"))
        bundle = build_unified_graphs(source)
        doc = build_architecture_intelligence(source, bundle)
        self.assertEqual(len(doc["relationships"]), 1)
        r = doc["relationships"][0]
        self.assertEqual(r["source"], doc["module_components"]["api/main.py"])
        self.assertEqual(r["target"], doc["module_components"]["service/worker.py"])
        self.assertEqual((r["import_count"], r["call_count"]), (1, 2))
        self.assertEqual(sum(len(c["internal_call_fact_ids"]) for c in doc["components"]), 1)
        self.assertTrue(validate_intelligence(doc, source, bundle))

    def test_source_graph_mismatch_and_tampering_rejected(self):
        source = mixed()
        bundle = build_unified_graphs(source)
        doc = build_architecture_intelligence(source, bundle)
        corrupt = deepcopy(bundle)
        corrupt["metrics"]["resolved_call_candidates"] += 1
        with self.assertRaises(ValueError):
            build_architecture_intelligence(source, corrupt)
        with self.assertRaises(ValueError):
            build_architecture_intelligence(model(("else.py", "def f(): pass")), bundle)
        doc["metrics"]["components"] += 1
        with self.assertRaises(ValueError):
            validate_intelligence(doc, source, bundle)

    def test_mixed_real_parsers_import_and_api_detection(self):
        source = mixed()
        doc = build_architecture_intelligence(source)
        recognized = {(x["language"], x["api"], x["kind"]) for x in doc["integration_candidates"]}
        required = {
            "python": {("python", "fastapi.FastAPI", "web_application_setup"),
                       ("python", "requests.get", "http_request"),
                       ("python", "sqlite3.connect", "database_connection")},
            "typescript": {("typescript", "axios.get", "http_request"),
                           ("typescript", "fetch", "http_request")},
            "javascript": {("javascript", "redis.createClient", "cache_client_setup")},
            "java": {("java", "java.net.http.HttpClient.newHttpClient", "http_client_setup")},
            "go": {("go", "net/http.ListenAndServe", "web_application_setup")},
        }
        for lang in default_registry().supported_languages:
            self.assertTrue(required[lang] <= recognized)
        self.assertTrue(all(x["destination"] is None and not x["runtime_observed"]
                            for x in doc["integration_candidates"]))
        for r in doc["relationships"]:
            c = {c["id"]: c for c in doc["components"]}
            self.assertEqual(c[r["source"]]["language"], c[r["target"]]["language"])
        self.assertEqual(doc["coverage"]["detected_code_files"], 6)

    def test_import_scoping_boundary_and_resolved_local_package(self):
        # Substrings and resolved repo imports are not technology candidates.
        source = model(("requests.py", "def get(): pass"),
                       ("main.py", "import requests\nimport requests_extra\nimport requests_extra.foo\ndef main():\n    requests.get()\n    requests_extra.get()"))
        doc = build_architecture_intelligence(source)
        self.assertFalse(doc["technologies"])
        self.assertFalse(doc["integration_candidates"])
        self.assertTrue(doc["unclassified_import_fact_ids"])

    def test_from_import_alias_and_dotted_import(self):
        doc = build_architecture_intelligence(model(
            ("main.py", "from requests import get as fetch_data\nimport urllib.request\ndef main():\n    fetch_data('x')\n    urllib.request.urlopen('x')")))
        self.assertEqual({x["api"] for x in doc["integration_candidates"]},
                         {"requests.get", "urllib.request.urlopen"})
        self.assertTrue(all(x["evidence_kind"] == "lexical_call_with_import"
                            for x in doc["integration_candidates"]))

    def test_duplicate_calls_conserve_occurrences_per_caller(self):
        source = model(("main.py", "import requests as r\ndef a():\n    r.get('a'); r.get('b')\ndef b():\n    r.get('c')"))
        doc = build_architecture_intelligence(source)
        rows = doc["integration_candidates"]
        self.assertEqual(len(rows), 2)
        self.assertEqual(sorted(r["observation_count"] for r in rows), [1, 2])
        fids = [i for r in rows for i in r["call_fact_ids"]]
        self.assertEqual(len(fids), len(set(fids)))
        self.assertEqual(len(fids), len(source.calls))
        self.assertEqual(len({r["caller_id"] for r in rows}), 2)

    def test_unknown_calls_remain_unmatched_and_no_target_guesses(self):
        doc = build_architecture_intelligence(model(
            ("main.py", "import requests as r\ndef main():\n    r.nonexistent()\n    send()\n    r.get('x')")))
        self.assertEqual({x["api"] for x in doc["integration_candidates"]}, {"requests.get"})
        self.assertEqual(len(doc["unmatched_unresolved_call_fact_ids"]), 2)
        self.assertIsNone(doc["integration_candidates"][0]["destination"])

    def test_named_symbol_shadow_suppresses_alias_attribution(self):
        source = model(("main.py", "import requests as r\ndef r(): pass\ndef main():\n    r.get('x')"))
        doc = build_architecture_intelligence(source)
        self.assertTrue(doc["technologies"])
        self.assertFalse(doc["integration_candidates"])

    def test_known_go_default_and_explicit_alias_are_distinguished(self):
        if "go" not in default_registry().supported_languages:
            self.skipTest("Go grammar unavailable")
        source = model(("a.go", 'package main\nimport "net/http"\nfunc main(){http.Get("x")}'),
                       ("x/b.go", 'package main\nimport h "net/http"\nfunc main(){h.Get("x")}'))
        doc = build_architecture_intelligence(source)
        self.assertEqual({x["evidence_kind"] for x in doc["integration_candidates"]},
                         {"catalog_go_default_binding", "lexical_call_with_import"})
        self.assertEqual({x["api"] for x in doc["integration_candidates"]}, {"net/http.Get"})

    def test_fetch_is_name_only_and_local_function_is_not_integration(self):
        if "javascript" not in default_registry().supported_languages:
            self.skipTest("JS grammar unavailable")
        doc = build_architecture_intelligence(model(
            ("a.js", "function start(){fetch('/x')}"),
            ("b.js", "function fetch(x){} function start(){fetch('/x')}")))
        rows = doc["integration_candidates"]
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["evidence_kind"], "name_only_candidate")
        self.assertIsNone(rows[0]["technology_id"])
        self.assertEqual(rows[0]["module_id"], "a.js")

    def test_entry_point_conventions_and_negative_candidates(self):
        source = model(("__main__.py", "print('x')"),
                       ("cli.py", "def main(): pass"),
                       ("util.py", "def run(): pass"),
                       ("tests/test_cli.py", "def main(): pass"),
                       ("wrong/main.go", "package library\nfunc main() {}"))
        doc = build_architecture_intelligence(source)
        self.assertEqual({e["module_id"] for e in doc["entry_points"]}, {"__main__.py", "cli.py"})
        self.assertTrue(all(e["status"] == "entry_point_candidate" for e in doc["entry_points"]))

    def test_no_forced_deployment_or_microservice_claim(self):
        doc = build_architecture_intelligence(model(("api/run.py", "import requests\ndef run(): pass")))
        self.assertFalse(doc["integration_candidates"])
        self.assertFalse(doc["runtime_verified"])
        self.assertNotIn("deployment", doc)
        self.assertEqual(doc["profile_candidates"], [])

    def test_profile_multiple_candidates_and_call_based_web_hint(self):
        doc = build_architecture_intelligence(model(
            ("main.py", "import fastapi\nimport argparse\nimport numpy\ndef main():\n    fastapi.FastAPI()")))
        self.assertTrue({"Web application candidate", "CLI application candidate",
                         "Data-processing source candidate", "Web application setup candidate"} <=
                        {p["label"] for p in doc["profile_candidates"]})

    def test_catalog_and_unmatched_imports_partition(self):
        source = model(("main.py", "import numpy\nimport requests\nimport unknown_pkg\nimport os\ndef main(): pass"))
        doc = build_architecture_intelligence(source)
        known = [fid for t in doc["technology_usage"] for fid in t["import_fact_ids"]]
        unknown = doc["unclassified_import_fact_ids"]
        self.assertEqual(Counter(known + unknown), Counter(doc["facts"]["imports"].keys()))
        self.assertEqual(len(known), 2)

    def test_valid_pages_and_source_evidence(self):
        from src.ai.architecture_renderer import validate_render_input
        doc = build_architecture_intelligence(mixed())
        plan, catalog = build_intelligence_view_plan(doc, "Fixture", max_nodes=4, max_edges=3)
        self.assertTrue(validate_render_input(plan))
        self.assertEqual(set(catalog), set(VIEW_IDS))
        for view in plan["views"]:
            self.assertLessEqual(view["counts"]["nodes"], 4)
            self.assertLessEqual(view["counts"]["edges"], 3)
            self.assertTrue(all(e["source_refs"] and not e["runtime_observed"] for e in view["edges"]))
        expected = sum(len(p["edge_ids"]) for ps in catalog.values() for p in ps)
        self.assertEqual(sum(len(v["edges"]) for v in plan["views"]), expected)

    def test_large_component_pagination(self):
        source = model(*[(f"apps/app{i}/src/api/main.py", "def main(): pass") for i in range(130)])
        doc = build_architecture_intelligence(source)
        self.assertEqual(doc["metrics"]["components"], 130)
        plan, catalog = build_intelligence_view_plan(doc, max_nodes=12, max_edges=10)
        self.assertGreater(len(catalog["components"]), 10)
        component_nodes = {n["id"] for v in plan["views"] if v["id"].startswith("components_") for n in v["nodes"]}
        self.assertEqual(component_nodes, {c["id"] for c in doc["components"]})
        self.assertEqual(sum(len(p["edge_ids"]) for p in catalog["entry_points"]), 130)

    def test_deterministic_output_on_repeated_build(self):
        source = mixed()
        a = build_architecture_intelligence(source)
        b = build_architecture_intelligence(source)
        self.assertEqual(a, b)
        self.assertEqual(build_intelligence_view_plan(a), build_intelligence_view_plan(b))
        self.assertEqual(json.loads(json.dumps(a)), a)

    def test_cli_stale_input_and_fresh_outputs(self):
        source = mixed()
        with TemporaryDirectory() as root:
            root = Path(root)
            code = root / "code_model.json"
            graph = root / "unified_graph.json"
            out = root / "output"
            code.write_text(json.dumps(source.to_dict()))
            graph.write_text(json.dumps(build_unified_graphs(source)))
            args = ["--code-model", str(code), "--unified-graph", str(graph), "--output-dir", str(out)]
            with redirect_stdout(io.StringIO()) as output:
                self.assertEqual(main(args), 0)
            self.assertIn("LLM calls: 0", output.getvalue())
            saved = json.loads((out / "architecture_intelligence.json").read_text())
            self.assertTrue(validate_intelligence(saved, source))
            with redirect_stderr(io.StringIO()):
                self.assertEqual(main(args), 1)
            self.assertEqual(saved, json.loads((out / "architecture_intelligence.json").read_text()))
            wrong = root / "wrong"
            code.write_text(json.dumps(model(("a.py", "def f(): pass")).to_dict()))
            with redirect_stderr(io.StringIO()):
                self.assertEqual(main(args[:-1] + [str(wrong)]), 1)
            self.assertFalse(wrong.exists())

    def test_render_failure_preserves_model_and_complete_plan(self):
        source = mixed()
        with TemporaryDirectory() as root:
            root = Path(root)
            code, out = root / "code_model.json", root / "out"
            code.write_text(json.dumps(source.to_dict()))
            with patch("src.ai.architecture_renderer.render_architecture", side_effect=OSError("missing dot")):
                with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                    self.assertEqual(main(["--code-model", str(code), "--output-dir", str(out), "--render"]), 1)
            manifest = json.loads((out / "intelligence_manifest.json").read_text())
            self.assertEqual(manifest["render_status"], "failed")
            self.assertTrue((out / "architecture_intelligence.json").exists())
            self.assertTrue((out / "intelligence_view_plan.json").exists())

    @unittest.skipUnless(shutil.which("dot"), "Graphviz unavailable")
    def test_real_graphviz_all_four_view_types(self):
        source = model(("api/main.py", "from core.work import work\nimport requests\ndef main():\n    work(); requests.get('x')"),
                       ("core/work.py", "def work(): pass"))
        with TemporaryDirectory() as root:
            root = Path(root)
            code, out = root / "code_model.json", root / "out"
            code.write_text(json.dumps(source.to_dict()))
            with redirect_stdout(io.StringIO()):
                self.assertEqual(main(["--code-model", str(code), "--output-dir", str(out), "--render"]), 0)
            m = json.loads((out / "intelligence_manifest.json").read_text())
            self.assertEqual(m["render_status"], "rendered")
            self.assertEqual(len(m["render_results"]), 4)
            for row in m["render_results"]:
                self.assertTrue(row["graph_elements_verified"])
                for ext in ("png", "svg", "dot"):
                    self.assertGreater((out / "rendered" / row["files"][ext]).stat().st_size, 0)


if __name__ == "__main__":
    unittest.main()
