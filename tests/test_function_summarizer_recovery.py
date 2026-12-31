import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from src.ai import function_summarizer as fs

GOOD = {"purpose": "Process data", "inputs": "Value", "outputs": "Result", "notes": "Uses local code"}


def function(i, source="return value"):
    return SimpleNamespace(function_id=f"app.py::f{i}@{i+1}", name=f"f{i}", file_path="app.py",
                           class_name=None, signature=f"def f{i}(value)", docstring=None,
                           source_code=source)


def respond(records, finish="stop"):
    return SimpleNamespace(content=json.dumps(records), response_metadata={"finish_reason":finish})


class ParserTests(unittest.TestCase):
    def test_fenced_json(self):
        data, complete = fs._parse_records("```json\n"+json.dumps({"F1":GOOD})+"\n```", {"F1"})
        self.assertTrue(complete)
        self.assertEqual(data, {"F1":GOOD})

    def test_valid_prefix_only(self):
        text='{"F1":'+json.dumps(GOOD)+',"F2":{"purpose":"unfinished'
        data, complete=fs._parse_records(text, {"F1","F2"})
        self.assertFalse(complete)
        self.assertEqual(data, {"F1":GOOD})

    def test_duplicate_top_level_key_rejected(self):
        text='{"F1":'+json.dumps(GOOD)+',"F1":'+json.dumps(GOOD)+'}'
        data, complete=fs._parse_records(text, {"F1"})
        self.assertEqual(data,{})
        self.assertFalse(complete)

    def test_missing_invalid_unknown_ids(self):
        data, complete=fs._parse_records(json.dumps({"F1":GOOD, "F2":{"purpose":"x"}, "F3":GOOD}), {"F1","F2"})
        self.assertEqual(data, {"F1":GOOD})
        self.assertFalse(complete)

    def test_bad_field_type_rejected(self):
        value=dict(GOOD, inputs=["not a string"])
        self.assertEqual(fs._parse_records(json.dumps({"F1":value}),{"F1"})[0],{})

    def test_trailing_comma_not_complete(self):
        text='{"F1":'+json.dumps(GOOD)+',}'
        self.assertFalse(fs._parse_records(text,{"F1"})[1])


class SummaryTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path=Path(self.temp.name)/"function_llm_summaries.json"
        self.calls=[]
        env={"LLM_PROVIDER":"groq","LLM_MAX_INPUT_TOKENS":"4500","LLM_MAX_OUTPUT_TOKENS":"2500",
             "LLM_TPM_LIMIT":"8000","LLM_SUMMARY_WORKERS":"1"}
        self.addCleanup(patch.stopall)
        patch.dict(os.environ,env,clear=True).start()
        patch.object(fs,"create_llm",return_value=object()).start()
        patch.object(fs.tiktoken,"get_encoding",return_value=SimpleNamespace(encode=lambda text,**_:list(text))).start()
        patch.object(fs,"get_rate_limiter",return_value=SimpleNamespace(limit=8000)).start()
        patch.object(fs,"estimate_prompt_tokens",side_effect=lambda system,user:512+(len(system)+len(user))//4).start()
        patch.object(fs,"random").start().uniform.return_value=0
        patch.object(fs,"is_non_retryable_error",side_effect=lambda e:isinstance(e,PermissionError)).start()
        patch.object(fs,"retry_after_seconds",return_value=0).start()

    def summarizer(self, **kwargs):
        return fs.FunctionSummarizer(batch_size=100,base_delay=0,**kwargs)

    def names(self, messages, kwargs):
        import re
        names=re.findall(r"(?m)^Name: (f\d+)$",messages[-1].content)
        count=len(names)
        self.calls.append((names,kwargs["max_tokens"]))
        self.assertGreater(count,0)
        self.assertLessEqual(kwargs["max_tokens"],2500)
        self.assertLessEqual(fs.estimate_prompt_tokens(messages[0].content,messages[1].content)+kwargs["max_tokens"],8000)
        return names

    def run_summary(self, funcs, fake, **kw):
        with patch.object(fs,"invoke_llm",side_effect=fake):
            return self.summarizer(**kw).summarize(SimpleNamespace(all_functions=funcs), self.path)

    def diagnostics(self):
        return json.loads(self.path.with_name("function_summary_diagnostics.json").read_text())

    def test_resume_only_submits_missing_functions(self):
        old = self.path.parent / "previous" / "codemap"
        old.mkdir(parents=True)
        for folder in (old, self.path.parent):
            (folder / "code_model.json").write_text(json.dumps({
                "files": [{"language": "python", "path": "app.py", "sha256": "same"}]}))
        f0, f1 = function(0), function(1)
        previous = old / self.path.name
        original = json.dumps({f0.function_id: GOOD, f1.function_id: "ERROR"})
        previous.write_text(original)
        def fake(llm, messages, **kwargs):
            self.assertEqual(self.names(messages, kwargs), ["f1"])
            return respond({"F1": GOOD})
        with patch.dict(os.environ, CODEMAP_REUSE_RUN=str(old.parent)):
            result = self.run_summary([f0, f1], fake)
        self.assertEqual(result, {f0.function_id: GOOD, f1.function_id: GOOD})
        self.assertEqual(previous.read_text(), original)
        self.assertEqual(self.diagnostics()["reused_summaries"], 1)

    def test_output_input_and_tpm_limits(self):
        s=self.summarizer()
        batches, oversized=s.plan_batches([s._build_context(function(i)) for i in range(100)])
        self.assertEqual(oversized,[])
        self.assertEqual(sum(map(len,batches)),100)
        self.assertEqual(max(map(len,batches)),8)
        self.assertLess(s._output_cap(1),s._output_cap(8))
        for b in batches:
            self.assertLessEqual(s._input_size(b),4500)
            self.assertLessEqual(s._input_size(b)+s._output_cap(len(b)),8000)

    def test_split_on_incomplete_without_repeating_group(self):
        def fake(llm,messages,**kw):
            names=self.names(messages,kw)
            if len(names)>2:
                return SimpleNamespace(content='{"F1":{"purpose":"cut',response_metadata={"finish_reason":"length"})
            return respond({f"F{i}":GOOD for i in range(1,len(names)+1)})
        out=self.run_summary([function(i) for i in range(4)],fake)
        self.assertEqual([len(c[0]) for c in self.calls],[4,2,2])
        self.assertEqual(sum(fs._valid_summary(v) for v in out.values()),4)
        self.assertEqual(self.diagnostics()["recovery_requests"],2)
        self.assertEqual(self.diagnostics()["length_finish_responses"],1)

    def test_partial_prefix_not_resubmitted(self):
        def fake(llm,messages,**kw):
            names=self.names(messages,kw)
            if len(self.calls)==1:
                return SimpleNamespace(content='{"F1":'+json.dumps(GOOD)+',"F2":{"purpose":"cut',
                                       response_metadata={"finish_reason":"length"})
            return respond({f"F{i}":GOOD for i in range(1,len(names)+1)})
        out=self.run_summary([function(i) for i in range(3)],fake)
        self.assertEqual([c[0] for c in self.calls],[["f0","f1","f2"],["f1"],["f2"]])
        self.assertEqual(len(out),3)
        self.assertEqual(self.diagnostics()["prefix_records_recovered"],1)

    def test_complete_partial_object_retries_missing_only(self):
        def fake(llm,messages,**kw):
            names=self.names(messages,kw)
            if len(self.calls)==1:
                return respond({"F1":GOOD,"F2":{"purpose":"missing fields"}})
            return respond({"F1":GOOD})
        out=self.run_summary([function(i) for i in range(2)],fake)
        self.assertEqual([c[0] for c in self.calls],[["f0","f1"],["f1"]])
        self.assertEqual(self.diagnostics()["valid_summaries"],2)

    def test_recovery_budget_zero(self):
        os.environ["LLM_SUMMARY_MAX_RECOVERY_CALLS"]="0"
        def fake(llm,messages,**kw):
            self.names(messages,kw)
            return respond({})
        out=self.run_summary([function(i) for i in range(16)],fake)
        self.assertEqual(len(self.calls),2)  # both initial batches still run
        self.assertEqual(self.diagnostics()["recovery_requests"],0)
        self.assertEqual(self.diagnostics()["missing_or_invalid"],16)

    def test_singleton_retry_bounded(self):
        os.environ["LLM_SUMMARY_MAX_RECOVERY_CALLS"]="20"
        def fake(llm,messages,**kw):
            self.names(messages,kw)
            return respond({})
        out=self.run_summary([function(0)],fake)
        self.assertEqual(len(self.calls),3)
        self.assertIsInstance(next(iter(out.values())),str)

    def test_nonretryable_error_retains_saved_prefix(self):
        def fake(llm,messages,**kw):
            self.names(messages,kw)
            if len(self.calls)==1:
                return respond({"F1":GOOD})
            raise PermissionError("secret response")
        with self.assertRaises(PermissionError):
            self.run_summary([function(i) for i in range(2)],fake)
        saved=json.loads(self.path.read_text())
        self.assertEqual(saved,{"app.py::f0@1":GOOD})
        self.assertEqual(self.diagnostics()["valid_summaries"],1)
        self.assertNotIn("secret response",self.path.with_name("function_summary_diagnostics.json").read_text())

    def test_provider_retry(self):
        def fake(llm,messages,**kw):
            self.names(messages,kw)
            if len(self.calls)==1:
                raise TimeoutError("timeout")
            return respond({"F1":GOOD})
        self.run_summary([function(0)],fake)
        self.assertEqual(self.diagnostics()["provider_exceptions"],1)
        self.assertEqual(self.diagnostics()["valid_summaries"],1)

    def test_parallel_checkpoints_complete(self):
        os.environ["LLM_SUMMARY_WORKERS"]="2"
        def fake(llm,messages,**kw):
            names=self.names(messages,kw)
            return respond({f"F{i}":GOOD for i in range(1,len(names)+1)})
        result=self.run_summary([function(i) for i in range(30)],fake)
        self.assertEqual(result,json.loads(self.path.read_text()))
        self.assertEqual(self.diagnostics()["valid_summaries"],30)
        self.assertEqual(self.diagnostics()["recovery_requests"],0)

    def test_oversized_no_request(self):
        def fake(*a,**kw):
            self.fail("oversized must not make request")
        out=self.run_summary([function(0,"x"*40000)],fake)
        self.assertEqual(self.diagnostics()["oversized_functions"],1)
        self.assertEqual(self.diagnostics()["request_attempts"],0)
        self.assertEqual(len(out),1)
