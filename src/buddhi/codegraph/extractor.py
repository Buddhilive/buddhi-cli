"""Multi-language AST/Tree-Sitter symbol, edge, import, call, and route extractor."""

from __future__ import annotations

import ast
import re
import threading
from pathlib import Path

from buddhi.codegraph.models import (
    ExtractedEdge,
    ExtractedNode,
    FileExtract,
    FileHashRecord,
    RawCall,
    RawImport,
    RawReference,
)
from buddhi.codegraph.noncode import extract_noncode
from buddhi.core.hashing import xxh3_bytes

# Thread-safe cache for tree-sitter-language-pack availability (fail-fast offline)
_TS_LOCK = threading.Lock()
_TS_LANG_CACHE: dict[str, object | None] = {}
_TS_OFFLINE_TRIPPED = False

_HTTP_CALL_OBJECTS: frozenset[str] = frozenset(
    {"requests", "httpx", "urllib", "aiohttp", "fetch", "axios", "http", "got", "superagent"}
)
_HTTP_METHODS: frozenset[str] = frozenset(
    {"get", "post", "put", "patch", "delete", "head", "options", "request"}
)
_ROUTE_DECORATORS: frozenset[str] = frozenset(
    {"get", "post", "put", "patch", "delete", "route", "api_route", "websocket", "endpoint"}
)
_PYTHON_BUILTINS: frozenset[str] = frozenset(
    {
        "abs",
        "all",
        "any",
        "bool",
        "bytes",
        "chr",
        "dict",
        "dir",
        "enumerate",
        "filter",
        "float",
        "getattr",
        "hasattr",
        "hash",
        "id",
        "int",
        "isinstance",
        "issubclass",
        "iter",
        "len",
        "list",
        "map",
        "max",
        "min",
        "next",
        "object",
        "open",
        "ord",
        "print",
        "range",
        "repr",
        "reversed",
        "round",
        "set",
        "setattr",
        "sorted",
        "str",
        "sum",
        "super",
        "tuple",
        "type",
        "vars",
        "zip",
    }
)

# Multi-language fallback regexes (used when Tree-Sitter grammar is unavailable offline)
_GENERIC_IMPORT_RE = re.compile(
    r"""^\s*(?:import|from|use|require\s*\(|#include)\s+['"<]?([A-Za-z0-9_./:@-]+)""",
    re.MULTILINE,
)
_GENERIC_CLASS_RE = re.compile(
    r"^\s*(?:export\s+)?(?:default\s+)?(?:abstract\s+|pub(?:\([^)]*\))?\s+|public\s+|private\s+|internal\s+|protected\s+)?"
    r"(class|interface|struct|enum|trait|type|record)\s+([A-Za-z_][A-Za-z0-9_]*)"
    r"(?:\s+(?:extends|implements|:)\s+([A-Za-z0-9_.,\s<>]+))?",
    re.MULTILINE,
)
_GENERIC_FUNC_RE = re.compile(
    r"^\s*(?:export\s+)?(?:default\s+)?(?:pub(?:\([^)]*\))?\s+|public\s+|private\s+|protected\s+|static\s+|virtual\s+|override\s+)?"
    r"(?:(async)\s+)?(?:function\*?|def|func(?:\s*\([^)]*\))?|fn|fun)\s+([A-Za-z_][A-Za-z0-9_]*)\s*\(",
    re.MULTILINE,
)
_GENERIC_CALL_RE = re.compile(
    r"(?<![A-Za-z0-9_])(?:([A-Za-z_][A-Za-z0-9_]*)\.)?([A-Za-z_][A-Za-z0-9_]*)\s*\("
)
_GENERIC_ROUTE_RE = re.compile(
    r"""(?:app|router|server|bp|gin|mux|r)\.(get|post|put|patch|delete|route|handle|use)\s*\(\s*['"`]([^'"`]+)['"`]""",
    re.IGNORECASE,
)
_GENERIC_THROW_RE = re.compile(r"\b(?:throw|raise|panic!)\s+(?:new\s+)?([A-Za-z_][A-Za-z0-9_]*)")
_GENERIC_KEYWORDS: frozenset[str] = frozenset(
    {
        "if",
        "for",
        "while",
        "switch",
        "catch",
        "return",
        "new",
        "sizeof",
        "typeof",
        "func",
        "function",
        "def",
        "fn",
        "class",
        "import",
        "from",
        "export",
        "await",
        "async",
        "match",
        "else",
        "elif",
    }
)


