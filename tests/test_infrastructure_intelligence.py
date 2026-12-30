import copy
import json
from types import SimpleNamespace as N
import unittest
from src.ai.architecture_evidence import build_architecture_evidence
from src.ai.system_profiler import build_system_profile
from src.ai.component_model import build_component_model
from src.ai.code_knowledge_graph import build_graph
from src.ai.call_resolution import build_resolution,project_graph
from src.ai.capability_model import build_capabilities
from src.ai.operation_journeys import build_journeys
from src.ai.interprocedural_dataflow import build_dataflow
from src.ai.state_effects import build_effects
from src.ai.infrastructure_intelligence import build_model,verify_model,attach_journeys,dot,explorer,literal_target,docker_launch

SOURCE={
    "app/main.py":"""import os as operating
DEFAULT=operating.getenv("DATABASE_URL")
def main(value):
    host=operating.environ["DATABASE_URL"]
    with open("out.txt","w") as f:
        f.write(value)
    return host
def shadow(operating):
    return operating.getenv("DATABASE_URL")
def dynamic(key):
    return operating.getenv(key)
if __name__=="__main__":
    main("test")
""",
    "app/other.py":"import os\ndef same():\n    return os.getenv('DATABASE_URL')\n",
    "Dockerfile":'FROM python:3.12\nEXPOSE 8080\nCMD ["python","-m","app.main"]\n',
    "compose.yaml":"""services:
  api:
    build: .
    ports:
      - "8080:8080"
    depends_on: [db]
    networks: [internal]
    volumes: [state:/app/state]
    environment:
      DATABASE_URL: "postgresql://user:VERY_SECRET_PASSWORD@db:5432/example"
      API_TOKEN: "NEVER_SERIALIZE_THIS"
    env_file: .env
  db:
    image: postgres:16
    networks: [internal]
  other:
    image: redis:7
networks:
  internal: {}
volumes:
  state: {}
""",
    "deploy/kube.yaml":"""apiVersion: apps/v1
kind: Deployment
metadata: {name: api, namespace: demo}
spec:
  template:
    metadata: {labels: {app: api}}
    spec:
      containers:
        - name: web
          image: demo/app
          command: ["python", "-m", "app.main"]
          env:
            - name: DATABASE_URL
              valueFrom:
                secretKeyRef: {name: creds, key: url}
          envFrom:
            - configMapRef: {name: settings}
      volumes:
        - name: state
          persistentVolumeClaim: {claimName: state}
---
apiVersion: v1
kind: Service
metadata: {name: service, namespace: demo}
spec:
  selector: {app: api}
  ports: [{port: 80, targetPort: 8080}]
---
apiVersion: networking.k8s.io/v1
kind: Ingress
metadata: {name: ingress, namespace: demo}
spec:
  defaultBackend:
    service: {name: service, port: {number: 80}}
---
apiVersion: v1
kind: Secret
metadata: {name: creds, namespace: demo}
data: {url: SUPER_SECRET_PAYLOAD}
---
apiVersion: v1
kind: ConfigMap
metadata: {name: settings, namespace: demo}
data: {key: HIDDEN_CONFIG_VALUE}
---
apiVersion: v1
kind: PersistentVolumeClaim
metadata: {name: state, namespace: demo}
spec: {}
""",
}

def fixture(sources=None):
    files=[N(relative_path=p,content=s,file_type=N(name="PYTHON" if p.endswith(".py") else "UNKNOWN")) for p,s in (SOURCE if sources is None else sources).items()]
    ing=N(files=files,metadata=N(git_info={"commit":"fixture"}),get_python_files=lambda:[f for f in files if f.file_type.name=="PYTHON"])
    e=build_architecture_evidence(ing);p=build_system_profile(e);c=build_component_model(e,p,offline=True)
    docs=dict(evidence=e,profile=p,components=c);g=build_graph(docs)
    return ing,docs,g

class InfrastructureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.args=fixture();cls.model=build_model(*cls.args)

    def test_service_network_storage_and_ports(self):
        m=self.model
        kinds={r["kind"] for r in m["relationships"]}
        self.assertTrue({"declared_startup_dependency","declared_network_membership","declared_build_recipe","declared_named_volume_mount","configured_service_hostname_candidate"}<=kinds)
        api=next(n for n in m["nodes"] if n["label"]=="api" and n["kind"]=="compose_service")
        self.assertEqual(api["details"]["ports"][0]["published_port"],8080)
        self.assertFalse(m["runtime_verified"])

    def test_kubernetes_routing_config_storage(self):
        self.assertTrue({"service_selector_match_candidate","declared_ingress_backend","declared_pod_volume_reference","declared_environment_resource_reference"}<={r["kind"] for r in self.model["relationships"]})
        ns={n["id"]:n for n in self.model["nodes"]}
        targets={ns[x["target"]]["kind"] for x in self.model["relationships"] if x["kind"]=="declared_environment_resource_reference"}
        self.assertEqual(targets,{"kubernetes_secret","kubernetes_configmap"})

    def test_launch_links(self):
        rows=self.model["launch_candidates"]
        self.assertEqual(len(rows),3)
        self.assertTrue(all(r["module_id"]=="app.main" for r in rows))
        self.assertTrue(any(x["kind"]=="module_owned_by_component" for x in self.model["relationships"]))

    def test_environment_scoping_and_redaction(self):
        m=self.model
        accesses=[r for r in m["source_environment_accesses"] if r["module_id"]=="app.main"]
        self.assertEqual(len(accesses),2)
        ids={r["id"] for r in accesses}
        self.assertTrue(m["environment_matches"])
        self.assertTrue(all(x["source_access_id"] in ids for x in m["environment_matches"]))
        for out in (json.dumps(m),dot(m),explorer(m)):
            for secret in ("VERY_SECRET_PASSWORD","NEVER_SERIALIZE_THIS","SUPER_SECRET_PAYLOAD","HIDDEN_CONFIG_VALUE","postgresql://user"):
                self.assertNotIn(secret,out)

    def test_no_guessing_launch(self):
        self.assertIsNone(literal_target(["sh","-c","python -m app.main"]))
        self.assertIsNone(docker_launch('FROM base\nFROM final\nCMD ["python","-m","app.main"]','Dockerfile'))
        self.assertIsNone(literal_target(["python","../main.py"]))
        self.assertEqual(literal_target(["python","-m","uvicorn","app.main:app"]),("module","app.main"))

    def test_missing_declarations_no_fabricated_resources(self):
        m=build_model(*fixture({"app/main.py":SOURCE["app/main.py"]}))
        self.assertEqual(m["deployment_status"],"not_established")
        self.assertFalse(m["relationships"])
        self.assertFalse(m["environment_matches"])
        self.assertIn("No supported infrastructure",dot(m))

    def test_namespace_ambiguity(self):
        src=dict(SOURCE)
        src["deploy/duplicate.yaml"]="apiVersion: v1\nkind: Secret\nmetadata: {name: creds, namespace: demo}\n"
        m=build_model(*fixture(src))
        self.assertGreater(m["coverage"]["gaps"]["unresolved_or_ambiguous_kubernetes_reference"],0)
        ns={n["id"]:n for n in m["nodes"]}
        self.assertFalse(any(ns[e["target"]]["kind"]=="kubernetes_secret" for e in m["relationships"] if e["kind"]=="declared_environment_resource_reference"))

    def test_unmatched_env_and_override(self):
        src=dict(SOURCE)
        src["compose.yaml"]=src["compose.yaml"].replace("build: .","build: .\n    command: [python, -m, app.missing]")
        m=build_model(*fixture(src))
        api=next(n["id"] for n in m["nodes"] if n["label"]=="api" and n["kind"]=="compose_service")
        self.assertFalse(any(r["resource_id"]==api and r["module_id"] for r in m["launch_candidates"]))
        decl={d["id"]:d for d in m["environment_declarations"]}
        self.assertFalse(any(decl[x["declaration_id"]]["resource_id"]==api for x in m["environment_matches"]))

    def test_verify_tamper_and_snapshot(self):
        self.assertIn(verify_model(*self.args,self.model)["status"],{"passed","passed_with_warnings"})
        tamper=copy.deepcopy(self.model);tamper["relationships"].pop()
        with self.assertRaises(ValueError):verify_model(*self.args,tamper)
        ing,docs,g=self.args
        modified,_,_=fixture({"app/main.py":"def new(): pass"})
        with self.assertRaises(ValueError):build_model(modified,docs,g)

    def test_operation_association(self):
        ing,docs,g=self.args
        r=build_resolution(ing,docs,g);cap=build_capabilities(project_graph(g,r))
        j=build_journeys(ing,docs,g,r,cap,focus=["app/main.py::main"],limit=1)
        d=build_dataflow(ing,docs,g,r,cap,j);e=build_effects(ing,docs,g,r,cap,j,d)
        m=attach_journeys(copy.deepcopy(self.model),docs,j,e)
        self.assertEqual(m["coverage"]["journeys_with_launch_associations"],1)
        self.assertTrue(m["journey_context"]["operations"][0]["journey_effect_count"])
        self.assertIn("no particular container",m["journey_context"]["operations"][0]["note"])
        verify_model(*self.args,m,j,e)

if __name__=="__main__":unittest.main()
