"""How much a model holds, by its name, when the provider doesn't say."""
import json

import pytest

from primnox2.context import service
from primnox2.models import context_probe, gateway, windows


@pytest.fixture(autouse=True)
def _nobody_says(monkeypatch):
    monkeypatch.setattr(context_probe, "detected", lambda *a, **k: None)


def _cloud(model, base="https://api.deepseek.com/v1", on_device=False):
    return gateway.OpenAICompatProvider(base, "", model, on_device=on_device, needs_key=False)


def test_a_model_of_a_million_is_not_given_48000(monkeypatch):
    # The report, 2026-12-23: "context defaulted to 48k on 1m one".
    provider = _cloud("deepseek-v4.1-flash-1214")
    monkeypatch.setattr(service, "provider_for", lambda *_: (provider, "deepseek-v4.1-flash-1214"))
    assert gateway.context_window_info(provider, "deepseek-v4.1-flash-1214") == (1_048_576, "estimate")
    assert service.budget_for_model() == int(1_048_576 * 0.75)


@pytest.mark.parametrize("model, tokens", [
    ("anthropic/claude-opus-5.6", 1_000_000),       # one model, as each provider spells it
    ("claude-opus-5-6", 1_000_000),
    ("claude-haiku-4-5-20251001", 200_000),
    ("deepseek-ai/DeepSeek-V4-Pro", 1_048_576),
    ("z-ai/glm-5.4:free", 1_048_576),
    ("cx/gpt-5.5", 1_050_000),
    ("deepseek-v4.1-flash-0110", 1_048_576),        # newer than the file: its closest relatives
    ("gpt-6.9", 1_050_000),
])
def test_known_names(model, tokens):
    assert windows.by_name(model) == tokens


@pytest.mark.parametrize("model", ["my-model", "deepseek-reasoner", "gpt-4-turbo", "claude-opus-7", "", "7b"])
def test_a_name_that_says_too_little_is_left_to_the_family(model):
    # GPT-4 Turbo holds 128,000: GPT-4.1, which holds a million, is no relative of it.
    assert windows.by_name(model) is None


def test_every_model_openrouter_lists_is_found_and_none_is_overstated():
    table = json.loads(windows.FILE.read_text(encoding="utf-8"))
    assert len(table) > 200
    assert all(windows.by_name(name) == size and 1024 <= size <= 20_000_000 for name, size in table.items())


def test_a_model_on_this_computer_keeps_the_cautious_guess():
    # LM Studio loads Qwen at what fits the memory and drops the rest unsaid.
    provider = _cloud("qwen3.5-9b", "http://127.0.0.1:1234/v1", on_device=True)
    assert gateway.context_window_info(provider, "qwen3.5-9b") == (32_768, "estimate")


def test_omniroute_is_on_this_computer_and_its_models_are_not():
    provider = _cloud("ds/deepseek-v4.1-flash", "http://127.0.0.1:20128/v1", on_device=False)
    assert gateway.context_window_for(provider, "ds/deepseek-v4.1-flash") == 1_048_576


def test_without_the_file_the_family_answers(monkeypatch, tmp_path):
    monkeypatch.setattr(windows, "FILE", tmp_path / "gone.json")
    windows._table.cache_clear(), windows.by_name.cache_clear()
    try:
        assert gateway.context_window_for(_cloud("claude-opus-5-6"), "claude-opus-5-6") == 200_000
    finally:
        monkeypatch.undo()
        windows._table.cache_clear(), windows.by_name.cache_clear()
