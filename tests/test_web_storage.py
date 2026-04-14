from __future__ import annotations

import shutil
import sys
import unittest
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from my_agent.web.storage import ConversationStore


class ConversationStoreTests(unittest.TestCase):
    def setUp(self) -> None:
        base_dir = Path(__file__).resolve().parents[1] / ".tmp_test"
        base_dir.mkdir(parents=True, exist_ok=True)
        self.workspace = base_dir / f"store_{uuid.uuid4().hex}"
        self.workspace.mkdir(parents=True, exist_ok=True)
        self.store = ConversationStore(self.workspace / "conversations.json")

    def tearDown(self) -> None:
        shutil.rmtree(self.workspace, ignore_errors=True)

    def test_create_and_append_exchange(self) -> None:
        conversation = self.store.create_conversation(workspace="D:/project/demo")
        updated = self.store.append_exchange(
            conversation["id"],
            workspace="D:/project/demo",
            user_content="请分析项目结构",
            assistant_content="项目结构很清晰。",
            attachments=[{"path": "lib/main.dart"}],
        )

        self.assertEqual(updated["title"], "请分析项目结构")
        self.assertEqual(len(updated["messages"]), 2)
        self.assertEqual(
            updated["messages"][0]["attachments"],
            [{"kind": "text", "path": "lib/main.dart", "name": "lib/main.dart"}],
        )
        listed = self.store.list_conversations()
        self.assertEqual(listed[0]["message_count"], 2)

    def test_append_exchange_preserves_image_attachment_metadata(self) -> None:
        conversation = self.store.create_conversation(workspace="D:/project/demo")
        updated = self.store.append_exchange(
            conversation["id"],
            workspace="D:/project/demo",
            user_content="请分析我上传的界面图",
            assistant_content="已收到图片。",
            attachments=[
                {
                    "kind": "image",
                    "name": "clipboard-image.png",
                    "path": "clipboard-image.png",
                    "mime_type": "image/png",
                    "data_url": "data:image/png;base64,AAA",
                }
            ],
        )

        self.assertEqual(updated["messages"][0]["attachments"][0]["kind"], "image")
        self.assertEqual(updated["messages"][0]["attachments"][0]["path"], "clipboard-image.png")
        self.assertEqual(updated["messages"][0]["attachments"][0]["mime_type"], "image/png")
        self.assertEqual(updated["messages"][0]["attachments"][0]["data_url"], "data:image/png;base64,AAA")


if __name__ == "__main__":
    unittest.main()
