from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any

from my_agent.tools.base import Tool, ToolError
from my_agent.tools.file_tools import resolve_path


def _command_has_forbidden_token(command: str) -> bool:
    normalized = command.lower()
    forbidden_tokens = [
        "remove-item",
        "del ",
        "erase ",
        "rd ",
        "rmdir ",
        "format ",
        "shutdown",
        "restart-computer",
        "stop-computer",
        "git reset --hard",
        "git clean -fd",
    ]
    return any(token in normalized for token in forbidden_tokens)


class RunShellTool(Tool):
    name = "run_shell"
    description = "Run a non-destructive PowerShell command inside the workspace."
    parameters = {
        "command": "PowerShell command string to execute inside the workspace.",
        "timeout_seconds": "Optional timeout in seconds. Default 30, max 120.",
    }

    def run(self, arguments: dict[str, Any]) -> str:
        command = str(arguments.get("command", "")).strip()
        if not command:
            raise ToolError("run_shell requires a non-empty 'command' argument.")
        if _command_has_forbidden_token(command):
            raise ToolError("Command was blocked because it appears destructive.")

        timeout_seconds = max(1, min(int(arguments.get("timeout_seconds", 30)), 120))
        completed = subprocess.run(
            [
                "powershell",
                "-NoLogo",
                "-NoProfile",
                "-Command",
                command,
            ],
            cwd=self.workspace_root,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=timeout_seconds,
            shell=False,
        )

        return json.dumps(
            {
                "ok": completed.returncode == 0,
                "exit_code": completed.returncode,
                "stdout": completed.stdout.strip(),
                "stderr": completed.stderr.strip(),
                "cwd": str(self.workspace_root),
            },
            ensure_ascii=False,
            indent=2,
        )


class GitStatusTool(Tool):
    name = "git_status"
    description = "Show git status for the current workspace."
    parameters = {}

    def run(self, arguments: dict[str, Any]) -> str:
        completed = subprocess.run(
            ["git", "status", "--short", "--branch"],
            cwd=self.workspace_root,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=30,
            shell=False,
        )
        return json.dumps(
            {
                "ok": completed.returncode == 0,
                "exit_code": completed.returncode,
                "stdout": completed.stdout.strip(),
                "stderr": completed.stderr.strip(),
            },
            ensure_ascii=False,
            indent=2,
        )


class GitDiffTool(Tool):
    name = "git_diff"
    description = "Show git diff for the workspace or for a specific path."
    parameters = {
        "path": "Optional file or directory path relative to the workspace root.",
        "staged": "Boolean. When true, show staged diff.",
    }

    def run(self, arguments: dict[str, Any]) -> str:
        command = ["git", "diff"]
        if bool(arguments.get("staged", False)):
            command.append("--staged")

        raw_path = arguments.get("path")
        if raw_path:
            target = resolve_path(self.workspace_root, str(raw_path))
            command.extend(["--", str(target)])

        completed = subprocess.run(
            command,
            cwd=self.workspace_root,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=30,
            shell=False,
        )
        return json.dumps(
            {
                "ok": completed.returncode == 0,
                "exit_code": completed.returncode,
                "stdout": completed.stdout.strip(),
                "stderr": completed.stderr.strip(),
            },
            ensure_ascii=False,
            indent=2,
        )


class PatchFileTool(Tool):
    name = "patch_file"
    description = "Apply precise patch operations to a file without overwriting the entire file."
    parameters = {
        "path": "File path relative to the workspace root.",
        "operations": (
            "List of operations. Supported op values: "
            "replace_exact, append, prepend. replace_exact requires old and new."
        ),
    }

    def run(self, arguments: dict[str, Any]) -> str:
        path = arguments.get("path")
        operations = arguments.get("operations")
        if not path or not isinstance(path, str):
            raise ToolError("patch_file requires a string 'path'.")
        if not isinstance(operations, list) or not operations:
            raise ToolError("patch_file requires a non-empty 'operations' list.")

        file_path = resolve_path(self.workspace_root, path)
        if not file_path.exists() or not file_path.is_file():
            raise ToolError(f"File does not exist: {file_path}")

        text = file_path.read_text(encoding="utf-8")
        applied = 0
        for operation in operations:
            if not isinstance(operation, dict):
                raise ToolError("Each patch operation must be an object.")
            op = str(operation.get("op", "")).strip()
            if op == "replace_exact":
                old = operation.get("old")
                new = operation.get("new")
                count = operation.get("count")
                if not isinstance(old, str) or not isinstance(new, str):
                    raise ToolError("replace_exact requires string 'old' and 'new'.")
                if old not in text:
                    raise ToolError("replace_exact could not find the requested old text.")
                if count is None:
                    text = text.replace(old, new)
                    applied += 1
                else:
                    text = text.replace(old, new, int(count))
                    applied += 1
            elif op == "append":
                value = operation.get("value")
                if not isinstance(value, str):
                    raise ToolError("append requires string 'value'.")
                text += value
                applied += 1
            elif op == "prepend":
                value = operation.get("value")
                if not isinstance(value, str):
                    raise ToolError("prepend requires string 'value'.")
                text = value + text
                applied += 1
            else:
                raise ToolError(f"Unsupported patch operation: {op}")

        file_path.write_text(text, encoding="utf-8")
        return json.dumps(
            {
                "ok": True,
                "path": str(file_path.relative_to(self.workspace_root)),
                "applied_operations": applied,
            },
            ensure_ascii=False,
            indent=2,
        )
