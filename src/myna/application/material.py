#
# Copyright (c) Oak Ridge National Laboratory.
#
# This file is part of Myna. For details, see the top-level license
# at https://github.com/ORNL-MDF/Myna/LICENSE.md.
#
# License: 3-clause BSD, see https://opensource.org/licenses/BSD-3-Clause.
#
"""Shared options for application wrappers that load Mist material data."""

import os
from pathlib import Path

from myna.core.context import get_workflow_input_file


def register_mist_arguments(app):
    """Register configuration-stage material controls."""
    app.register_argument(
        "--mist-file",
        default=None,
        type=str,
        help="Path to a custom Mist material JSON file",
    )
    app.register_argument(
        "--skip-mist",
        default=False,
        action="store_true",
        help="Preserve template material properties instead of loading Mist data",
    )


def mist_material_path(args, material):
    """Resolve a material file, or return None when Mist updates are disabled."""
    custom = getattr(args, "mist_file", None)
    skip = getattr(args, "skip_mist", False)
    if skip and custom is not None:
        raise ValueError("--skip-mist and --mist-file cannot be used together")
    if skip:
        return None
    if custom is None:
        return (
            Path(os.environ["MYNA_INSTALL_PATH"])
            / "mist_material_data"
            / f"{material}.json"
        )

    # Component argument construction quotes values containing spaces.
    if len(custom) >= 2 and custom[0] == custom[-1] and custom[0] in ("'", '"'):
        custom = custom[1:-1]
    path = Path(custom).expanduser()
    workflow_file = get_workflow_input_file()
    if not path.is_absolute() and workflow_file is not None:
        path = Path(workflow_file).resolve().parent / path
    return path.resolve()