def _try_get_ts_language(language: str) -> object | None:
    """Attempt to load a cached Tree-Sitter grammar via `tree-sitter-language-pack`.

    Opt-in (`BUDDHI_TREESITTER_PACK=1`) by default on Windows because lazy grammar
    downloads in v2.x can fail offline or fault inside restricted environments.
    """
    global _TS_OFFLINE_TRIPPED
    import os

    if os.environ.get("BUDDHI_TREESITTER_PACK", "").strip().lower() not in {
        "1",
        "true",
        "yes",
        "on",
    }:
        return None
    with _TS_LOCK:
        if _TS_OFFLINE_TRIPPED:
            return None
        if language in _TS_LANG_CACHE:
            return _TS_LANG_CACHE[language]
        try:
            import tree_sitter_language_pack as tslp

            lang_obj = tslp.get_language(language)
            _TS_LANG_CACHE[language] = lang_obj
            return lang_obj
        except Exception as exc:
            msg = str(exc).lower()
            if "download" in msg or "certificate" in msg or "network" in msg or "connect" in msg:
                _TS_OFFLINE_TRIPPED = True
            _TS_LANG_CACHE[language] = None
            return None


def _sig_line(lines: list[str], line_no: int) -> str:
    if 1 <= line_no <= len(lines):
        return lines[line_no - 1].strip()[:180]
    return ""


def extract_file(file_path: Path, rel_path: str, language: str) -> FileExtract:
    """Extract typed nodes, edges, imports, calls, references, and content hash for a file."""
    try:
        raw_bytes = file_path.read_bytes()
        stat = file_path.stat()
    except OSError:
        return FileExtract(file_path=rel_path, language=language)

    digest = xxh3_bytes(raw_bytes)
    hash_rec = FileHashRecord(
        file_path=rel_path,
        content_hash=digest,
        mtime_ns=stat.st_mtime_ns,
        size_bytes=stat.st_size,
        language=language,
    )
    source = raw_bytes.decode("utf-8", errors="replace")
    lines = source.splitlines()
    file_id = f"file:{rel_path}"

    result = FileExtract(
        file_path=rel_path,
        language=language,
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
        ],
        hash_record=hash_rec,
    )

    if extract_noncode(source, file_id, rel_path, language, lines, result):
        return result

    if language == "python":
        try:
            tree = ast.parse(source, filename=rel_path)
            _extract_python_ast(tree, file_id, rel_path, lines, result)
            return result
        except SyntaxError:
            # Fall through to generic extractor on partial/invalid syntax
            pass

    ts_lang = _try_get_ts_language(language)
    if ts_lang is not None:
        if _extract_with_treesitter(ts_lang, raw_bytes, file_id, rel_path, language, lines, result):
            return result

    _extract_generic_fallback(source, file_id, rel_path, language, lines, result)
    return result


