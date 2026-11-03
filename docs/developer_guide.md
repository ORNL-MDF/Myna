---
title: Myna Developer Guide
---

This guide focuses on extending Myna. For local validation details, see
[Testing](testing.md). For documentation maintenance, see
[Documentation](documentation.md).

## Local development workflow

Check that the current shell can find `uv` and has writable caches expected by the
repository:

```bash
python3 scripts/check_dev_tools.py
```

Install development dependencies from the repository root with:

```bash
uv sync --frozen --extra dev
```

Then rerun the preflight to verify that `pytest`, `ruff`, `mkdocs`, and `pre-commit`
are available through `uv run`:

```bash
python3 scripts/check_dev_tools.py
```

Some coding-agent and container shells do not inherit the same `PATH` or writable home
cache directories as an interactive terminal. If the preflight reports cache errors,
set writable cache locations before running `uv` or `pre-commit`:

```bash
export UV_CACHE_DIR=/tmp/uv-cache
export PRE_COMMIT_HOME=/tmp/pre-commit-cache
```

In PowerShell, use:

```powershell
$env:UV_CACHE_DIR = "/tmp/uv-cache"
$env:PRE_COMMIT_HOME = "/tmp/pre-commit-cache"
```

Run the default validation loop with:

```bash
uv run ruff format
uv run ruff check
uv run pytest
```

If you change dependencies, run `uv lock` and commit the updated `uv.lock`. If you
change documentation, run `uv run python scripts/check_docs_harness.py`; for MkDocs
pages, generate API docs with `uv run scripts/group_docs.py` and then run
`uv run mkdocs build --strict`.

## Developing new workflow components

The most common activity that will require development is implementing a new
workflow component to enable additional functionality. Before starting to implement
a new component you should answer several questions:

### Will this component require input files?

For example, a microstructure simulation may require thermal or solidification data.
If the component does require input files, then check if an existing `myna.core.files`
class exists with the required properties.

If there is no existing class, then you will have to implement a new `myna.core.files`
class. The `myna.core.files.FileVTK` is an example of a minimally
implemented class. It defines a file type (.vtk) and a basic check to determine if the
file is valid, i.e., if it has the extension of .vtk.

### What metadata does the component require from the build?

For example, a microstructure simulation would likely require the name of the material
to correctly set material properties. Check if existing classes for what you need
are defined in `myna.core.metadata`.

If class do not exist for one or more of required metadata values, then you will have
to make additional classes for each of the require metadata. There are two types of
metadata base classes, file-based and value-based metadata. The file-based metadata
base classes are defined in `myna.core.metadata.file` and define
file metadata as being associated with a build, a part, or a layer. The value-based
metadata base classes are defined in `myna.core.metadata.data` and
can be associated with a build or a part.

### What kind of file will the simulation output?

For example, a microstructure simulation may output a 3D volume of grain orientations.
Similar to the input files, check if an existing `myna.core.files` class exists with the
the required properties.

If there is no existing class, then you will have to create one. In addition to the
same considerations as input files, you may also want to implement `get_values_for_sync`
functionality if you intend for contents from that file to be uploaded back to the
database, however, this is optional (more on that later).

### Implementing the workflow component

With the above questions addressed, it is now time to implement a new component class.
An good example of a component class with the features mentioned above is
`myna.core.components.ComponentSolidificationPart`.
That class does not require a particular input file, it outputs a file class of `FileGV`
and requires several pieces of metadata. Additionally, it is associated with
layer-wise part simulations, hence the extension of the component types
`self.types.extend(["part", "layer"])`. The main functionality of components are
largely defined in the base Component class with the intention to keep implementing
new components fairly lightweight.

Once a new component is implemented, the `myna config` functionality will be enabled,
regardless of if there is an existing application. This will allow you to test that the
correct metadata is being supplied to the case directories. When composing your
input file, just provide an arbitrary name for the application, e.g., "test".

During configuration, adjacent components must have compatible declared file types.
A component requiring input must follow a component that produces that type (or a
subclass). A mismatch raises an error naming both steps and file types before
metadata extraction. A first step with an input requirement retains its existing
warning, so workflows using independently supplied inputs remain possible.

For workflows that request explicit layer lists, `myna config` normally fails when a
requested layer cannot be loaded from the database. Users can opt into best-effort
configuration for independent layer-wise cases with:

```yaml
myna:
  ignore_missing_layers: true
```

