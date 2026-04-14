from __future__ import annotations

import json
from collections.abc import Callable

from my_agent.config import Settings
from my_agent.llm import OpenAICompatibleClient
from my_agent.schemas import AgentAction, Message
from my_agent.tools import ToolError, ToolRegistry, build_default_registry


class CodeAgent:
    def __init__(self, settings: Settings, registry: ToolRegistry | None = None) -> None:
        self.settings = settings
        self.client = OpenAICompatibleClient(settings)
        self.registry = registry or build_default_registry(settings.workspace_root)

    def _system_prompt(self) -> str:
        return (
            "You are a software engineering agent working inside a local project.\n"
            f"Workspace root: {self.settings.workspace_root}\n"
            "You can inspect files, search code, and edit files through tools.\n"
            "Rules:\n"
            "- Use tools whenever you need repository facts or need to change files.\n"
            "- Never claim a file was changed unless a tool changed it.\n"
            "- Call at most one tool per response.\n"
            "- Stop when the task is complete.\n"
            "- Always respond with a single JSON object.\n"
            "JSON schema for a tool call:\n"
            '{"type":"tool_call","tool_name":"read_file","arguments":{"path":"README.md"},"reason":"why"}\n'
            "JSON schema for the final response:\n"
            '{"type":"final","final_answer":"summary for the user","reason":"why"}\n'
            "Available tools:\n"
            f"{json.dumps(self.registry.describe(), ensure_ascii=False, indent=2)}"
        )

    def _format_correction_prompt(self, raw_response: str) -> str:
        preview = raw_response.strip()
        if len(preview) > 500:
            preview = preview[:500] + "..."
        return (
            "Your previous response did not follow the required format.\n"
            "Reply again using exactly one JSON object and nothing else.\n"
            "Allowed shapes only:\n"
            '{"type":"tool_call","tool_name":"read_file","arguments":{"path":"README.md"},"reason":"why"}\n'
            '{"type":"final","final_answer":"summary for the user","reason":"why"}\n'
            f"Previous invalid response:\n{preview}"
        )

    def _emit_progress(
        self,
        callback: Callable[[str, str], None] | None,
        stage: str,
        message: str,
    ) -> None:
        if callback is None:
            return
        callback(stage, message)

    def run(
        self,
        task: str,
        user_attachments: list[dict[str, object]] | None = None,
        progress_callback: Callable[[str, str], None] | None = None,
    ) -> str:
        messages = [
            Message(role="system", content=self._system_prompt()),
            Message(role="user", content=task, attachments=list(user_attachments or [])),
        ]
        format_retry_count = 0

        self._emit_progress(progress_callback, "start", "Agent 已接收请求，正在分析任务。")

        for step_index in range(self.settings.max_steps):
            self._emit_progress(
                progress_callback,
                "llm_request",
                f"第 {step_index + 1} 轮处理中，正在请求模型决策下一步。",
            )
            raw_response = self.client.complete(messages)
            messages.append(Message(role="assistant", content=raw_response))
            try:
                action = AgentAction.from_text(raw_response)
                format_retry_count = 0
            except ValueError:
                format_retry_count += 1
                self._emit_progress(
                    progress_callback,
                    "format_retry",
                    "模型返回格式不符合要求，正在请求它重新按 JSON 输出。",
                )
                if format_retry_count > 2:
                    preview = raw_response.strip()
                    if len(preview) > 500:
                        preview = preview[:500] + "..."
                    raise RuntimeError(
                        "Model repeatedly returned invalid action format. "
                        f"Last response preview: {preview}"
                    ) from None
                messages.append(Message(role="user", content=self._format_correction_prompt(raw_response)))
                continue

            if action.type == "final":
                self._emit_progress(progress_callback, "final", "Agent 已完成分析，正在整理最终回答。")
                return action.final_answer or ""

            try:
                self._emit_progress(
                    progress_callback,
                    "tool_start",
                    f"正在执行工具 `{action.tool_name}`。",
                )
                tool_output = self.registry.run(action.tool_name or "", action.arguments)
                self._emit_progress(
                    progress_callback,
                    "tool_done",
                    f"工具 `{action.tool_name}` 已执行完成。",
                )
            except ToolError as exc:
                self._emit_progress(
                    progress_callback,
                    "tool_error",
                    f"工具 `{action.tool_name}` 执行失败，正在把错误反馈给模型。",
                )
                tool_output = json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False, indent=2)

            tool_message = (
                "[TOOL RESULT]\n"
                f"tool_name: {action.tool_name}\n"
                f"arguments: {json.dumps(action.arguments, ensure_ascii=False)}\n"
                f"result:\n{tool_output}"
            )
            messages.append(Message(role="user", content=tool_message))

        raise RuntimeError(
            f"Agent exceeded max steps ({self.settings.max_steps}) before reaching a final answer."
        )
