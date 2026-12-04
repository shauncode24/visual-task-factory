"""Tests for vtf.plugins.charts.renderer."""

from __future__ import annotations

import colorsys
import hashlib
from itertools import combinations
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from vtf.core.schemas import ChartSpec, Difficulty, ProfileSpec
from vtf.plugins.charts import renderer as r
from vtf.plugins.charts.generator import sample_spec

SUBTYPES = ["bar", "grouped_bar", "line", "pie"]


def make(subtype: str, difficulty: Difficulty = Difficulty.EASY, seed: int = 7) -> ChartSpec:
    return sample_spec(subtype, difficulty, ProfileSpec(), seed)


def pixels(spec: ChartSpec, tmp_path: Path, **factors: str) -> np.ndarray:
    with Image.open(r.render(spec, factors, tmp_path).path) as image:
        return np.asarray(image, dtype=int)


@pytest.mark.parametrize("subtype", SUBTYPES)
@pytest.mark.parametrize("difficulty", list(Difficulty))
def test_renders_have_fixed_size_and_are_readable(
    subtype: str, difficulty: Difficulty, tmp_path: Path
) -> None:
    for seed in range(4):
        spec = make(subtype, difficulty, seed)
        result = r.render(spec, {}, tmp_path)
        assert (result.width, result.height) == (800, 600)
        assert r.check_readability(r.build_figure(spec)) == []


def test_file_is_named_by_hash_without_metadata(tmp_path: Path) -> None:
    result = r.render(make("bar"), {}, tmp_path)
    path = Path(result.path)
    assert path.stem == result.sha256 == hashlib.sha256(path.read_bytes()).hexdigest()
    with Image.open(path) as image:
        assert image.info == {}
        assert not image.getexif()
        assert image.text == {}


def test_same_spec_gives_same_pixels(tmp_path: Path) -> None:
    spec = make("grouped_bar")
    assert r.render(spec, {}, tmp_path).sha256 == r.render(spec, {}, tmp_path).sha256


@pytest.mark.parametrize("subtype", SUBTYPES)
def test_every_applicable_factor_changes_the_image_only(subtype: str, tmp_path: Path) -> None:
    spec = make(subtype)
    before = spec.model_dump()
    clean = r.render(spec, {}, tmp_path).sha256
    for name, subtypes in r.FACTOR_SUBTYPES.items():
        level = r.FACTORS[name][1]
        if subtype in subtypes:
            assert r.render(spec, {name: level}, tmp_path).sha256 != clean, name
        else:
            with pytest.raises(ValueError):
                r.render(spec, {name: level}, tmp_path)
    assert spec.model_dump() == before


def test_value_labels_factor_removes_only_the_labels() -> None:
    spec = make("bar")
    shown, hidden = (r.render_bar(spec, {"value_labels": v}) for v in ("shown", "hidden"))
    assert len(shown.axes[0].texts) == len(spec.categories)
    assert len(hidden.axes[0].texts) == 0
    assert shown.axes[0].get_ylim() == hidden.axes[0].get_ylim()


def test_gridlines_factor_changes_only_the_plot_area(tmp_path: Path) -> None:
    spec = make("bar")
    on = pixels(spec, tmp_path, gridlines="on")
    off = pixels(spec, tmp_path, gridlines="off")
    rows, cols = np.nonzero((on != off).any(axis=2))
    assert rows.size
    assert cols.min() >= 0.12 * 800 - 2
    assert rows.min() >= (1 - 0.85) * 600 - 2 and rows.max() <= (1 - 0.19) * 600 + 2


@pytest.mark.parametrize("subtype", ["bar", "grouped_bar", "line"])
def test_baseline_factor_moves_the_lower_bound(subtype: str) -> None:
    spec = make(subtype)
    zero = r.build_figure(spec).axes[0].get_ylim()
    cut = r.build_figure(spec, {"baseline": "truncated"}).axes[0].get_ylim()
    assert zero[0] == 0
    assert 0 < cut[0] < min(min(v) for v in spec.series.values())
    assert cut[1] == zero[1]


