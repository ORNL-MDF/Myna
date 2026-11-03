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
from types import SimpleNamespace
import sys
import stat

import pytest
import yaml

from myna.application.adamantine.adamantine import AdamantineApp
from myna.application.additivefoam.additivefoam import AdditiveFOAM
from myna.application.cubit.cubit import CubitApp
from myna.application.cubit.vtk_to_exodus_region.app import CubitVtkToExodusApp
from myna.application.deer.deer import DeerApp
from myna.application.exaca.exaca import ExaCA
from myna.application.openfoam.mesh_part_vtk.app import OpenFOAMMeshPartVTK
from myna.application.rve.rve import RVE
from myna.application.thesis.melt_pool_geometry_part import ThesisMeltPoolGeometryPart
from myna.application.thesis.solidification_part import ThesisSolidificationPart
from myna.application.thesis.thesis import Thesis
from myna.application.thesis.temperature_part import ThesisTemperaturePart
from myna.application.thesis.temperature_surface_part import (
    ThesisTemperatureSurfacePart,
)
from myna.core.app.base import MynaApp
from myna.core.components.component import Component


def _count_option_actions(parser, option_string):
    return sum(option_string in action.option_strings for action in parser._actions)


def _write_shell_executable(path, body):
    path.write_text(f"#!/bin/sh\n{body}", encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IXUSR)


def test_parse_known_args_reuses_resolved_stage_namespace(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["test"])
    app = MynaApp()
    resolved_values = vars(app.args).copy()
    resolved_values["exec"] = "/resolved/app"
    resolved = SimpleNamespace(**resolved_values)
    monkeypatch.setattr(MynaApp, "_resolved_stage_args", resolved)
    monkeypatch.setattr(
        app.parser,
        "parse_known_args",
        lambda *args, **kwargs: pytest.fail("stage arguments were parsed twice"),
    )

    app.parse_known_args()

    assert app.args.exec == "/resolved/app"


def test_stage_loader_resolves_workspace_input_and_app_defaults(tmp_path, monkeypatch):
    monkeypatch.setattr(sys, "argv", ["test"])
    workspace = tmp_path / "workspace.yaml"
    workspace.write_text(
        "exaca:\n  microstructure_region:\n    execute:\n      nd: 2\n      mu: 7\n",
        encoding="utf-8",
    )
    component = Component()
    component.name = "exaca/microstructure_region"
    component.component_application = "exaca"
    component.component_class = "microstructure_region"
    component.workspace = str(workspace)
    component.execute_dict = {"nd": 4, "exaca-bin": "/input/ExaCA"}

    app = ExaCA()
    app.load_stage_arguments("execute", component.get_step_args_list("execute"))

    assert app.args.nd == 4
    assert app.args.mu == 7
    assert app.args.exaca_bin == "/input/ExaCA"
    assert app.args.std == 2


def test_register_argument_skips_duplicate_option_registration(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["test"])
    app = MynaApp()

    app.register_argument(
        "--demo",
        default="value",
        type=str,
        help="Demo parser option for regression coverage",
    )
    app.register_argument(
        "--demo",
        default="value",
        type=str,
        help="Demo parser option for regression coverage",
    )
    app.parse_known_args()

    assert _count_option_actions(app.parser, "--demo") == 1
    assert app.args.demo == "value"


def test_validate_executable_warns_by_default(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["test"])
    app = MynaApp()

    with pytest.warns(UserWarning, match="executable"):
        app.validate_executable(["definitely-not-installed-myna-executable"])


def test_validate_executable_can_be_required_by_app_argument(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["test", "--validate-executable"])
    app = MynaApp()

    with pytest.raises(FileNotFoundError, match="executable"):
        app.validate_executable(["definitely-not-installed-myna-executable"])


def test_validate_executable_can_be_required_by_myna_setting(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["test"])
    app = MynaApp()
    app.settings = {"myna": {"validate_all_executable": True}}

    with pytest.raises(FileNotFoundError, match="executable"):
        app.validate_executable(["definitely-not-installed-myna-executable"])


def test_validate_executable_checks_all_executables(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["test", "--validate-executable"])
    app = MynaApp()

    with pytest.raises(FileNotFoundError, match="second-myna-executable"):
        app.validate_executable(["/bin/sh", "second-myna-executable"])


