from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any, Literal


@dataclass(slots=True)
class Message:
    role: Literal["system", "user", "assistant"]
    content: str
    attachments: list[dict[str, Any]] = field(default_factory=list)

    def to_payload(self) -> dict[str, Any]:
        if not self.attachments:
            return {"role": self.role, "content": self.content}

        content: list[dict[str, Any]] = []
        if self.content.strip():
            content.append({"type": "text", "text": self.content})

        for attachment in self.attachments:
            if attachment.get("kind") != "image":
                continue
            data_url = attachment.get("data_url")
            if not isinstance(data_url, str) or not data_url:
                continue
            content.append({"type": "image_url", "image_url": {"url": data_url}})

        if not content:
            content.append({"type": "text", "text": self.content})
        return {"role": self.role, "content": content}


def extract_json_object(text: str) -> dict[str, Any]:
    decoder = json.JSONDecoder()
    for index, char in enumerate(text):
        if char != "{":
            continue
        try:
            payload, _ = decoder.raw_decode(text[index:])
        except json.JSONDecodeError:
            continue
        if isinstance(payload, dict):
            return payload
    raise ValueError("Model output did not contain a valid JSON object.")


@dataclass(slots=True)
class AgentAction:
    type: Literal["tool_call", "final"]
    tool_name: str | None = None
    arguments: dict[str, Any] = field(default_factory=dict)
    final_answer: str | None = None
    reason: str | None = None

    @classmethod
    def from_text(cls, text: str) -> "AgentAction":
        payload = extract_json_object(text)
        action_type = payload.get("type")
        if action_type not in {"tool_call", "final"}:
            raise ValueError("Action type must be 'tool_call' or 'final'.")

        if action_type == "tool_call":
            tool_name = payload.get("tool_name")
            if not tool_name or not isinstance(tool_name, str):
                raise ValueError("tool_call responses must include a string tool_name.")
            arguments = payload.get("arguments", {})
            if not isinstance(arguments, dict):
                raise ValueError("tool_call arguments must be an object.")
            return cls(
                type="tool_call",
                tool_name=tool_name,
                arguments=arguments,
                reason=payload.get("reason"),
            )

        final_answer = payload.get("final_answer")
        if not final_answer or not isinstance(final_answer, str):
            raise ValueError("final responses must include a string final_answer.")
        return cls(type="final", final_answer=final_answer, reason=payload.get("reason"))
