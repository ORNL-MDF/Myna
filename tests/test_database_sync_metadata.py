#
# Copyright (c) Oak Ridge National Laboratory.
#
# This file is part of Myna. For details, see the top-level license
# at https://github.com/ORNL-MDF/Myna/LICENSE.md.
#
# License: 3-clause BSD, see https://opensource.org/licenses/BSD-3-Clause.
#
"""Regression tests for sync metadata in noninteractive processes."""

import getpass
import os

import pytest
import yaml

from myna.core.context import workflow_context
from myna.core.db.database import Database


@pytest.mark.parametrize("has_username", [True, False])
def test_sync_metadata_without_controlling_terminal(
    tmp_path, monkeypatch, has_username
):
    input_file = tmp_path / "input.yaml"
    input_file.write_text(
        "steps: [{demo: {class: general, application: test}}]\n",
        encoding="utf-8",
    )
    case_dir = tmp_path / "demo"
    case_dir.mkdir()
    simulation = case_dir / "result.csv"
    simulation.write_text("value\n1\n", encoding="utf-8")
    metadata_file = tmp_path / "metadata.yaml"
    db = Database()
    db.build_segmentation_type = "time"

    def no_login():
        raise OSError("No controlling terminal")

    monkeypatch.setattr(os, "getlogin", no_login)

    def get_user():
        if not has_username:
            raise OSError("No user name available")
        return "worker"

    monkeypatch.setattr(getpass, "getuser", get_user)

    with workflow_context(input_file=str(input_file)):
        db.write_segment_sync_metadata(metadata_file, simulation, "0-1")

    entry = yaml.safe_load(metadata_file.read_text(encoding="utf-8"))["time_segment"][
        "0-1"
    ]
    assert entry["synced_by"] == ("worker" if has_username else "")
    assert entry["application"] == "test"
    assert entry["simulation_data_last_modified"]
    assert entry["synced_on"]
