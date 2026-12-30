import copy
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

from test_unified_explorer import make_fixture
from src.ai.git_change_intelligence import build, quality, render, main, function_index, relationship_diff
from src.ai.unified_explorer import quality as explorer_quality


def git(p,*args):
    return subprocess.check_output(["git","-C",str(p),*args],stderr=subprocess.PIPE).decode().strip()


class GitChangeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp=tempfile.TemporaryDirectory()
        cls.repo=Path(cls.temp.name)/"repo";cls.repo.mkdir()
        git(cls.repo,"init","-q");git(cls.repo,"config","user.email","test@example.invalid");git(cls.repo,"config","user.name","Fixture")
        (cls.repo/"app").mkdir()
        (cls.repo/"app/main.py").write_text("from app.worker import work\ndef main(value):\n    return work(value)\n")
        (cls.repo/"app/worker.py").write_text("def work(value):\n    return value\ndef gone():\n    return 1\ndef same():\n    return 2\n")
        (cls.repo/"rename.py").write_text("def stable():\n    return 1\n")
        (cls.repo/"dupes.py").write_text("def f():\n    return 1\ndef f():\n    return 2\n")
        (cls.repo/"bad.py").write_text("def valid():\n    return 1\n")
        git(cls.repo,"add",".");git(cls.repo,"commit","-qm","base");cls.base=git(cls.repo,"rev-parse","HEAD")
        (cls.repo/"app/worker.py").write_text("import os\ndef work(value, extra=0):\n    return value + extra\ndef added():\n    return 3\ndef same():\n    return 2\n")
        (cls.repo/"rename.py").rename(cls.repo/"renamed.py")
        (cls.repo/"dupes.py").write_text("def f():\n    return 3\ndef f():\n    return 2\n")
        (cls.repo/"bad.py").write_text("def invalid(\n")
        (cls.repo/"requirements.txt").write_text("example==1\n")
        git(cls.repo,"add",".");git(cls.repo,"commit","-qm","head");cls.head=git(cls.repo,"rev-parse","HEAD")
        cls.m=make_fixture(True)[3]
        cls.m=copy.deepcopy(cls.m);cls.m["snapshot"]["git_commit"]=cls.base[:8]

    @classmethod
    def tearDownClass(cls):cls.temp.cleanup()

    def result(self,**kw):return build(self.repo,self.base,self.head,**kw)

    def test_definition_changes_and_config(self):
        r=self.result();f=next(x for x in r["files"] if x["new_path"]=="app/worker.py")
        rows={x["qualified"]:x for x in f["functions"]}
        self.assertEqual(rows["work"]["status"],"modified")
        self.assertTrue(rows["work"]["signature_changed"])
        self.assertEqual(rows["gone"]["status"],"removed")
        self.assertEqual(rows["added"]["status"],"added")
        self.assertTrue(f["context_changed"])
        self.assertEqual(r["coverage"]["configuration_files"],1)

    def test_rename_and_ambiguity(self):
        r=self.result()
        f=next(x for x in r["files"] if x["new_path"]=="renamed.py")
        self.assertTrue(f["status"].startswith("R"))
        self.assertEqual(f["functions"][0]["status"],"relocated")
        self.assertEqual(r["coverage"]["function_statuses"]["ambiguous_definition"],1)

    def test_parse_failure_not_removed(self):
        r=self.result();f=next(x for x in r["files"] if x["new_path"]=="bad.py")
        self.assertEqual(f["comparison"],"unavailable")
        self.assertFalse(f["functions"])
        self.assertEqual(quality(r)["status"],"passed_with_warnings")

    def test_bounds_and_empty(self):
        r=self.result(max_blob_bytes=1)
        self.assertEqual(r["coverage"]["unavailable_python_comparisons"],r["coverage"]["python_files"])
        r=build(self.repo,self.head,self.head)
        self.assertEqual(r["coverage"]["changed_files"],0);self.assertEqual(r["refresh_plan"]["status"],"same_commit")

    def test_decorators_comments_and_local_context(self):
        a,c=function_index("@decorator\ndef f(x):\n    return x # a\n","a.py")
        b,d=function_index("@decorator\ndef f(x):\n    return x # b\n","a.py")
        self.assertEqual(a["f"][0]["ast_digest"],b["f"][0]["ast_digest"])
        self.assertNotEqual(a["f"][0]["source_digest"],b["f"][0]["source_digest"])
        self.assertEqual(c,d)

    def test_baseline_and_no_cache_reuse(self):
        r=self.result(explorer=self.m)
        self.assertTrue(r["baseline_exposure"]["context_seed_count"])
        self.assertTrue(r["baseline_exposure"]["caller_keys"])
        self.assertFalse(r["refresh_plan"]["summary_reuse_applied"])
        self.assertEqual(r["refresh_plan"]["structural_refresh"],"full_snapshot_reconstruction_required")
        with self.assertRaises(ValueError):build(self.repo,self.head,self.base,self.m)

    def test_relationship_diff_and_head_identity(self):
        head=copy.deepcopy(self.m);head["snapshot"]["git_commit"]=self.head
        e=next(e for e in head["graph"]["edges"] if e["kind"]=="CALLS_STATIC")
        head["graph"]["edges"].remove(e)
        rd=relationship_diff(self.m,head)
        self.assertTrue(rd["rows"])
        r=self.result(explorer=self.m,head_explorer=head)
        self.assertEqual(r["relationship_diff"],rd)
        with self.assertRaises(ValueError):self.result(explorer=self.m,head_explorer=self.m)

    def test_ambiguous_pair_not_reported_removed(self):
        head=copy.deepcopy(self.m)
        edge=next(e for e in head["graph"]["edges"] if e["kind"]=="CALLS_STATIC")
        n=next(n for n in head["graph"]["nodes"] if n["id"]==edge["target"])
        dup=copy.deepcopy(n);dup["id"]="duplicate";dup["key"]=n["key"].rsplit("@",1)[0]+"@999"
        head["graph"]["nodes"].append(dup)
        rd=relationship_diff(self.m,head)
        self.assertFalse(rd["rows"])
        self.assertGreater(rd["old_skipped_ambiguous_edges"],0)
        self.assertGreater(rd["new_skipped_ambiguous_edges"],0)

    def test_worktree_ignored_and_deterministic(self):
        p=self.repo/"untracked.py";p.write_text("raise Exception('do not execute')")
        try:
            a=self.result();b=self.result()
            self.assertEqual(a,b)
            self.assertFalse(any(f["new_path"]=="untracked.py" for f in a["files"]))
            self.assertEqual(git(self.repo,"rev-parse","HEAD"),self.head)
        finally:p.unlink()

    def test_cli_verified_output_and_tamper(self):
        with tempfile.TemporaryDirectory() as t:
            out=Path(t)/"out"
            args=["--repo",str(self.repo),"--output-dir",str(out)]
            self.assertEqual(main(["build",*args,"--base",self.base,"--head",self.head]),0)
            self.assertEqual(main(["verify",*args]),0)
            self.assertEqual(main(["build",*args,"--base",self.base,"--head",self.head]),1)
            (out/"git_change.html").write_text("tampered")
            self.assertEqual(main(["verify",*args]),1)

    def test_cli_declines_inside_checkout(self):
        self.assertEqual(main(["build","--repo",str(self.repo),"--output-dir",str(self.repo/"report"),"--base",self.base,"--head",self.head]),1)
        self.assertFalse((self.repo/"report").exists())

    def test_no_invalid_revision(self):
        with self.assertRaises(ValueError):build(self.repo,"--help",self.head)

if __name__=="__main__":unittest.main()
