#
# Copyright (c) Oak Ridge National Laboratory.
#
# This file is part of Myna. For details, see the top-level license
# at https://github.com/ORNL-MDF/Myna/LICENSE.md.
#
# License: 3-clause BSD, see https://opensource.org/licenses/BSD-3-Clause.
#
"""Tests for the package-location accessors in ``myna.core.paths``."""

import os
from pathlib import Path

import myna
from myna.core import paths


def test_install_path_is_the_myna_package_root():
    install_path = paths.get_install_path()
    assert install_path == Path(myna.__file__).resolve().parent
    assert (install_path / "mist_material_data").is_dir()


def test_app_path_is_the_application_directory():
    assert paths.get_app_path() == paths.get_install_path() / "application"
    assert paths.get_app_path().is_dir()


def test_paths_do_not_depend_on_environment(monkeypatch):
    expected = paths.get_install_path()
    monkeypatch.delenv("MYNA_INSTALL_PATH", raising=False)
    monkeypatch.delenv("MYNA_APP_PATH", raising=False)
    assert paths.get_install_path() == expected


def test_environment_exports_match_accessors_for_user_commands():
    # User-supplied commands may reference $MYNA_INSTALL_PATH / $MYNA_APP_PATH
    assert os.environ["MYNA_INSTALL_PATH"] == str(paths.get_install_path())
    assert os.environ["MYNA_APP_PATH"] == str(paths.get_app_path())