That flag only applies to configure-time `LayerFile` metadata for workflows whose
cases are independent by layer, such as part-layer or build-region-layer steps.
Region-layer steps still fail when any requested layer is missing because those cases
depend on the complete requested layer set.

For time-segmented builds, each part and build region gets its own zero-based
layer indices. A region with three time segments uses layers `0, 1, 2`
regardless of the number of segments in other regions or parts.

By default, `myna run` fails when an application finishes without producing one of its
expected output files. For best-effort workflows, the Myna-level `ignore_output_errors` flag
can skip that output-validation failure and continue to the next workflow step:

```yaml
myna:
  ignore_output_errors: true
```

This option only suppresses the component's missing or invalid output-file check.
Errors raised while configuring, executing, or postprocessing an application remain
fatal.

### Documentation impact for component types

Adding a new component class or component type under `src/myna/core/components/` uses
an expected Myna extension point, but it still touches an architecture-sensitive path.
The docs harness cannot infer from the diff whether a component change only extends
existing behavior or changes subsystem boundaries, control flow, or public extension
patterns.

If the change introduces a new public component pattern, component type, workflow
behavior, command, input shape, or extension point, update this guide and possibly
`ARCHITECTURE.md`. If the change only adds a concrete component using the existing
extension pattern, local docs harness and pre-commit checks may fail unless you provide
an explicit no-docs-needed rationale:

```bash
MYNA_DOCS_HARNESS_NO_ARCH_DOCS_REASON="extends an existing component extension point without changing architecture boundaries" \
  uv run python scripts/check_docs_harness.py
```

For PR CI, include the same decision in the PR body outside HTML comments:

```text
Architecture/docs: no update needed - extends an existing component extension point without changing architecture boundaries.
```

## Developing new applications

The top-level `myna.application` package loads application backends when their
submodule is accessed. Keep backend-specific Python imports inside the backend
package; importing `myna` or `myna.core` should not require an unrelated optional
application dependency. Missing backend dependencies may consequently be reported
when that backend is accessed rather than during the initial package import.

The same rule applies to database adapters: import the adapter or select its
datatype before using adapter-specific functionality. Avoid relying on wildcard
imports when optional backends are not installed, since wildcard imports resolve
all names listed in `__all__`.

Once a new component is implemented, you will have to implement a corresponding
application (app) to use with `myna run`. Applications consist of up to three stage
modules:

1. `configure.py`: Module that configures the files within each Myna case folder
generated during `myna config`. At the end of this stage, each case folder should be a
valid case directory for whatever model is being run.
2. `execute.py`: Module that executes the model for each case.
3. `postprocess.py`: Module that converts the output of the model into the required
myna file format for the component. This may be part of `execute.py`, as well.

These stage modules are imported and called sequentially by `Component.run_component`.
Each module should define a function named for the stage (`configure`, `execute`, or
`postprocess`) or a `main()` function. The stages are mainly separated for clarity of
the app functionality and for handling runtime issues. *Technically* all functionality
can be in one stage, however, this may get confusing so it is recommended to split
functions into three stages. If the model is not Python-based, these stages can simply
wrap other commands as needed. All steps are optional and if one of these modules is
not present, it will be ignored.

During `configure`, Mist-backed 3DThesis, AdditiveFOAM and Adamantine wrappers
use the bundled material selected by the build metadata. Set `mist-file` to
an absolute path or a JSON path relative to the workflow input file to supply
custom data. Alternatively, set `skip-mist: true` to keep the template's
material properties and laser absorption. Case-specific settings such as
preheat and beam power still apply. The two options are mutually exclusive.

Many of the already implemented apps use the `argparse` library to parse
user-specified inputs. In the input file, `configure`, `execute`, and
`postprocess` allow users to pass options to each stage for the app. Any parameters
that you wish to have accessible to users are intended to be adjusted through such
options, which are exposed to the active stage through `sys.argv` in the format
`--key value` or `--key` for Boolean flags. For Boolean flags, the assumed behavior is
False if the flag is not passed and True if the flag is passed.
The MPI flag string is passed as a single `--mpiflags=value` argument so a
single dash-prefixed flag (such as `--oversubscribe`) is not mistaken for
another Myna option. The MPI launcher accepts optional surrounding quotes
and splits the flag string on whitespace.

Use `MynaApp.start_subprocess` or `start_subprocess_with_mpi_args` to follow
the stage's Docker configuration. Pass `use_docker=False` to run a command on
the host with the configured environment script, if any. The next call still
uses the stage defaults. Pass only options supported by the selected launcher.

