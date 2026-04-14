from __future__ import annotations

import json
import shutil
import sys
import unittest
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from my_agent.tools.base import ToolError
from my_agent.tools.runtime_tools import PatchFileTool, RunShellTool


class RuntimeToolTests(unittest.TestCase):
    def setUp(self) -> None:
        base_dir = Path(__file__).resolve().parents[1] / ".tmp_test"
        base_dir.mkdir(parents=True, exist_ok=True)
        self.workspace = base_dir / f"runtime_{uuid.uuid4().hex}"
        self.workspace.mkdir(parents=True, exist_ok=True)

    def tearDown(self) -> None:
        shutil.rmtree(self.workspace, ignore_errors=True)

    def test_patch_file_replaces_exact_text(self) -> None:
        target = self.workspace / "notes.txt"
        target.write_text("alpha beta gamma", encoding="utf-8")
        tool = PatchFileTool(self.workspace)

        payload = json.loads(
            tool.run(
                {
                    "path": "notes.txt",
                    "operations": [
                        {"op": "replace_exact", "old": "beta", "new": "delta"},
                        {"op": "append", "value": "\nend"},
                    ],
                }
            )
        )

        self.assertTrue(payload["ok"])
        self.assertEqual(target.read_text(encoding="utf-8"), "alpha delta gamma\nend")

    def test_run_shell_blocks_destructive_command(self) -> None:
        tool = RunShellTool(self.workspace)
        with self.assertRaises(ToolError):
            tool.run({"command": "Remove-Item -Recurse .\\build"})


if __name__ == "__main__":
    unittest.main()
