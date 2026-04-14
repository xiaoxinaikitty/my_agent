from __future__ import annotations

import argparse
from pathlib import Path

from my_agent.agent import CodeAgent
from my_agent.config import Settings
from my_agent.tools import build_default_registry
from my_agent.web.server import serve_web_ui


def add_workspace_argument(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--workspace",
        default=None,
        help="Target project path. Defaults to WORKSPACE_ROOT or the current directory.",
    )


def resolve_workspace(args: argparse.Namespace, settings: Settings) -> None:
    if getattr(args, "workspace", None):
        settings.workspace_root = Path(args.workspace).resolve()
    if not settings.workspace_root.exists():
        raise SystemExit(f"Workspace does not exist: {settings.workspace_root}")
    if not settings.workspace_root.is_dir():
        raise SystemExit(f"Workspace is not a directory: {settings.workspace_root}")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run a minimal coding agent.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    run_parser = subparsers.add_parser("run", help="Execute a task with the agent.")
    run_parser.add_argument("task", help="Natural-language task for the agent.")
    add_workspace_argument(run_parser)

    tools_parser = subparsers.add_parser("tools", help="List all available local tools.")
    add_workspace_argument(tools_parser)

    serve_parser = subparsers.add_parser("serve", help="Launch the local web UI.")
    add_workspace_argument(serve_parser)
    serve_parser.add_argument("--host", default="127.0.0.1", help="Host interface to bind. Default 127.0.0.1.")
    serve_parser.add_argument("--port", type=int, default=8765, help="Port to bind. Default 8765.")
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()

    settings = Settings.from_env(Path.cwd())
    resolve_workspace(args, settings)

    if args.command == "tools":
        registry = build_default_registry(settings.workspace_root)
        print(f"workspace: {settings.workspace_root}")
        for item in registry.describe():
            print(f"- {item['name']}: {item['description']}")
        return 0

    if args.command == "serve":
        serve_web_ui(
            host=args.host,
            port=args.port,
            settings_factory=lambda: Settings.from_env(Path.cwd()),
        )
        return 0

    if not settings.api_key:
        raise SystemExit("Missing OPENAI_API_KEY. Create a .env file or export the environment variable first.")

    agent = CodeAgent(settings)
    answer = agent.run(args.task)
    print(answer)
    return 0
