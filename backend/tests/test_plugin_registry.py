"""Tests for vtf.core.plugin and vtf.core.registry."""

from __future__ import annotations

import pytest

from vtf.core import registry
from vtf.core.plugin import FamilyPlugin


class DummyPlugin:
    name = "dummy"
    subtypes = ["x"]
    factors: dict = {}
    knobs: dict = {}

    def sample_spec(self, subtype, difficulty, profile, seed, knobs=None): ...
    def render(self, spec, factors): ...
    def fidelity_check(self, spec, image_path): ...
    def question_templates(self, spec): ...
    def compute_answer(self, spec, q): ...
    def serialize_for_text(self, spec): ...


@pytest.fixture(autouse=True)
def isolated_registry(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(registry, "_PLUGINS", {})


def test_register_and_get() -> None:
    plugin = DummyPlugin()
    assert isinstance(plugin, FamilyPlugin)
    registry.register_plugin(plugin)
    registry.register_plugin(plugin)  # same instance is idempotent
    assert registry.get_plugin("dummy") is plugin


def test_duplicate_name_rejected() -> None:
    registry.register_plugin(DummyPlugin())
    with pytest.raises(ValueError):
        registry.register_plugin(DummyPlugin())


def test_unknown_name_and_non_plugin_rejected() -> None:
    with pytest.raises(KeyError):
        registry.get_plugin("missing")
    with pytest.raises(TypeError):
        registry.register_plugin(object())
