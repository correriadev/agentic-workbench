#!/usr/bin/env python3
"""Run the committed phone-harness suite in a disposable standalone Git checkout.

Upstream tests expect their component root to contain .git. Export the committed
subtree instead of changing those tests or creating a nested checkout in Workbench.
"""
import io
import os
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile


ROOT = Path(__file__).resolve().parents[1]
COMPONENT = "components/phone-harness"


def main():
    try:
        status = subprocess.run(
            ["git", "status", "--porcelain", "--untracked-files=no", "--", COMPONENT],
            cwd=ROOT, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        )
        if status.stdout.strip():
            print("phone-harness: tracked component changes are not committed. "
                  "Commit the component candidate first; this runner tests HEAD.", file=sys.stderr)
            return 2
        exported = subprocess.run(
            ["git", "archive", "--format=tar", f"HEAD:{COMPONENT}"],
            cwd=ROOT, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        )
        with tempfile.TemporaryDirectory(prefix="workbench-phone-harness-") as temporary:
            checkout = Path(temporary)
            with tarfile.open(fileobj=io.BytesIO(exported.stdout)) as archive:
                archive.extractall(checkout, filter="data")
            subprocess.run(["git", "init", "-q"], cwd=checkout, check=True)
            env = dict(os.environ)
            env.update(PHONE_HARNESS_TELEMETRY="0", PHONE_HARNESS_NO_UPDATE_CHECK="1",
                       PYTHONPATH=str(checkout / "src"))
            return subprocess.call(
                [sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"],
                cwd=checkout, env=env,
            )
    except (OSError, tarfile.TarError, subprocess.CalledProcessError) as error:
        detail = getattr(error, "stderr", None)
        print(f"phone-harness: {error}", file=sys.stderr)
        if detail:
            print(detail.decode(errors="replace").strip(), file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
