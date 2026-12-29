"""Regression and tamper tests. Reuses the existing view-planner fixture."""
from contextlib import redirect_stdout
from copy import deepcopy
import io
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import unittest
import xml.etree.ElementTree as ET

from test_architecture_view_planner import pipeline, make_plan
from src.ai.architecture_renderer import render_architecture, SVG_NS, XLINK_NS
from src.ai.architecture_validator import (
    QualityReport, audit_components, audit_dataflow, audit_deployment,
    audit_evidence, audit_workflow, audit_render_artifacts,
    validate_architecture,
)


def issue_codes(report):
    if isinstance(report, QualityReport):
        report = report.document()
    return {i["code"] for i in report["issues"]}


class ModelValidationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.docs = pipeline()

    def test_reject_changed_inventory_hash(self):
        e = deepcopy(self.docs[0])
        e["files"][0]["sha256"] = "a" * 64
        report = QualityReport()
        audit_evidence(report, e)
        self.assertIn("inventory_digest_mismatch", issue_codes(report))

    def test_reject_missing_component_relationship(self):
        e, p, c, *_ = deepcopy(self.docs)
        c["relationships"].pop()
        report = QualityReport()
        audit_components(report, e, p, c)
        self.assertIn("relationship_coverage", issue_codes(report))

    def test_reject_invented_component_call_evidence(self):
        e, p, c, *_ = deepcopy(self.docs)
        c["relationships"][0]["call_evidence"].append({
            "caller_id": "fictional", "callee_id": "fictional",
        })
        report = QualityReport()
        audit_components(report, e, p, c)
        self.assertIn("unsupported_component_relationship", issue_codes(report))

    def test_reject_missing_workflow_branch(self):
        e, _, _, w, *_ = deepcopy(self.docs)
        node = next(n for n in w["nodes"] if n["kind"] == "decision")
        w["edges"] = [x for x in w["edges"] if not (
            x["source"] == node["id"] and x["label"] == "condition false")]
        report = QualityReport()
        audit_workflow(report, e, w)
        self.assertIn("invalid_branch", issue_codes(report))

    def test_reject_omitted_overview_data_edge(self):
        e, _, _, w, d, _ = deepcopy(self.docs)
        d["overview_edges"].pop()
        report = QualityReport()
        audit_dataflow(report, e, w, d)
        self.assertIn("dataflow_projection_drift", issue_codes(report))

    def test_reject_unknown_data_workflow_anchor(self):
        e, _, _, w, d, _ = deepcopy(self.docs)
        d["lineage"]["edges"][0]["evidence"][0]["workflow_node_ids"] = ["N99999"]
        report = QualityReport()
        audit_dataflow(report, e, w, d)
        self.assertIn("unknown_workflow_anchor", issue_codes(report))

    def test_real_configuration_declarations_pass(self):
        e, *_, d = pipeline({
            "compose.yml": "services:\n  app:\n    build: .\n    depends_on: [db]\n    networks: [private]\n  db:\n    image: redis:7\nnetworks:\n  private: {}\n",
            "Dockerfile": "FROM python:3.12\n",
        })
        report = QualityReport()
        audit_deployment(report, e, d)
        self.assertEqual(report.document()["status"], "passed", report.issues)
        self.assertEqual(report.metrics["deployment_model"]["declared_resources"], 2)
        self.assertEqual(report.metrics["deployment_model"]["relationships"], 3)


