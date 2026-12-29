"""Offline tests for component ownership and static relationship assembly."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

try:
    import src.ai.component_model as cm
except ModuleNotFoundError as exc:
    if exc.name not in {"src", "src.ai", "src.ai.component_model"}:
        raise
    import component_model as cm


def ref(file, line):
    return {"file": file, "start_line": line, "end_line": line}


def fixture():
    e = {"schema_version": "1.0", "snapshot": {"ingested_file_digest": "abc"},
         "modules": [{"id": "cli", "file": "cli.py", "function_ids": ["F1"], "class_ids": []},
                     {"id": "engine", "file": "engine.py", "function_ids": ["F2"], "class_ids": []},
                     {"id": "utils", "file": "utils.py", "function_ids": ["F3"], "class_ids": []},
                     {"id": "setup", "file": "setup.py", "function_ids": [], "class_ids": []}],
         "functions": [
             {"id": fid, "module": module, "name": name, "qualified_name": name,
              "complexity": complexity, "source": ref(module+".py", 2),
              "summary": {"purpose": name+" purpose"}}
             for fid, module, name, complexity in [
                 ("F1", "cli", "main", 1), ("F2", "engine", "process", 9),
                 ("F3", "utils", "helper", 2)]],
         "classes": [],
         "entry_points": [{"kind": "main_guard", "function_id": "F1"}],
         "call_sites": [
             {"caller_id": "F1", "callee_id": "F2", "status": "resolved_static_candidate", "source": ref("cli.py", 5)},
             {"caller_id": "F2", "callee_id": "F3", "status": "resolved_static_candidate", "source": ref("engine.py", 8)},
             {"caller_id": "F2", "callee_id": "F3", "status": "resolved_static_candidate", "source": ref("engine.py", 9)},
             {"caller_id": "F1", "callee_id": "F3", "status": "unresolved_dynamic_or_builtin", "source": ref("cli.py", 6)},
         ],
         "imports": [
             {"module": "cli", "import_module": "engine", "target_module": "engine",
              "kind": "internal_static_candidate", "binding": "process", "source": ref("cli.py", 1)},
             {"module": "engine", "import_module": "numpy", "kind": "unresolved_or_third_party_candidate", "source": ref("engine.py", 1)},
             {"module": "setup", "import_module": "setuptools", "kind": "unresolved_or_third_party_candidate", "source": ref("setup.py", 1)},
         ]}
    p = {"schema_version": "1.0", "evidence_snapshot": e["snapshot"],
         "profile": {"primary_system_type": {"label": "CLI application"}},
         "operation_candidates": [{"function_id": "F2", "selection_status": "entry_reachable_candidate"}],
         "technology_stack": [{"name": "NumPy", "import_roots": ["numpy"]},
                               {"name": "setuptools", "import_roots": ["setuptools"]}]}
    return e, p


def proposed():
    return {"components": [
        {"title": "Interface", "responsibility": "Accept command arguments.", "role": "interface", "module_ids": ["cli"]},
        {"title": "Processing", "responsibility": "Perform work and use helpers.", "role": "processing", "module_ids": ["engine", "utils"]},
        {"title": "Packaging", "responsibility": "Configure installation.", "role": "packaging", "module_ids": ["setup"]},
    ]}


class ComponentModelTests(unittest.TestCase):
    def setUp(self):
        self.e, self.p = fixture()
        self.modules, _, _ = cm.get_indexes(self.e)
        self.packaging = cm.packaging_candidates(self.e, self.modules)

    def test_complete_offline_membership(self):
        with patch.object(cm, "semantic_groups", side_effect=AssertionError("No LLM expected")):
            out = cm.build_component_model(self.e, self.p, offline=True)
        self.assertEqual(out["coverage"]["assigned_modules"], 4)
        self.assertEqual(out["coverage"]["cross_component_call_sites"], 3)
        self.assertEqual(len(out["relationships"]), 2)
        packaging = next(c for c in out["components"] if c["role"] == "packaging")
        self.assertEqual(packaging["scope"], "packaging_candidate")

    def test_semantic_group_no_invented_edges(self):
        with patch.object(cm, "semantic_groups", return_value=proposed()) as mocked:
            out = cm.build_component_model(self.e, self.p)
        mocked.assert_called_once()
        self.assertEqual(out["grouping"]["method"], "llm_semantic_grouping")
        self.assertEqual(len(out["components"]), 3)
        self.assertEqual(len(out["relationships"]), 1)
        self.assertEqual(out["relationships"][0]["call_site_count"], 1)
        self.assertFalse(out["relationships"][0]["runtime_observed"])

    def test_reject_unknown_or_duplicate_or_missing_module(self):
        changes = [
            lambda d: d["components"][0]["module_ids"].append("nonexistent"),
            lambda d: d["components"][0]["module_ids"].append("engine"),
            lambda d: d["components"].pop(),
        ]
        for change in changes:
            with self.subTest(change=change):
                data = proposed()
                change(data)
                with self.assertRaises(ValueError):
                    cm.validate_groups(data, self.modules, self.packaging)

    def test_packaging_not_mixed(self):
        data = proposed()
        data["components"][1]["module_ids"].append("setup")
        data["components"].pop()
        with self.assertRaises(ValueError):
            cm.validate_groups(data, self.modules, self.packaging)

    def test_invalid_semantic_payload_falls_back(self):
        with patch.object(cm, "semantic_groups", return_value={"components": []}) as mocked:
            out = cm.build_component_model(self.e, self.p)
        mocked.assert_called_once()
        self.assertEqual(out["grouping"]["method"], "deterministic_fallback")
        self.assertTrue(out["grouping"]["complete_module_ownership"])

    def test_snapshot_mismatch_rejected(self):
        bad = deepcopy(self.p)
        bad["evidence_snapshot"]["ingested_file_digest"] = "wrong"
        with self.assertRaises(ValueError):
            cm.build_component_model(self.e, bad, offline=True)

    def test_save_and_stable_ids(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "component_model.json"
            result = cm.build_component_model(self.e, self.p, offline=True, output_path=path)
            self.assertEqual(json.loads(path.read_text()), result)
        self.assertEqual(cm.stable_id(["a", "b"]), cm.stable_id(["b", "a"]))
        self.assertNotEqual(cm.stable_id(["a", "b"]), cm.stable_id(["a"]))


if __name__ == "__main__":
    unittest.main()
