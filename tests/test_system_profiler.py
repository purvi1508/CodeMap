"""Offline tests for system profiling."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest

try:
    from src.ai.system_profiler import build_system_profile
except ModuleNotFoundError as exc:
    if exc.name not in {"src", "src.ai", "src.ai.system_profiler"}:
        raise
    from system_profiler import build_system_profile


def ref(file, line=1):
    return {"file": file, "start_line": line, "end_line": line}


def imp(root, kind="unresolved_or_third_party_candidate"):
    return {"import_module": root, "kind": kind, "source": ref("cli.py")}


def fixture():
    return {
        "schema_version": "1.0", "snapshot": {"git_commit": "abc"},
        "imports": [imp("argparse", "standard_library"), imp("cv2"),
                    imp("numpy"), imp("redis"), imp("flask", "internal_static_candidate")],
        "entry_points": [{"kind": "main_guard", "function_id": "F1", "source": ref("cli.py", 5)}],
        "functions": [
            {"id": "F1", "qualified_name": "main", "complexity": 1, "source": ref("cli.py")},
            {"id": "F2", "qualified_name": "process", "complexity": 10, "source": ref("engine.py"),
             "summary": {"purpose": "Process frames", "inputs": "video", "outputs": "frames"}},
            {"id": "F3", "qualified_name": "unreachable", "complexity": 99, "source": ref("unused.py")},
        ],
        "call_sites": [
            {"caller_id": "F1", "callee_id": "F2", "status": "resolved_static_candidate"},
            {"caller_id": "F2", "callee_id": "F1", "status": "resolved_static_candidate"},
            {"caller_id": "F2", "callee_id": "F3", "status": "unresolved_dynamic_or_builtin"},
        ],
        "pattern_findings": [{"id": "architectural_patterns:1", "category": "architectural_patterns",
                              "name": "Layered", "claim": "Model claim", "claim_verified": False}],
        "runtime_evidence": {"status": "configuration_not_yet_analyzed",
                             "configuration_candidates": ["Dockerfile"]},
    }


class SystemProfilerTests(unittest.TestCase):
    def test_cli_with_video_capability(self):
        profile = build_system_profile(fixture())
        self.assertEqual(profile["profile"]["primary_system_type"]["label"], "CLI application")
        self.assertTrue(any("Image or video" in c["name"] for c in profile["capabilities"]))
        self.assertNotIn("Flask", {t["name"] for t in profile["technology_stack"]})

    def test_entry_reachability_cycle_terminates_and_unreachable_not_promoted(self):
        profile = build_system_profile(fixture())
        self.assertEqual(profile["operation_candidates"][0]["function_id"], "F2")
        self.assertEqual(profile["operation_selection_coverage"]["statically_reachable_functions"], 2)
        self.assertNotIn("F3", {f["function_id"] for f in profile["operation_candidates"]})

    def test_deployment_and_pattern_claims_not_invented(self):
        profile = build_system_profile(fixture())
        self.assertEqual(profile["runtime_and_deployment"]["status"], "not_established")
        self.assertFalse(profile["architecture_style_hints"][0]["verified"])
        self.assertEqual(profile["runtime_and_deployment"]["configuration_candidates"], ["Dockerfile"])

    def test_outbound_http_is_not_a_web_backend(self):
        data = fixture()
        data["imports"] = [imp("requests"), imp("numpy")]
        data["entry_points"] = []
        profile = build_system_profile(data)
        self.assertEqual(profile["profile"]["primary_system_type"]["label"], "Unclassified Python codebase")
        self.assertTrue(any(c["name"] == "Outbound HTTP client capability" for c in profile["capabilities"]))

    def test_import_based_web_candidate_not_confirmed(self):
        data = fixture()
        data["imports"] = [imp("fastapi")]
        data["entry_points"] = []
        profile = build_system_profile(data)
        self.assertEqual(profile["profile"]["primary_system_type"]["status"], "import_based_candidate")

    def test_django_wsgi_and_url_imports_outrank_management_cli(self):
        data = fixture()
        data["imports"] += [
            {"kind":"unresolved_or_third_party_candidate","import_module":"django.core.wsgi",
             "import_symbol":"get_wsgi_application","source":ref("wsgi.py")},
            {"kind":"unresolved_or_third_party_candidate","import_module":"django.urls",
             "import_symbol":"path","source":ref("urls.py")},
        ]
        result = build_system_profile(data)["profile"]
        self.assertEqual(result["primary_system_type"]["label"], "Web/API application candidate")
        self.assertEqual(result["primary_system_type"]["status"], "framework_interface_import_candidate")
        self.assertTrue(any(x["label"]=="CLI application" for x in result["system_type_candidates"]))

    def test_framework_import_without_interface_evidence_stays_weaker(self):
        data=fixture()
        data["imports"].append(imp("django"))
        self.assertEqual(build_system_profile(data)["profile"]["primary_system_type"]["label"],"CLI application")

    def test_save_and_validate_version(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "system_profile.json"
            profile = build_system_profile(fixture(), path)
            self.assertEqual(json.loads(path.read_text()), profile)
        data = deepcopy(fixture())
        data["schema_version"] = "9.9"
        with self.assertRaises(ValueError):
            build_system_profile(data)


if __name__ == "__main__":
    unittest.main()
