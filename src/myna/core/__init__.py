#
# Copyright (c) Oak Ridge National Laboratory.
#
# This file is part of Myna. For details, see the top-level license
# at https://github.com/ORNL-MDF/Myna/LICENSE.md.
#
# License: 3-clause BSD, see https://opensource.org/licenses/BSD-3-Clause.
#
"""Myna core functionality.

Provides classes required to link databases and simulation workflow steps
for additive manufacturing process-structure-property simulations (and
possibly other applications).

Documentation is provided in docstrings, the root-level readme, and in
readme files within the "myna/application" and "examples" subdirectories.

Available subpackages:
  components:
    Defines general functionality for a workflow component, i.e., a workflow step,
    and create subclasses that define specific requirements for metadata,
    input file format, and output file format for a given workflow step.
  files:
    Defines file formats that are associated with various components to
    ensure that the output files from applications are compatible with
    proceeding components, regardless of the application backend.
  metadata:
    Defines types of metadata that can be accessed by components and
    provides the required functionality to extract each piece of metadata
    from implemented databases.
  utils:
    Utility functions that are used throughout this package and in the
    applications.
  workflow:
    Modules that handle configuring, running, and syncing Myna workflow
    steps based on the specified database.
"""

import os

from . import paths

# Export install locations for user-supplied commands that reference
# $MYNA_INSTALL_PATH and $MYNA_APP_PATH. Myna code should use `myna.core.paths`
# instead of reading these back from the environment.
os.environ["MYNA_INSTALL_PATH"] = str(paths.get_install_path())
os.environ["MYNA_APP_PATH"] = str(paths.get_app_path())

# Submodules
from . import metadata
from . import components
from . import files
from . import workflow
from . import utils
from . import db

__all__ = [
    "paths",
    "metadata",
    "components",
    "files",
    "workflow",
    "utils",
    "db",
]
