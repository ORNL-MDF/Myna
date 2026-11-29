#
# Copyright (c) Oak Ridge National Laboratory.
#
# This file is part of Myna. For details, see the top-level license
# at https://github.com/ORNL-MDF/Myna/LICENSE.md.
#
# License: 3-clause BSD, see https://opensource.org/licenses/BSD-3-Clause.
#
"""Regression tests for inclusive constant-height scan path intervals."""

import polars as pl
import pytest

from myna.core.metadata.file_scanpath import Scanpath


@pytest.mark.parametrize(
    "heights,expected",
    [
        ([], []),
        ([0], [(0, 0)]),
        ([0, 0, 0], [(0, 2)]),
        ([0, 0, 1, 2, 2, 3], [(0, 1), (2, 2), (3, 4), (5, 5)]),
        ([0, 1, 0], [(0, 0), (1, 1), (2, 2)]),
        ([0, 0, 1, 1], [(0, 1), (2, 3)]),
    ],
)
def test_constant_z_slice_indices(tmp_path, heights, expected):
    path = tmp_path / "scanpath.txt"
    pl.DataFrame({"Z(mm)": heights}, schema={"Z(mm)": pl.Float64}).write_csv(
        path, separator="\t"
    )
    scanpath = object.__new__(Scanpath)
    scanpath.file_local = str(path)

    intervals, frame = scanpath.get_constant_z_slice_indices()

    assert intervals == expected
    assert [
        index for start, end in intervals for index in range(start, end + 1)
    ] == list(range(len(heights)))
    for start, end in intervals:
        assert frame["Z(mm)"][start : end + 1].n_unique() == 1
