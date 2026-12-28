#
# Copyright (c) Oak Ridge National Laboratory.
#
# This file is part of Myna. For details, see the top-level license
# at https://github.com/ORNL-MDF/Myna/LICENSE.md.
#
# License: 3-clause BSD, see https://opensource.org/licenses/BSD-3-Clause.
#
import json
import os

import myna

from .example_paths import DATABASES_DIR


def test_myna_json_resolves_database_relative_scanpaths():
    db = myna.database.MynaJSON()
    db.set_path(
        os.fspath(DATABASES_DIR / "MynaJSON" / "MynaJSON_database_example.json")
    )

    scanpath = db.load(myna.core.metadata.Scanpath, part="P5", layer="51")

    assert os.path.exists(scanpath)


def test_myna_json_distinguishes_print_order_from_part_id_map(tmp_path):
    database_file = tmp_path / "database.json"
    part_map = tmp_path / "part_ids.parquet"
    database_file.write_text(
        json.dumps({"print_order": ["P2", "P1"], "part_id_map": part_map.name}),
        encoding="utf-8",
    )
    db = myna.database.MynaJSON()
    db.set_path(str(database_file))

    assert myna.core.metadata.PrintOrder(db).value == ["P2", "P1"]
    assert db.load(myna.core.metadata.PartIDMap, part=["P1", "P2"], layer="0") == str(
        part_map.resolve()
    )


def test_myna_json_missing_part_id_map_is_not_print_order(tmp_path):
    database_file = tmp_path / "database.json"
    database_file.write_text(json.dumps({"print_order": ["P1"]}), encoding="utf-8")
    db = myna.database.MynaJSON()
    db.set_path(str(database_file))

    assert db.load(myna.core.metadata.PartIDMap, part=["P1"], layer="0") is None