@pytest.mark.parametrize(
    "app_cls",
    [AdditiveFOAM, AdamantineApp, DeerApp, ExaCA, Thesis],
)
def test_apps_accept_exec_argument(monkeypatch, app_cls):
    monkeypatch.setattr(sys, "argv", ["test", "--exec", "/custom/application-bin"])
    app = app_cls()
    if app_cls in (DeerApp, ExaCA, Thesis):
        app.parse_execute_arguments()

    assert app.args.exec == "/custom/application-bin"
    assert app.get_required_executables("execute") == ["/custom/application-bin"]
    assert app.get_required_executables("configure") == []


def test_base_app_does_not_register_exec(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["test"])
    app = MynaApp()

    assert not hasattr(app.args, "exec")
    assert _count_option_actions(app.parser, "--exec") == 0


def test_register_argument_rejects_conflicting_option_redefinitions(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["test"])
    app = MynaApp()

    app.register_argument(
        "--demo",
        default="value",
        type=str,
        help="Demo parser option for regression coverage",
    )

    with pytest.raises(ValueError, match="option '--demo'"):
        app.register_argument(
            "--demo",
            default="different",
            type=str,
            help="Demo parser option for regression coverage",
        )


def test_register_argument_deduplicates_across_hooks(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["test"])
    app = MynaApp()

    app.register_argument(
        "--demo",
        default="value",
        type=str,
        help="Demo parser option for regression coverage",
    )
    app.register_argument(
        "--demo",
        default="value",
        type=str,
        help="Demo parser option for regression coverage",
    )
    app.parse_known_args()

    assert _count_option_actions(app.parser, "--demo") == 1
    assert app.args.demo == "value"


def test_register_argument_rejects_shadowing_base_arguments(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["test"])
    app = MynaApp()

    with pytest.raises(ValueError, match="option '--np'"):
        app.register_argument(
            "--np",
            default=2,
            type=int,
            help="Conflicting processor override",
        )


def test_register_argument_skips_duplicate_positional_registration(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["test"])
    app = MynaApp()

    app.register_argument("demo_positional")
    app.register_argument("demo_positional")

    positional_actions = [
        action for action in app.parser._actions if action.dest == "demo_positional"
    ]
    assert len(positional_actions) == 1


def test_register_argument_rejects_conflicting_positional_dest_redefinitions(
    monkeypatch,
):
    monkeypatch.setattr(sys, "argv", ["test"])
    app = MynaApp()

    app.register_argument("demo_positional")

    with pytest.raises(ValueError, match="dest 'demo_positional'"):
        app.register_argument("demo_positional", nargs="?")


