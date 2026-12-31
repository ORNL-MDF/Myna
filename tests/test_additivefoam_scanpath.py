#
# Copyright (c) Oak Ridge National Laboratory.
#
# This file is part of Myna. For details, see the top-level license
# at https://github.com/ORNL-MDF/Myna/LICENSE.md.
#
# License: 3-clause BSD, see https://opensource.org/licenses/BSD-3-Clause.
#
"""Regression tests for layer-relative AdditiveFOAM scan timing."""

from unittest.mock import Mock

import pandas as pd
import pytest

from myna.application.additivefoam.additivefoam import AdditiveFOAM
from myna.application.additivefoam.path import convert_peregrine_scanpath


@pytest.mark.parametrize("initial_wait,expected_wait", [(0.0, 1e-8), (2.5, 2.5)])
def test_convert_scanpath_preserves_initial_wait(tmp_path, initial_wait, expected_wait):
    source = tmp_path / "source.txt"
    output = tmp_path / "output.txt"
    source.write_text(
        "Mode X(mm) Y(mm) Z(mm) Pmod tParam\n"
        f"1 0 1 0 0 {initial_wait}\n"
        "0 1 1 0 1 0.001\n"
        "1 1 1 0 0 0.25\n"
        "0 2 1 0 1 0.001\n",
        encoding="utf-8",
    )
    convert_peregrine_scanpath(source, output, power=150)
    df = pd.read_csv(output, sep=r"\s+")
    assert df["tParam"].tolist() == pytest.approx([expected_wait, 0.001, 0.25, 0.001])
    assert df["Power(W)"].tolist() == [0, 150, 0, 150]


@pytest.mark.parametrize("initial_wait", [0.0, 2.5])
@pytest.mark.parametrize(
    "bb_min,bb_max,relative_start,relative_end",
    [
        ([-0.0005, 0], [0.0005, 0.002], 0.0, 1.25),
        ([0.0015, 0], [0.0025, 0.002], 1.25, 2.25),
        ([-0.0005, 0], [0.0025, 0.002], 0.0, 2.25),
    ],
)
def test_region_times_include_initial_dwell(
    tmp_path, initial_wait, bb_min, bb_max, relative_start, relative_end
):
    source = tmp_path / "source.txt"
    source.write_text(
        "Mode X(mm) Y(mm) Z(mm) Pmod tParam\n"
        f"1 0 1 0 0 {initial_wait}\n"
        "0 1 1 0 1 0.001\n"
        "1 1 1 0 0 0.25\n"
        "0 2 1 0 1 0.001\n",
        encoding="utf-8",
    )
    constant = tmp_path / "constant"
    constant.mkdir()
    convert_peregrine_scanpath(source, constant / "scan.txt")
    app = object.__new__(AdditiveFOAM)
    app.update_start_and_end_times = Mock()
    app.update_region_start_and_end_times(
        str(tmp_path), {"bb_min": bb_min, "bb_max": bb_max}, "scan.txt"
    )
    app.update_start_and_end_times.assert_called_once_with(
        str(tmp_path),
        pytest.approx(initial_wait + relative_start),
        pytest.approx(initial_wait + relative_end),
    )