def _extract_python_ast(
    tree: ast.AST,
    file_id: str,
    rel_path: str,
    lines: list[str],
    result: FileExtract,
) -> None:
    """Extract rich Python symbols, imports, inheritance, decorators, calls, types & routes."""
    module_name = rel_path.rsplit(".", 1)[0].replace("/", ".")
    if module_name.endswith(".__init__"):
        module_name = module_name[: -len(".__init__")]
    mod_id = f"module:{rel_path}"
    result.nodes.append(
        ExtractedNode(
            id=mod_id,
            kind="module",
            name=module_name.rsplit(".", 1)[-1],
            qualified_name=module_name,
            file_path=rel_path,
            language="python",
            start_line=1,
            end_line=max(1, len(lines)),
            parent_id=file_id,
        )
    )
    result.edges.append(ExtractedEdge(file_id, mod_id, "defines", "defines"))

    def _expr_name(node: ast.AST | None) -> str:
        if node is None:
            return ""
        if isinstance(node, ast.Name):
            return node.id
        if isinstance(node, ast.Attribute):
            left = _expr_name(node.value)
            return f"{left}.{node.attr}" if left else node.attr
        if isinstance(node, ast.Subscript):
            return _expr_name(node.value)
        return ""

    def _collect_type_refs(ann: ast.AST | None, source_id: str) -> None:
        if ann is None:
            return
        for sub in ast.walk(ann):
            if (
                isinstance(sub, ast.Name)
                and sub.id not in _PYTHON_BUILTINS
                and sub.id[:1].isupper()
            ):
                result.raw_refs.append(
                    RawReference(
                        source_id=source_id,
                        target_name=sub.id,
                        kind="uses_type",
                        file_path=rel_path,
                        line_no=getattr(sub, "lineno", 0),
                    )
                )

    def _collect_body_signals(body: list[ast.stmt], scope_id: str) -> None:
        seen_calls: set[tuple[str, str | None, bool]] = set()
        seen_throws: set[str] = set()
        for stmt in body:
            for node in ast.walk(stmt):
                if isinstance(node, ast.Call):
                    is_async = False
                    if isinstance(node.func, ast.Name):
                        callee = node.func.id
                        if callee in _PYTHON_BUILTINS:
                            continue
                        key: tuple[str, str | None, bool] = (callee, None, is_async)
                        if key not in seen_calls:
                            seen_calls.add(key)
                            result.raw_calls.append(
                                RawCall(
                                    source_id=scope_id,
                                    callee_name=callee,
                                    file_path=rel_path,
                                    line_no=node.lineno,
                                    is_async=is_async,
                                    is_http=callee in {"fetch"},
                                )
                            )
                    elif isinstance(node.func, ast.Attribute):
                        callee = node.func.attr
                        recv = _expr_name(node.func.value)
                        is_http = (
                            recv.split(".")[0] in _HTTP_CALL_OBJECTS and callee in _HTTP_METHODS
                        )
                        key = (callee, recv or None, is_http)
                        if key not in seen_calls:
                            seen_calls.add(key)
                            result.raw_calls.append(
                                RawCall(
                                    source_id=scope_id,
                                    callee_name=callee,
                                    file_path=rel_path,
                                    line_no=node.lineno,
                                    receiver=recv or None,
                                    is_http=is_http,
                                )
                            )
                elif isinstance(node, ast.Await) and isinstance(node.value, ast.Call):
                    call = node.value
                    if isinstance(call.func, ast.Name):
                        callee = call.func.id
                        if callee not in _PYTHON_BUILTINS:
                            result.raw_calls.append(
                                RawCall(
                                    source_id=scope_id,
                                    callee_name=callee,
                                    file_path=rel_path,
                                    line_no=call.lineno,
                                    is_async=True,
                                )
                            )
                    elif isinstance(call.func, ast.Attribute):
                        callee = call.func.attr
                        recv = _expr_name(call.func.value)
                        result.raw_calls.append(
                            RawCall(
                                source_id=scope_id,
                                callee_name=callee,
                                file_path=rel_path,
                                line_no=call.lineno,
                                is_async=True,
                                receiver=recv or None,
                                is_http=(
                                    recv.split(".")[0] in _HTTP_CALL_OBJECTS
                                    and callee in _HTTP_METHODS
                                ),
                            )
                        )
                elif isinstance(node, ast.Raise) and node.exc is not None:
                    exc_name = ""
                    if isinstance(node.exc, ast.Call):
                        exc_name = _expr_name(node.exc.func)
                    else:
                        exc_name = _expr_name(node.exc)
                    if exc_name and exc_name not in seen_throws:
                        seen_throws.add(exc_name)
                        result.raw_refs.append(
                            RawReference(
                                source_id=scope_id,
                                target_name=exc_name,
                                kind="throws",
                                file_path=rel_path,
                                line_no=node.lineno,
                            )
                        )

    def _inspect_decorators(
        decorators: list[ast.expr],
        owner_id: str,
        owner_name: str,
    ) -> None:
        for dec in decorators:
            dec_name = _expr_name(dec.func if isinstance(dec, ast.Call) else dec)
            if dec_name:
                result.raw_refs.append(
                    RawReference(
                        source_id=owner_id,
                        target_name=dec_name,
                        kind="decorates",
                        file_path=rel_path,
                        line_no=getattr(dec, "lineno", 0),
                    )
                )
            if isinstance(dec, ast.Call) and isinstance(dec.func, ast.Attribute):
                method = dec.func.attr.lower()
                if method in _ROUTE_DECORATORS and dec.args:
                    first = dec.args[0]
                    if isinstance(first, ast.Constant) and isinstance(first.value, str):
                        route_path = first.value
                        route_id = f"route:{rel_path}:{method.upper()}:{route_path}"
                        result.nodes.append(
                            ExtractedNode(
                                id=route_id,
                                kind="route",
                                name=f"{method.upper()} {route_path}",
                                qualified_name=f"{rel_path}::{method.upper()} {route_path}",
                                file_path=rel_path,
                                language="python",
                                start_line=dec.lineno,
                                end_line=dec.lineno,
                                parent_id=file_id,
                                signature=_sig_line(lines, dec.lineno),
                            )
                        )
                        result.edges.append(
                            ExtractedEdge(file_id, route_id, "contains", "contains")
                        )
                        result.edges.append(
                            ExtractedEdge(
                                route_id, owner_id, "calls", f"route_handler:{owner_name}"
                            )
                        )

    def _classify_python_class(stmt: ast.ClassDef) -> str:
        bases = {_expr_name(b).rsplit(".", 1)[-1] for b in stmt.bases}
        if bases & {"Enum", "IntEnum", "StrEnum", "Flag", "IntFlag"}:
            return "enum"
        if bases & {"Protocol", "ABC", "ABCMeta"}:
            return "interface"
        return "class"

    for stmt in getattr(tree, "body", []):
        if isinstance(stmt, ast.Import):
            for alias in stmt.names:
                result.raw_imports.append(
                    RawImport(
                        source_file_id=file_id,
                        file_path=rel_path,
                        module=alias.name,
                        alias=alias.asname,
                    )
                )
        elif isinstance(stmt, ast.ImportFrom):
            mod = stmt.module or ""
            for alias in stmt.names:
                result.raw_imports.append(
                    RawImport(
                        source_file_id=file_id,
                        file_path=rel_path,
                        module=mod,
                        symbol=alias.name if alias.name != "*" else None,
                        alias=alias.asname,
                        is_relative=(stmt.level or 0) > 0,
                    )
                )
        elif isinstance(stmt, ast.ClassDef):
            ckind = _classify_python_class(stmt)
            cid = f"{ckind}:{rel_path}:{stmt.name}"
            result.nodes.append(
                ExtractedNode(
                    id=cid,
                    kind=ckind,
                    name=stmt.name,
                    qualified_name=f"{rel_path}::{stmt.name}",
                    file_path=rel_path,
                    language="python",
                    start_line=stmt.lineno,
                    end_line=stmt.end_lineno or stmt.lineno,
                    parent_id=file_id,
                    signature=_sig_line(lines, stmt.lineno),
                )
            )
            result.edges.append(ExtractedEdge(file_id, cid, "contains", "contains"))
            _inspect_decorators(stmt.decorator_list, cid, stmt.name)
            for base in stmt.bases:
                bname = _expr_name(base)
                if bname:
                    result.raw_refs.append(
                        RawReference(
                            source_id=cid,
                            target_name=bname,
                            kind="inherits",
                            file_path=rel_path,
                            line_no=stmt.lineno,
                        )
                    )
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
                            signature=_sig_line(lines, item.lineno),
                        )
                    )
                    result.edges.append(ExtractedEdge(cid, mid, "contains", "contains"))
                    _inspect_decorators(item.decorator_list, mid, item.name)
                    _collect_type_refs(item.returns, mid)
                    for arg in item.args.args + item.args.kwonlyargs:
                        _collect_type_refs(arg.annotation, mid)
                    _collect_body_signals(item.body, mid)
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
                    signature=_sig_line(lines, stmt.lineno),
                )
            )
            result.edges.append(ExtractedEdge(file_id, fid, "contains", "contains"))
            _inspect_decorators(stmt.decorator_list, fid, stmt.name)
            _collect_type_refs(stmt.returns, fid)
            for arg in stmt.args.args + stmt.args.kwonlyargs:
                _collect_type_refs(arg.annotation, fid)
            _collect_body_signals(stmt.body, fid)
        elif isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name):
            ann_name = _expr_name(stmt.annotation)
            if ann_name == "TypeAlias" or stmt.target.id[:1].isupper():
                tid = f"type:{rel_path}:{stmt.target.id}"
                result.nodes.append(
                    ExtractedNode(
                        id=tid,
                        kind="type",
                        name=stmt.target.id,
                        qualified_name=f"{rel_path}::{stmt.target.id}",
                        file_path=rel_path,
                        language="python",
                        start_line=stmt.lineno,
                        end_line=stmt.end_lineno or stmt.lineno,
                        parent_id=file_id,
                        signature=_sig_line(lines, stmt.lineno),
                    )
                )
                result.edges.append(ExtractedEdge(file_id, tid, "defines", "defines"))


