from collections import Counter
from copy import deepcopy
from types import SimpleNamespace as NS
from pathlib import Path
import sys
import unittest

from src.ai.architecture_views import SourceIndex
from src.ai.architecture_evidence import build_architecture_evidence, entry_points
from src.ai.framework_entries import find_framework_entries, entry_coverage
from src.ai.system_profiler import build_system_profile
from src.ai.component_model import build_component_model
from src.ai.deployment_model import launch_contexts

def fixture(sources):
    files=[NS(relative_path=p,content=s,file_type=NS(name="PYTHON")) for p,s in sources.items()]
    return NS(files=files,metadata=NS(git_info={"commit":"abc"}),get_python_files=lambda:files)

def scan(sources):
    return find_framework_entries(SourceIndex(fixture(sources)))

DJANGO={
    "hc/urls.py":'''from django.urls import path as p, include, re_path
from hc.api import views
from hc.api.views import Ping
urlpatterns = [
    p("ping/<uuid:code>", views.ping),
    p("v/", Ping.as_view()),
    p("nested/", include("hc.extra.urls")),
    re_path(r"^dynamic/", wrapper(views.ping)),
]
urlpatterns += [p("ping-again/", views.ping)]
''',
    "hc/api/views.py":'''from django.views import View
def ping(request):
    return process()
def process():
    return None
class Ping(View):
    def get(self, request):
        return process()
    async def post(self, request):
        return process()
    def helper(self):
        pass
''',
    "hc/wsgi.py":'''from django.core.wsgi import get_wsgi_application as get_app
application = get_app()
''',
    "hc/api/management/commands/cleanup.py":'''from django.core.management.base import BaseCommand
class Command(BaseCommand):
    def handle(self, *args, **kwargs):
        pass
''',
}

