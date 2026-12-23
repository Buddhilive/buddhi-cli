"""LiteRT-LM model discovery, alias resolution, and CLI management wrappers."""

from __future__ import annotations

import re
import subprocess
from collections.abc import Callable, Sequence
from dataclasses import dataclass

CliRunner = Callable[..., subprocess.CompletedProcess[str]]

_ROW_RE = re.compile(
    r"^(?P<id>\S+)\s+(?P<size>\d+(?:\.\d+)?\s*[KMGT]?B)\s+(?P<modified>\d{4}-\d{2}-\d{2}\s+\d{2}:\d{2}:\d{2})\s*$"
)
_SEPARATOR_RE = re.compile(r"[-_.\s]+")


class ModelResolutionError(RuntimeError):
    """Raised when a configured model name cannot be matched to an installed LiteRT-LM model."""


@dataclass(frozen=True)
class InstalledModel:
    """Single model row returned by `litert-lm list`."""

    id: str
    size: str = ""
    modified: str = ""

    def to_dict(self, *, default_id: str | None = None) -> dict[str, object]:
        return {
            "id": self.id,
            "size": self.size,
            "modified": self.modified,
            "installed": True,
            "default": default_id is not None and self.id == default_id,
        }


def normalize_model_key(name: str) -> str:
    """Normalize a model ID or filename for alias matching."""
    cleaned = name.strip().lower()
    if cleaned.endswith(".litertlm"):
        cleaned = cleaned[: -len(".litertlm")]
    tokens = [tok for tok in _SEPARATOR_RE.split(cleaned) if tok]
    if tokens and tokens[-1] == "it":
        tokens.pop()
    return "".join(tokens)


def parse_litert_list_output(output: str) -> list[InstalledModel]:
    """Parse `litert-lm list` table output, ignoring deprecation warnings and headers."""
    models: list[InstalledModel] = []
    for raw_line in output.splitlines():
        line = raw_line.strip()
        if not line or line.startswith(("ID ", "Listing models", "WARNING:", "C:\\", "/")):
            continue
        match = _ROW_RE.match(line)
        if match:
            models.append(
                InstalledModel(
                    id=match.group("id"),
                    size=match.group("size"),
                    modified=match.group("modified"),
                )
            )
    return models


def resolve_model_id(requested: str, installed: Sequence[InstalledModel]) -> str:
    """Resolve a requested model name/filename to an installed `litert-lm` ID."""
    if not installed:
        raise ModelResolutionError(
            f"No LiteRT-LM models installed (requested {requested!r}). "
            "Run: litert-lm import --from-huggingface-repo=<repo> <file>"
        )

    req_stripped = requested.strip()
    for item in installed:
        if item.id == req_stripped:
            return item.id

    req_lower = req_stripped.lower()
    for item in installed:
        if item.id.lower() == req_lower:
            return item.id

    req_key = normalize_model_key(req_stripped)
    exact_key_matches = [item.id for item in installed if normalize_model_key(item.id) == req_key]
    if len(exact_key_matches) == 1:
        return exact_key_matches[0]

    # Single-family fallback: e.g. "gemma4-e4b-instruct" matching sole installed "gemma4-e4b".
    prefix_matches = [
        item.id
        for item in installed
        if req_key.startswith(normalize_model_key(item.id))
        or normalize_model_key(item.id).startswith(req_key)
    ]
    if len(prefix_matches) == 1:
        return prefix_matches[0]

    available = ", ".join(item.id for item in installed)
    raise ModelResolutionError(
        f"Model {requested!r} not found in LiteRT-LM store. Installed models: {available}"
    )


def list_installed(run_cli: CliRunner, timeout_s: float = 30.0) -> list[InstalledModel]:
    """Query `litert-lm list` and return parsed installed models."""
    res = run_cli("list", timeout_s=timeout_s)
    if res.returncode != 0:
        detail = (res.stderr or res.stdout).strip()
        raise RuntimeError(f"litert-lm list failed (exit {res.returncode}): {detail}")
    return parse_litert_list_output(res.stdout)


def import_model(
    run_cli: CliRunner,
    target: str,
    *,
    repo: str | None = None,
    timeout_s: float = 600.0,
) -> subprocess.CompletedProcess[str]:
    """Import a local `.litertlm` path or Hugging Face model file."""
    args: list[str] = ["import"]
    if repo:
        args.append(f"--from-huggingface-repo={repo}")
    args.append(target)
    return run_cli(*args, timeout_s=timeout_s)


def describe_model(run_cli: CliRunner, name: str) -> subprocess.CompletedProcess[str]:
    return run_cli("describe", name)


def delete_model(run_cli: CliRunner, name: str) -> subprocess.CompletedProcess[str]:
    return run_cli("delete", name)


def rename_model(
    run_cli: CliRunner, old_name: str, new_name: str
) -> subprocess.CompletedProcess[str]:
    return run_cli("rename", old_name, new_name)
