#
# Copyright (c) Oak Ridge National Laboratory.
#
# This file is part of Myna. For details, see the top-level license
# at https://github.com/ORNL-MDF/Myna/LICENSE.md.
#
# License: 3-clause BSD, see https://opensource.org/licenses/BSD-3-Clause.
#
"""Regression tests for part-specific Pelican scan path caches."""

from pathlib import Path
from unittest.mock import Mock

import polars as pl
import pytest
import yaml

from myna.database.pelican import Pelican


@pytest.mark.parametrize("initial_cache", ["other_part", "empty"])
def test_scanpath_export_accepts_new_part(tmp_path, monkeypatch, initial_cache):
    db = Pelican()
    db.set_path(str(tmp_path))
    cache_file = Path(db.scan_export_dict)
    cache_file.parent.mkdir()
    original = {"P0": {"scanpath000.txt": {"start_time": 1.0, "end_time": 2.0}}}
    if initial_cache == "other_part":
        cache_file.write_text(yaml.safe_dump(original), encoding="utf-8")
    else:
        cache_file.write_text("", encoding="utf-8")
        original = {}

    segment = {"start_time": 1.0, "end_time": 2.0, "starting_points": None, "layer": 0}
    monkeypatch.setattr(db, "get_segment_details", lambda part, layer: segment)
    load = Mock(return_value=pl.DataFrame({"time (s)": [1.0, 2.0]}))
    monkeypatch.setattr(db, "load_build_data", load)
    monkeypatch.setattr(db, "clean_build_data", lambda df: df)
    monkeypatch.setattr(db, "convert_dataframe_to_myna_scanpath", lambda df: df)

    exported = Path(db.get_scan_path("P1", 0))
    assert exported.is_file()
    assert exported.parent.name == "P1"
    assert yaml.safe_load(cache_file.read_text(encoding="utf-8")) == {
        **original,
        "P1": {exported.name: {"start_time": 1.0, "end_time": 2.0}},
    }
    assert db.get_scan_path("P1", 0) == str(exported)
    load.assert_called_once_with(segment_dict=segment, datatype="raw")
