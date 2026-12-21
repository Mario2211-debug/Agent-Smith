"""Run with python -m unittest scripts.test_task_deadline."""

import asyncio
import shlex
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
from types import SimpleNamespace
from unittest.mock import patch

from mcp.server.fastmcp import FastMCP


def serve():
    server = FastMCP("deadline-test")

    @server.tool()
    async def delay(seconds: float) -> str:
        await asyncio.sleep(seconds)
        return "finished"

    @server.resource("test://slow")
    async def slow() -> str:
        return await delay(2)

    server.run()


class DeadlineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from src.mcp.client import MCPClient

        cls.client = MCPClient.stdio(shlex.join([sys.executable, __file__])).connect()
        cls.addClassCleanup(cls.client.close)

    def setUp(self):
        from src.sandbox.sandbox import Sandbox

        self.box = Sandbox(mcp=self.client)
        self.addCleanup(self.box.close)
        self.assertTrue(self.box.execute("pass").success)

    def test_only_sandbox_timer_pauses(self):
        for budget in (None, 2):
            result = self.box.execute("print(delay(0.35))", timeout=0.2,
                                      task_timeout=budget)
            self.assertEqual(result.output.strip(), "finished", result.error)

    def test_consecutive_calls_share_budget(self):
        result = self.box.execute("print(delay(0.4)); print(delay(2))",
                                  task_timeout=0.7)
        self.assertIn("finished", result.output)
        self.assertTrue(result.timed_out)
        self.assertLess(result.duration_seconds, 1.0)
        self.assertTrue(self.box.execute("pass").success)

    def test_worker_after_mcp(self):
        result = self.box.execute("delay(0.4)\nwhile True: pass",
                                  timeout=2, task_timeout=0.7)
        self.assertTrue(result.timed_out)
        self.assertLess(result.duration_seconds, 1.0)

    def test_resource_timeout(self):
        result = self.box.execute("read_resource('test://slow')", task_timeout=0.3)
        self.assertTrue(result.timed_out, result.error)
        self.assertLess(result.duration_seconds, 1)

    def test_agents_reserve_write_margin(self):
        import agent_mbpp
        import agent_swebench

        task = SimpleNamespace(task_id=1, instance_id="test", hints_text="",
                               problem_statement="", task_definition="",
                               function_definition="", test_list=[])
        response = SimpleNamespace(text="```python\ndelay(2)\n```",
                                   input_tokens=1, output_tokens=1)
        for agent in (agent_mbpp, agent_swebench):
            with self.subTest(agent=agent.__name__), TemporaryDirectory() as tmp:
                runner = agent.MBPPRunner(None, task, self.client, max_iterations=1)
                path = Path(tmp) / "solution.json"
                budget = 0.5 + agent.RESULT_WRITE_MARGIN_SECONDS
                start = perf_counter()
                with patch.object(agent, "START", start - agent.TASK_TIME_LIMIT_SECONDS + budget), \
                        patch.object(runner, "request_solution", return_value=response):
                    runner.save_solution(str(path), runner.agent_cycle())
                saved = agent.SolutionOutput.model_validate_json(path.read_text())
                self.assertFalse(saved.success)
                self.assertIn("time budget exhausted during tests", saved.error)
                self.assertLess(perf_counter() - start, min(1.2, budget))

    def test_sandbox_limit_still_applies(self):
        result = self.box.execute("while True: pass", timeout=0.2, task_timeout=2)
        self.assertTrue(result.timed_out)
        self.assertIn("execution exceeded", result.error)
        self.assertLess(result.duration_seconds, 1)


if __name__ == "__main__":
    serve()