def test_myna_app_init_tolerates_missing_step_name(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "argv", ["test"])
    input_file = tmp_path / "input.json"
    input_file.write_text(
        json.dumps(
            {
                "steps": [
                    {
                        "3dthesis": {
                            "class": "temperature_surface_part",
                            "application": "thesis",
                        }
                    }
                ],
                "data": {"output_paths": {"3dthesis": []}},
                "myna": {},
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setenv("MYNA_INPUT", str(input_file))
    monkeypatch.delenv("MYNA_STEP_NAME", raising=False)

    app = MynaApp()

    assert app.step_name is None
    assert app.step_number is None
    assert app.component is None


def test_myna_app_registers_docker_config_argument(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["test"])
    app = MynaApp()

    assert _count_option_actions(app.parser, "--docker-config") == 1
    assert app.args.docker_config is None


def test_start_subprocess_loads_docker_run_kwargs_from_config(monkeypatch, tmp_path):
    docker_config_file = tmp_path / "docker-run.yaml"
    docker_config_file.write_text(
        yaml.safe_dump({"remove": True, "volumes": {"/host": {"bind": "/data"}}}),
        encoding="utf-8",
    )

    monkeypatch.setattr(
        sys,
        "argv",
        [
            "test",
            "--docker-image",
            "example:latest",
            "--docker-config",
            str(docker_config_file),
        ],
    )

    captured = {}

    class FakeContainers:
        def run(self, image, command, **kwargs):
            captured["image"] = image
            captured["command"] = command
            captured["kwargs"] = kwargs
            return SimpleNamespace(name="fake-container")

    monkeypatch.setattr(
        "myna.core.app.base.docker.from_env",
        lambda: SimpleNamespace(containers=FakeContainers()),
    )

    app = MynaApp()
    app.start_subprocess(["echo", "hello"], volumes={"/addition": {"bind": "/work"}})

    assert captured["image"] == "example:latest"
    assert captured["command"] == ["bash", "-lc", "echo hello"]
    assert "entrypoint" not in captured["kwargs"]
    assert captured["kwargs"]["detach"] is True
    assert captured["kwargs"]["user"] == str(os.getuid())
    assert captured["kwargs"]["remove"] is True
    assert captured["kwargs"]["volumes"] == {
        "/host": {"bind": "/data"},
        "/addition": {"bind": "/work"},
    }

    app.start_subprocess(["echo", "hello", ">", "output.txt"])
    assert captured["command"] == ["bash", "-lc", "echo hello > output.txt"]


@pytest.mark.parametrize("mpi", [False, True])
def test_start_subprocess_can_run_on_host_with_docker_config(monkeypatch, mpi):
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "test",
            "--docker-image",
            "example:latest",
            "--docker-config",
            "nonexistent.yaml",
        ],
    )
    app = MynaApp()
    calls = []
    monkeypatch.setattr(
        "myna.core.app.base.subprocess.Popen",
        lambda args, **kwargs: calls.append((args, kwargs)) or SimpleNamespace(pid=42),
    )

    def fail_docker():
        pytest.fail("Host subprocess must not initialize Docker")

    monkeypatch.setattr("myna.core.app.base.docker.from_env", fail_docker)

    launch = app.start_subprocess_with_mpi_args if mpi else app.start_subprocess
    process = launch(["echo", "hello"], use_docker=False, cwd="/work")

    assert process.pid == 42
    assert calls == [(["echo", "hello"], {"cwd": "/work"})]
    assert app.args.docker_image == "example:latest"


def test_start_docker_subprocess_requires_image(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["test"])
    app = MynaApp()

    with pytest.raises(ValueError, match="Docker image is required"):
        app.start_docker_subprocess(["echo", "hello"])


def test_start_subprocess_docker_config_overrides_default_user(monkeypatch, tmp_path):
    docker_config_file = tmp_path / "docker-run.yaml"
    docker_config_file.write_text("user: '1234:5678'\n", encoding="utf-8")

    monkeypatch.setattr(
        sys,
        "argv",
        [
            "test",
            "--docker-image",
            "example:latest",
            "--docker-config",
            str(docker_config_file),
        ],
    )

    captured = {}

    class FakeContainers:
        def run(self, image, command, **kwargs):
            captured["kwargs"] = kwargs
            return SimpleNamespace(name="fake-container")

    monkeypatch.setattr(
        "myna.core.app.base.docker.from_env",
        lambda: SimpleNamespace(containers=FakeContainers()),
    )

    app = MynaApp()
    app.start_subprocess(["echo", "hello"])

    assert captured["kwargs"]["user"] == "1234:5678"


def test_start_subprocess_docker_is_windows_compatible(monkeypatch, tmp_path):
    monkeypatch.delattr(os, "getuid", raising=False)
    docker_config_file = tmp_path / "docker-run.yaml"
    docker_config_file.write_text("user: '1234:5678'\n", encoding="utf-8")
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "test",
            "--docker-image",
            "example:latest",
            "--docker-config",
            str(docker_config_file),
        ],
    )

    captured = {}

    class FakeContainers:
        def run(self, image, command, **kwargs):
            captured["kwargs"] = kwargs
            return SimpleNamespace(name="fake-container")

    monkeypatch.setattr(
        "myna.core.app.base.docker.from_env",
        lambda: SimpleNamespace(containers=FakeContainers()),
    )

    app = MynaApp()
    app.start_subprocess(["echo", "hello"])

    assert captured["kwargs"]["user"] == "1234:5678"


def test_start_subprocess_rejects_non_mapping_docker_config(monkeypatch, tmp_path):
    docker_config_file = tmp_path / "docker-run.yaml"
    docker_config_file.write_text("- remove\n", encoding="utf-8")

    monkeypatch.setattr(
        sys,
        "argv",
        [
            "test",
            "--docker-image",
            "example:latest",
            "--docker-config",
            str(docker_config_file),
        ],
    )

    app = MynaApp()

    with pytest.raises(TypeError, match="mapping of docker run kwargs"):
        app.start_subprocess(["echo", "hello"])


