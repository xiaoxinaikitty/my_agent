from __future__ import annotations

import json
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def serialize_attachments(attachments: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    serialized: list[dict[str, Any]] = []
    for item in attachments or []:
        if not isinstance(item, dict):
            continue

        path = str(item.get("path") or item.get("name") or "未命名文件")
        kind = "image" if item.get("kind") == "image" else "text"
        entry: dict[str, Any] = {
            "kind": kind,
            "path": path,
            "name": str(item.get("name") or path),
        }

        if kind == "image":
            data_url = item.get("data_url")
            mime_type = item.get("mime_type")
            if isinstance(data_url, str) and data_url:
                entry["data_url"] = data_url
            if isinstance(mime_type, str) and mime_type:
                entry["mime_type"] = mime_type

        serialized.append(entry)
    return serialized


class ConversationStore:
    def __init__(self, storage_path: Path | None = None) -> None:
        default_path = Path(__file__).resolve().parents[3] / ".my_agent" / "conversations.json"
        self.storage_path = (storage_path or default_path).resolve()
        self.storage_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()

    def _load(self) -> dict[str, Any]:
        if not self.storage_path.exists():
            return {"conversations": []}
        raw = self.storage_path.read_text(encoding="utf-8").strip()
        if not raw:
            return {"conversations": []}
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            return {"conversations": []}
        if not isinstance(data, dict):
            return {"conversations": []}
        conversations = data.get("conversations")
        if not isinstance(conversations, list):
            return {"conversations": []}
        return {"conversations": conversations}

    def _save(self, data: dict[str, Any]) -> None:
        self.storage_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    def list_conversations(self) -> list[dict[str, Any]]:
        with self._lock:
            data = self._load()
            conversations = sorted(
                data["conversations"],
                key=lambda item: item.get("updated_at", ""),
                reverse=True,
            )
            return [
                {
                    "id": item["id"],
                    "title": item.get("title", "新对话"),
                    "workspace": item.get("workspace", ""),
                    "created_at": item.get("created_at"),
                    "updated_at": item.get("updated_at"),
                    "message_count": len(item.get("messages", [])),
                    "last_preview": item.get("last_preview", ""),
                }
                for item in conversations
            ]

    def create_conversation(self, title: str | None = None, workspace: str | None = None) -> dict[str, Any]:
        now = utc_now_iso()
        conversation = {
            "id": uuid.uuid4().hex,
            "title": title or "新对话",
            "workspace": workspace or "",
            "created_at": now,
            "updated_at": now,
            "last_preview": "",
            "messages": [],
        }
        with self._lock:
            data = self._load()
            data["conversations"].append(conversation)
            self._save(data)
        return conversation

    def get_conversation(self, conversation_id: str) -> dict[str, Any] | None:
        with self._lock:
            data = self._load()
            for conversation in data["conversations"]:
                if conversation.get("id") == conversation_id:
                    return conversation
        return None

    def append_exchange(
        self,
        conversation_id: str,
        *,
        workspace: str,
        user_content: str,
        assistant_content: str,
        attachments: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        now = utc_now_iso()
        message_attachments = serialize_attachments(attachments)

        with self._lock:
            data = self._load()
            for conversation in data["conversations"]:
                if conversation.get("id") != conversation_id:
                    continue

                conversation["workspace"] = workspace
                if not conversation.get("messages"):
                    title = user_content.strip().replace("\n", " ")
                    conversation["title"] = title[:28] + ("..." if len(title) > 28 else "")

                user_message = {
                    "role": "user",
                    "content": user_content,
                    "created_at": now,
                    "attachments": message_attachments,
                }
                assistant_message = {
                    "role": "assistant",
                    "content": assistant_content,
                    "created_at": now,
                    "attachments": [],
                }
                conversation.setdefault("messages", []).extend([user_message, assistant_message])
                conversation["updated_at"] = now
                conversation["last_preview"] = assistant_content[:90]
                self._save(data)
                return conversation

        raise KeyError(f"Conversation not found: {conversation_id}")