class FrameworkEntryTests(unittest.TestCase):
    def test_django_alias_include_cbv_and_unknown(self):
        rows=scan(DJANGO)
        kinds=Counter(r["kind"] for r in rows)
        self.assertEqual(kinds,{"django_route":5,"django_url_include":1,"django_wsgi":1,"django_management_command":1})
        ping=[r for r in rows if r.get("route")=="ping/<uuid:code>"][0]
        self.assertEqual(ping["function_id"],"hc/api/views.py::ping@2")
        cbv=[r for r in rows if r.get("route")=="v/"]
        self.assertEqual({r["http_methods"][0] for r in cbv},{"GET","POST"})
        self.assertFalse(any("helper" in (r["function_id"] or "") for r in rows))
        dynamic=next(r for r in rows if r.get("route")=="^dynamic/")
        self.assertIsNone(dynamic["function_id"])
        include=next(r for r in rows if r["kind"]=="django_url_include")
        self.assertEqual(include["resolution_status"],"include_declaration")
        self.assertFalse(any(r["runtime_observed"] for r in rows))

    def test_unrelated_path_and_shadowed_alias_ignored(self):
        sources={"bad.py":'''from django.urls import path
def handler(request):
    pass
path = custom
urlpatterns = [path("fake/", handler)]
''',"unrelated.py":'''def path(*args):
    pass
def handler(request):
    pass
urlpatterns = [path("fake/", handler)]
'''}
        self.assertEqual(scan(sources),[])

    def test_not_every_path_call_is_route(self):
        self.assertEqual(scan({"a.py":"from django.urls import path\ndef f(): pass\nother = [path('x', f)]\n"}),[])

    def test_relative_import_django(self):
        rows=scan({"pkg/urls.py":"from django.urls import path\nfrom . import views\nurlpatterns = [path('x/', views.index)]\n",
                   "pkg/views.py":"def index(request): pass\n"})
        self.assertEqual(rows[0]["function_id"],"pkg/views.py::index@1")

    def test_fastapi_flask_routes_lifecycle_and_direct_registration(self):
        rows=scan({"web.py":'''from fastapi import FastAPI as API
from flask import Flask
app = API()
web = Flask(__name__)
@app.get("/one")
async def one():
    pass
@app.on_event("startup")
def start():
    pass
@web.route("/two", methods=["GET","POST"])
def two():
    pass
def three():
    pass
app.add_api_route("/three", three, methods=["PATCH"])
web.add_url_rule("/four", view_func=three, methods=["GET"])
''',"fake.py":"class Fake: pass\napp = Fake()\n@app.get('/not-real')\ndef f(): pass\n"})
        self.assertEqual(Counter(r["kind"] for r in rows),{"fastapi_route":2,"flask_route":2,"fastapi_lifecycle":1})
        self.assertEqual(next(r["http_methods"] for r in rows if r["route"]=="/two"),["GET","POST"])
        self.assertEqual(next(r["http_methods"] for r in rows if r["route"]=="/three"),["PATCH"])
        self.assertFalse(any(r["source"]["file"]=="fake.py" for r in rows))

    def test_celery_and_cli(self):
        rows=scan({"jobs.py":'''from celery import shared_task as task, Celery
import click
from typer import Typer
worker = Celery("x")
cli = Typer()
@task
def run():
    pass
@worker.task()
def refresh():
    pass
@click.group()
def root():
    pass
@root.command()
def hello():
    pass
@cli.command()
def world():
    pass
'''})
        self.assertEqual(Counter(r["kind"] for r in rows),{"celery_task":2,"click_command":2,"typer_command":1})

    def test_routes_not_launch_contexts_and_reachability(self):
        evidence=build_architecture_evidence(fixture(DJANGO))
        profile=build_system_profile(evidence)
        comp=build_component_model(evidence,profile,offline=True)
        self.assertEqual(evidence["entry_point_coverage"]["unique_resolved_functions"],4)
        self.assertIn("hc/api/views.py::ping@2",profile["operation_selection_coverage"]["resolved_entry_functions"])
        self.assertGreaterEqual(profile["operation_selection_coverage"]["statically_reachable_functions"],5)
        contexts=launch_contexts(evidence,comp)
        self.assertEqual(len(contexts),1)
        self.assertEqual(contexts[0]["declarations"][0]["kind"],"django_wsgi")
        self.assertGreaterEqual(comp["coverage"]["components_with_entry_points"],2)

    def test_many_routes_bounded_context(self):
        from src.ai.architecture_view_planner import context_view
        paths=",".join(f"path('r{i}/', view)" for i in range(250))
        src={"urls.py":f"from django.urls import path\nfrom views import view\nurlpatterns=[{paths}]",
             "views.py":"def view(request): pass"}
        e=build_architecture_evidence(fixture(src)); p=build_system_profile(e)
        c=build_component_model(e,p,offline=True)
        self.assertEqual(e["entry_point_coverage"]["declarations"],250)
        dep={"status":"not_established","launch_contexts":launch_contexts(e,c)}
        v=context_view("test",e,p,c,{}, {},dep)
        self.assertEqual(len(v["nodes"]),2)
        interface=next(n for n in v["nodes"] if n["kind"]=="entry")
        self.assertEqual(len(interface["details"]["entry_declarations"]),250)

    def test_preview_snapshot_and_component_preservation(self):
        sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
        from preview_framework_entries import refresh
        ing=fixture(DJANGO)
        e=build_architecture_evidence(ing)
        # Simulate an old evidence file with no framework entries.
        e["entry_points"]=[]; e.pop("entry_point_coverage",None)
        p=build_system_profile(e); c=build_component_model(e,p,offline=True)
        e2,p2,c2=refresh(ing,deepcopy(e),p,c)
        self.assertEqual(e2["entry_point_coverage"]["unique_resolved_functions"],4)
        self.assertEqual(c2["relationships"],c["relationships"])
        self.assertEqual(c2["grouping"],c["grouping"])
        self.assertEqual({x["id"] for x in c2["components"]},{x["id"] for x in c["components"]})
        self.assertEqual(c2["entry_refresh"]["llm_requests"],0)
        changed=fixture({**DJANGO,"hc/new.py":"def new(): pass"})
        with self.assertRaisesRegex(ValueError,"snapshot mismatch"):
            refresh(changed,deepcopy(e),p,c)

    def test_imported_router_and_url_append(self):
        rows=scan({"app/router.py":"from fastapi import APIRouter\nrouter = APIRouter()\n",
                   "app/views.py":"from .router import router\n@router.get('/a')\ndef a(): pass\n",
                   "urls.py":"from django.urls import path\ndef view(request): pass\nurlpatterns=[]\nurlpatterns.append(path('x/', view))\nurlpatterns.extend([path('y/', view)])\n"})
        self.assertEqual(Counter(r["kind"] for r in rows),{"fastapi_route":1,"django_route":2})

    def test_entry_validation_rejects_tampered_target(self):
        from src.ai.framework_entries import validate_framework_entries
        e=build_architecture_evidence(fixture(DJANGO))
        self.assertEqual(e["entry_point_validation"]["status"],"passed")
        r=next(r for r in e["entry_points"] if r.get("function_id"))
        r["target_source"]["start_line"]=9999
        with self.assertRaisesRegex(ValueError,"handler source"):
            validate_framework_entries(e)

    def test_framework_quality_gate_and_render(self):
        import shutil
        from tempfile import TemporaryDirectory
        from src.ai.workflow_model import build_workflow
        from src.ai.dataflow_model import build_dataflow
        from src.ai.deployment_model import build_deployment_model
        from src.ai.architecture_view_planner import build_architecture_view_plan
        from src.ai.architecture_validator import QualityReport,audit_evidence,audit_components,validate_architecture
        from src.ai.architecture_renderer import render_architecture
        ing=fixture(DJANGO)
        e=build_architecture_evidence(ing); p=build_system_profile(e); c=build_component_model(e,p,offline=True)
        quality=QualityReport()
        audit_evidence(quality,e); audit_components(quality,e,p,c)
        self.assertFalse(quality.issues,quality.issues)
        changed=deepcopy(c)
        comp=next(x for x in changed["components"] if x["entry_function_ids"])
        comp["entry_function_ids"]=[]
        check=QualityReport(); audit_components(check,e,p,changed)
        self.assertIn("entry_reachability_drift",{i["code"] for i in check.issues})
        if not shutil.which("dot"): return
        with TemporaryDirectory() as temp:
            root=Path(temp)
            w=build_workflow(ing,e,p,c,root,focus="hc/api/views.py::ping",offline=True)
            d=build_dataflow(ing,e,p,c,w,root,offline=True)
            dep=build_deployment_model(ing,e,p,c,dataflow=d)
            plan=build_architecture_view_plan(e,p,c,w,d,dep,project_name="Django fixture")
            rendered=root/"rendered"
            render_architecture(plan,rendered)
            report=validate_architecture(e,p,c,w,d,dep,plan,rendered)
            self.assertNotEqual(report["status"],"failed",report["issues"])
            self.assertTrue((rendered/"system_context.png").exists())

    def test_streamlit_ui_not_function_or_launch(self):
        e=build_architecture_evidence(fixture({"app.py":"import streamlit as st\nst.title('hello')\nst.write('world')\n"}))
        self.assertEqual(e["entry_point_coverage"]["ui_module_declarations"],1)
        self.assertEqual(e["entry_point_coverage"]["unique_resolved_functions"],0)
        p=build_system_profile(e); c=build_component_model(e,p,offline=True)
        self.assertEqual(launch_contexts(e,c),[])
