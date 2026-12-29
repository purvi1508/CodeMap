"""Offline regression tests for source-backed deployment declarations."""
from copy import deepcopy
import json
from pathlib import Path
from types import SimpleNamespace as NS
import tempfile
import unittest

from src.ai import deployment_model as dm
from src.ai.architecture_evidence import get_file_inventory


def fixture(extra=None):
    files={"cli.py":"def main():\n    pass\n", "pyproject.toml":"[project.scripts]\ndemo = 'cli:main'\n"}
    files.update(extra or {})
    fs=[NS(relative_path=Path(path),content=text,file_type=NS(name="UNKNOWN"))
        for path,text in files.items()]
    ing=NS(files=fs)
    _,digest=get_file_inventory(ing)
    snap={"ingested_file_digest":digest}
    e={"schema_version":"1.0","snapshot":snap,
       "entry_points":[
           {"kind":"main_guard","function_id":"cli.py::main@1","target":"main","source":{"file":"cli.py","start_line":1,"end_line":1}},
           {"kind":"package_script","function_id":"cli.py::main@1","target":"cli:main","name":"demo","source":{"file":"pyproject.toml","section":"project.scripts"}},
       ]}
    p={"schema_version":"1.0","evidence_snapshot":snap,
       "profile":{"primary_system_type":{"label":"CLI application"}}}
    c={"schema_version":"1.0","evidence_snapshot":snap,
       "grouping":{"complete_module_ownership":True},
       "components":[{"id":"C1","function_ids":["cli.py::main@1"]}]}
    return ing,e,p,c


COMPOSE="""services:
  app:
    build: .
    ports:
      - "8080:8000"
    depends_on:
      db:
        condition: service_started
    networks: [internal]
    environment:
      SECRET_TOKEN: DO_NOT_SERIALIZE_ME
  db:
    image: postgres:16
    networks: [internal]
    environment:
      POSTGRES_PASSWORD: DO_NOT_SERIALIZE_ME
networks:
  internal: {}
"""

DEPLOY="""apiVersion: apps/v1
kind: Deployment
metadata:
  name: web
  namespace: demo
spec:
  template:
    metadata:
      labels:
        app: web
    spec:
      containers:
        - name: web
          image: nginx:1.27
          ports:
            - containerPort: 80
          env:
            - name: TOKEN
              value: DO_NOT_SERIALIZE_ME
---
apiVersion: v1
kind: Service
metadata:
  name: web-service
  namespace: demo
spec:
  selector:
    app: web
  ports:
    - port: 80
      targetPort: 80
---
apiVersion: networking.k8s.io/v1
kind: Ingress
metadata:
  name: web-ingress
  namespace: demo
spec:
  rules:
    - host: example.invalid
      http:
        paths:
          - path: /
            pathType: Prefix
            backend:
              service:
                name: web-service
                port:
                  number: 80
---
apiVersion: v1
kind: Secret
metadata:
  name: credentials
data:
  key: DO_NOT_SERIALIZE_ME
"""


