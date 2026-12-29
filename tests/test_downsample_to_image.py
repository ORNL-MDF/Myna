#
# Copyright (c) Oak Ridge National Laboratory.
#
# This file is part of Myna. For details, see the top-level license
# at https://github.com/ORNL-MDF/Myna/LICENSE.md.
#
# License: 3-clause BSD, see https://opensource.org/licenses/BSD-3-Clause.
#
"""Regression tests for pixel aggregation of signed data."""

import numpy as np
import pytest

from myna.core.utils import downsample_to_image


@pytest.mark.parametrize(
    "mode,expected", [("min", 2.0), ("max", 5.0), ("average", 3.5)]
)
def test_positive_samples_preserve_pixel_values(mode, expected):
    image = downsample_to_image([0.1, 0.2], [0.1, 0.2], [2, 5], 2, 2.0, mode=mode)
    np.testing.assert_array_equal(image, [[0, 0], [expected, 0]])


@pytest.mark.parametrize(
    "mode,expected", [("min", -5.0), ("max", -2.0), ("average", -3.5)]
)
def test_negative_samples_preserve_pixel_values(mode, expected):
    image = downsample_to_image([0.1, 0.2], [0.1, 0.2], [-2, -5], 2, 2.0, mode=mode)
    np.testing.assert_array_equal(image, [[0, 0], [expected, 0]])


@pytest.mark.parametrize("mode", ["min", "max", "average"])
def test_empty_or_filtered_pixels_remain_zero(mode):
    image = downsample_to_image(
        [np.nan, -1, 0.5, 4],
        [0.1, 0.1, 0.5, 0.1],
        [10, 1, np.inf, -3],
        2,
        2.0,
        mode=mode,
    )
    np.testing.assert_array_equal(image, np.zeros((2, 2)))
