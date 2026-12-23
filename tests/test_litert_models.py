"""LiteRT-LM model discovery, alias resolution, and CLI wrapper tests."""

from __future__ import annotations

import subprocess

import pytest

from buddhi.runtime.litert_models import (
    InstalledModel,
    ModelResolutionError,
    normalize_model_key,
    parse_litert_list_output,
    resolve_model_id,
)

SAMPLE_LIST_OUTPUT = """\
C:\\Python310\\lib\\site-packages\\litert_lm_cli\\main.py:22: FutureWarning: deprecated
  import litert_lm
WARNING: litert-lm-cli support for Python 3.10 and older is deprecated.
Listing models in: C:\\Users\\Buddhi\\.litert-lm\\models
ID                               SIZE            MODIFIED
embeddinggemma-2-740m.litertlm   462.2 MB        2026-12-01 18:40:46
gemma4-e2b                       2.4 GB          2026-07-08 11:31:03
gemma4-e4b                       3.4 GB          2026-05-20 20:07:02
"""


def test_parse_litert_list_output() -> None:
    models = parse_litert_list_output(SAMPLE_LIST_OUTPUT)
    assert [m.id for m in models] == [
        "embeddinggemma-2-740m.litertlm",
        "gemma4-e2b",
        "gemma4-e4b",
    ]
    assert models[2].size == "3.4 GB"
    assert models[2].modified == "2026-05-20 20:07:02"


def test_normalize_model_key_strips_separators_suffix_and_it() -> None:
    assert normalize_model_key("gemma-4-E4B-it.litertlm") == "gemma4e4b"
    assert normalize_model_key("gemma4-e4b") == "gemma4e4b"
    assert normalize_model_key("GEMMA_4_E4B_IT") == "gemma4e4b"
    assert normalize_model_key("embeddinggemma-2-740m.litertlm") == "embeddinggemma2740m"


def test_resolve_model_id_matches_alias() -> None:
    installed = parse_litert_list_output(SAMPLE_LIST_OUTPUT)
    assert resolve_model_id("gemma-4-E4B-it.litertlm", installed) == "gemma4-e4b"
    assert resolve_model_id("gemma-4-E4B-it", installed) == "gemma4-e4b"
    assert resolve_model_id("gemma4-e4b", installed) == "gemma4-e4b"
    assert resolve_model_id("gemma4-e2b", installed) == "gemma4-e2b"


def test_resolve_model_id_single_family_fallback() -> None:
    installed = [InstalledModel(id="gemma4-e4b", size="3.4 GB", modified="2026-05-20 20:07:02")]
    assert resolve_model_id("gemma4-e4b-instruct", installed) == "gemma4-e4b"


def test_resolve_model_id_ambiguous_or_missing_raises_with_choices() -> None:
    installed = parse_litert_list_output(SAMPLE_LIST_OUTPUT)
    with pytest.raises(ModelResolutionError, match="gemma4-e4b"):
        resolve_model_id("llama-3-8b", installed)


def test_resolve_model_id_empty_list_raises() -> None:
    with pytest.raises(ModelResolutionError, match="litert-lm import"):
        resolve_model_id("gemma-4-E4B-it", [])


def test_cli_wrappers_pass_expected_args(monkeypatch: pytest.MonkeyPatch) -> None:
    from buddhi.runtime import litert_models

    calls: list[tuple[str, ...]] = []

    def fake_runner(*args: str, timeout_s: float = 120.0) -> subprocess.CompletedProcess[str]:
        calls.append(args)
        return subprocess.CompletedProcess(args, 0, stdout=SAMPLE_LIST_OUTPUT, stderr="")

    found = litert_models.list_installed(fake_runner)
    assert len(found) == 3
    litert_models.describe_model(fake_runner, "gemma4-e4b")
    litert_models.delete_model(fake_runner, "gemma4-e2b")
    litert_models.rename_model(fake_runner, "old", "new")
    litert_models.import_model(fake_runner, "gemma4-e4b.litertlm", repo="org/repo")

    assert calls[0] == ("list",)
    assert calls[1] == ("describe", "gemma4-e4b")
    assert calls[2] == ("delete", "gemma4-e2b")
    assert calls[3] == ("rename", "old", "new")
    assert calls[4] == ("import", "--from-huggingface-repo=org/repo", "gemma4-e4b.litertlm")
