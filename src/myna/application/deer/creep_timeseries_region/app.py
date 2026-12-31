#
# Copyright (c) Oak Ridge National Laboratory.
#
# This file is part of Myna. For details, see the top-level license
# at https://github.com/ORNL-MDF/Myna/LICENSE.md.
#
# License: 3-clause BSD, see https://opensource.org/licenses/BSD-3-Clause.
#
"""Defines the application behavior for the `deer/creep_timeseries_region` application"""

import os
import shutil
import subprocess
import numpy as np
import polars as pl
from myna.application.deer import DeerApp, NetCDF4Dataset
from myna.core.utils import working_directory


class CreepTimeseriesRegionDeerApp(DeerApp):
    """`MynaApp` class to run a Deer creep simulation by taking in an Exodus mesh file
    with Euler Angle variables. Outputs an Exodus file for visualization (not used by
    Myna) and a CSV file with the time series data (used for Myna).

    > ![warning]
    >
    > There is not currently a material database associated with this application, so
    > material-specific behavior will not automatically be resolved. To run this
    > application with different material behavior than the default SS316H simplified
    > behavior, use the `--template` option in the configure dictionary of Myna input
    > file and point to the modified template. Note that file names must be the same
    > for this app to work:
    >
    > - "case.i"
    > - "grain_boundary_properties.i"
    > - "material_model.xml"
    """

    def __init__(self):
        super().__init__()
        self.class_name = "creep_timeseries_region"

        # Set names for template files
        self.orientation_file_name = "orientation.txt"
        self.grain_boundary_file_name = "grain_boundary_properties.i"
        self.case_input_file_name = "case.i"
        self.material_model_file_name = "material_model.xml"
        self.output_csv_name = "wCreep_out.csv"

    def register_configure_arguments(self):
        """Check for arguments relevant to the configure step and update app settings"""
        self.register_argument(
            "--loaddir",
            default="z",
            type=str,
            help='(str) loading direction ("x" , "y", "z")',
        )
        self.register_argument(
            "--load",
            default="100",
            type=float,
            help="(float) load in Newtons",
        )
        super().register_configure_arguments()

    def configure_case(self, case_dir, exodus_file):
        """Configure a single case

        Args:
            case_dir: directory to configure into a valid Deer case
            exodus_file: Exodus mesh file associated with the case"""
        self.copy_template_to_case(case_dir)
        exodus_file = self.copy_mesh_to_case(case_dir, exodus_file)
        self.generate_orientation_file(case_dir, exodus_file)
        self.update_case_loading_parameters(case_dir, exodus_file)

    def configure(self):
        """Configure all cases for the Myna step"""

        # Check for arguments relevant to the configure step
        self.load_stage_arguments("configure")

        # Get input (exodus_files) and output paths, then iterate through cases
        exodus_files = self.settings["data"]["output_paths"][self.last_step_name]
        output_files = self.settings["data"]["output_paths"][self.step_name]
        case_dirs = [os.path.dirname(x) for x in output_files]
        for case_dir, exodus_file in zip(case_dirs, exodus_files):
            self.configure_case(case_dir, exodus_file)

    def copy_mesh_to_case(self, case_dir, exodus_mesh_file):
        """Copy the upstream mesh into the current case directory and return its path."""

        case_dir = os.path.abspath(case_dir)
        exodus_mesh_file = os.path.abspath(exodus_mesh_file)
        case_mesh_file = os.path.join(case_dir, os.path.basename(exodus_mesh_file))
        shutil.copy2(exodus_mesh_file, case_mesh_file)
        return case_mesh_file

    def run_case(self, exodus_mesh_file, case_dir):
        """Run a case based on the given input and output file paths

        Args:
            exodus_mesh_file: Exodus mesh file to use as Deer input
            case_dir: directory containing a valid Deer case to run
        """

        # Get mesh properties
        mesh_data = NetCDF4Dataset(exodus_mesh_file)

        # Launch process
        case_dir = os.path.abspath(case_dir)
        exodus_mesh_file = os.path.abspath(exodus_mesh_file)
        host_path_map = {
            "grain_boundary": os.path.join(case_dir, self.grain_boundary_file_name),
            "case_input": os.path.join(case_dir, self.case_input_file_name),
            "exodus_mesh": exodus_mesh_file,
            "orientation": os.path.join(case_dir, self.orientation_file_name),
            "material_model": os.path.join(case_dir, self.material_model_file_name),
        }
        with working_directory(case_dir):
            with open("deer_run.log", "w", encoding="utf-8") as f:
                container_case_path = "/home/myna"
                path_map = host_path_map
                kwargs = {
                    "stdout": f,
                    "stderr": subprocess.STDOUT,
                }
                if self.args.docker_image is not None:
                    path_map = {
                        key: os.path.join(
                            container_case_path,
                            os.path.relpath(path, start=case_dir),
                        )
                        for key, path in host_path_map.items()
                    }
                    kwargs = {
                        "remove": True,
                        "volumes": {
                            case_dir: {"bind": container_case_path},
                        },
                        "working_dir": container_case_path,
                    }
                cmd_args = [
                    self.args.exec,
                    "-i",
                    path_map["grain_boundary"],
                    path_map["case_input"],
                    f"Mesh/base/file={path_map['exodus_mesh']}",
                    "UserObjects/euler_angle_file/prop_file_name"
                    + f"={path_map['orientation']}",
                    "UserObjects/euler_angle_file/read_type=block",
                    f"UserObjects/euler_angle_file/nblock={mesh_data.max_block_number}",
                    "Materials/stress/database" + f"={path_map['material_model']}",
                ]
                if self.args.docker_image is not None:
                    cmd_args.extend([">>", "deer_run.log", "2>&1"])
                process = self.start_subprocess_with_mpi_args(cmd_args, **kwargs)
        return process

    def execute(self):
        """Run all cases for the Myna step"""
        self.load_stage_arguments("execute")
        csv_files = self.settings["data"]["output_paths"][self.step_name]
        processes = []
        for csv_file in csv_files:
            if (not os.path.exists(csv_file)) or (self.args.overwrite):
                # Execute the case
                case_dir = os.path.dirname(csv_file)
                exodus_file = self.get_case_mesh_path(case_dir)
                process = self.run_case(exodus_file, case_dir)

                # Handle serial versus batch submission processes
                if self.args.batch:
                    processes.append(process)
                else:
                    self.wait_for_process_success(process)

        # Wait for batched jobs to finish
        if self.args.batch:
            self.wait_for_all_process_success(processes)

        # Copy output to the Myna format
        # Deer output has the following column names (units):
        #
        #   - "time": elapsed time (h)
        #   - "D_avg","D_max","D_min"
        #   - "a","b"
        #   - "strain": engineering strain
        #   - "strain_rate": (s^-1)

        for myna_file in csv_files:
            case_dir = os.path.dirname(myna_file)
            case_file = os.path.join(case_dir, self.output_csv_name)
            case_data = pl.read_csv(case_file)
            case_data = case_data.with_columns(
                (pl.col("time") * 3600).alias("time (s)")
            )
            myna_data = case_data.select(["time (s)", "strain"])
            myna_data.write_csv(myna_file)

    def generate_orientation_file(self, case_dir, exodus_mesh_file):
        """Generates the orientation file for an Exodus file with stored Euler angle
        variables: "euler_bunge_zxz_phi1", "euler_bunge_zxz_Phi", and "euler_bunge_zxz_phi2"

        Args:
            case_dir: path to case directory to generate the orientation file for
            exodus_mesh_file: path to the mesh file to get orientations from
        """

        mesh_data = NetCDF4Dataset(exodus_mesh_file)

        np.savetxt(
            os.path.join(case_dir, self.orientation_file_name),
            mesh_data.get_full_orientation_array(),
            delimiter=" ",
            fmt="%.6f",
        )

    def get_case_mesh_path(self, case_dir):
        """Return the staged Exodus mesh path for a configured case."""

        output_mesh_base = os.path.splitext(self.output_csv_name)[0]
        configured_outputs = {
            f"{output_mesh_base}{suffix}" for suffix in (".e", ".exo", ".exoII")
        }
        case_files = [
            os.path.join(case_dir, filename)
            for filename in os.listdir(case_dir)
            if filename.endswith((".e", ".exo", ".exoII"))
            and filename not in configured_outputs
            and os.path.isfile(os.path.join(case_dir, filename))
        ]
        if len(case_files) != 1:
            raise FileNotFoundError(
                f"Expected exactly one staged Exodus mesh in {case_dir}, found "
                + f"{len(case_files)}: {sorted(os.path.basename(x) for x in case_files)}"
            )
        return case_files[0]

    def update_case_loading_parameters(self, case_dir, exodus_mesh_file):
        """Update case input file with loading direction, load, and RVE size

        Args:
            case_dir: path to the case directory to update"""

        # Get Deer template case file
        deer_case_input_file = os.path.join(case_dir, self.case_input_file_name)
        with open(deer_case_input_file, "r", encoding="utf-8") as f:
            input_file_str = f.read()

        # Get mesh dimensions
        mesh_data = NetCDF4Dataset(exodus_mesh_file)
        if self.args.loaddir.lower() == "x":
            rve_length = mesh_data.range[0]
        elif self.args.loaddir.lower() == "y":
            rve_length = mesh_data.range[1]
        elif self.args.loaddir.lower() == "z":
            rve_length = mesh_data.range[2]
        else:
            raise ValueError('loaddir must be "x", "y", or "z"')

        # Update string values
        input_file_str = input_file_str.replace("{LOADDIR}", str(self.args.loaddir))
        input_file_str = input_file_str.replace("{LOAD}", str(self.args.load))
        input_file_str = input_file_str.replace("{RVE_LENGTH}", str(rve_length))
        input_file_str = input_file_str.replace(
            "{OUTPUT_NAME}", str(self.output_csv_name.replace(".csv", ""))
        )

        with open(deer_case_input_file, "w", encoding="utf-8") as f:
            f.write(input_file_str)
