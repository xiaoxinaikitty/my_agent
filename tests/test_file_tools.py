from __future__ import annotations

import json
import sys
import shutil
import unittest
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from my_agent.tools.file_tools import ReadFileTool, ReplaceTextTool, WriteFileTool, resolve_path
from my_agent.tools.base import ToolError


class FileToolTests(unittest.TestCase):
    def setUp(self) -> None:
        base_dir = Path(__file__).resolve().parents[1] / ".tmp_test"
        base_dir.mkdir(parents=True, exist_ok=True)
        self.workspace = base_dir / f"case_{uuid.uuid4().hex}"
        self.workspace.mkdir(parents=True, exist_ok=True)

    def tearDown(self) -> None:
        shutil.rmtree(self.workspace, ignore_errors=True)

    def test_write_and_read_file(self) -> None:
        writer = WriteFileTool(self.workspace)
        reader = ReadFileTool(self.workspace)

        writer.run({"path": "notes/demo.py", "content": "print('hello')", "overwrite": False})
        payload = json.loads(reader.run({"path": "notes/demo.py"}))

        self.assertTrue(payload["ok"])
        self.assertEqual(payload["content"], "print('hello')")

    def test_replace_text(self) -> None:
        target = self.workspace / "main.py"
        target.write_text("value = 1\nvalue = 1\n", encoding="utf-8")
        replacer = ReplaceTextTool(self.workspace)

        payload = json.loads(
            replacer.run({"path": "main.py", "old": "value = 1", "new": "value = 2", "count": 1})
        )

        self.assertEqual(payload["replacements"], 1)
        self.assertEqual(target.read_text(encoding="utf-8"), "value = 2\nvalue = 1\n")

    def test_resolve_path_blocks_workspace_escape(self) -> None:
        with self.assertRaises(ToolError):
            resolve_path(self.workspace, "../outside.txt")


if __name__ == "__main__":
    unittest.main()
