#
# Copyright (c) Oak Ridge National Laboratory.
#
# This file is part of Myna. For details, see the top-level license
# at https://github.com/ORNL-MDF/Myna/LICENSE.md.
#
# License: 3-clause BSD, see https://opensource.org/licenses/BSD-3-Clause.
#
"""Tests for scan path position interpolation."""

import pytest

from myna.application.thesis.path import Path


def _load_path(tmp_path, rows):
    source = tmp_path / "Path.txt"
    source.write_text("Mode X(mm) Y(mm) Pmod tParam\n" + rows, encoding="utf-8")
    path = Path()
    path.loadData(source)
    return path


@pytest.mark.parametrize(
    "time,expected",
    [(0.0, [0.0, 0.0]), (0.5, [1.5, 2.0]), (1.0, [3.0, 4.0]), (2.0, [3.0, 4.0])],
)
def test_location_on_single_vector_and_after_end(tmp_path, time, expected):
    path = _load_path(tmp_path, "0 3.0 4.0 1 0.005\n")
    location, index = path.getLocation(time)
    assert location == pytest.approx(expected)
    assert index == 0


@pytest.mark.parametrize(
    "time,expected,index",
    [
        (0.25, [1.0, 2.0], 0),
        (0.5, [1.0, 2.0], 0),
        (1.0, [2.5, 4.0], 1),
        (1.5, [4.0, 6.0], 1),
        (2.0, [4.0, 6.0], 1),
    ],
)
def test_location_during_dwell_and_final_vector(tmp_path, time, expected, index):
    path = _load_path(tmp_path, "1 1.0 2.0 0 0.5\n0 4.0 6.0 1 0.005\n")
    location, actual_index = path.getLocation(time)
    assert location == pytest.approx(expected)
    assert actual_index == index