def _extract_with_treesitter(
    ts_lang: object,
    raw_bytes: bytes,
    file_id: str,
    rel_path: str,
    language: str,
    lines: list[str],
    result: FileExtract,
) -> bool:
    """Generic Tree-Sitter AST walker supporting multi-language symbol & call extraction."""
    try:
        from tree_sitter import Parser

        parser = Parser(ts_lang)  # type: ignore[arg-type]
        tree = parser.parse(raw_bytes)
        root = tree.root_node
    except Exception:
        return False

    class_types = {
        "class_declaration",
        "class_definition",
        "class_specifier",
        "struct_item",
        "struct_specifier",
        "type_spec",
    }
    iface_types = {"interface_declaration", "trait_item", "protocol_declaration"}
    enum_types = {"enum_declaration", "enum_item", "enum_specifier"}
    type_types = {"type_alias_declaration", "type_declaration", "type_definition"}
    func_types = {
        "function_declaration",
        "function_definition",
        "function_item",
        "arrow_function",
        "generator_function_declaration",
    }
    method_types = {"method_definition", "method_declaration", "method_elem"}
    import_types = {"import_statement", "import_declaration", "use_declaration"}
    call_types = {"call_expression", "call", "invocation_expression"}

    def _node_name(node: object) -> str:
        name_node = getattr(node, "child_by_field_name", lambda _: None)("name")
        if name_node is not None:
            return bytes(name_node.text).decode("utf-8", errors="replace").strip()
        return ""

    def _walk(node: object, parent_id: str) -> None:
        ntype = str(getattr(node, "type", ""))
        start_line = int(getattr(node, "start_point", (0, 0))[0]) + 1
        end_line = int(getattr(node, "end_point", (0, 0))[0]) + 1
        next_parent = parent_id

        if ntype in class_types | iface_types | enum_types | type_types:
            name = _node_name(node)
            if name:
                kind = (
                    "interface"
                    if ntype in iface_types
                    else "enum"
                    if ntype in enum_types
                    else "type"
                    if ntype in type_types
                    else "class"
                )
                nid = f"{kind}:{rel_path}:{name}"
                result.nodes.append(
                    ExtractedNode(
                        id=nid,
                        kind=kind,
                        name=name,
                        qualified_name=f"{rel_path}::{name}",
                        file_path=rel_path,
                        language=language,
                        start_line=start_line,
                        end_line=end_line,
                        parent_id=parent_id,
                        signature=_sig_line(lines, start_line),
                    )
                )
                result.edges.append(ExtractedEdge(parent_id, nid, "contains", "contains"))
                next_parent = nid
        elif ntype in func_types | method_types:
            name = _node_name(node)
            if name:
                kind = "method" if ntype in method_types or parent_id != file_id else "function"
                nid = f"{kind}:{rel_path}:{name}:{start_line}"
                result.nodes.append(
                    ExtractedNode(
                        id=nid,
                        kind=kind,
                        name=name,
                        qualified_name=f"{rel_path}::{name}",
                        file_path=rel_path,
                        language=language,
                        start_line=start_line,
                        end_line=end_line,
                        parent_id=parent_id,
                        signature=_sig_line(lines, start_line),
                    )
                )
                result.edges.append(ExtractedEdge(parent_id, nid, "contains", "contains"))
                next_parent = nid
        elif ntype in import_types:
            txt = bytes(getattr(node, "text", b"")).decode("utf-8", errors="replace")
            m = _GENERIC_IMPORT_RE.search(txt)
            if m:
                result.raw_imports.append(
                    RawImport(source_file_id=file_id, file_path=rel_path, module=m.group(1))
                )
        elif ntype in call_types:
            fn_node = getattr(node, "child_by_field_name", lambda _: None)("function")
            if fn_node is not None:
                raw_fn = bytes(fn_node.text).decode("utf-8", errors="replace").strip()
                parts = raw_fn.rsplit(".", 1)
                callee = parts[-1]
                recv = parts[0] if len(parts) == 2 else None
                if callee and callee not in _GENERIC_KEYWORDS:
                    result.raw_calls.append(
                        RawCall(
                            source_id=parent_id,
                            callee_name=callee,
                            file_path=rel_path,
                            line_no=start_line,
                            receiver=recv,
                            is_http=bool(
                                (recv and recv.split(".")[0] in _HTTP_CALL_OBJECTS)
                                and callee in _HTTP_METHODS
                            ),
                        )
                    )

        for child in getattr(node, "children", ()):
            _walk(child, next_parent)

    _walk(root, file_id)
    return True