@unittest.skipUnless(shutil.which("dot"), "Graphviz dot is required for rendered-artifact tests")
class RenderedValidationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.docs = pipeline()
        cls.plan = make_plan(cls.docs)
        cls.tmp = TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.reference = Path(cls.tmp.name) / "reference"
        with redirect_stdout(io.StringIO()):
            render_architecture(cls.plan, cls.reference)

    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "rendered"
        shutil.copytree(self.reference, self.root)

    def audit(self, **kwargs):
        report = QualityReport(self.plan["project_name"])
        report.check("render_artifacts", lambda: audit_render_artifacts(
            report, self.plan, self.root, **kwargs))
        return report.document()

    def test_complete_pipeline_passes_and_writes_reports(self):
        dest = self.root.parent / "reports"
        doc = validate_architecture(*self.docs, self.plan, self.root, output_dir=dest)
        self.assertEqual(doc["status"], "passed", doc["issues"])
        self.assertEqual(doc["summary"]["passed_checks"], 9)
        self.assertFalse(doc["semantic_claims_verified"])
        self.assertFalse(doc["runtime_verified"])
        self.assertEqual(doc["metrics"]["render_artifacts"]["verified_view_artifact_sets"], 5)
        self.assertEqual(doc, json.loads((dest / "quality_report.json").read_text()))
        self.assertIn("Static", (dest / "quality_report.md").read_text().title())

    def test_plan_content_drift(self):
        plan = deepcopy(self.plan)
        plan["views"][0]["nodes"][0]["title"] = "Invented module"
        doc = validate_architecture(*self.docs, plan, self.root)
        self.assertEqual(doc["status"], "failed")
        self.assertIn("view_content_drift", issue_codes(doc))

    def test_stale_model_digest(self):
        docs = deepcopy(self.docs)
        docs[3]["evidence_snapshot"]["ingested_file_digest"] = "different"
        doc = validate_architecture(*docs, self.plan, self.root)
        self.assertEqual(next(c["status"] for c in doc["checks"]
                              if c["check"] == "snapshot_consistency"), "failed")

    def test_corrupt_png(self):
        (self.root / "application_architecture.png").write_bytes(b"not a PNG")
        doc = self.audit()
        self.assertIn("invalid_render_artifact", issue_codes(doc))

    def test_modified_svg_endpoint(self):
        path = self.root / "application_architecture.svg"
        tree = ET.parse(path)
        edge = next(g for g in tree.iter(f"{{{SVG_NS}}}g") if g.get("class") == "edge")
        edge.find(f"{{{SVG_NS}}}title").text = "invented->connection"
        tree.write(path, encoding="utf-8")
        self.assertIn("invalid_render_artifact", issue_codes(self.audit()))

    def test_modified_visible_title(self):
        path = self.root / "application_architecture.svg"
        tree = ET.parse(path)
        node = next(g for g in tree.iter(f"{{{SVG_NS}}}g") if g.get("class") == "node")
        next(node.iter(f"{{{SVG_NS}}}text")).text = "Invented title"
        tree.write(path, encoding="utf-8")
        self.assertIn("invalid_render_artifact", issue_codes(self.audit()))

    def test_external_svg_image(self):
        path = self.root / "application_architecture.svg"
        tree = ET.parse(path)
        image = next(tree.iter(f"{{{SVG_NS}}}image"))
        image.set(f"{{{XLINK_NS}}}href", "https://example.invalid/icon.png")
        tree.write(path, encoding="utf-8")
        self.assertIn("invalid_render_artifact", issue_codes(self.audit()))

    def test_modified_explanation(self):
        path = self.root / "node_explanations.json"
        side = json.loads(path.read_text())
        side["views"][0]["nodes"][0]["description"] = "Unrelated explanation"
        path.write_text(json.dumps(side))
        self.assertIn("sidecar_content_drift", issue_codes(self.audit()))

    def test_partial_render_requires_explicit_opt_in(self):
        # Reuse the intact rendered files, but declare only one selected view
        # in the manifest and sidecar as the renderer would for --views.
        for name in ("render_manifest.json", "node_explanations.json"):
            path = self.root / name
            data = json.loads(path.read_text())
            data["views"] = data["views"][:1]
            path.write_text(json.dumps(data))
        full = self.audit()
        self.assertEqual(full["status"], "failed")
        partial = self.audit(allow_partial=True)
        self.assertEqual(partial["status"], "passed_with_warnings", partial["issues"])
        self.assertIn("view_not_rendered", issue_codes(partial))


if __name__ == "__main__":
    unittest.main()