def test_start_subprocess_docker_config_sets_custom_entrypoint(monkeypatch, tmp_path):
    docker_config_file = tmp_path / "docker-run.yaml"
    docker_config_file.write_text("entrypoint: /custom-entrypoint\n", encoding="utf-8")

    monkeypatch.setattr(
        sys,
        "argv",
        [
            "test",
            "--docker-image",
            "example:latest",
            "--docker-config",
            str(docker_config_file),
        ],
    )

    captured = {}

    class FakeContainers:
        def run(self, image, command, **kwargs):
            captured["command"] = command
            captured["kwargs"] = kwargs
            return SimpleNamespace(name="fake-container")

    monkeypatch.setattr(
        "myna.core.app.base.docker.from_env",
        lambda: SimpleNamespace(containers=FakeContainers()),
    )

    app = MynaApp()
    app.start_subprocess(["echo", "hello"])

    assert captured["command"] == ["bash", "-lc", "echo hello"]
    assert captured["kwargs"]["entrypoint"] == "/custom-entrypoint"


@pytest.mark.parametrize("reserved_key", ["image", "command", "detach"])
def test_start_subprocess_rejects_reserved_docker_config_keys(
    monkeypatch, tmp_path, reserved_key
):
    docker_config_file = tmp_path / "docker-run.yaml"
    docker_config_file.write_text(
        yaml.safe_dump({reserved_key: "reserved"}),
        encoding="utf-8",
    )

    monkeypatch.setattr(
        sys,
        "argv",
        [
            "test",
            "--docker-image",
            "example:latest",
            "--docker-config",
            str(docker_config_file),
        ],
    )

    app = MynaApp()

    with pytest.raises(
        ValueError, match=f"reserved docker run kwargs .*{reserved_key}"
    ):
        app.start_subprocess(["echo", "hello"])


@pytest.mark.parametrize(
    "stage_calls",
    [
        ("parse_execute_arguments", "parse_configure_arguments"),
        ("parse_configure_arguments", "parse_execute_arguments"),
        ("parse_execute_arguments", "parse_execute_arguments"),
    ],
)
def test_deer_stage_parsers_are_idempotent(monkeypatch, stage_calls):
    monkeypatch.setattr(sys, "argv", ["test"])
    app = DeerApp()

    for stage_call in stage_calls:
        getattr(app, stage_call)()

    assert _count_option_actions(app.parser, "--moosepath") == 1
    assert app.args.moosepath is None


@pytest.mark.parametrize(
    "stage_calls",
    [
        ("parse_execute_arguments", "parse_configure_arguments"),
        ("parse_configure_arguments", "parse_execute_arguments"),
        ("parse_execute_arguments", "parse_execute_arguments"),
    ],
)
@pytest.mark.filterwarnings(
    'ignore:cubit/.* app executable "(psculpt|epu)" was not found\\.:UserWarning'
)
def test_cubit_stage_parsers_are_idempotent(monkeypatch, stage_calls):
    monkeypatch.setattr(sys, "argv", ["test"])
    app = CubitApp()

    for stage_call in stage_calls:
        getattr(app, stage_call)()

    assert _count_option_actions(app.parser, "--cubitpath") == 1
    assert app.args.cubitpath is None


@pytest.mark.filterwarnings(
    'ignore:cubit/.* app executable "(psculpt|epu)" was not found\\.:UserWarning'
)
def test_cubit_declares_assembled_executable_paths(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["test"])
    app = CubitApp()

    app.parse_configure_arguments()

    assert app.get_required_executables("execute") == ["psculpt", "epu"]


@pytest.mark.parametrize(
    "stage_calls",
    [
        ("parse_execute_arguments", "parse_configure_arguments"),
        ("parse_configure_arguments", "parse_execute_arguments"),
        ("parse_execute_arguments", "parse_execute_arguments"),
    ],
)
@pytest.mark.filterwarnings(
    'ignore:cubit/.* app executable "(psculpt|epu)" was not found\\.:UserWarning'
)
def test_cubit_vtk_to_exodus_stage_parsers_are_idempotent(monkeypatch, stage_calls):
    monkeypatch.setattr(sys, "argv", ["test"])
    app = CubitVtkToExodusApp()

    for stage_call in stage_calls:
        getattr(app, stage_call)()

    assert _count_option_actions(app.parser, "--spn-xyz-order") == 1
    assert _count_option_actions(app.parser, "--orientation-segment-gb") == 1
    assert _count_option_actions(app.parser, "--centroid-bbox-size") == 1
    assert _count_option_actions(app.parser, "--min-grain-voxel-count") == 1
    assert app.args.spn_xyz_order == 5
    assert app.args.orientation_segment_gb is None
    assert app.args.centroid_bbox_size is None
    assert app.args.min_grain_voxel_count == 10


