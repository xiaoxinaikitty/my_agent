from __future__ import annotations

import json
import time
from functools import partial
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from my_agent.agent import CodeAgent
from my_agent.config import Settings
from my_agent.web.storage import ConversationStore


STATIC_DIR = Path(__file__).resolve().parent / "static"
MAX_ATTACHMENT_CHARS = 12000
MAX_HISTORY_MESSAGES = 8
STREAM_CHUNK_SIZE = 120
STREAM_CHUNK_DELAY_SECONDS = 0.015


def truncate_text(text: str, max_chars: int) -> str:
    if len(text) <= max_chars:
        return text
    return text[:max_chars] + "\n...[truncated]"


def build_agent_task(
    task: str,
    history_messages: list[dict[str, Any]] | None = None,
    selected_files: list[dict[str, Any]] | None = None,
) -> str:
    sections = [f"Current user request:\n{task.strip()}"]

    if history_messages:
        transcript_lines = []
        for message in history_messages[-MAX_HISTORY_MESSAGES:]:
            role = str(message.get("role", "user")).upper()
            content = str(message.get("content", "")).strip()
            if not content:
                continue
            transcript_lines.append(f"{role}:\n{truncate_text(content, 1500)}")
        if transcript_lines:
            sections.insert(0, "Recent conversation:\n" + "\n\n".join(transcript_lines))

    if selected_files:
        file_sections = []
        image_labels = []
        for item in selected_files:
            if not isinstance(item, dict):
                continue
            if item.get("kind") == "image":
                image_labels.append(str(item.get("path") or item.get("name") or "uploaded-image"))
                continue
            label = str(item.get("path") or item.get("name") or "selected-file")
            content = str(item.get("content", ""))
            if not content.strip():
                continue
            file_sections.append(f"File: {label}\n```\n{truncate_text(content, MAX_ATTACHMENT_CHARS)}\n```")
        if image_labels:
            sections.append(
                "The user also attached reference images. Analyze their visual content and style precisely.\n"
                + "\n".join(f"- {label}" for label in image_labels[:6])
            )
        if file_sections:
            sections.append(
                "Selected files from the browser are included below. Prioritize these files when answering.\n"
                + "\n\n".join(file_sections)
            )

    return "\n\n".join(sections)


