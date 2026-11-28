"""Verify the existing analysis with deterministic synthetic surfaces."""

from math import sqrt

import pytest

from analysis import analyze_measurement, calculate_average, calculate_std, calculate_thickness
from models import Measurement, Point


def test_core_calculations() -> None:
    """Surface statistics use Z and thickness is an absolute difference."""
    points = [Point(98, 1), Point(98, 3), Point(98, 5)]
    assert calculate_average(points) == 3
    assert calculate_std(points) == 2
    assert calculate_thickness(0.1, 0.3) == pytest.approx(0.2)


@pytest.mark.parametrize("electrode", ["REF", "PURE"])
def test_single_surface_electrode(electrode: str) -> None:
    """REF and PURE analyze five electrode points and six plastic points."""
    scan = Measurement("synthetic.csv", "S1", electrode, 1,
                       [Point(0, z) for z in [1] * 5 + [2] * 6])
    result = analyze_measurement(scan)
    assert (result.avg1, result.avg2, result.thickness1) == (1, 2, 1)
    assert (result.avg3, result.std3, result.thickness2, result.thickness3) == (None,) * 4


def test_ism_thicknesses() -> None:
    """ISM reports the top-to-plastic, bottom-to-plastic and top-to-bottom distances."""
    depths = [1, 2, 3, 4, 5] + [12] * 6 + [6, 7, 8, 9, 10]
    scan = Measurement("synthetic.csv", "S1", "ISM", 1,
                       [Point(x, z) for x, z in enumerate(depths)])
    result = analyze_measurement(scan)
    assert (result.avg1, result.avg2, result.avg3) == (3, 12, 8)
    assert (result.std1, result.std2, result.std3) == pytest.approx((sqrt(2.5), 0, sqrt(2.5)))
    assert (result.thickness1, result.thickness2, result.thickness3) == (9, 4, 5)