Applications that derive from `MynaApp` should read workflow state from app attributes
such as `self.input_file`, `self.step_name`, `self.last_step_name`, and
`self.step_index`. Avoid reading `MYNA_*` environment variables directly in new app
code; those names are only populated temporarily while a stage is running for
compatibility with existing wrappers and direct stage invocation through Myna 1.2.
These environment fallbacks and temporary environment exposure are deprecated in
Myna 1.2 and will be removed in Myna 1.3. Use `WorkflowContext`, `MynaApp` workflow
attributes, or `get_workflow_input_file()` instead. `MYNA_CONFIG_INPUT` is deprecated
on the same schedule.

For `MynaApp` stage arguments, declare options in `register_configure_arguments()`,
`register_execute_arguments()`, or `register_postprocess_arguments()`. The base
`parse_*_arguments()` methods resolve registered values. Overriding those parsing
methods as registration hooks is deprecated in Myna 1.2 and will be removed in Myna
1.3. The shared `--exec` option is deprecated; use the application-specific executable
option. The legacy `--mpiargs` string is deprecated; use `--mpiexec`, `--np`, and
`--mpiflags`. These compatibility paths and their conversion or precedence behavior
will be removed in Myna 1.3.

Because stage modules are imported and executed in-process, they should restore any
global process state they modify, especially the current working directory. Prefer
`myna.core.utils.working_directory()` over bare `os.chdir()` calls.

`MynaApp.copy_template_to_case` initializes a missing or empty case directory
and one containing only `myna_data.yaml`. If any other files are present,
the helper skips copying unless you enable overwrite.

It is likely that your app will require a `template` directory, or a set of input
files for your model that get copied into every case. If you are using a template
directory, then the intended functionality is that during `configure.py` the template
folder is copied into each of the case directory *and then updated*. Updating the files
inside the original template folder should be avoided. When users can point an app at
a custom template directory, prefer targeted updates to the copied files for the
parameters that the app explicitly owns rather than regenerating whole template files;
that preserves user-provided settings that are outside the app's declared interface.

## Declaring application executables

`MynaApp` does not register an executable option. An application that runs one external
binary registers an app-level `exec` argument with its default executable name, for
example `self.register_argument("--exec", default="ExaCA", type=str, ...)`, and runs
`self.args.exec`. `exec` is a single string. Applications that do not register `--exec`
ignore it if a user supplies one.

Applications that need more than one binary (for example Cubit, which uses `psculpt` and
`epu`) should not overload `exec`. Define a custom argument, such as `cubitpath`, and use
it to set an internal variable for each binary so every executable is routed to the
right place.

Override `get_required_executables(operation)` to return the executables needed for
`"configure"`, `"execute"`, or `"postprocess"`; `myna config` and `myna validate` use
that list to check each executable before any workflow files are created.

## Versioning applications

There is base `MynaApp` functionality to extract a version number from process output
given a regex pattern to match. This can be used to have branching behavior in a Myna
application based on the version of the executable that is being used. Adding in branching
logic instead of updating the logic to handle only the most recent version of a code
is generally preferable for backwards compatibility.

When app wrappers gate behavior on executable versions, Myna compares versions using the
numeric `major.minor.patch` components parsed from the discovered version string. This
follows semver ordering for the numeric core. Suffixes such as `-dev` or other build- or
packaging-specific trailing labels are intentionally ignored for version-specific checks
performed through `myna.core.utils.parse_version_tuple()` and
`myna.core.utils.version_at_least()`. Omitted trailing numeric components are treated
as zero, so versions such as `4.0` and `4.0.0` compare equally.
If a wrapper enforces an app-specific minimum executable version, document that minimum
in the corresponding user-facing example or app documentation so workflow authors can
see the requirement before runtime.

If an executable does not expose a clean banner version and an app must recover a version
from embedded binary strings, prefer normalizing the discovered token to the comparable
numeric semver core before using it in app-level minimum-version checks. This keeps app
decisions stable across packaging differences that may preserve the numeric release while
altering or truncating suffix text.

## Application stage arguments

Applications define stage options in their `MynaApp` argument methods. `myna run`
collects workflow and workspace settings through `Component.get_step_args_list()` and
passes them through the shared stage argument loader. Input-file values override
workspace values. Executable validation uses the same definitions and resolved values,
without executing the stage or changing `sys.argv`. Resolved defaults remain structured
values on the app object.