@pytest.mark.parametrize(
    "stage_calls",
    [
        ("parse_execute_arguments", "parse_configure_arguments"),
        ("parse_configure_arguments", "parse_execute_arguments"),
        ("parse_execute_arguments", "parse_execute_arguments"),
    ],
)
@pytest.mark.filterwarnings(
    'ignore:thesis/None app executable "3DThesis" was not found\\.:UserWarning'
)
def test_thesis_stage_parsers_are_idempotent(monkeypatch, stage_calls):
    monkeypatch.setattr(sys, "argv", ["test"])
    app = Thesis()

    for stage_call in stage_calls:
        getattr(app, stage_call)()

    assert _count_option_actions(app.parser, "--res") == 1
    assert _count_option_actions(app.parser, "--z-res") == 1
    assert _count_option_actions(app.parser, "--nout") == 1
    assert app.args.res == pytest.approx(12.5e-6)
    assert app.args.z_res is None
    assert app.args.nout == 1000


@pytest.mark.parametrize(
    "stage_call",
    [
        "parse_configure_arguments",
        "parse_execute_arguments",
    ],
)
@pytest.mark.filterwarnings(
    'ignore:thesis/None app executable "3DThesis" was not found\\.:UserWarning'
)
def test_thesis_stage_parsers_set_default_executable(monkeypatch, stage_call):
    monkeypatch.setattr(sys, "argv", ["test"])
    app = Thesis()

    getattr(app, stage_call)()

    assert app.args.exec == "3DThesis"


@pytest.mark.parametrize(
    "app_cls",
    [
        ThesisTemperaturePart,
        ThesisSolidificationPart,
        ThesisMeltPoolGeometryPart,
    ],
)
@pytest.mark.filterwarnings(
    'ignore:thesis/.* app executable "3DThesis" was not found\\.:UserWarning'
)
@pytest.mark.parametrize(
    "stage_calls",
    [
        ("parse_configure_arguments", "parse_execute_arguments"),
        ("parse_execute_arguments", "parse_configure_arguments"),
        ("parse_configure_arguments", "parse_configure_arguments"),
    ],
)
def test_thesis_part_layer_configure_parsers_register_initial_temperature_arguments(
    monkeypatch, app_cls, stage_calls
):
    monkeypatch.setattr(sys, "argv", ["test"])
    app = app_cls()

    for stage_call in stage_calls:
        getattr(app, stage_call)()

    assert _count_option_actions(app.parser, "--initial-temperature-file") == 1
    assert _count_option_actions(app.parser, "--no-auto-initial-temperature") == 1
    assert app.args.initial_temperature_file is None
    assert app.args.auto_initial_temperature is True


@pytest.mark.parametrize(
    "stage_calls",
    [
        ("parse_configure_arguments", "parse_execute_arguments"),
        ("parse_execute_arguments", "parse_configure_arguments"),
        ("parse_configure_arguments", "parse_configure_arguments"),
    ],
)
@pytest.mark.filterwarnings(
    'ignore:thesis/melt_pool_geometry_part app executable "3DThesis" was not found\\.:UserWarning'
)
def test_melt_pool_geometry_stage_parsers_register_sampling_mode(
    monkeypatch, stage_calls
):
    monkeypatch.setattr(sys, "argv", ["test"])
    app = ThesisMeltPoolGeometryPart()

    for stage_call in stage_calls:
        getattr(app, stage_call)()

    assert _count_option_actions(app.parser, "--sampling-mode") == 1
    assert _count_option_actions(app.parser, "--mp-stats-interp") == 1
    assert app.args.sampling_mode == "snapshots"
    assert app.args.mp_stats_interp is False


