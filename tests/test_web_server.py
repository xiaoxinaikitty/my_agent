from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from my_agent.web.server import build_agent_task, iter_text_chunks


class WebServerHelperTests(unittest.TestCase):
    def test_build_agent_task_includes_history_and_selected_files(self) -> None:
        prompt = build_agent_task(
            task="请继续分析状态管理方案。",
            history_messages=[
                {"role": "user", "content": "先看看项目结构。"},
                {"role": "assistant", "content": "项目入口在 lib/main.dart。"},
            ],
            selected_files=[
                {"path": "lib/main.dart", "content": "void main() => runApp(const App());"},
            ],
        )

        self.assertIn("Recent conversation:", prompt)
        self.assertIn("USER:\n先看看项目结构。", prompt)
        self.assertIn("File: lib/main.dart", prompt)
        self.assertIn("Current user request:\n请继续分析状态管理方案。", prompt)

    def test_build_agent_task_mentions_attached_images(self) -> None:
        prompt = build_agent_task(
            task="请分析我上传的界面图。",
            selected_files=[
                {"kind": "image", "path": "clipboard-image-1.png", "data_url": "data:image/png;base64,AAA"},
            ],
        )

        self.assertIn("The user also attached reference images.", prompt)
        self.assertIn("clipboard-image-1.png", prompt)

    def test_iter_text_chunks_splits_text_for_streaming(self) -> None:
        self.assertEqual(iter_text_chunks("abcdef", chunk_size=2), ["ab", "cd", "ef"])
        self.assertEqual(iter_text_chunks("", chunk_size=2), [])


if __name__ == "__main__":
    unittest.main()
