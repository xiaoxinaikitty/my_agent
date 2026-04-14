from __future__ import annotations

from pathlib import Path

from my_agent.tools.base import ToolRegistry
from my_agent.tools.file_tools import (
    ListFilesTool,
    ReadFileTool,
    ReplaceTextTool,
    SearchTextTool,
    WriteFileTool,
)
from my_agent.tools.runtime_tools import GitDiffTool, GitStatusTool, PatchFileTool, RunShellTool


def build_default_registry(workspace_root: Path) -> ToolRegistry:
    tools = [
        ListFilesTool(workspace_root),
        ReadFileTool(workspace_root),
        SearchTextTool(workspace_root),
        WriteFileTool(workspace_root),
        ReplaceTextTool(workspace_root),
        PatchFileTool(workspace_root),
        RunShellTool(workspace_root),
        GitStatusTool(workspace_root),
        GitDiffTool(workspace_root),
    ]
    return ToolRegistry(tools)