def split_selected_files(selected_files: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    text_files: list[dict[str, Any]] = []
    image_files: list[dict[str, Any]] = []
    for item in selected_files:
        if not isinstance(item, dict):
            continue
        if item.get("kind") == "image":
            image_files.append(item)
        else:
            text_files.append(item)
    return text_files, image_files


def iter_text_chunks(text: str, chunk_size: int = STREAM_CHUNK_SIZE) -> list[str]:
    if chunk_size <= 0:
        raise ValueError("chunk_size must be greater than zero.")
    if not text:
        return []
    return [text[index : index + chunk_size] for index in range(0, len(text), chunk_size)]


class AgentWebHandler(SimpleHTTPRequestHandler):
    server_version = "MyAgentHTTP/0.1"

    def __init__(self, *args: Any, settings_factory, conversation_store: ConversationStore, **kwargs: Any) -> None:
        self._settings_factory = settings_factory
        self._conversation_store = conversation_store
        super().__init__(*args, directory=str(STATIC_DIR), **kwargs)

    def _send_json(self, payload: dict[str, Any], status: int = 200) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _send_sse_headers(self) -> None:
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Connection", "keep-alive")
        self.end_headers()

    def _send_sse_event(self, payload: dict[str, Any]) -> None:
        body = f"data: {json.dumps(payload, ensure_ascii=False)}\n\n".encode("utf-8")
        self.wfile.write(body)
        self.wfile.flush()

    def send_error(self, code: int, message: str | None = None, explain: str | None = None) -> None:
        if urlparse(self.path).path.startswith("/api/"):
            text = message or HTTPStatus(code).phrase
            self._send_json({"ok": False, "error": text}, status=code)
            return
        super().send_error(code, message, explain)

    def _read_json_body(self) -> dict[str, Any]:
        content_length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(content_length).decode("utf-8", errors="replace")
        try:
            payload = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise ValueError("Invalid JSON body.") from exc
        if not isinstance(payload, dict):
            raise ValueError("JSON body must be an object.")
        return payload

    def _prepare_chat_request(self, payload: dict[str, Any]) -> dict[str, Any]:
        task = str(payload.get("task", "")).strip()
        workspace = str(payload.get("workspace", "")).strip()
        conversation_id = str(payload.get("conversation_id", "")).strip()
        selected_files = payload.get("selected_files", [])
        if selected_files is None:
            selected_files = []
        if not isinstance(selected_files, list):
            raise ValueError("selected_files must be a list.")
        if not task:
            raise ValueError("Task is required.")

        settings = self._settings_factory()
        if workspace:
            settings.workspace_root = Path(workspace).resolve()
        if not settings.workspace_root.exists() or not settings.workspace_root.is_dir():
            raise ValueError(f"Workspace is invalid: {settings.workspace_root}")

        conversation = self._conversation_store.get_conversation(conversation_id) if conversation_id else None
        if conversation is None:
            conversation = self._conversation_store.create_conversation(workspace=str(settings.workspace_root))
            conversation_id = conversation["id"]

        _, image_files = split_selected_files(selected_files)
        full_task = build_agent_task(
            task=task,
            history_messages=conversation.get("messages", []),
            selected_files=selected_files,
        )

        image_attachments = [
            {
                "kind": "image",
                "name": item.get("name"),
                "data_url": item.get("data_url"),
            }
            for item in image_files
            if isinstance(item.get("data_url"), str)
        ]
        return {
            "task": task,
            "settings": settings,
            "selected_files": selected_files,
            "conversation_id": conversation_id,
            "full_task": full_task,
            "image_attachments": image_attachments,
        }

    def do_GET(self) -> None:  # noqa: N802
        path = urlparse(self.path).path
        if path in {"/api/health", "/api/healthz"}:
            self._send_json({"ok": True})
            return
        if path.rstrip("/") == "/api/conversations":
            self._send_json({"ok": True, "conversations": self._conversation_store.list_conversations()})
            return
        if path.startswith("/api/conversations/"):
            conversation_id = path.rsplit("/", 1)[-1]
            conversation = self._conversation_store.get_conversation(conversation_id)
            if conversation is None:
                self._send_json({"ok": False, "error": "Conversation not found."}, status=HTTPStatus.NOT_FOUND)
                return
            self._send_json({"ok": True, "conversation": conversation})
            return
        super().do_GET()

    def do_POST(self) -> None:  # noqa: N802
        path = urlparse(self.path).path

        if path.rstrip("/") == "/api/conversations":
            try:
                payload = self._read_json_body()
            except ValueError as exc:
                self._send_json({"ok": False, "error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
                return
            conversation = self._conversation_store.create_conversation(
                title=str(payload.get("title", "")).strip() or None,
                workspace=str(payload.get("workspace", "")).strip() or None,
            )
            self._send_json({"ok": True, "conversation": conversation}, status=HTTPStatus.CREATED)
            return

        if path not in {"/api/chat", "/api/chat/stream"}:
            self._send_json({"ok": False, "error": "Not found."}, status=HTTPStatus.NOT_FOUND)
            return

        try:
            payload = self._read_json_body()
        except ValueError as exc:
            self._send_json({"ok": False, "error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
            return

        try:
            request_data = self._prepare_chat_request(payload)
        except ValueError as exc:
            self._send_json({"ok": False, "error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
            return

        task = request_data["task"]
        settings = request_data["settings"]
        selected_files = request_data["selected_files"]
        conversation_id = request_data["conversation_id"]
        full_task = request_data["full_task"]
        image_attachments = request_data["image_attachments"]

        if path == "/api/chat/stream":
            self._send_sse_headers()
            self._send_sse_event({"type": "status", "stage": "start", "message": "请求已接收，正在准备上下文。"})

            try:
                answer = CodeAgent(settings).run(
                    full_task,
                    user_attachments=image_attachments,
                    progress_callback=lambda stage, message: self._send_sse_event(
                        {"type": "status", "stage": stage, "message": message}
                    ),
                )
                updated_conversation = self._conversation_store.append_exchange(
                    conversation_id,
                    workspace=str(settings.workspace_root),
                    user_content=task,
                    assistant_content=answer,
                    attachments=selected_files,
                )
                self._send_sse_event({"type": "status", "stage": "answer", "message": "正在输出回答。"})
                for chunk in iter_text_chunks(answer):
                    self._send_sse_event({"type": "answer_delta", "delta": chunk})
                    time.sleep(STREAM_CHUNK_DELAY_SECONDS)
                self._send_sse_event(
                    {
                        "type": "done",
                        "answer": answer,
                        "workspace": str(settings.workspace_root),
                        "conversation": updated_conversation,
                    }
                )
            except Exception as exc:  # noqa: BLE001
                self._send_sse_event(
                    {
                        "type": "error",
                        "error": str(exc),
                        "workspace": str(settings.workspace_root),
                    }
                )
            return

        try:
            answer = CodeAgent(settings).run(
                full_task,
                user_attachments=image_attachments,
            )
        except Exception as exc:  # noqa: BLE001
            self._send_json(
                {"ok": False, "error": str(exc), "workspace": str(settings.workspace_root)},
                status=HTTPStatus.INTERNAL_SERVER_ERROR,
            )
            return

        updated_conversation = self._conversation_store.append_exchange(
            conversation_id,
            workspace=str(settings.workspace_root),
            user_content=task,
            assistant_content=answer,
            attachments=selected_files,
        )
        self._send_json(
            {
                "ok": True,
                "answer": answer,
                "workspace": str(settings.workspace_root),
                "conversation": updated_conversation,
            }
        )


def serve_web_ui(host: str, port: int, settings_factory) -> None:
    store = ConversationStore()
    handler = partial(AgentWebHandler, settings_factory=settings_factory, conversation_store=store)
    server = ThreadingHTTPServer((host, port), handler)
    print(f"Serving UI at http://{host}:{port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