class DeploymentTests(unittest.TestCase):
    def test_cli_is_not_a_deployed_service(self):
        result=dm.build_deployment_model(*fixture())
        self.assertEqual(result["status"],"not_established")
        self.assertFalse(result["runtime_verified"])
        self.assertEqual(len(result["launch_contexts"]),1)
        launch=result["launch_contexts"][0]
        self.assertEqual(launch["component_ids"],["C1"])
        self.assertEqual(len(launch["declarations"]),2)
        self.assertEqual(result["resources"],[])

    def test_dockerfile_is_build_declaration_not_runtime_topology(self):
        result=dm.build_deployment_model(*fixture({"Dockerfile":
            "FROM python:3.12-slim AS base\nRUN echo DO_NOT_SERIALIZE_ME\nEXPOSE 8000/tcp\nCMD [\"python\", \"cli.py\"]\n"}))
        self.assertEqual(result["status"],"container_build_recipe_found")
        recipe=result["build_recipes"][0]
        self.assertEqual(recipe["stages"][0]["image"],"python:3.12-slim")
        self.assertEqual(recipe["exposed_port_declarations"][0]["container_port"],8000)
        self.assertEqual(recipe["launch_instructions"][0]["instruction"],"CMD")
        self.assertNotIn("DO_NOT_SERIALIZE_ME",json.dumps(result))
        self.assertFalse(recipe["runtime_observed"])

    def test_compose_explicit_services_and_networks(self):
        result=dm.build_deployment_model(*fixture({"compose.yml":COMPOSE,"Dockerfile":"FROM python:3.12\n"}))
        self.assertEqual(result["status"],"deployment_declarations_found")
        services={r["name"]:r for r in result["resources"]}
        self.assertEqual(set(services),{"app","db"})
        self.assertEqual(services["db"]["technology_hint"]["name"],"PostgreSQL")
        self.assertEqual(services["app"]["ports"][0]["published_port"],8080)
        self.assertFalse(services["app"]["ports"][0]["public_access_verified"])
        self.assertEqual(services["app"]["build_recipe_id"],result["build_recipes"][0]["id"])
        links=result["relationships"]
        self.assertTrue(any(l["source"]==services["app"]["id"] and l["target"]==services["db"]["id"]
                            and l["kind"]=="declared_startup_dependency" for l in links))
        self.assertEqual(sum(l["kind"]=="declared_network_membership" for l in links),2)
        self.assertNotIn("DO_NOT_SERIALIZE_ME",json.dumps(result))
        self.assertTrue(all(not x["runtime_observed"] for x in links))

    def test_compose_child_build_context(self):
        res=dm.build_deployment_model(*fixture({
            "deploy/compose.yaml":"services:\n  app:\n    build:\n      context: ../app\n      dockerfile: app.Dockerfile\n",
            "app/app.Dockerfile":"FROM python:3.12\n"}))
        self.assertEqual(res["resources"][0]["build_recipe_id"],res["build_recipes"][0]["id"])

    def test_compose_missing_dependency_does_not_invent_service(self):
        result=dm.build_deployment_model(*fixture({"compose.yaml":
            "services:\n  app:\n    image: evil-example/postgres:16\n    depends_on: [missing]\n"}))
        self.assertEqual(len(result["resources"]),1)
        self.assertIsNone(result["resources"][0]["technology_hint"])
        self.assertEqual(result["relationships"],[])

    def test_kubernetes_selectors_and_ingress(self):
        result=dm.build_deployment_model(*fixture({"k8s/app.yaml":DEPLOY}))
        values={r["name"]:r for r in result["resources"]}
        self.assertEqual(set(values),{"web","web-service","web-ingress"})
        self.assertEqual(values["web"]["containers"][0]["technology_hint"]["name"],"NGINX")
        link_kinds={l["kind"] for l in result["relationships"]}
        self.assertEqual(link_kinds,{"service_selector_match_candidate","declared_ingress_backend"})
        self.assertNotIn("DO_NOT_SERIALIZE_ME",json.dumps(result))
        self.assertNotIn("example.invalid",json.dumps(result))

    def test_kubernetes_namespace_mismatch(self):
        src=DEPLOY.replace("name: web-service\n  namespace: demo","name: web-service\n  namespace: other")
        result=dm.build_deployment_model(*fixture({"k8s/app.yaml":src}))
        self.assertEqual(result["relationships"],[])

    def test_unknown_kind_is_not_a_resource(self):
        result=dm.build_deployment_model(*fixture({"k8s/wrong.yml":
            "apiVersion: unrelated.example/v1\nkind: Deployment\nmetadata:\n  name: fake\n"}))
        self.assertEqual(result["resources"],[])

    def test_ci_and_terraform_are_inventory_only(self):
        result=dm.build_deployment_model(*fixture({".github/workflows/ci.yml":"jobs: {}",
                                                   "terraform/main.tf":"resource \"aws_instance\" \"demo\" {}"}))
        self.assertEqual(result["status"],"not_established")
        self.assertTrue(any(c["kind"]=="ci_configuration" for c in result["configuration_inventory"]))
        self.assertTrue(any(c["file"]=="terraform/main.tf" for c in result["configuration_inventory"]))

    def test_dockerfile_payload_does_not_create_fake_stages(self):
        recipe=dm.dockerfile("Dockerfile","FROM python:3.12\nRUN echo \\\nFROM fake:99\nRUN <<EOF\nFROM another:99\nEOF\n")
        self.assertEqual(len(recipe["stages"]),1)
        self.assertEqual(recipe["parse_status"],"partial")

    def test_malformed_yaml_does_not_leak_source_or_fail_pipeline(self):
        res=dm.build_deployment_model(*fixture({"compose.yml":"services: [ DO_NOT_SERIALIZE_ME\n"}))
        self.assertEqual(res["status"],"not_established")
        self.assertEqual(len(res["warnings"]),1)
        self.assertNotIn("DO_NOT_SERIALIZE_ME",json.dumps(res))

    def test_dataflow_snapshot_and_serialization(self):
        ing,e,p,c=fixture()
        df={"schema_version":"1.0","evidence_snapshot":e["snapshot"],
            "lineage":{"items":[{"name":"Video source","kind":"external_input",
                                 "location_expression":"DO_NOT_SERIALIZE_ME","refs":[]} ]}}
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"deployment_model.json"
            res=dm.build_deployment_model(ing,e,p,c,dataflow=df,output_path=path)
            self.assertEqual(res,json.loads(path.read_text()))
            self.assertEqual(len(res["source_io_candidates"]),1)
            self.assertNotIn("DO_NOT_SERIALIZE_ME",json.dumps(res))
        bad=deepcopy(df)
        bad["evidence_snapshot"]={"ingested_file_digest":"different"}
        with self.assertRaisesRegex(ValueError,"snapshot mismatch"):
            dm.build_deployment_model(ing,e,p,c,dataflow=bad)

    def test_source_integration_requires_a_recognized_call(self):
        ing,e,p,c=fixture()
        fid="cli.py::main@1"
        e["functions"]=[{"id":fid,"module":"cli"}]
        e["imports"]=[
            {"module":"cli","binding":"http","import_module":"requests","import_symbol":None,
             "kind":"unresolved_or_third_party_candidate","source":{"file":"cli.py","start_line":1}},
            {"module":"cli","binding":"db_connect","import_module":"sqlite3","import_symbol":"connect",
             "kind":"standard_library","source":{"file":"cli.py","start_line":2}},
            {"module":"cli","binding":"redis","import_module":"redis","import_symbol":None,
             "kind":"unresolved_or_third_party_candidate","source":{"file":"cli.py","start_line":3}},
        ]
        e["call_sites"]=[
            {"caller_id":fid,"callee_expression":"http.get","callee_id":None,
             "status":"unresolved_or_third_party_candidate","source":{"file":"cli.py","start_line":4}},
            {"caller_id":fid,"callee_expression":"db_connect","callee_id":None,
             "status":"standard_library","source":{"file":"cli.py","start_line":5}},
        ]
        result=dm.build_deployment_model(ing,e,p,c)
        items=result["source_integration_candidates"]
        self.assertEqual({i["api"] for i in items},{"requests.get","sqlite3.connect"})
        self.assertTrue(all(i["component_id"]=="C1" and not i["runtime_observed"] for i in items))
        self.assertEqual(result["status"],"not_established")
        self.assertEqual(result["resources"],[])

    def test_safe_relative_build_paths(self):
        inventory={"repo/Dockerfile"}
        self.assertIsNone(dm.path_in_repo("repo","../../secret",inventory))
        self.assertIsNone(dm.path_in_repo("repo","https://example.invalid/Dockerfile",inventory))
        self.assertEqual(dm.path_in_repo("repo","Dockerfile",inventory),"repo/Dockerfile")


if __name__=="__main__":
    unittest.main()
