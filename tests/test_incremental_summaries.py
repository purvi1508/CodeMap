import copy
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from types import SimpleNamespace

from src.ai.architecture_views import SourceIndex
from src.ai.incremental_summaries import prepare,execute,verify,entry_path,cached,atomic,sha,digest

POLICY={"provider":"fake","model":"fixture","scope":"private"}
RECORD={"purpose":"Process value","inputs":"Value","outputs":"Value","notes":"Static summary"}

def git(repo,*args):
    return subprocess.check_output(["git","-C",str(repo),*args],stderr=subprocess.PIPE).decode().strip()

class IncrementalTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.root=Path(self.temp.name)
        self.repo=self.root/"target";self.repo.mkdir()
        self.cache=self.root/"cache"
        git(self.repo,"init","-q");git(self.repo,"config","user.email","fixture@example.invalid");git(self.repo,"config","user.name","Fixture")
        (self.repo/"main.py").write_text("from worker import work\ndef main(x):\n    return work(x)\n")
        (self.repo/"worker.py").write_text("def work(x):\n    return x\n")
        (self.repo/"other.py").write_text("def other(x):\n    return x*2\n")
        self.base=self.save_run("base")

    def tearDown(self):self.temp.cleanup()

    def save_run(self,name):
        git(self.repo,"add",".");git(self.repo,"commit","-qm",name)
        rev=git(self.repo,"rev-parse","HEAD")
        items=[SimpleNamespace(relative_path=Path(p.name),content=p.read_text()) for p in sorted(self.repo.glob("*.py"))]
        index=SourceIndex(SimpleNamespace(get_python_files=lambda:items))
        files=[{"path":str(i.relative_path),"sha256":sha(i.content)} for i in items]
        ev={"snapshot":{"git_commit":rev,"ingested_file_digest":sha("".join(f["path"]+"\0"+f["sha256"]+"\n" for f in files))},
            "files":files,"modules":[{"id":m.name,"file":m.path} for m in index.modules.values()],
            "functions":[{"id":f.id,"source":{"file":f.path,"start_line":f.start,"end_line":f.end}} for f in index.functions.values()]}
        d=self.root/name
        atomic(d/"architecture_evidence.json",ev)
        atomic(d/"function_selection.json",{"selected_count":len(index.functions),"selected_ids":list(index.functions)})
        return d

    def prep(self,loc=None,pol=None):return prepare(self.repo,loc or self.base,pol or POLICY)

    def fake(self,functions,path):
        return {f.function_id:dict(RECORD) for f in functions}

    def test_preview_and_warm_cache(self):
        p,f=self.prep()
        r=execute(p,f,self.cache,self.root/"preview")
        self.assertEqual(r["coverage"]["initial_cache_misses"],3)
        self.assertFalse(self.cache.exists())
        r=execute(p,f,self.cache,self.root/"live",True,self.fake)
        self.assertEqual(r["coverage"]["available"],3)
        r=execute(p,f,self.cache,self.root/"warm",True,lambda *_:self.fail("unexpected request"))
        self.assertEqual(r["coverage"]["initial_cache_hits"],3)
        self.assertEqual(verify(p,r,{k:RECORD for k in p["keys"]})["status"],"passed")

    def test_dependency_invalidation(self):
        p,f=self.prep()
        execute(p,f,self.cache,self.root/"live",True,self.fake)
        (self.repo/"worker.py").write_text("def work(x):\n    return x+1\n")
        new=self.save_run("new")
        q,g=self.prep(new)
        r=execute(q,g,self.cache,self.root/"next")
        self.assertEqual(r["cache_hits"],["other.py::other@1"])
        self.assertEqual(set(r["cache_misses"]),{"main.py::main@2","worker.py::work@1"})

    def test_config_invalidates(self):
        p,_=self.prep()
        (self.repo/"requirements.txt").write_text("fixture==1\n")
        q,_=self.prep(self.save_run("config"))
        self.assertTrue(all(p["keys"][k]!=q["keys"][k] for k in p["keys"]))

    def test_new_unindexed_file_invalidates(self):
        p,_=self.prep()
        (self.repo/"new.py").write_text("value=1\n")
        q,_=self.prep(self.save_run("added"))
        self.assertTrue(all(p["keys"][k]!=q["keys"][k] for k in p["keys"]))

    def test_policy_isolation(self):
        p,_=self.prep();q,_=self.prep(pol={**POLICY,"model":"different"})
        self.assertTrue(all(p["keys"][k]!=q["keys"][k] for k in p["keys"]))

    def test_dirty_worktree_ignored(self):
        p,_=self.prep()
        (self.repo/"main.py").write_text("raise Exception('never execute')\n")
        q,_=self.prep()
        self.assertEqual(p,q)

    def test_tampered_inventory(self):
        path=self.base/"architecture_evidence.json";ev=json.loads(path.read_text())
        ev["files"][0]["sha256"]="0"*64
        ev["snapshot"]["ingested_file_digest"]=sha("".join(f["path"]+"\0"+f["sha256"]+"\n" for f in ev["files"]))
        atomic(path,ev)
        with self.assertRaisesRegex(ValueError,"source digest mismatch"):self.prep()

    def test_unknown_selection(self):
        path=self.base/"function_selection.json"
        atomic(path,{"selected_count":1,"selected_ids":["unknown"]})
        with self.assertRaises(ValueError):self.prep()

    def test_tampered_cache_entry_is_miss(self):
        p,f=self.prep();execute(p,f,self.cache,self.root/"live",True,self.fake)
        key=next(iter(p["keys"].values()))
        path=entry_path(self.cache,key)
        obj=json.loads(path.read_text());obj["summary"]["purpose"]="Changed";atomic(path,obj)
        self.assertIsNone(cached(self.cache,key))
        r=execute(p,f,self.cache,self.root/"cold")
        self.assertEqual(len(r["cache_misses"]),1)

    def test_partial_checkpoint(self):
        p,f=self.prep()
        def interrupted(functions,path):
            atomic(path,{functions[0].function_id:RECORD})
            raise RuntimeError("provider")
        r=execute(p,f,self.cache,self.root/"partial",True,interrupted)
        self.assertEqual(r["stage_error"],"RuntimeError")
        self.assertEqual(r["coverage"]["available"],1)
        r=execute(p,f,self.cache,self.root/"retry",True,self.fake)
        self.assertEqual(r["coverage"]["initial_cache_hits"],1)
        self.assertEqual(r["coverage"]["available"],3)

    def test_invalid_record_never_cached(self):
        p,f=self.prep()
        r=execute(p,f,self.cache,self.root/"bad",True,lambda funcs,path:{x.function_id:{"purpose":"only"} for x in funcs})
        self.assertEqual(r["coverage"]["available"],0)
        self.assertFalse(self.cache.exists())

    def test_verify_rejects_tampering(self):
        p,f=self.prep()
        r=execute(p,f,self.cache,self.root/"live",True,self.fake)
        records={k:RECORD for k in p["keys"]}
        self.assertEqual(verify(p,r,records)["status"],"passed")
        bad=copy.deepcopy(r);bad["coverage"]["initial_cache_hits"]=100
        with self.assertRaises(ValueError):verify(p,bad,records)
        with self.assertRaises(ValueError):verify(p,r,{})

if __name__=="__main__":unittest.main()