@pytest.mark.parametrize(
    "stage_calls",
    [
        ("parse_execute_arguments", "parse_configure_arguments"),
        ("parse_configure_arguments", "parse_execute_arguments"),
        ("parse_execute_arguments", "parse_execute_arguments"),
    ],
)
@pytest.mark.filterwarnings(
    'ignore:thesis/temperature_surface_part app executable "3DThesis" was not found\\.:UserWarning'
)
def test_temperature_surface_part_stage_parsers_are_idempotent(
    monkeypatch, stage_calls
):
    monkeypatch.setattr(sys, "argv", ["test"])
    app = ThesisTemperatureSurfacePart()

    for stage_call in stage_calls:
        getattr(app, stage_call)()

    assert _count_option_actions(app.parser, "--res") == 1
    assert _count_option_actions(app.parser, "--wait") == 1
    assert _count_option_actions(app.parser, "--use-prior-layer-average") == 1
    assert app.args.res == pytest.approx(100e-6)
    assert app.args.wait == pytest.approx(0.0)
    assert app.args.use_prior_layer_average is False


@pytest.mark.parametrize(
    "stage_call",
    [
        "parse_configure_arguments",
        "parse_execute_arguments",
    ],
)
@pytest.mark.filterwarnings(
    'ignore:thesis/temperature_surface_part app executable "3DThesis" was not found\\.:UserWarning'
)
def test_temperature_surface_part_stage_parsers_set_default_executable(
    monkeypatch, stage_call
):
    monkeypatch.setattr(sys, "argv", ["test"])
    app = ThesisTemperatureSurfacePart()

    getattr(app, stage_call)()

    assert app.args.exec == "3DThesis"


@pytest.mark.parametrize(
    "stage_calls",
    [
        ("parse_execute_arguments", "parse_configure_arguments"),
        ("parse_configure_arguments", "parse_execute_arguments"),
        ("parse_execute_arguments", "parse_execute_arguments"),
    ],
)
@pytest.mark.filterwarnings(
    'ignore:exaca/None app executable "ExaCA" was not found\\.:UserWarning'
)
def test_exaca_stage_parsers_are_idempotent(monkeypatch, stage_calls):
    monkeypatch.setattr(sys, "argv", ["test"])
    app = ExaCA()

    for stage_call in stage_calls:
        getattr(app, stage_call)()

    assert _count_option_actions(app.parser, "--cell-size") == 1
    assert _count_option_actions(app.parser, "--nd") == 1
    assert _count_option_actions(app.parser, "--mu") == 1
    assert _count_option_actions(app.parser, "--std") == 1
    assert _count_option_actions(app.parser, "--sub-size") == 1


@pytest.mark.parametrize(
    "stage_call",
    [
        "parse_configure_arguments",
        "parse_execute_arguments",
    ],
)
@pytest.mark.filterwarnings(
    'ignore:exaca/None app executable "ExaCA" was not found\\.:UserWarning'
)
def test_exaca_stage_parsers_set_default_executable(monkeypatch, stage_call):
    monkeypatch.setattr(sys, "argv", ["test"])
    app = ExaCA()

    getattr(app, stage_call)()

    if "execute" in stage_call:
        assert app.args.exec == "ExaCA"


def test_exaca_get_executable_version_reads_banner_before_missing_input_error(
    monkeypatch, tmp_path
):
    executable = tmp_path / "ExaCA"
    _write_shell_executable(
        executable,
        'printf "%s\\n" "ExaCA version: 2.1.0-dev"\n'
        'printf "%s\\n" "Error: Must provide path to input file" >&2\n'
        "exit 1\n",
    )
    monkeypatch.setattr(sys, "argv", ["test", "--exec", str(executable)])

    app = ExaCA()
    app.parse_execute_arguments()

    assert app.get_executable_version() == "2.1.0-dev"


def test_thesis_get_executable_version_falls_back_to_embedded_binary_strings(
    monkeypatch, tmp_path
):
    executable = tmp_path / "3DThesis"
    _write_shell_executable(
        executable,
        'printf "%s\\n" "Input file argument required" >&2\n'
        "exit 1\n"
        "# Version:\n"
        "# 4.1.0-dev\n"
        "# Commit hash:\n"
        "# 2de7fc6d8cfa5de78b111df97b1a4d9156a8cf60\n",
    )
    monkeypatch.setattr(sys, "argv", ["test", "--exec", str(executable)])

    app = Thesis()
    app.parse_execute_arguments()

    assert app.get_executable_version() == "4.1.0"


