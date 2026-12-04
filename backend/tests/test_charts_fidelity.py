"""Tests for vtf.plugins.charts.fidelity."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from vtf.core.schemas import ChartSpec, Difficulty, FidelityReport, ProfileSpec
from vtf.plugins.charts import fidelity as f
from vtf.plugins.charts import renderer as r
from vtf.plugins.charts.generator import sample_spec

SUBTYPES = ["bar", "grouped_bar", "line", "pie"]


def make(
    subtype: str,
    difficulty: Difficulty = Difficulty.MEDIUM,
    seed: int = 11,
    characteristics: list[str] | None = None,
) -> ChartSpec:
    profile = ProfileSpec(characteristics=characteristics or [])
    return sample_spec(subtype, difficulty, profile, seed)


def with_factors(spec: ChartSpec, **factors: str) -> ChartSpec:
    return spec.model_copy(update={"factors": {**spec.factors, **factors}})


def check(spec: ChartSpec, tmp_path: Path) -> FidelityReport:
    return f.fidelity_check(spec, r.render(spec, {}, tmp_path).path)


def failures(report: FidelityReport) -> list[str]:
    bad = [
        f"{i.item}: expected {i.expected}, measured {i.measured}"
        for i in report.errors
        if i.error is None or i.error > report.tolerance[i.metric]
    ]
    return bad + report.notes


def change_value(spec: ChartSpec, index: int, delta: float) -> ChartSpec:
    name = next(iter(spec.series))
    values = list(spec.series[name])
    values[index] += delta
    return spec.model_copy(update={"series": {**spec.series, name: values}})


def test_calibration_is_returned_with_the_render(tmp_path: Path) -> None:
    spec = make("bar")
    cal = r.render(spec, {}, tmp_path).calibration
    assert cal == f.calibrate(spec)
    assert (cal.y_lower, cal.y_upper) == (spec.y_min, spec.y_max)
    assert 0 < cal.left < cal.right < 800 and 0 < cal.top < cal.bottom < 600
    assert f.pixel_to_value(cal, f.y_to_pixel(cal, 123.0)) == pytest.approx(123.0)


@pytest.mark.parametrize("subtype", SUBTYPES)
@pytest.mark.parametrize("difficulty", list(Difficulty))
def test_clean_renders_pass(subtype: str, difficulty: Difficulty, tmp_path: Path) -> None:
    for seed in range(12):
        report = check(make(subtype, difficulty, seed), tmp_path)
        assert report.passed, (seed, failures(report))


def test_every_bar_is_detected() -> None:
    for subtype in ("bar", "grouped_bar"):
        spec = make(subtype, Difficulty.HARD)
        pixels = np.asarray(r.figure_to_image(r.build_figure(spec)))
        found, problems = f.detect_bars(spec, pixels, f.calibrate(spec))
        assert problems == []
        assert len(found) == len(spec.series) * len(spec.categories)


@pytest.mark.parametrize("subtype", ["bar", "grouped_bar", "line"])
@pytest.mark.parametrize("name", ["zero_value", "negative_value", "one_extreme_value"])
def test_awkward_values_pass(subtype: str, name: str, tmp_path: Path) -> None:
    for seed in range(6):
        report = check(make(subtype, Difficulty.MEDIUM, seed, [name]), tmp_path)
        assert report.passed, (seed, failures(report))


@pytest.mark.parametrize("subtype", SUBTYPES)
def test_every_applicable_factor_variant_passes(subtype: str, tmp_path: Path) -> None:
    for seed in range(6):
        base = make(subtype, Difficulty.HARD, seed)
        for name, subtypes in r.FACTOR_SUBTYPES.items():
            if subtype not in subtypes:
                continue
            variant = with_factors(base, **{name: r.FACTORS[name][1]})
            assert f.same_data(base, variant)
            report = check(variant, tmp_path)
            assert report.passed, (seed, name, failures(report))


def test_degraded_image_of_other_data_fails(tmp_path: Path) -> None:
    spec = with_factors(make("bar"), degrade="downscale_jpeg")
    image = r.render(change_value(spec, 0, 40), {}, tmp_path).path
    report = f.fidelity_check(spec, image)
    assert not report.passed
    assert any("does not match" in note for note in report.notes)


@pytest.mark.parametrize("subtype", SUBTYPES)
def test_image_of_different_data_fails(subtype: str, tmp_path: Path) -> None:
    spec = make(subtype)
    image = r.render(change_value(spec, 1, 30), {}, tmp_path).path
    assert not f.fidelity_check(spec, image).passed


def test_shifted_bar_fails(tmp_path: Path) -> None:
    spec = make("bar")
    result = r.render(spec, {}, tmp_path)
    pixels = f.load_rgb(result.path).copy()
    cal = result.calibration
    centre = round(f.x_to_pixel(cal, 2))
    columns = slice(centre - 15, centre + 15)
    rows = slice(int(cal.top) + 20, int(cal.bottom) - 2)
    region = pixels[rows, columns].copy()
    pixels[rows, columns] = np.roll(region, -20, axis=0)
    corrupted = tmp_path / "corrupted.png"
    Image.fromarray(pixels).save(corrupted)

    assert f.fidelity_check(spec, result.path).passed
    report = f.fidelity_check(spec, corrupted)
    assert not report.passed
    assert any(spec.categories[2] in line for line in failures(report))


def test_extra_and_missing_elements_fail(tmp_path: Path) -> None:
    spec = make("bar")
    result = r.render(spec, {}, tmp_path)
    cal = result.calibration
    for name, colour, centre in [
        ("missing", (255, 255, 255), f.x_to_pixel(cal, 0)),
        ("extra", (31, 119, 180), f.x_to_pixel(cal, 0.5)),
    ]:
        pixels = f.load_rgb(result.path).copy()
        half = 30 if name == "missing" else 4
        width = slice(round(centre) - half, round(centre) + half)
        if name == "missing":
            pixels[int(cal.top) : int(cal.bottom), width] = colour
        else:
            wide = slice(round(centre) - 3, round(centre) + 3)
            pixels[int(cal.top) + 5 : int(cal.top) + 60, wide] = colour
            pixels[int(cal.top) + 5 : int(cal.top) + 60, slice(150, 185)] = colour
        corrupted = tmp_path / f"{name}.png"
        Image.fromarray(pixels).save(corrupted)
        assert not f.fidelity_check(spec, corrupted).passed, name


def test_wrong_size_image_fails(tmp_path: Path) -> None:
    path = tmp_path / "small.png"
    Image.new("RGB", (100, 100), "white").save(path)
    assert not f.fidelity_check(make("bar"), path).passed


@pytest.mark.parametrize("gap", [50, 12, 5, 2, 1])
def test_staircase_gaps_are_resolvable(gap: float, tmp_path: Path) -> None:
    for seed in range(10):
        spec = sample_spec(
            "bar", Difficulty.MEDIUM, ProfileSpec(), seed, knobs={"top2_gap_pct": gap}
        )
        image = r.render(spec, {}, tmp_path).path
        assert f.fidelity_check(spec, image).passed
        report = f.knob_resolution_check(spec, image)
        assert report.passed, (seed, report.notes)


def test_one_percent_gap_on_a_stretched_axis_is_rejected(tmp_path: Path) -> None:
    spec = sample_spec(
        "bar", Difficulty.MEDIUM, ProfileSpec(), 3, knobs={"top2_gap_pct": 1}
    )
    stretched = spec.model_copy(update={"y_max": spec.y_max * 6})
    report = f.knob_resolution_check(stretched, r.render(stretched, {}, tmp_path).path)
    assert not report.passed
    assert any("below render resolution" in note for note in report.notes)
