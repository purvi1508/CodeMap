"""Offline unit tests; install in tests/ alongside existing CodeMap tests."""
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace as NS
import unittest

from src.ai.architecture_evidence import build_architecture_evidence


def file(path, content, lang="PYTHON"):
    return NS(relative_path=Path(path), content=content, file_type=NS(name=lang))


def fixture():
    files = [
        file("cli.py", "from pkg.engine import process as run\ndef main():\n    run('sample')\nif __name__ == '__main__':\n    main()\n"),
        file("pkg/engine.py", "from .helpers import transform\nimport numpy as np\ndef process(value, token='secret-default-value'):\n    return transform(value)\n"),
        file("pkg/helpers.py", "def transform(value):\n    return value.upper()\n"),
        file("pkg/unrelated.py", "def transform(value):\n    return value.lower()\n"),
        file("Dockerfile", "FROM python:3.12\nENV PRIVATE_VALUE=do-not-copy\n", "UNKNOWN"),
        file("pyproject.toml", '[project.scripts]\napp = "cli:main"\n', "UNKNOWN"),
    ]
    return NS(files=files, metadata=NS(git_info={"commit":"abcdef12"}),
              get_python_files=lambda: [f for f in files if f.file_type.name == "PYTHON"])


class EvidenceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.ingestion = fixture()
        self.summary = self.root / "summaries.json"
        self.patterns = self.root / "patterns.json"
        self.summary.write_text(json.dumps({
            "pkg/engine.py::process@3": {"purpose":"Transform input", "inputs":"value",
                                         "outputs":"transformed value", "notes":"example"},
            "wrong.py::old@1": {"purpose":"stale","inputs":"","outputs":"","notes":""}
        }), encoding="utf-8")
        self.patterns.write_text(json.dumps({"design_patterns":[
            {"pattern_name":"Facade","location":"cli.py::main","confidence":"medium","evidence":"Model claim"},
            {"pattern_name":"Other","location":"ghost.py::x","confidence":"high","evidence":"Unverified"}],
            "summary":"Model interpretation"}), encoding="utf-8")

    def tearDown(self):
        self.temp.cleanup()

    def build(self):
        return build_architecture_evidence(self.ingestion, summaries_path=self.summary,
                   patterns_path=self.patterns, output_path=self.root / "evidence.json")

    def test_calls_not_invented_from_duplicate_names(self):
        result = self.build()
        calls = result["call_sites"]
        resolved = [c for c in calls if c["callee_id"]]
        self.assertEqual({c["callee_id"] for c in resolved},
                         {"pkg/engine.py::process@3", "pkg/helpers.py::transform@1"})
        self.assertEqual(next(c["source"]["start_line"] for c in resolved if
                              c["callee_id"] == "pkg/helpers.py::transform@1"), 4)

    def test_claims_and_facts_have_different_status(self):
        result = self.build()
        self.assertEqual(result["coverage"]["matched_function_summaries"], 1)
        self.assertEqual(result["coverage"]["unmatched_summary_keys"], 1)
        patterns = result["pattern_findings"]
        self.assertEqual(patterns[0]["matched_entity_id"], "cli.py::main@2")
        self.assertFalse(patterns[0]["claim_verified"])
        self.assertIsNone(patterns[1]["matched_entity_id"])

    def test_main_and_packaging_entrypoints(self):
        result = self.build()
        self.assertEqual({p["kind"] for p in result["entry_points"]}, {"main_guard", "package_script"})
        self.assertEqual({p["function_id"] for p in result["entry_points"]}, {"cli.py::main@2"})

    def test_configs_are_inventory_only_and_no_raw_secrets(self):
        result = self.build()
        self.assertIn("Dockerfile", result["runtime_evidence"]["configuration_candidates"])
        self.assertEqual(result["runtime_evidence"]["status"], "configuration_not_yet_analyzed")
        data = (self.root / "evidence.json").read_text()
        self.assertNotIn("do-not-copy", data)
        self.assertNotIn("secret-default-value", data)
        self.assertEqual(result["snapshot"]["git_commit"], "abcdef12")
        self.assertEqual(len(result["snapshot"]["ingested_file_digest"]), 64)


if __name__ == "__main__":
    unittest.main()