def test_thesis_get_executable_version_reports_missing_embedded_version(
    monkeypatch, tmp_path
):
    executable = tmp_path / "3DThesis"
    _write_shell_executable(
        executable,
        'printf "%s\\n" "Input file argument required" >&2\nexit 1\n',
    )
    monkeypatch.setattr(sys, "argv", ["test", "--exec", str(executable)])

    with pytest.raises(
        RuntimeError,
        match="Banner detection failed and no embedded version string was found",
    ):
        app = Thesis()
        app.parse_execute_arguments()
        app.get_executable_version()


def test_thesis_get_executable_version_reads_embedded_strings_in_docker(
    monkeypatch,
):
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "test",
            "--exec",
            "/container/bin/3DThesis",
            "--docker-image",
            "thesis:latest",
        ],
    )
    app = Thesis()
    app.parse_execute_arguments()
    calls = []

    def fake_run(cmd_args, timeout=30):
        calls.append(cmd_args)
        if cmd_args == ["/container/bin/3DThesis", "--version"]:
            return "Input file argument required\n", 1
        if cmd_args == [
            "sh",
            "-lc",
            "resolved=$(command -v /container/bin/3DThesis 2>/dev/null || true); "
            'if [ -z "$resolved" ]; then resolved=/container/bin/3DThesis; fi; '
            'if [ ! -r "$resolved" ]; then echo "Executable not readable: $resolved" >&2; '
            'exit 2; fi; strings -a "$resolved"',
        ]:
            return (
                "Version:\n4.1.0-dev\nCommit hash:\n2de7fc6d8cfa5de78b111df97b1a4d9156a8cf60\n",
                0,
            )
        raise AssertionError(f"Unexpected command: {cmd_args}")

    monkeypatch.setattr(app, "_run_executable_version_command", fake_run)

    assert app.get_executable_version() == "4.1.0"
    assert calls == [
        ["/container/bin/3DThesis", "--version"],
        [
            "sh",
            "-lc",
            "resolved=$(command -v /container/bin/3DThesis 2>/dev/null || true); "
            'if [ -z "$resolved" ]; then resolved=/container/bin/3DThesis; fi; '
            'if [ ! -r "$resolved" ]; then echo "Executable not readable: $resolved" >&2; '
            'exit 2; fi; strings -a "$resolved"',
        ],
    ]


def test_thesis_extract_version_from_binary_strings_normalizes_semver_core():
    printable_strings = ["noise", "4.1.0-deH", "GLIBCXX_3.4.32"]

    assert Thesis._extract_version_from_binary_strings(printable_strings) == "4.1.0"


def test_melt_pool_geometry_version_check_rejects_old_versions(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["test"])
    app = ThesisMeltPoolGeometryPart()
    monkeypatch.setattr(
        app,
        "get_executable_version",
        lambda *args, **kwargs: "3.9.9",
    )

    with pytest.raises(
        RuntimeError,
        match="thesis/melt_pool_geometry_part requires 3DThesis version 4.0.0 or later, but found 3.9.9",
    ):
        app.require_supported_3dthesis_version()


@pytest.mark.parametrize("version", ["4.0.0", "4.0.1", "4.1.0"])
def test_melt_pool_geometry_version_check_accepts_supported_versions(
    monkeypatch, version
):
    monkeypatch.setattr(sys, "argv", ["test"])
    app = ThesisMeltPoolGeometryPart()
    monkeypatch.setattr(
        app,
        "get_executable_version",
        lambda *args, **kwargs: version,
    )

    assert app.require_supported_3dthesis_version() == version


@pytest.mark.parametrize(
    "stage_calls",
    [
        ("parse_execute_arguments", "parse_postprocess_arguments"),
        ("parse_postprocess_arguments", "parse_execute_arguments"),
        ("parse_execute_arguments", "parse_execute_arguments"),
    ],
)
def test_rve_stage_parsers_are_idempotent(monkeypatch, stage_calls):
    monkeypatch.setattr(sys, "argv", ["test"])
    app = RVE()

    for stage_call in stage_calls:
        getattr(app, stage_call)()

    assert _count_option_actions(app.parser, "--num-region") == 1
    assert _count_option_actions(app.parser, "--max-layers") == 1


