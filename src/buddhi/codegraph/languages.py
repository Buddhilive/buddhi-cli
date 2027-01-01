"""Supported languages (60+ extensions) and ignore rules for the code-graph scanner."""

from __future__ import annotations

from pathlib import Path

LANGUAGE_BY_SUFFIX: dict[str, str] = {
    ".py": "python",
    ".pyi": "python",
    ".pyw": "python",
    ".js": "javascript",
    ".jsx": "javascript",
    ".mjs": "javascript",
    ".cjs": "javascript",
    ".ts": "typescript",
    ".mts": "typescript",
    ".cts": "typescript",
    ".tsx": "tsx",
    ".go": "go",
    ".rs": "rust",
    ".java": "java",
    ".kt": "kotlin",
    ".kts": "kotlin",
    ".cs": "csharp",
    ".swift": "swift",
    ".c": "c",
    ".h": "c",
    ".cc": "cpp",
    ".cpp": "cpp",
    ".cxx": "cpp",
    ".hh": "cpp",
    ".hpp": "cpp",
    ".hxx": "cpp",
    ".rb": "ruby",
    ".php": "php",
    ".scala": "scala",
    ".sc": "scala",
    ".dart": "dart",
    ".lua": "lua",
    ".zig": "zig",
    ".ex": "elixir",
    ".exs": "elixir",
    ".erl": "erlang",
    ".hrl": "erlang",
    ".hs": "haskell",
    ".ml": "ocaml",
    ".mli": "ocaml",
    ".clj": "clojure",
    ".cljs": "clojure",
    ".groovy": "groovy",
    ".r": "r",
    ".jl": "julia",
    ".pl": "perl",
    ".pm": "perl",
    ".sh": "bash",
    ".bash": "bash",
    ".zsh": "bash",
    ".ps1": "powershell",
    ".sql": "sql",
    ".yaml": "yaml",
    ".yml": "yaml",
    ".md": "markdown",
    ".markdown": "markdown",
    ".vue": "vue",
    ".svelte": "svelte",
    ".astro": "astro",
    ".sol": "solidity",
    ".proto": "protobuf",
    ".graphql": "graphql",
    ".gql": "graphql",
    ".tf": "hcl",
    ".hcl": "hcl",
    ".nim": "nim",
    ".v": "v",
    ".d": "d",
    ".f90": "fortran",
    ".objc": "objc",
    ".m": "objc",
    ".mm": "objcpp",
}

IGNORED_DIRS: frozenset[str] = frozenset(
    {
        ".git",
        ".hg",
        ".svn",
        ".venv",
        "venv",
        "env",
        "node_modules",
        "__pycache__",
        ".buddhi",
        ".pytest_cache",
        ".mypy_cache",
        ".ruff_cache",
        ".tox",
        ".nox",
        ".next",
        ".nuxt",
        ".svelte-kit",
        "target",
        "dist",
        "build",
        "out",
        "coverage",
        "vendor",
        "temp",
    }
)


def detect_language(path: Path) -> str | None:
    """Return canonical language identifier for a source or config file path, or None."""
    name_low = path.name.casefold()
    if name_low == "dockerfile" or name_low.startswith("dockerfile."):
        return "dockerfile"
    return LANGUAGE_BY_SUFFIX.get(path.suffix.casefold())


def is_test_file(rel_path: str) -> bool:
    """Heuristic check for test files across major language ecosystems."""
    low = rel_path.replace("\\", "/").casefold()
    name = low.rsplit("/", 1)[-1]
    parts = set(low.split("/")[:-1])
    if parts & {"test", "tests", "__tests__", "spec", "specs"}:
        return True
    return name.startswith("test_") or name.endswith(
        (
            "_test.py",
            "_test.go",
            "_test.rs",
            ".test.ts",
            ".test.tsx",
            ".test.js",
            ".test.jsx",
            ".spec.ts",
            ".spec.tsx",
            ".spec.js",
            ".spec.jsx",
            "test.java",
            "tests.cs",
        )
    )
