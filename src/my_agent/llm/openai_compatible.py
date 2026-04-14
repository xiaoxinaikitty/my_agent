from __future__ import annotations

import json
import socket
from urllib.parse import urlsplit, urlunsplit
from urllib import error, request

from my_agent.config import Settings
from my_agent.schemas import Message


class OpenAICompatibleClient:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def _candidate_endpoints(self) -> list[str]:
        base = self.settings.api_base.rstrip("/")
        if self.settings.wire_api == "responses":
            suffix = "/responses"
        else:
            suffix = "/chat/completions"

        candidates = [f"{base}{suffix}"]

        parsed = urlsplit(base)
        if not parsed.path.endswith("/v1"):
            v1_base = urlunsplit((parsed.scheme, parsed.netloc, f"{parsed.path}/v1", parsed.query, parsed.fragment))
            candidates.append(f"{v1_base.rstrip('/')}{suffix}")

        # Remove duplicates while preserving order.
        return list(dict.fromkeys(candidates))

    def _build_responses_content_blocks(self, message: Message) -> list[dict]:
        if message.role == "assistant":
            return [{"type": "output_text", "text": message.content}]

        content: list[dict] = []
        if message.content.strip():
            content.append({"type": "input_text", "text": message.content})

        for attachment in message.attachments:
            if attachment.get("kind") != "image":
                continue
            data_url = attachment.get("data_url")
            if not isinstance(data_url, str) or not data_url:
                continue
            content.append({"type": "input_image", "image_url": data_url})

        if not content:
            content.append({"type": "input_text", "text": message.content})
        return content

    def _extract_chat_content(self, data: dict) -> str:
        try:
            message = data["choices"][0]["message"]
        except (KeyError, IndexError, TypeError) as exc:
            raise RuntimeError(f"Unexpected LLM response payload: {json.dumps(data, ensure_ascii=False)}") from exc

        content = message.get("content")
        if isinstance(content, str):
            return content
        if isinstance(content, list):
            text_parts: list[str] = []
            for item in content:
                if isinstance(item, dict) and item.get("type") in {"text", "output_text"}:
                    text_value = item.get("text")
                    if isinstance(text_value, str):
                        text_parts.append(text_value)
            if text_parts:
                return "\n".join(text_parts)
        raise RuntimeError(f"Unexpected LLM message content: {json.dumps(message, ensure_ascii=False)}")

    def _extract_responses_content(self, data: dict) -> str:
        output_text = data.get("output_text")
        if isinstance(output_text, str) and output_text.strip():
            return output_text

        output = data.get("output")
        if isinstance(output, list):
            text_parts: list[str] = []
            for item in output:
                if not isinstance(item, dict):
                    continue
                content = item.get("content")
                if not isinstance(content, list):
                    continue
                for part in content:
                    if isinstance(part, dict) and part.get("type") in {"output_text", "text"}:
                        text_value = part.get("text")
                        if isinstance(text_value, str):
                            text_parts.append(text_value)
            if text_parts:
                return "\n".join(text_parts)

        raise RuntimeError(f"Unexpected Responses API payload: {json.dumps(data, ensure_ascii=False)}")

    def _extract_from_stream_event(self, event: dict) -> str:
        event_type = event.get("type")
        if event_type == "response.output_text.delta":
            delta = event.get("delta")
            return delta if isinstance(delta, str) else ""

        if event_type == "response.output_text.done":
            text = event.get("text")
            return text if isinstance(text, str) else ""

        if event_type == "response.content_part.added":
            part = event.get("part")
            if isinstance(part, dict) and part.get("type") in {"output_text", "text"}:
                text = part.get("text")
                return text if isinstance(text, str) else ""

        if event_type == "response.completed":
            response_payload = event.get("response")
            if isinstance(response_payload, dict):
                try:
                    return self._extract_responses_content(response_payload)
                except RuntimeError:
                    return ""

        return ""

    def _extract_sse_content(self, raw: str) -> str:
        chunks: list[str] = []
        event_lines: list[str] = []

        def flush_event() -> None:
            if not event_lines:
                return
            data_lines = [line[5:].lstrip() for line in event_lines if line.startswith("data:")]
            event_lines.clear()
            if not data_lines:
                return
            data_text = "\n".join(data_lines).strip()
            if not data_text or data_text == "[DONE]":
                return
            try:
                event = json.loads(data_text)
            except json.JSONDecodeError:
                return
            piece = self._extract_from_stream_event(event)
            if piece:
                chunks.append(piece)

        for line in raw.splitlines():
            if line.strip() == "":
                flush_event()
                continue
            if line.startswith(":"):
                continue
            event_lines.append(line)

        flush_event()
        return "".join(chunks).strip()

    def _build_payload(self, messages: list[Message]) -> dict:
        if self.settings.wire_api == "responses":
            instructions_parts = [message.content for message in messages if message.role == "system"]
            input_items = [
                {
                    "role": message.role,
                    "content": self._build_responses_content_blocks(message),
                }
                for message in messages
                if message.role != "system"
            ]

            payload: dict[str, object] = {
                "model": self.settings.model_name,
                "input": input_items,
                "text": {"format": {"type": "text"}},
            }
            if instructions_parts:
                payload["instructions"] = "\n\n".join(instructions_parts)
            if self.settings.reasoning_effort:
                payload["reasoning"] = {"effort": self.settings.reasoning_effort}
            if self.settings.verbosity:
                payload["text"] = {
                    "format": {"type": "text"},
                    "verbosity": self.settings.verbosity,
                }
            if self.settings.max_output_tokens is not None:
                payload["max_output_tokens"] = self.settings.max_output_tokens
            if self.settings.responses_use_stream:
                payload["stream"] = True
            return payload

        payload = {
            "model": self.settings.model_name,
            "messages": [message.to_payload() for message in messages],
            "temperature": self.settings.temperature,
        }
        if self.settings.reasoning_effort:
            payload["reasoning"] = {"effort": self.settings.reasoning_effort}
        if self.settings.max_output_tokens is not None:
            payload["max_tokens"] = self.settings.max_output_tokens
        return payload

    def _extract_content(self, data: dict) -> str:
        if self.settings.wire_api == "responses":
            return self._extract_responses_content(data)
        return self._extract_chat_content(data)

    def complete(self, messages: list[Message]) -> str:
        payload = self._build_payload(messages)
        body = json.dumps(payload).encode("utf-8")
        errors: list[str] = []

        for endpoint in self._candidate_endpoints():
            accept_header = "text/event-stream" if self.settings.wire_api == "responses" and self.settings.responses_use_stream else "application/json"
            req = request.Request(
                endpoint,
                data=body,
                headers={
                    "Content-Type": "application/json",
                    "Accept": accept_header,
                    "Authorization": f"Bearer {self.settings.api_key}",
                },
                method="POST",
            )

            try:
                with request.urlopen(req, timeout=self.settings.request_timeout_seconds) as response:
                    raw = response.read().decode("utf-8", errors="replace")
            except error.HTTPError as exc:
                detail = exc.read().decode("utf-8", errors="replace").strip()
                preview = detail[:400] or "<empty body>"
                errors.append(f"{endpoint} -> HTTP {exc.code}: {preview}")
                continue
            except error.URLError as exc:
                errors.append(f"{endpoint} -> URL error: {exc.reason}")
                continue
            except (TimeoutError, socket.timeout) as exc:
                errors.append(f"{endpoint} -> timeout: {exc}")
                continue

            if not raw.strip():
                errors.append(f"{endpoint} -> empty response body")
                continue

            if self.settings.wire_api == "responses" and self.settings.responses_use_stream:
                text = self._extract_sse_content(raw)
                if text:
                    return text

            try:
                data = json.loads(raw)
            except json.JSONDecodeError:
                preview = raw[:400].strip()
                errors.append(f"{endpoint} -> non-JSON response: {preview}")
                continue

            return self._extract_content(data)

        raise RuntimeError("LLM request failed for all candidate endpoints:\n" + "\n".join(errors))
