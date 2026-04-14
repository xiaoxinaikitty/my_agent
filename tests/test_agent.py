from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from my_agent.agent import CodeAgent
from my_agent.config import Settings
from my_agent.schemas import Message
from my_agent.tools import build_default_registry


class FakeClient:
    def __init__(self, outputs: list[str]) -> None:
        self.outputs = outputs[:]
        self.calls: list[list[Message]] = []

    def complete(self, messages: list[Message]) -> str:
        self.calls.append(messages[:])
        if not self.outputs:
            raise RuntimeError("No more fake outputs configured.")
        return self.outputs.pop(0)


class CodeAgentTests(unittest.TestCase):
    def build_settings(self) -> Settings:
        return Settings(
            api_key="test-key",
            api_base="https://example.com/v1",
            model_name="gpt-5.4",
            wire_api="responses",
            responses_use_stream=True,
            reasoning_effort="high",
            verbosity="low",
            max_output_tokens=512,
            request_timeout_seconds=180,
            workspace_root=Path("D:/agent/my_agent").resolve(),
            max_steps=8,
            temperature=0.1,
        )

    def test_agent_retries_after_invalid_format(self) -> None:
        agent = CodeAgent(self.build_settings(), registry=build_default_registry(Path("D:/agent/my_agent").resolve()))
        fake_client = FakeClient(
            [
                "可以，我先查看一下项目。",
                json.dumps({"type": "final", "final_answer": "我可以查看这个项目代码。", "reason": "done"}, ensure_ascii=False),
            ]
        )
        agent.client = fake_client

        result = agent.run("你可以进入这个项目查看代码吗")

        self.assertEqual(result, "我可以查看这个项目代码。")
        self.assertEqual(len(fake_client.calls), 2)
        last_messages = fake_client.calls[-1]
        self.assertTrue(any("did not follow the required format" in message.content for message in last_messages if message.role == "user"))

    def test_agent_reports_progress_during_tool_and_final_steps(self) -> None:
        class FakeRegistry:
            def describe(self) -> list[dict[str, str]]:
                return [{"name": "read_file", "description": "read", "parameters": {}}]

            def run(self, name: str, arguments: dict[str, str]) -> str:
                self.last_call = (name, arguments)
                return "file content"

        registry = FakeRegistry()
        agent = CodeAgent(self.build_settings(), registry=registry)  # type: ignore[arg-type]
        fake_client = FakeClient(
            [
                json.dumps(
                    {"type": "tool_call", "tool_name": "read_file", "arguments": {"path": "README.md"}, "reason": "inspect"},
                    ensure_ascii=False,
                ),
                json.dumps({"type": "final", "final_answer": "done", "reason": "complete"}, ensure_ascii=False),
            ]
        )
        agent.client = fake_client

        progress_events: list[tuple[str, str]] = []
        result = agent.run("分析项目", progress_callback=lambda stage, message: progress_events.append((stage, message)))

        self.assertEqual(result, "done")
        self.assertIn(("start", "Agent 已接收请求，正在分析任务。"), progress_events)
        self.assertTrue(any(stage == "tool_start" and "read_file" in message for stage, message in progress_events))
        self.assertTrue(any(stage == "tool_done" and "read_file" in message for stage, message in progress_events))
        self.assertTrue(any(stage == "final" for stage, _ in progress_events))


if __name__ == "__main__":
    unittest.main()