def _extract_generic_fallback(
    source: str,
    file_id: str,
    rel_path: str,
    language: str,
    lines: list[str],
    result: FileExtract,
) -> None:
    """Offline structural fallback extractor for non-Python languages."""
    for m in _GENERIC_IMPORT_RE.finditer(source):
        mod = m.group(1).strip()
        if mod:
            result.raw_imports.append(
                RawImport(source_file_id=file_id, file_path=rel_path, module=mod)
            )

    seen_ids: set[str] = {n.id for n in result.nodes}
    for m in _GENERIC_CLASS_RE.finditer(source):
        raw_kind = m.group(1).lower()
        name = m.group(2)
        bases_raw = m.group(3) or ""
        kind = (
            "interface"
            if raw_kind in {"interface", "trait"}
            else "enum"
            if raw_kind == "enum"
            else "type"
            if raw_kind == "type"
            else "class"
        )
        line_no = source.count("\n", 0, m.start()) + 1
        nid = f"{kind}:{rel_path}:{name}"
        if nid not in seen_ids:
            seen_ids.add(nid)
            result.nodes.append(
                ExtractedNode(
                    id=nid,
                    kind=kind,
                    name=name,
                    qualified_name=f"{rel_path}::{name}",
                    file_path=rel_path,
                    language=language,
                    start_line=line_no,
                    end_line=line_no,
                    parent_id=file_id,
                    signature=_sig_line(lines, line_no),
                )
            )
            result.edges.append(ExtractedEdge(file_id, nid, "contains", "contains"))
            for b in re.split(r"[,\s]+", bases_raw.strip()):
                b_clean = b.split("<", 1)[0].strip()
                if b_clean and b_clean[:1].isalpha():
                    ref_kind = "implements" if "implements" in m.group(0) else "inherits"
                    result.raw_refs.append(
                        RawReference(
                            source_id=nid,
                            target_name=b_clean,
                            kind=ref_kind,
                            file_path=rel_path,
                            line_no=line_no,
                        )
                    )

    for m in _GENERIC_FUNC_RE.finditer(source):
        is_async = bool(m.group(1))
        name = m.group(2)
        if name in _GENERIC_KEYWORDS:
            continue
        line_no = source.count("\n", 0, m.start()) + 1
        nid = f"func:{rel_path}:{name}"
        if nid not in seen_ids:
            seen_ids.add(nid)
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
                    signature=_sig_line(lines, line_no),
                )
            )
            result.edges.append(ExtractedEdge(file_id, nid, "contains", "contains"))
            if is_async:
                result.raw_calls.append(
                    RawCall(source_id=file_id, callee_name=name, file_path=rel_path, is_async=True)
                )

    for m in _GENERIC_ROUTE_RE.finditer(source):
        method = m.group(1).upper()
        rpath = m.group(2)
        line_no = source.count("\n", 0, m.start()) + 1
        rid = f"route:{rel_path}:{method}:{rpath}"
        if rid not in seen_ids:
            seen_ids.add(rid)
            result.nodes.append(
                ExtractedNode(
                    id=rid,
                    kind="route",
                    name=f"{method} {rpath}",
                    qualified_name=f"{rel_path}::{method} {rpath}",
                    file_path=rel_path,
                    language=language,
                    start_line=line_no,
                    end_line=line_no,
                    parent_id=file_id,
                    signature=_sig_line(lines, line_no),
                )
            )
            result.edges.append(ExtractedEdge(file_id, rid, "contains", "contains"))

    # Light call & throw scan scoped to file_id (bounded to keep graphs crisp)
    seen_calls: set[str] = set()
    for m in _GENERIC_CALL_RE.finditer(source):
        recv, callee = m.group(1), m.group(2)
        if callee in _GENERIC_KEYWORDS or callee in seen_calls or len(seen_calls) >= 80:
            continue
        seen_calls.add(callee)
        is_http = bool(
            recv and recv.split(".")[0] in _HTTP_CALL_OBJECTS and callee in _HTTP_METHODS
        )
        result.raw_calls.append(
            RawCall(
                source_id=file_id,
                callee_name=callee,
                file_path=rel_path,
                receiver=recv,
                is_http=is_http,
            )
        )

    for m in _GENERIC_THROW_RE.finditer(source):
        exc = m.group(1)
        if exc and exc not in _GENERIC_KEYWORDS:
            result.raw_refs.append(
                RawReference(source_id=file_id, target_name=exc, kind="throws", file_path=rel_path)
            )
