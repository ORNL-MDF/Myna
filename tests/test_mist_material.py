#
# Copyright (c) Oak Ridge National Laboratory.
#
# This file is part of Myna. For details, see the top-level license
# at https://github.com/ORNL-MDF/Myna/LICENSE.md.
#
# License: 3-clause BSD, see https://opensource.org/licenses/BSD-3-Clause.
#
"""Tests for explicit Mist material selection and template preservation."""

from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from myna.application.adamantine.temperature_part_pvd.app import (
    AdamantineTemperatureApp,
)
from myna.application.additivefoam.additivefoam import AdditiveFOAM
from myna.application.material import mist_material_path, register_mist_arguments
from myna.application.thesis.thesis import Thesis
from myna.core import paths as core_paths
from myna.core.app.base import MynaApp
from myna.core.context import workflow_context


def test_material_path_defaults_to_packaged_material(monkeypatch, tmp_path):
    monkeypatch.setattr(core_paths, "get_install_path", lambda: tmp_path)
    assert mist_material_path(SimpleNamespace(), "SS316") == (
        tmp_path / "mist_material_data" / "SS316.json"
    )


def test_material_path_resolves_custom_workflow_relative_file(tmp_path):
    with workflow_context(input_file=str(tmp_path / "input.yaml")):
        assert (
            mist_material_path(SimpleNamespace(mist_file='"my alloy.json"'), "unknown")
            == (tmp_path / "my alloy.json").resolve()
        )


def test_material_options_are_exclusive():
    with pytest.raises(ValueError, match="cannot be used together"):
        mist_material_path(
            SimpleNamespace(skip_mist=True, mist_file="custom.json"), "X"
        )


@pytest.mark.parametrize("flag", ["--skip-mist", "--mist-file"])
def test_material_options_register_with_app(monkeypatch, flag):
    import sys

    argv = ["test", flag]
    if flag == "--mist-file":
        argv.append("custom.json")
    monkeypatch.setattr(sys, "argv", argv)
    app = MynaApp()
    register_mist_arguments(app)
    app.parse_known_args()
    if flag == "--skip-mist":
        assert app.args.skip_mist
    else:
        assert app.args.mist_file == "custom.json"


def test_thesis_skip_mist_preserves_material(monkeypatch, tmp_path):
    material = tmp_path / "Material.txt"
    material.write_text("template material", encoding="utf-8")
    app = object.__new__(Thesis)
    app.args = SimpleNamespace(skip_mist=True)
    loader = Mock()
    monkeypatch.setattr(
        "myna.application.thesis.thesis.mist.core.MaterialInformation", loader
    )
    assert app._write_case_material(str(tmp_path), "unbundled") is None
    assert material.read_text(encoding="utf-8") == "template material"
    loader.assert_not_called()


def test_thesis_custom_mist_file_is_loaded(monkeypatch, tmp_path):
    app = object.__new__(Thesis)
    custom = tmp_path / "custom.json"
    app.args = SimpleNamespace(mist_file=str(custom))
    loader = Mock()
    monkeypatch.setattr(
        "myna.application.thesis.thesis.mist.core.MaterialInformation", loader
    )
    app._write_case_material(str(tmp_path), "unbundled")
    loader.assert_called_once_with(str(custom.resolve()))
    loader.return_value.write_3dthesis_input.assert_called_once_with(
        str(tmp_path / "Material.txt")
    )


def test_additivefoam_skip_mist_does_not_modify_template(monkeypatch, tmp_path):
    app = object.__new__(AdditiveFOAM)
    app.args = SimpleNamespace(skip_mist=True)
    app.settings = {
        "data": {"build": {"build_data": {"material": {"value": "unbundled"}}}}
    }
    loader = Mock()
    monkeypatch.setattr(
        "myna.application.additivefoam.additivefoam.mist.core.MaterialInformation",
        loader,
    )
    update = Mock()
    monkeypatch.setattr(
        "myna.application.additivefoam.additivefoam.update_parameter", update
    )
    app.update_material_properties(str(tmp_path))
    loader.assert_not_called()
    update.assert_not_called()


def test_adamantine_skip_mist_preserves_materials_and_absorption(monkeypatch):
    app = object.__new__(AdamantineTemperatureApp)
    app.args = SimpleNamespace(skip_mist=True)
    loader = Mock()
    monkeypatch.setattr(
        "myna.application.adamantine.temperature_part_pvd.app.mist.core.MaterialInformation",
        loader,
    )
    inputs = {
        "materials": {"custom": {}},
        "sources": {"beam_0": {"absorption_efficiency": 0.5}},
    }
    assert app.update_material_property_dict_from_mist(inputs, "unbundled") == inputs
    loader.assert_not_called()


def test_thesis_skip_mist_preserves_beam_efficiency(monkeypatch, tmp_path):
    app = object.__new__(Thesis)
    app.args = SimpleNamespace(skip_mist=True, res=10e-6)
    (tmp_path / "Material.txt").write_text("T_0 300\n", encoding="utf-8")
    (tmp_path / "Domain.txt").write_text("Res 1e-5\n", encoding="utf-8")
    (tmp_path / "Beam.txt").write_text(
        "Width_X 0\nWidth_Y 0\nPower 0\nEfficiency 0.75\n", encoding="utf-8"
    )
    monkeypatch.setattr(app, "copy_template_to_case", Mock())
    monkeypatch.setattr(app, "_copy_scanfile", Mock())
    settings = {
        "build": {"build_data": {"material": {"value": "X"}, "preheat": {"value": 350}}}
    }
    app._configure_standard_part_case(str(tmp_path), "unused", 100, 1, "mm", settings)
    from myna.application.thesis.parse import read_parameter

    assert read_parameter(str(tmp_path / "Beam.txt"), "Efficiency") == ["0.75"]
    assert float(read_parameter(str(tmp_path / "Material.txt"), "T_0")[0]) == 350
