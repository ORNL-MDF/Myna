#
# Copyright (c) Oak Ridge National Laboratory.
#
# This file is part of Myna. For details, see the top-level license
# at https://github.com/ORNL-MDF/Myna/LICENSE.md.
#
# License: 3-clause BSD, see https://opensource.org/licenses/BSD-3-Clause.
#
"""Regression tests for CSV output validation."""

import pytest

from myna.core.files.file_temperature import FileTemperature


@pytest.mark.parametrize("contents", [b"", b"\n", b"\xff,\xff\n"])
def test_unreadable_csv_header_is_invalid(tmp_path, contents):
    path = tmp_path / "temperature.csv"
    path.write_bytes(contents)
    assert FileTemperature(path).file_is_valid() is False


@pytest.mark.parametrize(
    "contents",
    [
        "x (m),y (m),T (K)\n",
        "x (m),y (m),T (K)\n1,2,300\n",
    ],
)
def test_valid_csv_header_remains_accepted(tmp_path, contents):
    path = tmp_path / "temperature.csv"
    path.write_text(contents, encoding="utf-8")
    assert FileTemperature(path).file_is_valid() is True


def test_missing_required_csv_column_is_invalid(tmp_path):
    path = tmp_path / "temperature.csv"
    path.write_text("x (m),y (m)\n1,2\n", encoding="utf-8")
    assert FileTemperature(path).file_is_valid() is False
