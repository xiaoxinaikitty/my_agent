from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from my_agent.config import Settings
from my_agent.llm.openai_compatible import OpenAICompatibleClient
from my_agent.schemas import Message


class OpenAICompatibleClientTests(unittest.TestCase):
    def build_settings(self, wire_api: str) -> Settings:
        return Settings(
            api_key="test-key",
            api_base="https://fastai.fast",
            model_name="gpt-5.4",
            wire_api=wire_api,
            responses_use_stream=True,
            reasoning_effort="high",
            verbosity="low",
            max_output_tokens=512,
            request_timeout_seconds=180,
            workspace_root=Path("D:/agent/my_agent").resolve(),
            max_steps=8,
            temperature=0.1,
        )

    def test_responses_payload_uses_input_blocks(self) -> None:
        client = OpenAICompatibleClient(self.build_settings("responses"))
        payload = client._build_payload(
            [
                Message(role="system", content="You are helpful."),
                Message(role="user", content="Analyze this project."),
            ]
        )

        self.assertEqual(payload["model"], "gpt-5.4")
        self.assertEqual(payload["reasoning"], {"effort": "high"})
        self.assertEqual(payload["instructions"], "You are helpful.")
        self.assertEqual(payload["text"], {"format": {"type": "text"}, "verbosity": "low"})
        self.assertEqual(payload["max_output_tokens"], 512)
        self.assertTrue(payload["stream"])
        self.assertIn("input", payload)
        self.assertEqual(
            payload["input"],
            [
                {
                    "role": "user",
                    "content": [{"type": "input_text", "text": "Analyze this project."}],
                }
            ],
        )

    def test_responses_payload_maps_assistant_history_to_output_text(self) -> None:
        client = OpenAICompatibleClient(self.build_settings("responses"))
        payload = client._build_payload(
            [
                Message(role="system", content="You are helpful."),
                Message(role="user", content="Analyze this project."),
                Message(role="assistant", content='{"type":"final","final_answer":"ok"}'),
                Message(role="user", content="Reply in JSON only."),
            ]
        )

        self.assertEqual(payload["input"][0]["content"][0]["type"], "input_text")
        self.assertEqual(payload["input"][1]["content"][0]["type"], "output_text")
        self.assertEqual(payload["input"][2]["content"][0]["type"], "input_text")

    def test_responses_payload_supports_user_image_attachment(self) -> None:
        client = OpenAICompatibleClient(self.build_settings("responses"))
        payload = client._build_payload(
            [
                Message(
                    role="user",
                    content="请分析这张界面截图。",
                    attachments=[
                        {
                            "kind": "image",
                            "name": "ui.png",
                            "data_url": "data:image/png;base64,AAA",
                        }
                    ],
                )
            ]
        )

        self.assertEqual(payload["input"][0]["content"][0]["type"], "input_text")
        self.assertEqual(payload["input"][0]["content"][1]["type"], "input_image")
        self.assertEqual(payload["input"][0]["content"][1]["image_url"], "data:image/png;base64,AAA")

    def test_responses_output_is_extracted(self) -> None:
        client = OpenAICompatibleClient(self.build_settings("responses"))
        text = client._extract_content(
            {
                "output": [
                    {
                        "type": "message",
                        "content": [
                            {"type": "output_text", "text": "Project structure looks clear."}
                        ],
                    }
                ]
            }
        )

        self.assertEqual(text, "Project structure looks clear.")

    def test_chat_payload_keeps_messages_shape(self) -> None:
        client = OpenAICompatibleClient(self.build_settings("chat_completions"))
        payload = client._build_payload([Message(role="user", content="Hello")])

        self.assertIn("messages", payload)
        self.assertEqual(payload["messages"][0], {"role": "user", "content": "Hello"})
        self.assertEqual(payload["reasoning"], {"effort": "high"})
        self.assertEqual(payload["max_tokens"], 512)

    def test_stream_sse_output_is_extracted(self) -> None:
        client = OpenAICompatibleClient(self.build_settings("responses"))
        raw = (
            "event: response.output_text.delta\n"
            "data: {\"type\":\"response.output_text.delta\",\"delta\":\"Hello\"}\n\n"
            "event: response.output_text.delta\n"
            "data: {\"type\":\"response.output_text.delta\",\"delta\":\" world\"}\n\n"
            "data: [DONE]\n\n"
        )

        self.assertEqual(client._extract_sse_content(raw), "Hello world")


if __name__ == "__main__":
    unittest.main()
