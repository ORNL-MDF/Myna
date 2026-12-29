#
# Copyright (c) Oak Ridge National Laboratory.
#
# This file is part of Myna. For details, see the top-level license
# at https://github.com/ORNL-MDF/Myna/LICENSE.md.
#
# License: 3-clause BSD, see https://opensource.org/licenses/BSD-3-Clause.
#
"""Regression tests for adjacent layer region grouping."""

import pytest

from myna.core.utils import get_adjacent_layer_regions


def _data(parts):
    return {
        "build": {"parts": {name: {"layers": layers} for name, layers in parts.items()}}
    }


def _region(*layers):
    return {"layer_start": layers[0], "layer_end": layers[-1], "layers": list(layers)}


def test_regions_split_at_gaps_and_keep_all_layers():
    assert get_adjacent_layer_regions(_data({"P0": [8, 2, 1, 8, 9, 5]})) == {
        "P0": [_region(1, 2), _region(5), _region(8, 9)]
    }


def test_regions_respect_maximum_layer_count():
    assert get_adjacent_layer_regions(_data({"P0": list(range(1, 8))}), 3) == {
        "P0": [_region(1, 2, 3), _region(4, 5, 6), _region(7)]
    }


def test_single_layer_regions_and_empty_parts():
    assert get_adjacent_layer_regions(
        _data({"P0": [2, 3], "P1": [], "P2": [7]}), 1
    ) == {"P0": [_region(2), _region(3)], "P1": [], "P2": [_region(7)]}


@pytest.mark.parametrize("size", [0, -1])
def test_invalid_region_size(size):
    with pytest.raises(ValueError, match="positive"):
        get_adjacent_layer_regions(_data({"P0": [1, 2]}), size)
