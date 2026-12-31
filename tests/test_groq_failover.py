import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import Mock, patch

from src.ai import groq_failover as pool
from src.ai.llm_client import create_llm
from src.ai import llm_runtime as rt
from src.ai.function_summarizer import load_previous_summaries


class Limit(Exception):
    status_code = 429

    def __init__(self, seconds):
        self.response = NS(headers={"retry-after": str(seconds)})


@patch.dict(os.environ, {"LLM_PROVIDER":"groq", "GROQ_API_KEY":"first",
                        "GROQ_FALLBACK_KEYS":" first, second, second, "}, clear=True)
class Failover(unittest.TestCase):
    def setUp(self):
        self.state = patch.dict(pool._until, {}, clear=True)
        self.state.start()
        self.addCleanup(self.state.stop)
        self.clients = {"first": Mock(), "second": Mock()}
        self.factory = patch("src.ai.llm_client.ChatOpenAI",
                             side_effect=lambda **kw: self.clients[kw["api_key"]])
        self.factory.start()
        self.addCleanup(self.factory.stop)
        self.clients["first"].invoke.side_effect = Limit(1684)
        self.clients["second"].invoke.return_value = NS(usage_metadata={})

    def test_shared_across_stages(self):
        with patch.object(pool.time,"monotonic",return_value=0) as clock:
            create_llm().invoke(["a"])
            create_llm().invoke(["b"])
            self.assertEqual(self.clients["first"].invoke.call_count, 1)
            clock.return_value = 1685
            self.clients["first"].invoke.side_effect = None
            create_llm().invoke(["c"])
            self.assertEqual(self.clients["first"].invoke.call_count, 2)

    def test_exhaustion(self):
        self.clients["second"].invoke.side_effect = Limit(814)
        for _ in range(2):
            with self.assertRaises(pool.PoolCoolingDown) as ctx:
                create_llm().invoke([])
            self.assertEqual(rt.retry_after_seconds(ctx.exception),814)
        for item in self.clients.values():
            item.invoke.assert_called_once()

    def test_auth_error(self):
        exc = Exception()
        exc.status_code = 401
        self.clients["first"].invoke.side_effect = exc
        with self.assertRaises(Exception) as ctx:
            create_llm().invoke([])
        self.assertIs(ctx.exception,exc)
        self.clients["second"].invoke.assert_not_called()

    def test_wait_race(self):
        def reserve():
            pool._until["first"] = pool.time.monotonic()+100
        create_llm().dispatch(lambda c: c.invoke([]), reserve)
        self.clients["first"].invoke.assert_not_called()
        self.clients["second"].invoke.assert_called_once()

    @patch("src.ai.llm_runtime.get_rate_limiter")
    @patch("src.ai.llm_runtime.tiktoken.get_encoding")
    def test_usage(self, tokenizer, limiter):
        tokenizer.return_value.encode.return_value = []
        limiter.return_value.limit = 8000
        rt.reset_usage_stats()
        self.addCleanup(rt.reset_usage_stats)
        rt.invoke_llm(create_llm(), ["prompt"], max_tokens=40)
        stats = rt.get_usage_stats()
        self.assertEqual([stats[k] for k in ("attempted_calls","failed_calls","successful_calls")],[2,1,1])
        self.assertEqual(limiter.return_value.reserve.call_count,2)
        self.clients["second"].invoke.assert_called_once_with(["prompt"],max_tokens=40)


class Reuse(unittest.TestCase):
    def test_reuse_valid_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            old = Path(tmp)
            new = old / "new"
            new.mkdir()
            source = {"files":[{"path":"a.py","sha256":"original","language":"python"}]}
            for d in [old,new]:
                (d/"code_model.json").write_text(json.dumps(source))
            record = dict.fromkeys(("purpose","inputs","outputs","notes"),"ok")
            (old/"function_llm_summaries.json").write_text(json.dumps(
                {"ok":record, "bad":"error", "outside":record}))
            self.assertEqual(load_previous_summaries(old,new,["ok","bad"]),{"ok":record})
            source["files"][0]["sha256"]="different"
            (new/"code_model.json").write_text(json.dumps(source))
            with self.assertRaises(ValueError):
                load_previous_summaries(old,new,["ok"])
