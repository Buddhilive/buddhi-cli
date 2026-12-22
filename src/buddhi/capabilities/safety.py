"""Ingestion safety caps, symlink/junction containment, and JSON Schema argument validation."""

from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any

MAX_CAPABILITY_BYTES = 16 * 1024 * 1024  # 16 MiB
MAX_CAPABILITY_FILES = 512
MAX_FRONTMATTER_BYTES = 64 * 1024  # 64 KiB
MAX_INVOKE_ARGS_BYTES = 1024 * 1024  # 1 MiB
MAX_SCHEMA_DEPTH = 12

_DRIVE_PREFIX_RE = re.compile(r"^[A-Za-z]:")


class CapabilitySafetyError(ValueError):
    """Raised when a capability asset or attachment violates safety invariants."""


def is_contained_path(path: Path, root: Path) -> bool:
    """Return True if path is not a symlink and resolves strictly inside root.

    Uses os.path.realpath() to catch Windows NTFS junctions / reparse points.
    """
    try:
        if path.is_symlink():
            return False
        real_root = Path(os.path.realpath(str(root)))
        real_target = Path(os.path.realpath(str(path)))
        return real_target == real_root or real_target.is_relative_to(real_root)
    except (OSError, ValueError):
        return False


def has_dotfile_segment(rel_path: Path) -> bool:
    """Return True if any non-`.agents` segment of a relative path starts with '.'."""
    parts = rel_path.parts
    for idx, part in enumerate(parts):
        if part in {".", ".."}:
            continue
        # Permit canonical top-level `.agents` directory itself
        if idx == 0 and part == ".agents":
            continue
        if part.startswith("."):
            return True
    return False


def validate_relative_attachment(raw_path: str) -> None:
    """Reject traversal, absolute paths, drive letters, NUL bytes, and dotfiles."""
    if not raw_path or "\x00" in raw_path:
        raise CapabilitySafetyError(f"Invalid attachment path: {raw_path!r}")
    normalized = raw_path.replace("\\", "/")
    if normalized.startswith("/") or _DRIVE_PREFIX_RE.match(normalized):
        raise CapabilitySafetyError(f"Absolute attachment path rejected: {raw_path!r}")
    parts = [p for p in normalized.split("/") if p]
    if ".." in parts:
        raise CapabilitySafetyError(f"Path traversal rejected in attachment: {raw_path!r}")
    if any(p.startswith(".") for p in parts):
        raise CapabilitySafetyError(f"Hidden/dotfile attachment rejected: {raw_path!r}")


def validate_capability_safety(
    *,
    content_bytes: int | None = None,
    content_text: str | None = None,
    asset_path: Path | None = None,
    asset_root: Path | None = None,
    attachments: list[str] | None = None,
) -> list[str]:
    """Validate safety limits for a filesystem or DB-backed capability.

    Raises CapabilitySafetyError on hard violations and returns skipped dotfile warnings.
    """
    warnings: list[str] = []
    if attachments is not None:
        if len(attachments) > MAX_CAPABILITY_FILES:
            raise CapabilitySafetyError(
                f"Attachment count {len(attachments)} exceeds limit of {MAX_CAPABILITY_FILES}"
            )
        for att in attachments:
            validate_relative_attachment(att)

    if asset_path is not None and asset_root is not None:
        if not is_contained_path(asset_path, asset_root):
            raise CapabilitySafetyError(
                f"Symlink or path escape outside root rejected: {asset_path}"
            )
        try:
            rel = Path(os.path.realpath(str(asset_path))).relative_to(
                Path(os.path.realpath(str(asset_root)))
            )
            if has_dotfile_segment(rel):
                raise CapabilitySafetyError(f"Hidden/dotfile asset rejected: {asset_path}")
        except ValueError as exc:
            raise CapabilitySafetyError(f"Asset outside root rejected: {asset_path}") from exc

        if asset_path.is_dir():
            file_count = 0
            total_bytes = 0
            for dirpath, dirnames, filenames in os.walk(asset_path, followlinks=False):
                current_dir = Path(dirpath)
                # Filter hidden dirs and symlinks before descending
                safe_dirs: list[str] = []
                for dname in dirnames:
                    candidate = current_dir / dname
                    if dname.startswith("."):
                        warnings.append(f"Skipped hidden directory: {candidate}")
                        continue
                    if candidate.is_symlink() or not is_contained_path(candidate, asset_root):
                        raise CapabilitySafetyError(
                            f"Symlink/junction directory rejected: {candidate}"
                        )
                    safe_dirs.append(dname)
                dirnames[:] = safe_dirs

                for fname in filenames:
                    candidate = current_dir / fname
                    if fname.startswith("."):
                        warnings.append(f"Skipped hidden file: {candidate}")
                        continue
                    if candidate.is_symlink() or not is_contained_path(candidate, asset_root):
                        raise CapabilitySafetyError(f"Symlink/junction file rejected: {candidate}")
                    file_count += 1
                    if file_count > MAX_CAPABILITY_FILES:
                        raise CapabilitySafetyError(
                            f"Capability directory exceeds {MAX_CAPABILITY_FILES} files: "
                            f"{asset_path}"
                        )
                    total_bytes += candidate.stat().st_size
                    if total_bytes > MAX_CAPABILITY_BYTES:
                        raise CapabilitySafetyError(
                            f"Capability directory exceeds 16 MiB cap: {asset_path}"
                        )
        elif asset_path.is_file():
            size = asset_path.stat().st_size
            if size > MAX_CAPABILITY_BYTES:
                raise CapabilitySafetyError(
                    f"Capability file exceeds 16 MiB cap ({size} bytes): {asset_path}"
                )

    if content_bytes is not None and content_bytes > MAX_CAPABILITY_BYTES:
        raise CapabilitySafetyError(
            f"Capability content exceeds 16 MiB cap ({content_bytes} bytes)"
        )
    if content_text is not None:
        encoded_size = len(content_text.encode("utf-8"))
        if encoded_size > MAX_CAPABILITY_BYTES:
            raise CapabilitySafetyError(
                f"Capability content exceeds 16 MiB cap ({encoded_size} bytes)"
            )
    return warnings


