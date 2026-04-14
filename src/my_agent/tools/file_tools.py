from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from my_agent.tools.base import Tool, ToolError, ToolRegistry


def resolve_path(workspace_root: Path, raw_path: str) -> Path:
    candidate = Path(raw_path)
    if not candidate.is_absolute():
        candidate = workspace_root / candidate
    resolved = candidate.resolve()
    try:
        resolved.relative_to(workspace_root)
    except ValueError as exc:
        raise ToolError(f"Path escapes workspace root: {raw_path}") from exc
    return resolved


class ListFilesTool(Tool):
    name = "list_files"
    description = "List files under a directory inside the workspace."
    parameters = {
        "path": "Directory relative to the workspace root. Default '.'",
        "glob": "Optional glob pattern such as '*.py' or '**/*.md'",
    }

    def run(self, arguments: dict[str, Any]) -> str:
        base_path = resolve_path(self.workspace_root, str(arguments.get("path", ".")))
        pattern = str(arguments.get("glob", "**/*"))
        if not base_path.exists():
            raise ToolError(f"Directory does not exist: {base_path}")
        if not base_path.is_dir():
            raise ToolError(f"Path is not a directory: {base_path}")

        files = [
            str(path.relative_to(self.workspace_root))
            for path in base_path.glob(pattern)
            if path.is_file()
        ]
        files.sort()
        return json.dumps({"ok": True, "files": files}, ensure_ascii=False, indent=2)


class ReadFileTool(Tool):
    name = "read_file"
    description = "Read a file from the workspace, optionally by line range."
    parameters = {
        "path": "File path relative to the workspace root.",
        "start_line": "Optional 1-based starting line.",
        "end_line": "Optional 1-based ending line inclusive.",
    }

    def run(self, arguments: dict[str, Any]) -> str:
        if "path" not in arguments:
            raise ToolError("read_file requires a 'path' argument.")

        file_path = resolve_path(self.workspace_root, str(arguments["path"]))
        if not file_path.exists() or not file_path.is_file():
            raise ToolError(f"File does not exist: {file_path}")

        lines = file_path.read_text(encoding="utf-8").splitlines()
        start_line = int(arguments.get("start_line", 1))
        end_line = int(arguments.get("end_line", len(lines)))
        if start_line < 1 or end_line < start_line:
            raise ToolError("Invalid line range.")

        selected = lines[start_line - 1 : end_line]
        content = "\n".join(selected)
        return json.dumps(
            {
                "ok": True,
                "path": str(file_path.relative_to(self.workspace_root)),
                "start_line": start_line,
                "end_line": end_line,
                "content": content,
            },
            ensure_ascii=False,
            indent=2,
        )


class SearchTextTool(Tool):
    name = "search_text"
    description = "Search text in workspace files and return matching lines."
    parameters = {
        "query": "Text to search for.",
        "path": "Optional directory relative to the workspace root. Default '.'",
        "glob": "Optional file glob filter. Default '*.py'",
    }

    def run(self, arguments: dict[str, Any]) -> str:
        query = str(arguments.get("query", "")).strip()
        if not query:
            raise ToolError("search_text requires a non-empty 'query' argument.")

        base_path = resolve_path(self.workspace_root, str(arguments.get("path", ".")))
        pattern = str(arguments.get("glob", "*.py"))
        if not base_path.exists():
            raise ToolError(f"Path does not exist: {base_path}")

        results: list[dict[str, Any]] = []
        for file_path in sorted(base_path.rglob(pattern)):
            if not file_path.is_file():
                continue
            try:
                lines = file_path.read_text(encoding="utf-8").splitlines()
            except UnicodeDecodeError:
                continue
            for line_number, line in enumerate(lines, start=1):
                if query in line:
                    results.append(
                        {
                            "path": str(file_path.relative_to(self.workspace_root)),
                            "line": line_number,
                            "content": line.strip(),
                        }
                    )

        return json.dumps({"ok": True, "matches": results}, ensure_ascii=False, indent=2)


class WriteFileTool(Tool):
    name = "write_file"
    description = "Create or overwrite a file inside the workspace."
    parameters = {
        "path": "File path relative to the workspace root.",
        "content": "Complete file content to write.",
        "overwrite": "Boolean. Must be true when overwriting an existing file.",
    }

    def run(self, arguments: dict[str, Any]) -> str:
        if "path" not in arguments or "content" not in arguments:
            raise ToolError("write_file requires 'path' and 'content'.")

        file_path = resolve_path(self.workspace_root, str(arguments["path"]))
        overwrite = bool(arguments.get("overwrite", False))
        if file_path.exists() and not overwrite:
            raise ToolError("File already exists. Pass overwrite=true to replace it.")

        file_path.parent.mkdir(parents=True, exist_ok=True)
        file_path.write_text(str(arguments["content"]), encoding="utf-8")
        return json.dumps(
            {"ok": True, "path": str(file_path.relative_to(self.workspace_root))},
            ensure_ascii=False,
            indent=2,
        )


class ReplaceTextTool(Tool):
    name = "replace_text"
    description = "Replace an exact text snippet inside a file."
    parameters = {
        "path": "File path relative to the workspace root.",
        "old": "The exact old text to replace.",
        "new": "The new text.",
        "count": "Optional maximum number of replacements. Default is all matches.",
    }

    def run(self, arguments: dict[str, Any]) -> str:
        required = {"path", "old", "new"}
        if not required.issubset(arguments):
            raise ToolError("replace_text requires 'path', 'old', and 'new'.")

        file_path = resolve_path(self.workspace_root, str(arguments["path"]))
        if not file_path.exists() or not file_path.is_file():
            raise ToolError(f"File does not exist: {file_path}")

        text = file_path.read_text(encoding="utf-8")
        old = str(arguments["old"])
        new = str(arguments["new"])
        if old not in text:
            raise ToolError("Old text was not found in the target file.")

        requested_count = arguments.get("count")
        if requested_count is None:
            replacements = text.count(old)
            updated = text.replace(old, new)
        else:
            replacements = min(text.count(old), int(requested_count))
            updated = text.replace(old, new, int(requested_count))

        file_path.write_text(updated, encoding="utf-8")
        return json.dumps(
            {
                "ok": True,
                "path": str(file_path.relative_to(self.workspace_root)),
                "replacements": replacements,
            },
            ensure_ascii=False,
            indent=2,
        )


def build_default_registry(workspace_root: Path) -> ToolRegistry:
    tools = [
        ListFilesTool(workspace_root),
        ReadFileTool(workspace_root),
        SearchTextTool(workspace_root),
        WriteFileTool(workspace_root),
        ReplaceTextTool(workspace_root),
    ]
    return ToolRegistry(tools)
