"""Runs both LangGraph graphs against a scripted fake API: no key, no cost."""
import json
import unittest
from unittest import mock

import anthropic
import httpx2

from ministry_budget import agents


def reply(stop_reason, *content):
    return {"id": "msg_test", "type": "message", "role": "assistant", "model": agents.MODEL,
            "content": list(content), "stop_reason": stop_reason, "stop_sequence": None,
            "usage": {"input_tokens": 1, "output_tokens": 1}}


def call(name, **args):
    return {"type": "tool_use", "id": f"toolu_{name}", "name": name, "input": args}


def text(value):
    return {"type": "text", "text": value}


class OrchestrationTest(unittest.TestCase):
    def test_orchestrator_delegates_to_sql_agent(self):
        script = [
            reply("tool_use", call("query_budget_database", request="Defence total")),
            reply("tool_use", call("run_sql", query="SELECT ROUND(SUM(total_cr)) FROM "
                                   "india_ministry_allocation WHERE ministry='Ministry of Defence'")),
            reply("end_turn", text("784678 crore")),
            reply("end_turn", text("Defence gets 784678 crore.")),
        ]
        sent = []

        def handler(request):
            sent.append(json.loads(request.content))
            return httpx2.Response(200, json=script[len(sent) - 1])

        with mock.patch.object(agents, "PROVIDER", "anthropic"), \
             mock.patch.object(agents, "MODEL", "claude-opus-5-6"):
            llm = agents.build_llm()
        llm.client = anthropic.Anthropic(
            api_key="test", base_url="http://test.invalid",
            http_client=anthropic.DefaultHttpxClient(transport=httpx2.MockTransport(handler)))
        answer, trace = agents.answer("Defence budget?", llm=llm)

        self.assertEqual(answer, "Defence gets 784678 crore.")
        self.assertEqual([s["step"] for s in trace], ["sql_agent", "sql"])
        sql_result = sent[2]["messages"][-1]["content"][0]["content"]
        self.assertIn("784678", json.dumps(sql_result))
        self.assertEqual(sent[0]["fallbacks"], "default")
        self.assertEqual(sent[0]["model"], "claude-opus-5-6")
        self.assertNotIn("tool_choice", sent[0])


if __name__ == "__main__":
    unittest.main()
