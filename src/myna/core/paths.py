#
# Copyright (c) Oak Ridge National Laboratory.
#
# This file is part of Myna. For details, see the top-level license
# at https://github.com/ORNL-MDF/Myna/LICENSE.md.
#
# License: 3-clause BSD, see https://opensource.org/licenses/BSD-3-Clause.
#
"""Locations of resources within the installed Myna package.

These paths are static properties of the installed package, so they are derived
from the package location rather than read from environment variables. Import
this module (``from myna.core import paths``) and call the accessors at the point of
use so that tests can substitute a different install location.

The ``MYNA_INSTALL_PATH`` and ``MYNA_APP_PATH`` environment variables are still
exported by ``myna.core`` on import because user-supplied commands may reference
``$MYNA_INSTALL_PATH`` and ``$MYNA_APP_PATH``. Myna code should not read them back.
"""

import os
from pathlib import Path


def get_install_path() -> Path:
    """Return the root of the installed ``myna`` package."""
    return Path(os.path.abspath(__file__)).parents[1]


def get_app_path() -> Path:
    """Return the ``myna/application`` directory of the installed package."""
    return get_install_path() / "application"