def test_rve_selection_execute_parser_is_idempotent(monkeypatch):
    pytest.importorskip("matplotlib")
    pytest.importorskip("scipy")
    pytest.importorskip("skimage")
    from myna.application.rve.rve_selection.app import RVESelection

    monkeypatch.setattr(sys, "argv", ["test"])
    app = RVESelection()

    app.parse_execute_arguments()
    app.parse_execute_arguments()

    assert _count_option_actions(app.parser, "--num-region") == 1
    assert _count_option_actions(app.parser, "--max-layers") == 1
    assert _count_option_actions(app.parser, "--bid") == 1
    assert _count_option_actions(app.parser, "--max-layers-per-region") == 1


def test_openfoam_mesh_part_vtk_execute_parser_is_idempotent(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["test"])
    app = OpenFOAMMeshPartVTK()

    app.parse_execute_arguments()
    app.parse_execute_arguments()

    assert _count_option_actions(app.parser, "--scale") == 1
    assert _count_option_actions(app.parser, "--coarse") == 1
    assert _count_option_actions(app.parser, "--refine") == 1


@pytest.mark.parametrize(
    "flags,expected",
    [
        ("--oversubscribe", ["--oversubscribe"]),
        ("--bind-to none", ["--bind-to", "none"]),
        ('"--bind-to none"', ["--bind-to", "none"]),
        ("'--bind-to none'", ["--bind-to", "none"]),
        ("--bind-to   none", ["--bind-to", "none"]),
        ("", []),
        ('""', []),
    ],
)
def test_mpi_flags_preserve_unquoted_and_quoted_values(monkeypatch, flags, expected):
    monkeypatch.setattr(
        sys, "argv", ["test", "--mpiexec", "mpirun", "--np", "1", f"--mpiflags={flags}"]
    )
    app = MynaApp()
    launched = []
    monkeypatch.setattr(
        app, "start_subprocess", lambda args, **kwargs: launched.append(args)
    )
    app.start_subprocess_with_mpi_args(["solver"])
    assert launched == [["mpirun", "-n", "1", *expected, "solver"]]


@pytest.mark.parametrize(
    "flags,expected",
    [
        ("--oversubscribe", ["--oversubscribe"]),
        ("--bind-to none", ["--bind-to", "none"]),
        ("", []),
    ],
)
def test_workflow_mpi_flags_reach_launcher(monkeypatch, flags, expected):
    from myna.core.components.component import Component

    component = Component()
    component.execute_dict = {"mpiexec": "mpirun", "np": 1, "mpiflags": flags}
    monkeypatch.setattr(sys, "argv", ["test", *component.get_step_args_list("execute")])
    app = MynaApp()
    launched = []
    monkeypatch.setattr(
        app, "start_subprocess", lambda args, **kwargs: launched.append(args)
    )
    app.start_subprocess_with_mpi_args(["solver"])
    assert launched == [["mpirun", "-n", "1", *expected, "solver"]]


@pytest.mark.parametrize("has_metadata", [False, True])
@pytest.mark.parametrize("overwrite", [False, True])
def test_copy_template_preserves_existing_case(
    monkeypatch, tmp_path, has_metadata, overwrite
):
    monkeypatch.setattr(sys, "argv", ["test"])
    template = tmp_path / "template"
    template.mkdir()
    (template / "input.txt").write_text("template", encoding="utf-8")
    case = tmp_path / "case"
    case.mkdir()
    (case / "input.txt").write_text("custom", encoding="utf-8")
    if has_metadata:
        (case / "myna_data.yaml").write_text("{}", encoding="utf-8")
    app = MynaApp()
    app.args.template = str(template)
    app.args.overwrite = overwrite
    app.copy_template_to_case(case)
    assert (case / "input.txt").read_text(encoding="utf-8") == (
        "template" if overwrite else "custom"
    )


@pytest.mark.parametrize("case_state", ["missing", "empty", "metadata_only"])
def test_copy_template_initializes_new_case(monkeypatch, tmp_path, case_state):
    monkeypatch.setattr(sys, "argv", ["test"])
    template = tmp_path / "template"
    template.mkdir()
    (template / "input.txt").write_text("template", encoding="utf-8")
    case = tmp_path / "case"
    if case_state != "missing":
        case.mkdir()
    if case_state == "metadata_only":
        (case / "myna_data.yaml").write_text("{}", encoding="utf-8")
    app = MynaApp()
    app.args.template = str(template)
    app.copy_template_to_case(case)
    assert (case / "input.txt").read_text(encoding="utf-8") == "template"
