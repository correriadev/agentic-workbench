#!/usr/bin/env python3
"""Run the integrated phone-harness source with Workbench privacy defaults."""
import argparse
import os
from pathlib import Path
import subprocess
import sys


# Isolated Python excludes the caller's working directory, PYTHONPATH and user
# site packages. The selected interpreter's environment still supplies pyobjc
# on macOS. Keep the caller's cwd and stdin for scripts and their relative files.
BOOTSTRAP = """import runpy, sys
sys.path.insert(0, sys.argv.pop(1))
sys.argv[0] = "phone-harness"
runpy.run_module("phone_harness.run", run_name="__main__")
"""


def command_name(arguments):
    """Find the upstream command after its global session selector."""
    words = iter(arguments)
    for word in words:
        if word == "--session":
            next(words, None)
        elif not word.startswith("--session="):
            return word
    return None


def main(argv=None):
    parser = argparse.ArgumentParser(
        description=__doc__,
        epilog="Put upstream arguments after --. With none, pass a Python script on stdin.",
    )
    parser.add_argument("--workbench", type=Path,
                        help="Workbench checkout; otherwise AGENTIC_WORKBENCH_ROOT or this skill's repository")
    parser.add_argument("--python", default=sys.executable, metavar="EXECUTABLE",
                        help="Python with the component dependencies installed (default: this interpreter)")
    parser.add_argument("harness_args", nargs=argparse.REMAINDER, metavar="ARG")
    args = parser.parse_args(argv)
    arguments = args.harness_args
    if arguments[:1] == ["--"]:
        arguments = arguments[1:]
    if command_name(arguments) == "update":
        parser.error("Update the integrated component through upstreams/README.md; "
                     "the upstream CLI update command does not preserve Workbench integration.")

    selected = args.workbench or os.environ.get("AGENTIC_WORKBENCH_ROOT")
    if selected is None:
        parents = Path(__file__).resolve().parents
        selected = parents[3] if len(parents) > 3 else parents[-1]
    root = Path(selected).expanduser().resolve()
    component = root / "components" / "phone-harness"
    source = component / "src"
    required = (component / "pyproject.toml", source / "phone_harness" / "__init__.py",
                source / "phone_harness" / "run.py")
    if not all(path.is_file() for path in required):
        parser.error(f"Integrated components/phone-harness is unavailable under {root}. "
                     "Set --workbench or AGENTIC_WORKBENCH_ROOT to the Workbench checkout; "
                     "no global or PyPI installation will be substituted.")

    env = dict(os.environ)
    env.update(DO_NOT_TRACK="1", PHONE_HARNESS_TELEMETRY="0", PHONE_HARNESS_NO_UPDATE_CHECK="1")
    command = [args.python, "-I", "-B", "-c", BOOTSTRAP, str(source), *arguments]
    try:
        return subprocess.call(command, env=env)
    except OSError as error:
        parser.error(f"Could not run Python {args.python!r}: {error}")
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