def test_truncation_is_refused_when_data_reaches_zero() -> None:
    spec = sample_spec("bar", Difficulty.EASY, ProfileSpec(characteristics=["zero_value"]), 1)
    assert r.truncated_lower(spec) is None
    with pytest.raises(ValueError):
        r.render_bar(spec, {"baseline": "truncated"})


def test_negative_values_render_readably() -> None:
    profile = ProfileSpec(characteristics=["negative_value"])
    for subtype in ("bar", "grouped_bar", "line"):
        spec = sample_spec(subtype, Difficulty.MEDIUM, profile, 4)
        assert spec.y_min < 0
        assert r.check_readability(r.build_figure(spec)) == []


def test_palettes_are_different() -> None:
    def hues(palette: tuple[str, ...]) -> list[float]:
        rgb = [[int(c[i : i + 2], 16) / 255 for i in (1, 3, 5)] for c in palette]
        return [colorsys.rgb_to_hsv(*c)[0] * 360 for c in rgb]

    assert min(abs(a - b) for a, b in combinations(hues(r.DISTINCT_PALETTE), 2)) > 20
    assert max(hues(r.SIMILAR_PALETTE)) - min(hues(r.SIMILAR_PALETTE)) < 20
    for palette in (r.DISTINCT_PALETTE, r.SIMILAR_PALETTE, r.PIE_PALETTE):
        rgb = [np.array([int(c[i : i + 2], 16) for i in (1, 3, 5)]) for c in palette]
        assert min(np.linalg.norm(a - b) for a, b in combinations(rgb, 2)) > 40


def test_degrade_loses_detail_but_keeps_the_canvas(tmp_path: Path) -> None:
    spec = make("bar")
    clean = pixels(spec, tmp_path)
    degraded = pixels(spec, tmp_path, degrade="downscale_jpeg")
    assert degraded.shape == clean.shape
    assert np.abs(degraded - clean).mean() > 0.5


def test_grouped_bar_has_a_legend() -> None:
    spec = make("grouped_bar")
    legend = r.render_grouped_bar(spec).legends[0]
    assert [t.get_text() for t in legend.get_texts()] == list(spec.series)


def test_line_has_markers_at_every_data_point() -> None:
    spec = make("line", Difficulty.HARD)
    lines = r.render_line(spec).axes[0].get_lines()
    assert len(lines) == len(spec.series)
    for line, values in zip(lines, spec.series.values()):
        assert line.get_marker() == "o"
        assert list(line.get_ydata()) == values


def test_pie_shows_no_percentages_and_supports_donut(tmp_path: Path) -> None:
    spec = make("pie")
    texts = [t.get_text() for t in r.render_pie(spec).axes[0].texts]
    assert [t for t in texts if t] == spec.categories
    solid = r.render(spec, {"donut": "off"}, tmp_path).sha256
    assert r.render(spec, {"donut": "on"}, tmp_path).sha256 != solid


@pytest.mark.parametrize(("count", "rotation"), [(10, 0), (11, 45), (20, 45)])
def test_x_labels_rotate_from_eleven_categories(count: int, rotation: int) -> None:
    spec = sample_spec(
        "bar", Difficulty.HARD, ProfileSpec(), 3, knobs={"category_load": count}
    )
    figure = r.render_bar(spec)
    assert {t.get_rotation() for t in figure.axes[0].get_xticklabels()} == {rotation}
    assert r.check_readability(figure) == []


def test_clipped_and_crowded_renders_are_flagged() -> None:
    long_title = make("bar").model_copy(update={"title": "A very long title " * 10})
    assert any("clipped" in i for i in r.check_readability(r.render_bar(long_title)))

    base = make("bar")
    wide = base.model_copy(
        update={"categories": [f"Extremely long category {i}" for i in range(len(base.categories))]}
    )
    assert any("overlapping" in i for i in r.check_readability(r.render_bar(wide)))


def test_unknown_factor_or_level_raises() -> None:
    with pytest.raises(ValueError):
        r.render_bar(make("bar"), {"sparkles": "on"})
    with pytest.raises(ValueError):
        r.render_bar(make("bar"), {"gridlines": "maybe"})
