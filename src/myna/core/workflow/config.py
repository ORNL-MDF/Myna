#
# Copyright (c) Oak Ridge National Laboratory.
#
# This file is part of Myna. For details, see the top-level license
# at https://github.com/ORNL-MDF/Myna/LICENSE.md.
#
# License: 3-clause BSD, see https://opensource.org/licenses/BSD-3-Clause.
#
"""Defines `myna config` functionality"""

import os
import copy
from myna.core.workflow.load_input import load_input, write_input
from myna.core.utils import nested_set, nested_get
from myna.core import components
from myna.core.context import workflow_context, workflow_env
from myna.core import metadata
from myna import database
from importlib.metadata import version
import datetime
import getpass
from git import Repo, InvalidGitRepositoryError


def _workflow_components(steps):
    """Resolve components and reject incompatible adjacent file contracts."""
    step_objects = []
    for step in steps:
        name, step_settings = next(iter(step.items()))
        class_name = step_settings["class"]
        obj = components.return_step_class(class_name)
        obj.name = name
        obj.component_class = class_name
        obj.component_application = step_settings["application"]
        if step_objects and obj.input_requirement is not None:
            previous = step_objects[-1]
            output = previous.output_requirement
            if output is None or not issubclass(output, obj.input_requirement):
                output_name = output.__name__ if output is not None else "no output"
                raise ValueError(
                    f"Incompatible adjacent steps: '{previous.name}' produces "
                    f"{output_name}, but '{name}' requires "
                    f"{obj.input_requirement.__name__}."
                )
        step_objects.append(obj)
    return step_objects


def _should_ignore_missing_layers(settings):
    """Whether configure should skip missing layer metadata when possible."""

    return bool(nested_get(settings, ["myna", "ignore_missing_layers"], False))


def _strict_executable_validation(settings):
    """Return whether config should fail on missing executables."""

    return bool(nested_get(settings, ["myna", "validate_all_executable"], True))


def _can_skip_missing_layers(step_obj, settings):
    """Whether the active step allows missing layers to be skipped."""

    return (
        _should_ignore_missing_layers(settings)
        and "layer" in step_obj.types
        and "region" not in step_obj.types
    )


def _is_missing_layer_error(error):
    """Whether an error indicates missing layer-scoped metadata."""

    return isinstance(error, (FileNotFoundError, LookupError, IndexError, TypeError))


def _remove_missing_part_layer(settings, part, layer):
    """Remove a missing layer from part-scoped configured data."""

    layer_value = int(layer)
    layer_key = str(layer)
    part_settings = nested_get(settings, ["data", "build", "parts", part], {})
    part_settings["layers"] = [
        int(x)
        for x in nested_get(part_settings, ["layers"], [])
        if int(x) != layer_value
    ]
    nested_get(part_settings, ["layer_data"], {}).pop(layer_key, None)


def _remove_missing_build_region_layer(settings, build_region, layer):
    """Remove a missing layer from build-region configured data."""

    layer_value = int(layer)
    layer_key = str(layer)
    build_region_settings = nested_get(
        settings, ["data", "build", "build_regions", build_region], {}
    )
    build_region_settings["layerlist"] = [
        int(x)
        for x in nested_get(build_region_settings, ["layerlist"], [])
        if int(x) != layer_value
    ]
    for part in nested_get(build_region_settings, ["partlist"], []):
        nested_get(build_region_settings, ["parts", part, "layer_data"], {}).pop(
            layer_key, None
        )


def _warn_for_skipped_layers(step_name, skipped_layers):
    """Print a concise warning for layers skipped during configure."""

    if not skipped_layers:
        return

    print(f'Warning: Step "{step_name}" skipped missing layer metadata for:')
    for scope_name in sorted(skipped_layers):
        layers = ", ".join(str(x) for x in sorted(skipped_layers[scope_name]))
        print(f"  - {scope_name}: {layers}")


