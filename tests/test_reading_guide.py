from unittest import TestCase
from unittest.mock import patch
from src.ai.reading_guide import explain, index_source
from src.ai.replay_gallery import explanation

class ReadingTests(TestCase):
    def setUp(self):
        fs = [dict(id=f, qualified_name=f,source=dict(file="m.py",start_line=1)) for f in "abcd"]
        calls = [dict(caller_id=a,callee_id=b,status="resolved_static_candidate", source=dict(start_line=i))
                 for i,(a,b) in enumerate(["ab","bc","ca","ab"],1)]
        self.rows=index_source(dict(functions=fs,call_sites=calls),"a")
        self.plan=dict(project_name="test", focal_function_id="a",views=[])

    def test_paths(self):
        self.assertEqual(self.rows["a"]["calls"]["b"],[1,4])
        self.assertEqual(self.rows["b"]["callers"]["a"],[1,4])
        self.assertEqual(self.rows["c"]["parent"],"b")
        self.assertIsNone(self.rows["a"]["parent"])
        self.assertNotIn("parent",self.rows["d"])

    @patch("src.ai.reading_guide.ask")
    def test_offline(self,ask):
        explain(self.plan,self.rows,False)
        ask.assert_not_called()

    @patch("src.ai.reading_guide.ask")
    def test_bad_id(self,ask):
        ask.return_value={"overview":dict(what="A",why="B",effect="C",refs=["ghost"])}
        self.assertFalse(explain(self.plan,self.rows,True)["accepted"])

    @patch("src.ai.reading_guide.ask")
    def test_html(self,ask):
        ask.return_value={"overview":dict(what="<script>",why="B",effect="C",refs=["F0"])}
        extra=explain(self.plan,self.rows,True)
        self.assertEqual(extra["accepted"]["overview"]["anchors"],["a"])
        self.assertIn("&lt;script&gt;",explanation(extra,"overview"))

    @patch("src.ai.reading_guide.ask",side_effect=ValueError("sensitive"))
    def test_diagnostic(self,ask):
        extra=explain(self.plan,self.rows,True)
        self.assertNotIn("sensitive",str(extra))
        self.assertEqual(extra["issues"][0]["error"],"ValueError")
