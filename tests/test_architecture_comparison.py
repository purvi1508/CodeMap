"""V2.18 real Git snapshots and reconstructed source-backed explorer tests."""
import copy
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time
import unittest
from types import SimpleNamespace as N
from unittest.mock import patch

from src.ai.architecture_evidence import build_architecture_evidence
from src.ai.system_profiler import build_system_profile
from src.ai.component_model import build_component_model
from src.ai.code_knowledge_graph import build_graph, ARTIFACTS
from src.ai.call_resolution import build_resolution, project_graph
from src.ai.capability_model import build_capabilities
from src.ai.operation_journeys import build_journeys
from src.ai.interprocedural_dataflow import build_dataflow
from src.ai.state_effects import build_effects
from src.ai.infrastructure_intelligence import build_model as build_infra, attach_journeys
from src.ai.semantic_architecture import assemble, settings_for
from src.ai.unified_explorer import build_model, verified_inputs, quality as explorer_quality
from src.ai.incremental_summaries import prepare,execute
from codemap_workspace.architecture_comparison import (
    build, quality, render, main, component_overlap, compare_inventory, summary_key_comparison)
from codemap_workspace.server import Workspace

POLICY={"provider":"fake","model":"fixture","scope":"private"}
RECORD={"purpose":"Process value","inputs":"Value","outputs":"Value","notes":"Static summary"}

def git(repo,*args):
    return subprocess.check_output(["git","-C",str(repo),*args],stderr=subprocess.PIPE).decode().strip()

def write(p,v):
    p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(json.dumps(v))

def snapshot(repo,root,rev):
    files=[N(relative_path=str(p.relative_to(repo)),content=p.read_text(),file_type=N(name="PYTHON")) for p in sorted(repo.rglob("*.py"))]
    ing=N(files=files,metadata=N(git_info={"commit":rev}),get_python_files=lambda:files)
    e=build_architecture_evidence(ing);p=build_system_profile(e);c=build_component_model(e,p,offline=True)
    docs={"evidence":e,"profile":p,"components":c};g=build_graph(docs);r=build_resolution(ing,docs,g)
    cap=build_capabilities(project_graph(g,r));j=build_journeys(ing,docs,g,r,cap,focus=["app/main.py::main"],limit=1)
    d=build_dataflow(ing,docs,g,r,cap,j);eff=build_effects(ing,docs,g,r,cap,j,d)
    infra=attach_journeys(build_infra(ing,docs,g),docs,j,eff)
    args=(ing,docs,g,r,cap,j,d,eff,infra)
    sem=assemble(*args,settings_for(live=False,max_requests=0,counter="utf8_upper_bound",provider="test",model="fixture"),None)
    reports=verified_inputs(ing,docs,{k:ARTIFACTS[k][0] for k in docs},g,r,cap,j,d,eff,infra,sem)
    m=build_model(docs,g,r,cap,j,d,eff,infra,sem,reports,"Comparison fixture")
    write(root/"explorer"/"explorer_model.json",m)
    write(root/"explorer"/"explorer_quality.json",explorer_quality(m))
    write(root/"codemap"/"architecture_evidence.json",e)
    ids=[f["id"] for f in e["functions"]]
    write(root/"codemap"/"function_selection.json",{"selected_count":len(ids),"selected_ids":ids})
    return m

class ComparisonTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp=tempfile.TemporaryDirectory()
        cls.root=Path(cls.temp.name).resolve()
        cls.repo=cls.root/"repo";cls.repo.mkdir()
        git(cls.repo,"init","-q");git(cls.repo,"config","user.email","test@example.invalid");git(cls.repo,"config","user.name","Fixture")
        (cls.repo/"app").mkdir()
        (cls.repo/"app/main.py").write_text("from app.worker import work\ndef main(value):\n    return work(value)\nif __name__ == '__main__':\n    main(1)\n")
        (cls.repo/"app/worker.py").write_text("def work(value):\n    return value\n")
        (cls.repo/"app/other.py").write_text("def other(value):\n    return value * 2\n")
        git(cls.repo,"add",".");git(cls.repo,"commit","-qm","base")
        cls.base=git(cls.repo,"rev-parse","HEAD");cls.ar=cls.root/"runs"/"base"
        cls.a=snapshot(cls.repo,cls.ar,cls.base)
        (cls.repo/"app/worker.py").write_text("def helper(value):\n    return value + 1\ndef work(value):\n    return helper(value)\n")
        git(cls.repo,"add",".");git(cls.repo,"commit","-qm","head")
        cls.head=git(cls.repo,"rev-parse","HEAD");cls.br=cls.root/"runs"/"head"
        cls.b=snapshot(cls.repo,cls.br,cls.head)
        cls.result=build(cls.repo,cls.a,cls.b,base_summary_run=cls.ar,head_summary_run=cls.br,policy=POLICY)

    @classmethod
    def tearDownClass(cls):cls.temp.cleanup()

    def test_real_git_relationship_and_inventory_diff(self):
        r=self.result
        self.assertEqual(r["git"]["coverage"]["changed_files"],1)
        self.assertTrue(any(x["source"].endswith("::work") and x["target"].endswith("::helper") for x in r["git"]["relationship_diff"]["rows"]))
        self.assertTrue(any(x["identity"].endswith("::helper") for x in r["inventory"]["function"]["added"]))
        self.assertEqual(r["git"]["base_commit"],self.base)
        self.assertEqual(r["git"]["head_commit"],self.head)

    def test_two_sided_operations(self):
        r=self.result
        self.assertTrue(r["git"]["baseline_exposure"]["operation_candidates"])
        self.assertTrue(r["head_exposure"]["operation_candidates"])
        self.assertEqual(r["operations"][0]["status"],"scope_or_coverage_changed")
        self.assertTrue(r["operations"][0]["before"]["exposure"]["changed_file_functions"])

    def test_cache_key_invalidation_and_actual_native_hits(self):
        sp=self.result["summary_plan"]
        self.assertEqual(sp["head_keys_present_in_base_plan"],1)
        statuses={r["identity"]:r["status"] for r in sp["rows"]}
        self.assertEqual(statuses["app/main.py::main"],"cache_key_changed")
        self.assertEqual(statuses["app/worker.py::work"],"cache_key_changed")
        self.assertEqual(statuses["app/other.py::other"],"same_cache_key")
        self.assertIsNone(sp["actual_cache_hits"])
        with tempfile.TemporaryDirectory() as tmp:
            t=Path(tmp);cache=t/"cache"
            p,f=prepare(self.repo,self.ar/"codemap",POLICY)
            execute(p,f,cache,t/"cold",True,lambda fs,path:{x.function_id:dict(RECORD) for x in fs})
            q,g=prepare(self.repo,self.br/"codemap",POLICY)
            preview=execute(q,g,cache,t/"head")
            self.assertEqual(preview["coverage"]["initial_cache_hits"],1)
            self.assertEqual(preview["coverage"]["initial_cache_misses"],3)
            self.assertEqual(preview["cache_hits"],["app/other.py::other@1"])

    def test_component_rename_vs_split(self):
        b=copy.deepcopy(self.a)
        comp=next(n for n in b["graph"]["nodes"] if n["kind"]=="component")
        comp["label"]="Renamed"
        r=component_overlap(self.a,b)
        self.assertIn("label_or_role_changed",[x["status"] for x in r["groups"]])
        # Minimal valid membership fixture: one group -> two groups.
        def model(owners):
            ns=[{"id":id,"kind":"component","label":id} for id in sorted(set(owners.values()))]
            ns.extend({"id":p,"kind":"module","component_id":id,"source_refs":[{"file":p}]} for p,id in owners.items())
            return {"graph":{"nodes":ns,"component_links":[]}}
        a=model({"a.py":"old","b.py":"old"});b=model({"a.py":"new1","b.py":"new2"})
        self.assertEqual(component_overlap(a,b)["groups"][0]["status"],"split_candidate")
        self.assertEqual(component_overlap(b,a)["groups"][0]["status"],"merge_candidate")

    def test_ambiguity_not_reported_added_removed(self):
        b=copy.deepcopy(self.a)
        n=copy.deepcopy(next(n for n in b["graph"]["nodes"] if n["kind"]=="function"))
        n["id"]="duplicate";n["key"]=n["key"].rsplit("@",1)[0]+"@999"
        b["graph"]["nodes"].append(n)
        r=compare_inventory(self.a,b)["function"]
        self.assertIn(n["key"].rsplit("@",1)[0],r["ambiguous"])
        self.assertFalse(r["added"]);self.assertFalse(r["removed"])

    def test_determinism_and_no_provider(self):
        self.assertEqual(self.result,build(self.repo,self.a,self.b,base_summary_run=self.ar,head_summary_run=self.br,policy=POLICY))
        self.assertEqual(quality(self.result)["additional_llm_requests"],0)
        self.assertFalse(quality(self.result)["summary_reuse_applied"])
        self.assertIn("Before and after architecture",render(self.result))
        self.assertIn("Head key matches",render(self.result))

    def test_same_commit(self):
        r=build(self.repo,self.a,self.a)
        self.assertEqual(r["git"]["coverage"]["changed_files"],0)
        self.assertEqual(r["git"]["relationship_diff"]["rows"],[])
        self.assertTrue(all(g["status"]=="same_membership" for g in r["components"]["groups"]))

    def test_summary_snapshot_mismatch(self):
        with self.assertRaises(ValueError):build(self.repo,self.a,self.b,base_summary_run=self.br,head_summary_run=self.br,policy=POLICY)

    def test_wrong_commit(self):
        bad=copy.deepcopy(self.b);bad["snapshot"]["git_commit"]="deadbeef"
        with self.assertRaises(ValueError):build(self.repo,self.a,bad)

    def test_inert_html(self):
        r=copy.deepcopy(self.result);r["base_project"]="</script><script>alert(1)</script>"
        self.assertNotIn(r["base_project"],render(r))
        self.assertIn("connect-src 'none'",render(r))

    def test_native_cli_and_tamper(self):
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)/"out"
            args=["--repo",str(self.repo),"--explorer-dir",str(self.ar/"explorer"),
                  "--head-explorer-dir",str(self.br/"explorer"),"--output-dir",str(out)]
            self.assertEqual(main(["build",*args]),0)
            self.assertEqual(main(["verify",*args]),0)
            self.assertEqual(main(["build",*args]),1)
            (out/"architecture_comparison.html").write_text("tampered")
            self.assertEqual(main(["verify",*args]),1)

    def test_workspace_job(self):
        w=Workspace(self.root/"runs",self.root)
        for run in (self.ar,self.br):
            e=run/"explorer"
            files={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in e.iterdir()}
            rows=[{"stage":s,"quality":"passed","seconds":0,"files":files if s=="explorer" else {}} for s in
                  ["baseline","knowledge","resolution","journeys","dataflow","effects","infrastructure","semantic","explorer"]]
            write(run/"pipeline_manifest.json",{"schema":"2.15","config":{"output":str(run)},"completed":rows})
        j=w.start({"kind":"compare","run":"base","head_run":"head","repo":str(self.repo)})
        for _ in range(200):
            result=w.job(j["id"])
            if result["status"] in {"completed","failed"}:break
            time.sleep(.05)
        self.assertEqual(result["status"],"completed",result)
        self.assertIn(b"Architecture revision comparison",w.action_report("base",j["id"]))
        with self.assertRaises(ValueError):w.start({"kind":"compare","run":"base","head_run":"base","repo":str(self.repo)})

if __name__=="__main__":unittest.main()