def read_text_bounded(path: Path, max_bytes: int = MAX_CAPABILITY_BYTES) -> str:
    """Read UTF-8 text with stat pre-check and bounded streaming byte cap."""
    size = path.stat().st_size
    if size > max_bytes:
        raise CapabilitySafetyError(
            f"Capability file exceeds {max_bytes} byte cap ({size} bytes): {path}"
        )
    buf = bytearray()
    with path.open("rb") as fh:
        while True:
            chunk = fh.read(min(65536, max_bytes + 1 - len(buf)))
            if not chunk:
                break
            buf.extend(chunk)
            if len(buf) > max_bytes:
                raise CapabilitySafetyError(
                    f"Capability file exceeds {max_bytes} byte cap: {path}"
                )
    return buf.decode("utf-8")


def validate_frontmatter_size(raw_yaml: str) -> None:
    """Reject oversized YAML frontmatter blocks before yaml.safe_load."""
    size = len(raw_yaml.encode("utf-8"))
    if size > MAX_FRONTMATTER_BYTES:
        raise CapabilitySafetyError(
            f"YAML frontmatter exceeds {MAX_FRONTMATTER_BYTES} byte cap ({size} bytes)"
        )


def _check_type(value: Any, expected_type: str) -> bool:
    if expected_type == "string":
        return isinstance(value, str)
    if expected_type == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if expected_type == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if expected_type == "boolean":
        return isinstance(value, bool)
    if expected_type == "array":
        return isinstance(value, list)
    if expected_type == "object":
        return isinstance(value, dict)
    if expected_type == "null":
        return value is None
    return True


def _check_depth(value: Any, path: str, depth: int, errors: list[str]) -> None:
    if depth > MAX_SCHEMA_DEPTH:
        errors.append(f"{path}: exceeds max nesting depth ({MAX_SCHEMA_DEPTH})")
        return
    if isinstance(value, dict):
        for k, v in value.items():
            _check_depth(v, f"{path}.{k}", depth + 1, errors)
    elif isinstance(value, list):
        for idx, item in enumerate(value):
            _check_depth(item, f"{path}[{idx}]", depth + 1, errors)


def _validate_value(
    value: Any,
    schema: dict[str, Any],
    path: str,
    depth: int,
    errors: list[str],
) -> None:
    if depth > MAX_SCHEMA_DEPTH:
        errors.append(f"{path}: exceeds max nesting depth ({MAX_SCHEMA_DEPTH})")
        return
    if not schema:
        _check_depth(value, path, depth, errors)
        return
    expected = schema.get("type")
    if isinstance(expected, str) and not _check_type(value, expected):
        errors.append(f"{path}: expected {expected}, got {type(value).__name__}")
        return
    if isinstance(expected, list) and not any(_check_type(value, str(t)) for t in expected):
        errors.append(f"{path}: expected one of {expected}, got {type(value).__name__}")
        return
    if "enum" in schema and isinstance(schema["enum"], list) and value not in schema["enum"]:
        errors.append(f"{path}: value {value!r} not in enum {schema['enum']}")
    if isinstance(value, dict):
        required = schema.get("required") or []
        if isinstance(required, list):
            for key in required:
                if key not in value:
                    errors.append(f"{path}.{key}: missing required field")
        props = schema.get("properties")
        if isinstance(props, dict):
            for k, v in value.items():
                if k in props and isinstance(props[k], dict):
                    _validate_value(v, props[k], f"{path}.{k}", depth + 1, errors)
                elif schema.get("additionalProperties") is False:
                    errors.append(f"{path}.{k}: unexpected additional property")
                else:
                    _check_depth(v, f"{path}.{k}", depth + 1, errors)
        else:
            for k, v in value.items():
                _check_depth(v, f"{path}.{k}", depth + 1, errors)
    elif isinstance(value, list):
        items_schema = schema.get("items")
        if isinstance(items_schema, dict):
            for idx, item in enumerate(value):
                _validate_value(item, items_schema, f"{path}[{idx}]", depth + 1, errors)
        else:
            for idx, item in enumerate(value):
                _check_depth(item, f"{path}[{idx}]", depth + 1, errors)


def validate_tool_arguments(arguments: Any, schema_json: dict[str, Any]) -> list[str]:
    """Validate invoke arguments against a JSON Schema subset and 1 MiB cap."""
    try:
        serialized = json.dumps(arguments).encode("utf-8")
    except (TypeError, ValueError) as exc:
        return [f"Arguments are not JSON-serializable: {exc}"]
    if len(serialized) > MAX_INVOKE_ARGS_BYTES:
        return [f"Arguments exceed 1 MiB cap ({len(serialized)} bytes)"]
    if not isinstance(arguments, dict):
        return [f"Arguments must be a JSON object, got {type(arguments).__name__}"]
    errors: list[str] = []
    _validate_value(arguments, schema_json, "$", 0, errors)
    return errors