# Parser comes from the top-level command parsing
def parse(parser):
    """Main function for configuring a myna case from the command line"""

    parser.add_argument(
        "--input",
        default="input.yaml",
        type=str,
        help="path to the desired input file to run"
        + ", for example: "
        + "--input demo.yaml",
    )
    parser.add_argument(
        "--output",
        type=str,
        help="path to the desired output file to write"
        + ", for example: "
        + "--output demo.yaml",
    )
    parser.add_argument(
        "--avail",
        default=False,
        action="store_true",
        help="switch to show all available data files, but will"
        + "not update input file data values",
    )
    parser.add_argument(
        "--overwrite",
        dest="overwrite",
        default=False,
        action="store_true",
        help="(flag) overwrite existing files in Myna resources, default = False",
    )

    # Parse cmd arguments
    args = parser.parse_args()
    config(args.input, args.output, args.avail, args.overwrite)


def config(input_file, output_file=None, show_avail=False, overwrite=False):
    """Configure a myna workflow based on an input file

    Args:
      input_file: path to Myna input file
      output_file: path to write configured input file, if None set input_file
      show_avail: only shows available data files, but does not copy
      overwrite: flag to overwrite existing files in Myna resources"""

    # Set environmental variable for input file location
    os.environ["MYNA_INPUT"] = os.path.abspath(input_file)
    os.environ["MYNA_CONFIG_INPUT"] = os.path.abspath(
        input_file
    )  # MYNA_CONFIG_INPUT will be deprecated in future versions

    # Set output file
    if output_file is None:
        output_file = input_file

    # Load input file
    settings = load_input(input_file)

    # Validate every application before checking databases or creating files.
    for index, step in enumerate(settings.get("steps", [])):
        step_name = next(iter(step))
        step_settings = step[step_name]
        step_obj = components.return_step_class(step_settings["class"])
        step_obj.name = step_name
        step_obj.component_class = step_settings["class"]
        step_obj.component_application = step_settings["application"]
        step_obj.input_file = os.path.abspath(input_file)
        step_obj.step_index = index
        step_obj.apply_settings(
            step_settings, settings.get("data"), settings.get("myna")
        )
        with workflow_context(
            input_file=os.path.abspath(input_file),
            step_name=step_name,
            step_class=step_settings["class"],
            step_index=index,
        ) as context:
            with workflow_env(context, operation="validate"):
                # Configuration requires usable executables by default. The
                # existing workflow setting remains an explicit opt-out.
                step_obj.validate_executables(
                    strict=_strict_executable_validation(settings)
                )

    # Check build directory contains the expected metadata folder
    build_path = nested_get(settings, ["data", "build", "path"])
    datatype = database.return_datatype_class(
        nested_get(settings, ["data", "build", "datatype"], "None")
    )
    datatype.set_path(build_path)
    if not datatype.exists():
        print(f"ERROR: Could not find valid {datatype} in" + f" {build_path}")
        raise FileNotFoundError

    # Write out initial Myna configuration metadata
    nested_set(settings, ["myna", "version"], version("myna"))
    user_name = ""
    try:
        user_name = getpass.getuser()  # may fail when run by service manager, e.g., CI
    except OSError:
        pass
    configure_dict = {
        "datetime-start": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "user-login": user_name,
        "input-file": os.path.abspath(input_file),
        "output-file": os.path.abspath(output_file),
    }
    nested_set(settings, ["myna", "configure"], configure_dict)

    # Check if necessary paths exist and create if not
    nested_get(settings, ["data", "output_paths"], {})
    nested_get(settings, ["data", "build", "parts"], {})
    nested_get(settings, ["data", "build", "build_regions"], {})

    # If specified, get available data. Otherwise extract necessary data
    if show_avail:
        print("Available metadata:\n-------------------------")
        last_path = ""
        for path, dirs, files in os.walk(datatype.path):
            for f in files:
                if len(dirs) == 0:
                    if last_path is not path:
                        print(path)
                    print("    " * (len(dirs) + 1), f)
                    last_path = path
        return

    step_objects = _workflow_components(settings["steps"])

    # Get part names at build level and build region levels
    all_parts = list(settings["data"]["build"].get("parts", {}).keys())
    build_regions = nested_get(settings, ["data", "build", "build_regions"], {})
    for build_region in build_regions.keys():
        build_region_parts = build_regions[build_region].get("partlist", [])
        all_parts.extend(build_region_parts)
    all_parts = list(set(all_parts))

    # Get list of all segments in build parts and build_region parts
    # Possible options for types segments are:
    # - datatype.build_segmentation_type == "layer": uses layers
    # - datatype.build_segmentation_type == "time": uses time chunks
    all_layers = []
    if datatype.build_segmentation_type == "layer":
        for part in nested_get(settings, ["data", "build", "parts"], []):
            part_layers = nested_get(
                settings, ["data", "build", "parts", part, "layers"], []
            )
            all_layers.extend(part_layers)
        for build_region in nested_get(
            settings, ["data", "build", "build_regions"], []
        ):
            build_region_layers = nested_get(
                settings,
                ["data", "build", "build_regions", build_region, "layerlist"],
                [],
            )
            all_layers.extend(build_region_layers)
    elif datatype.build_segmentation_type == "time":
        for part in nested_get(settings, ["data", "build", "parts"], []):
            part_segments = nested_get(
                settings, ["data", "build", "parts", part, "time_segments"], []
            )
            layers = list(range(len(part_segments)))
            nested_set(settings, ["data", "build", "parts", part, "layers"], layers)
            for segment_index in layers:
                all_layers.append(segment_index)
        for build_region in nested_get(
            settings, ["data", "build", "build_regions"], []
        ):
            build_region_segments = nested_get(
                settings,
                ["data", "build", "build_regions", build_region, "time_segments"],
                [],
            )
            layers = list(range(len(build_region_segments)))
            nested_set(
                settings,
                ["data", "build", "build_regions", build_region, "layerlist"],
                layers,
            )
            for segment_index in layers:
                all_layers.append(segment_index)
    else:
        msg = (
            f"Database type {type(datatype)} has an invalid build_segmentation_type."
            + '" Must be either "layer" or "time".'
        )
        raise LookupError(msg)
    all_layers = list(set(all_layers))

    # Determine which data needs to be added based on component class requirements
    step_obj_prev = None
    for i, (step, step_obj) in enumerate(zip(settings["steps"], step_objects)):
        step_name = step_obj.name
        component_class_name = step_obj.component_class
        print(f"\n- Configuring step {step_name} ({component_class_name})")

        # Raise warning if there is an input requirement and it is the first step
        if (i == 0) and step_obj.input_requirement is not None:
            print(f"Warning: Step {step_name} requires input, but is the first step.")

        # Set the input and output templates
        step_obj.input_template = step.get(step_name).get("input_template")
        if (step_obj.input_template == "") or (step_obj.input_template is None):
            if step_obj_prev is not None:
                step_obj.input_template = step_obj_prev.output_template
        step_obj.output_template = step.get(step_name).get("output_template")

        # Get any CUI labels for the build
        try:
            settings["data"]["build"]["cui-markings"] = datatype.get_cui_info()
        except NotImplementedError:
            settings["data"]["build"]["cui-markings"] = "N/A"
            pass

        # Get the data requirements associated with that class
        skipped_layers = {}
        for data_req in step_obj.data_requirements:
            # For each data requirements, lookup the corresponding data object
            data_class_name = metadata.return_data_class_name(data_req)
            constructor = vars(metadata)[data_class_name]

            # Construct the relevant data object
            if constructor.__base__ == metadata.BuildMetadata:
                nested_keys = ["data", "build", "build_data"]
                nested_get(settings, nested_keys, {})
                data_obj = constructor(datatype)
                datum = {"value": data_obj.value, "unit": data_obj.unit}
                nested_keys.append(data_req)
                nested_set(settings, nested_keys, datum)
            elif constructor.__base__ == metadata.PartMetadata:
                if "build_region" in step_obj.types:
                    nested_keys = ["data", "build", "build_regions"]
                    build_regions = list(nested_get(settings, nested_keys, {}).keys())
                    for build_region in build_regions:
                        nested_keys_buildregion = nested_keys + [
                            build_region,
                            "partlist",
                        ]
                        parts = nested_get(settings, nested_keys_buildregion, [])
                        for part in parts:
                            data_obj = constructor(datatype, str(part))
                            datum = {"value": data_obj.value, "unit": data_obj.unit}
                            nested_partkeys = nested_keys + [
                                build_region,
                                "parts",
                                part,
                                data_req,
                            ]
                            nested_set(settings, nested_partkeys, datum)
                else:
                    nested_keys = ["data", "build", "parts"]
                    parts = nested_get(settings, nested_keys, {})
                    for part in parts.keys():
                        data_obj = constructor(datatype, part)
                        datum = {"value": data_obj.value, "unit": data_obj.unit}
                        nested_partkeys = nested_keys + [part, data_req]
                        nested_set(settings, nested_partkeys, datum)

            # Construct the relevant file object
            elif constructor.__base__ == metadata.BuildFile:
                data_obj = constructor(datatype)
                data_obj.copy_file(overwrite=overwrite)
                datum = {
                    "file_local": data_obj.file_local,
                    "file_database": data_obj.file_database,
                }
                nested_set(settings, ["data", "build", data_req], datum)
            elif constructor.__base__ == metadata.BuildLayerPartsetFile:
                nested_keys = ["data", "build", "layer_data"]
                nested_get(settings, nested_keys, {})
                for layer in all_layers:
                    data_obj = constructor(datatype, all_parts, layer)
                    data_obj.copy_file()
                    datum = {
                        "file_local": data_obj.file_local,
                        "file_database": data_obj.file_database,
                    }
                    nested_layerkey = nested_keys + [f"{layer}", data_req]
                    nested_set(settings, nested_layerkey, datum)
            elif constructor.__base__ == metadata.PartFile:

                def set_partfile_entry(datatype, part, input_dict, nested_keys):
                    data_obj = constructor(datatype, str(part))
                    data_obj.copy_file(overwrite=overwrite)
                    partfile_dict = {
                        "file_local": data_obj.file_local,
                        "file_database": data_obj.file_database,
                    }
                    nested_set(input_dict, nested_keys, partfile_dict)

                if "build_region" in step_obj.types:
                    nested_keys = ["data", "build", "build_regions"]
                    for build_region in nested_get(settings, nested_keys, {}):
                        nested_buildregion_keys = nested_keys + [build_region, "parts"]
                        parts = nested_get(settings, nested_buildregion_keys, {})
                        for part in parts.keys():
                            nested_partkeys = nested_buildregion_keys + [part, data_req]
                            set_partfile_entry(
                                datatype, part, settings, nested_partkeys
                            )
                else:
                    nested_keys = ["data", "build", "parts"]
                    parts = nested_get(settings, nested_keys, {})
                    for part in parts.keys():
                        nested_partkeys = nested_keys + [part, data_req]
                        set_partfile_entry(datatype, part, settings, nested_partkeys)

            elif constructor.__base__ == metadata.LayerFile:

                def set_layerfile_entry(datatype, part, layer, input_dict, nested_keys):
                    data_obj = constructor(datatype, part, layer)
                    data_obj.copy_file(overwrite=overwrite)
                    layerfile_dict = {
                        "file_local": data_obj.file_local,
                        "file_database": data_obj.file_database,
                    }
                    nested_set(input_dict, nested_keys, layerfile_dict)

                if "build_region" in step_obj.types:
                    nested_keys = ["data", "build", "build_regions"]
                    builds_regions = list(nested_get(settings, nested_keys, {}).keys())
                    for build_region in builds_regions:
                        parts = nested_get(
                            settings, nested_keys + [build_region, "partlist"], []
                        )
                        for part in parts:
                            part_layers = nested_get(
                                settings, nested_keys + [build_region, "layerlist"], []
                            )
                            for part_layer in part_layers:
                                layer = f"{part_layer}"
                                nested_layerkeys = nested_keys + [
                                    build_region,
                                    "parts",
                                    part,
                                    "layer_data",
                                    layer,
                                    data_req,
                                ]
                                try:
                                    set_layerfile_entry(
                                        datatype,
                                        part,
                                        layer,
                                        settings,
                                        nested_layerkeys,
                                    )
                                except Exception as error:  # pragma: no cover - re-raise path covered below
                                    if not (
                                        _can_skip_missing_layers(step_obj, settings)
                                        and _is_missing_layer_error(error)
                                    ):
                                        raise
                                    skipped_layers.setdefault(build_region, set()).add(
                                        int(layer)
                                    )
                                    _remove_missing_build_region_layer(
                                        settings, build_region, layer
                                    )
                                    break
                else:
                    parts = nested_get(settings, ["data", "build", "parts"], {})
                    for part in parts.keys():
                        # Check for layers in part dictionary
                        part_layers = nested_get(parts, [part, "layers"], [])
                        for part_layer in part_layers:
                            layer = f"{part_layer}"
                            nested_keys = [
                                "data",
                                "build",
                                "parts",
                                part,
                                "layer_data",
                                layer,
                                data_req,
                            ]
                            try:
                                set_layerfile_entry(
                                    datatype, part, layer, settings, nested_keys
                                )
                            except Exception as error:  # pragma: no cover - re-raise path covered below
                                if not (
                                    _can_skip_missing_layers(step_obj, settings)
                                    and _is_missing_layer_error(error)
                                ):
                                    raise
                                skipped_layers.setdefault(part, set()).add(int(layer))
                                _remove_missing_part_layer(settings, part, layer)

                        # Check for layers in region dictionary
                        regions = nested_get(parts, [part, "regions"], {})
                        for region in regions.keys():
                            region_layers = nested_get(
                                parts, [part, "regions", region, "layers"], []
                            )
                            for region_layer in region_layers:
                                layer = f"{region_layer}"
                                nested_keys = [
                                    "data",
                                    "build",
                                    "parts",
                                    part,
                                    "regions",
                                    region,
                                    "layer_data",
                                    layer,
                                    data_req,
                                ]
                                set_layerfile_entry(
                                    datatype, part, layer, settings, nested_keys
                                )

        _warn_for_skipped_layers(step_name, skipped_layers)

        # Save data to step object
        step_obj.apply_settings(
            step[step_name], settings.get("data"), settings.get("myna")
        )

        # Make needed directories and copy data dict to each case directory
        case_dirs = step_obj.get_files_from_template("")
        for case_dir in case_dirs:
            # Set up case directory if it doesn't exist
            if not os.path.exists(case_dir):
                os.makedirs(case_dir)

            # Select only relevant build, part, and layer information
            data_dict_case = {"build": {}}
            data_dict_case["build"] = copy.deepcopy(settings["data"]["build"])
            base_path = os.path.abspath(os.path.dirname(input_file))
            build_struct = (
                os.path.abspath(case_dir).replace(base_path, "").split(os.sep)
            )
            if "build_region" in step_obj.types:
                data_dict_case["build"].pop("parts", None)
                build_region = build_struct[2]
                build_region_parts = data_dict_case["build"]["build_regions"][
                    build_region
                ]["parts"]
                keys = list(data_dict_case["build"]["build_regions"].keys())
                for key in keys:
                    if key != build_region:
                        data_dict_case["build"]["build_regions"].pop(key, None)
                    else:
                        if "part" in step_obj.types:
                            nested_buildregion_keys = [
                                "build",
                                "build_regions",
                                build_region,
                                "parts",
                            ]
                            build_region_parts = nested_get(
                                data_dict_case, nested_buildregion_keys, {}
                            )
                            for part in build_region_parts.keys():
                                if "layer" in step_obj.types:
                                    layer = build_struct[3]
                                    nested_layerdata_keys = nested_buildregion_keys + [
                                        part,
                                        "layer_data",
                                    ]
                                    part_layer_data = nested_get(
                                        data_dict_case, nested_layerdata_keys, {}
                                    )
                                    for key in part_layer_data.keys():
                                        if key != str(layer):
                                            data_dict_case["build"]["parts"][part][
                                                "layer_data"
                                            ].pop(key, None)
                                    nested_layerlist_keys = nested_buildregion_keys + [
                                        part,
                                        "layerlist",
                                    ]
                                    nested_set(
                                        data_dict_case,
                                        nested_layerlist_keys,
                                        [int(layer)],
                                    )
            elif "part" in step_obj.types:
                part = build_struct[2]
                keys = list(data_dict_case["build"]["parts"].keys())
                for key in keys:
                    if key != part:
                        data_dict_case["build"]["parts"].pop(key, None)
                if "region" in step_obj.types:
                    region = build_struct[3]
                    keys = list(
                        data_dict_case["build"]["parts"][part]["regions"].keys()
                    )
                    for key in keys:
                        if key != region:
                            data_dict_case["build"]["parts"][part]["regions"].pop(
                                key, None
                            )
                    if "layer" in step_obj.types:
                        layer = build_struct[4]
                        keys = list(
                            data_dict_case["build"]["parts"][part]["regions"][region][
                                "layer_data"
                            ].keys()
                        )
                        for key in keys:
                            if key != str(layer):
                                data_dict_case["build"]["parts"][part]["regions"][
                                    region
                                ]["layer_data"].pop(key, None)
                        data_dict_case["build"]["parts"][part]["regions"][region][
                            "layers"
                        ] = [int(layer)]
                elif "layer" in step_obj.types:
                    layer = build_struct[3]
                    keys = list(
                        nested_get(
                            data_dict_case, ["build", "parts", part, "layer_data"], {}
                        ).keys()
                    )
                    for key in keys:
                        if key != str(layer):
                            data_dict_case["build"]["parts"][part]["layer_data"].pop(
                                key, None
                            )
                    data_dict_case["build"]["parts"][part]["layers"] = [int(layer)]

            # Copy basic information about the Myna workflow
            data_dict_case["myna"] = nested_get(settings, ["myna"])

            # Add information about the git repository (if present)
            try:
                repo_path = os.path.abspath(
                    os.path.join(os.environ["MYNA_INSTALL_PATH"], "..", "..")
                )
                repo = Repo(repo_path)
                nested_set(
                    data_dict_case, ["myna", "git", "commit"], repo.head.commit.hexsha
                )
                nested_set(
                    data_dict_case, ["myna", "git", "branch"], str(repo.active_branch)
                )
                nested_set(
                    data_dict_case, ["myna", "git", "origin"], repo.remotes.origin.url
                )
                is_dirty = repo.is_dirty()
                nested_set(data_dict_case, ["myna", "git", "is_dirty"], is_dirty)
                if is_dirty:
                    dirty_files = []
                    untracked_files = []
                    diffs = repo.head.commit.diff(None)
                    for d in diffs:
                        dirty_files.append(str(d.a_path))
                    for untracked in repo.untracked_files:
                        untracked_files.append(untracked)
                    nested_set(
                        data_dict_case, ["myna", "git", "dirty_files"], dirty_files
                    )
                    nested_set(
                        data_dict_case,
                        ["myna", "git", "untracked_files"],
                        untracked_files,
                    )
                nested_set(
                    settings,
                    ["myna", "git"],
                    nested_get(data_dict_case, ["myna", "git"]),
                )
            except (InvalidGitRepositoryError, TypeError):
                # InvalidGitRepositoryError: Not a Git repository
                # TypeError: HEAD is detached
                pass

            # Set configure data
            nested_set(
                data_dict_case,
                ["myna", "configure"],
                nested_get(settings, ["myna", "configure"]),
            )

            # Write data to case directory
            myna_data_file = os.path.join(case_dir, "myna_data.yaml")
            write_input(data_dict_case, myna_data_file, relative_paths=True)

        # Show the inputs associated with the step
        if step_obj.input_requirement is not None:
            print(f'  > Expecting input for step "{step_name}":')
            if step_obj_prev is not None:
                files, exists, valid = step_obj.get_input_files(step_obj_prev)
                if len(files) > 0:
                    for f, e, v in zip(files, exists, valid):
                        print(f"    - {f} (exists = {e}, valid = {v})")

        # Set the outputs associated with the step
        if step_obj.output_requirement is not None:
            print(f'  > Expecting output for step "{step_name}":')
            step_obj.apply_settings(
                step[step_name], settings.get("data"), settings.get("myna")
            )
            files, exists, valid = step_obj.get_output_files()
            if len(files) > 0:
                for f, e, v in zip(files, exists, valid):
                    print(f"    - {f} (exists = {e}, valid = {v})")
            nested_set(settings, ["data", "output_paths", step_name], files)

        # Save step as previous step to get input files for next step
        step_obj_prev = step_obj

        print(f'  > "{step_name}" complete\n')

    # Write out configuration metadata
    nested_set(
        settings,
        ["myna", "configure", "datetime-end"],
        datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    )

    write_input(settings, output_file, relative_paths=True)
