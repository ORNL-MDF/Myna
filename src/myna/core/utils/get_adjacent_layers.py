#
# Copyright (c) Oak Ridge National Laboratory.
#
# This file is part of Myna. For details, see the top-level license
# at https://github.com/ORNL-MDF/Myna/LICENSE.md.
#
# License: 3-clause BSD, see https://opensource.org/licenses/BSD-3-Clause.
#
"""Tools for parsing lists of layer numbers"""


def get_adjacent_layer_regions(myna_data, region_size=20):
    """
    Args:
      myna_data: data dictionary from a configured Myna input file
      region_size: maximum number of adjacent layers to include in a region

    Returns:
      part_layer_sets: dictionary with strings of part names as the keys. Each entry
                       contains a list of dictionaries where each dictionary represents
                       a set of adjacent layers with keys "layer_start" (int),
                       "layer_end" (int), "layers" (list of int)
    """

    if region_size < 1:
        raise ValueError("region_size must be positive")

    part_layer_sets = {}
    for part, part_dict in myna_data["build"]["parts"].items():
        regions = []
        layers = sorted(set(part_dict["layers"]))
        current = []
        for layer in layers:
            if current and (layer != current[-1] + 1 or len(current) >= region_size):
                regions.append(
                    {
                        "layer_start": current[0],
                        "layer_end": current[-1],
                        "layers": current,
                    }
                )
                current = []
            current.append(layer)

        if current:
            regions.append(
                {"layer_start": current[0], "layer_end": current[-1], "layers": current}
            )
        part_layer_sets[part] = regions

    return part_layer_sets
