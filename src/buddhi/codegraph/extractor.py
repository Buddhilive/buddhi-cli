"""Lean symbol & edge extractor (Python AST + regex fallback for JS/TS/other languages)."""

from __future__ import annotations

import ast
import re
from dataclasses import dataclass, field
from pathlib import Path


@dataclass(slots=True)
class ExtractedNode:
    id: str
    kind: str
    name: str
    qualified_name: str
    file_path: str
    language: str
    start_line: int
    end_line: int
    parent_id: str | None = None
    signature: str = ""
    snippet: str = ""


@dataclass(slots=True)
class ExtractedEdge:
    source_id: str
    target_id: str
    kind: str
    context: str = "contains"
    confidence: str = "EXTRACTED"
    confidence_score: float = 1.0


@dataclass(slots=True)
class FileExtract:
    nodes: list[ExtractedNode] = field(default_factory=list)
    edges: list[ExtractedEdge] = field(default_factory=list)


_FUNC_RE = re.compile(
    r"^\s*(?:export\s+)?(?:async\s+)?(?:function|def|func|fn)\s+([A-Za-z_][A-Za-z0-9_]*)\s*\(",
    re.MULTILINE,
)
_CLASS_RE = re.compile(
    r"^\s*(?:export\s+)?(?:class|interface|struct|enum|type)\s+([A-Za-z_][A-Za-z0-9_]*)\b",
    re.MULTILINE,
)


def extract_file(file_path: Path, rel_path: str, language: str) -> FileExtract:
    """Extract structural symbols and call/import/contains edges from a source file."""
    try:
        source = file_path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return FileExtract()

    lines = source.splitlines()
    file_id = f"file:{rel_path}"
    result = FileExtract(
        nodes=[
            ExtractedNode(
                id=file_id,
                kind="file",
                name=file_path.name,
                qualified_name=rel_path,
                file_path=rel_path,
                language=language,
                start_line=1,
                end_line=max(1, len(lines)),
            )
        ]
    )

    if language == "python":
        try:
            tree = ast.parse(source, filename=rel_path)
        except SyntaxError:
            return result
        _walk_python_ast(tree, file_id, rel_path, lines, result)
        return result

    # Compact generic extraction for JS/TS/Go/Rust/etc.
    for match in _CLASS_RE.finditer(source):
        name = match.group(1)
        line_no = source.count("\n", 0, match.start()) + 1
        nid = f"class:{rel_path}:{name}"
        result.nodes.append(
            ExtractedNode(
                id=nid,
                kind="class",
                name=name,
                qualified_name=f"{rel_path}::{name}",
                file_path=rel_path,
                language=language,
                start_line=line_no,
                end_line=line_no,
                parent_id=file_id,
                signature=lines[line_no - 1].strip() if line_no <= len(lines) else "",
            )
        )
        result.edges.append(ExtractedEdge(file_id, nid, "contains", "contains"))

    for match in _FUNC_RE.finditer(source):
        name = match.group(1)
        line_no = source.count("\n", 0, match.start()) + 1
        nid = f"func:{rel_path}:{name}"
        result.nodes.append(
            ExtractedNode(
                id=nid,
                kind="function",
                name=name,
                qualified_name=f"{rel_path}::{name}",
                file_path=rel_path,
                language=language,
                start_line=line_no,
                end_line=line_no,
                parent_id=file_id,
                signature=lines[line_no - 1].strip() if line_no <= len(lines) else "",
            )
        )
        result.edges.append(ExtractedEdge(file_id, nid, "contains", "contains"))

    return result


def _walk_python_ast(
    tree: ast.AST,
    file_id: str,
    rel_path: str,
    lines: list[str],
    result: FileExtract,
) -> None:
    def _sig(lineno: int) -> str:
        return lines[lineno - 1].strip()[:160] if 1 <= lineno <= len(lines) else ""

    for stmt in getattr(tree, "body", []):
        if isinstance(stmt, ast.ClassDef):
            cid = f"class:{rel_path}:{stmt.name}"
            result.nodes.append(
                ExtractedNode(
                    id=cid,
                    kind="class",
                    name=stmt.name,
                    qualified_name=f"{rel_path}::{stmt.name}",
                    file_path=rel_path,
                    language="python",
                    start_line=stmt.lineno,
                    end_line=stmt.end_lineno or stmt.lineno,
                    parent_id=file_id,
                    signature=_sig(stmt.lineno),
                )
            )
            result.edges.append(ExtractedEdge(file_id, cid, "contains", "contains"))
            for item in stmt.body:
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    mid = f"method:{rel_path}:{stmt.name}.{item.name}"
                    result.nodes.append(
                        ExtractedNode(
                            id=mid,
                            kind="method",
                            name=item.name,
                            qualified_name=f"{rel_path}::{stmt.name}.{item.name}",
                            file_path=rel_path,
                            language="python",
                            start_line=item.lineno,
                            end_line=item.end_lineno or item.lineno,
                            parent_id=cid,
                            signature=_sig(item.lineno),
                        )
                    )
                    result.edges.append(ExtractedEdge(cid, mid, "contains", "contains"))
        elif isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
            fid = f"func:{rel_path}:{stmt.name}"
            result.nodes.append(
                ExtractedNode(
                    id=fid,
                    kind="function",
                    name=stmt.name,
                    qualified_name=f"{rel_path}::{stmt.name}",
                    file_path=rel_path,
                    language="python",
                    start_line=stmt.lineno,
                    end_line=stmt.end_lineno or stmt.lineno,
                    parent_id=file_id,
                    signature=_sig(stmt.lineno),
                )
            )
            result.edges.append(ExtractedEdge(file_id, fid, "contains", "contains"))
