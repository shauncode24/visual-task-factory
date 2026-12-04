"""Tests for vtf.core.versions."""

from __future__ import annotations

from vtf.core.versions import GENERATOR_VERSION, RENDERER_VERSION, library_versions


def test_version_constants() -> None:
    assert GENERATOR_VERSION == "1.0"
    assert RENDERER_VERSION == "1.0"


def test_library_versions_returns_expected_keys() -> None:
    versions = library_versions()
    assert isinstance(versions, dict)
    expected_keys = {"matplotlib", "numpy", "shapely", "pillow", "opencv"}
    assert set(versions.keys()) == expected_keys
    for key, val in versions.items():
        assert isinstance(val, str) and val, f"Missing version for {key}"
