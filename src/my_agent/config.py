from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


def load_dotenv(dotenv_path: Path) -> None:
    if not dotenv_path.exists():
        return

    for raw_line in dotenv_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def find_dotenv(base_dir: Path) -> Path | None:
    candidates: list[Path] = []

    env_file = os.getenv("MY_AGENT_ENV_FILE")
    if env_file:
        candidates.append(Path(env_file).expanduser())

    candidates.append(base_dir / ".env")
    candidates.append(Path(__file__).resolve().parents[2] / ".env")
    candidates.append(Path.home() / ".my_agent" / ".env")

    seen: set[Path] = set()
    for candidate in candidates:
        resolved = candidate.resolve()
        if resolved in seen:
            continue
        seen.add(resolved)
        if resolved.exists():
            return resolved
    return None


@dataclass(slots=True)
class Settings:
    api_key: str
    api_base: str
    model_name: str
    wire_api: str
    responses_use_stream: bool
    reasoning_effort: str | None
    verbosity: str | None
    max_output_tokens: int | None
    request_timeout_seconds: int
    workspace_root: Path
    max_steps: int
    temperature: float

    @classmethod
    def from_env(cls, cwd: Path | None = None) -> "Settings":
        base_dir = cwd or Path.cwd()
        dotenv_path = find_dotenv(base_dir)
        if dotenv_path is not None:
            load_dotenv(dotenv_path)

        workspace_raw = os.getenv("WORKSPACE_ROOT", ".")
        workspace_root = Path(workspace_raw)
        if not workspace_root.is_absolute():
            workspace_root = (base_dir / workspace_root).resolve()
        else:
            workspace_root = workspace_root.resolve()

        return cls(
            api_key=os.getenv("OPENAI_API_KEY", ""),
            api_base=os.getenv("OPENAI_API_BASE", "https://api.openai.com/v1").rstrip("/"),
            model_name=os.getenv("MODEL_NAME", "gpt-4.1-mini"),
            wire_api=os.getenv("OPENAI_WIRE_API", "chat_completions").strip().lower(),
            responses_use_stream=os.getenv("RESPONSES_USE_STREAM", "true").strip().lower() in {"1", "true", "yes", "on"},
            reasoning_effort=os.getenv("MODEL_REASONING_EFFORT") or None,
            verbosity=os.getenv("MODEL_VERBOSITY") or None,
            max_output_tokens=int(os.getenv("MAX_OUTPUT_TOKENS")) if os.getenv("MAX_OUTPUT_TOKENS") else None,
            request_timeout_seconds=int(os.getenv("REQUEST_TIMEOUT_SECONDS", "180")),
            workspace_root=workspace_root,
            max_steps=int(os.getenv("MAX_STEPS", "8")),
            temperature=float(os.getenv("TEMPERATURE", "0.1")),
        )
