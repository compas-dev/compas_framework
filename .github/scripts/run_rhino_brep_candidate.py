"""Run the BRep round trips with installed candidate wheels and the Rhino 8 bundle."""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from time import monotonic
from time import sleep
from zipfile import ZipFile

from candidate_artifacts import sha256_file
from candidate_artifacts import verify_offline_bundle

DEFAULT_RHINOCODE = Path("/Applications/Rhino 8.app/Contents/Resources/bin/rhinocode")
HARNESS = Path(__file__).resolve().parents[1] / "brep-interchange"

_INSTALLATION_CHECK = """
import importlib
import sys
from importlib.metadata import distribution
from pathlib import Path

site = Path(sys.argv[1]).resolve()
for name in ("compas", "compas_occ"):
    module = importlib.import_module(name)
    installed = distribution(name)
    assert Path(module.__file__).resolve().is_relative_to(site), module.__file__
    assert Path(installed.locate_file("")).resolve() == site, installed.locate_file("")
    print(f"{name} {installed.version} installed from the selected wheel")
"""


def _candidate_wheels(bundle: Path) -> tuple[Path, Path]:
    manifest = verify_offline_bundle(bundle, brep=True)
    wheels = {item.distribution: bundle / "wheels" / item.wheel.filename for item in manifest.packages}
    return wheels["compas"], wheels["compas-occ"]


def _rhino_id(rhinocode: Path) -> str:
    result = subprocess.run([rhinocode, "list"], check=True, capture_output=True, text=True, timeout=30)
    ids = re.findall(r"^\s*\d+\s+(rhinocode_remotepipe_\S+)", result.stdout, re.MULTILINE)
    if len(ids) != 1:
        raise ValueError("Start one Rhino 8 session or select it explicitly with --rhino-id.")
    return ids[0]


def _run_host(rhinocode: Path, host: str, directory: Path, script: str, report_name: str) -> None:
    deadline = monotonic() + 180
    subprocess.run([rhinocode, "--rhino", host, "script", directory / script], check=True, cwd=directory, timeout=180)
    report_path = directory / report_name
    # RhinoCode can return after dispatch, before ScriptEditor finishes.
    while not report_path.is_file():
        if monotonic() >= deadline:
            raise TimeoutError(f"Rhino did not produce {report_name} after running {script}.")
        sleep(0.25)
    report = json.loads(report_path.read_text(encoding="utf-8"))
    if "error" in report:
        raise ValueError(f"Rhino failed.\n{report['error']}")
    if not report["rhino"].startswith("8.") or not report["python"].startswith("3.9."):
        raise ValueError(f"Expected Rhino 8 with embedded Python 3.9, found Rhino {report['rhino']} with Python {report['python']}.")
    for name, phase in report.items():
        if isinstance(phase, dict) and "error" in phase:
            raise ValueError(f"Rhino {name} failed.\n{phase['error']}")


def run(wheels: tuple[Path, Path], bundle: Path, bundle_sha256: str, output: Path, rhinocode: Path, host: str | None) -> None:
    """Install exact wheels and execute both native round trips for each fixture."""
    if sys.version_info[:2] != (3, 12):
        raise ValueError("Run the OCC candidate side with Python 3.12.")
    bundle = bundle.resolve(strict=True)
    bundle_digest = sha256_file(bundle)
    if bundle_digest != bundle_sha256:
        raise ValueError(f"Rhino 8 bundle has SHA-256 {bundle_digest}, expected {bundle_sha256}.")

    core, occ = wheels
    wheels = core.resolve(strict=True), occ.resolve(strict=True)
    output = output.resolve()
    output.mkdir()
    matrix = output / "matrix"
    site = output / "site"
    shutil.copytree(HARNESS, matrix, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    with ZipFile(bundle) as archive:
        archive.extractall(matrix)

    environment = os.environ.copy()
    environment.update(PIP_NO_INDEX="1", PYTHONPATH="", PYTHONNOUSERSITE="1", PYTHONDONTWRITEBYTECODE="1")
    environment.pop("PYTHONOPTIMIZE", None)
    subprocess.run(
        [sys.executable, "-m", "pip", "install", "--no-index", "--no-deps", "--target", site, *wheels],
        check=True,
        cwd=matrix,
        env=environment,
    )
    environment["PYTHONPATH"] = str(site)
    subprocess.run([sys.executable, "-c", _INSTALLATION_CHECK, site], check=True, cwd=matrix, env=environment)
    evidence = {
        "rhino_bundle": {"filename": bundle.name, "sha256": bundle_digest},
        "wheels": {wheel.name: sha256_file(wheel) for wheel in wheels},
    }
    (output / "artifact-evidence.json").write_text(json.dumps(evidence, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    def run_python(*arguments: str | Path) -> None:
        subprocess.run([sys.executable, *arguments], check=True, cwd=matrix, env=environment)

    host = host or _rhino_id(rhinocode)
    run_python("run_interchange.py", "occ", "export", matrix)
    _run_host(rhinocode, host, matrix, "run_interchange_in_rhino.py", "rhino-interchange-host-report.json")
    run_python("run_interchange.py", "occ", "import", matrix, "--source", "rhino")
    run_python("run_interchange.py", "occ", "return", matrix)
    _run_host(rhinocode, host, matrix, "run_return_in_rhino.py", "rhino-interchange-host-return-report.json")
    run_python("test_interchange.py", matrix, "--bundle", bundle)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    selection = parser.add_mutually_exclusive_group(required=True)
    selection.add_argument("--candidate-bundle", type=Path, help="Credential-free bundle from candidate artifact retrieval.")
    selection.add_argument("--wheels", nargs=2, type=Path, metavar=("CORE", "OCC"), help="Two explicit local candidate wheels.")
    parser.add_argument("--bundle", type=Path, required=True, help="Exact Rhino 8 codec ZIP.")
    parser.add_argument("--bundle-sha256", required=True, help="SHA-256 from the reviewed Rhino codec build.")
    parser.add_argument("--output", type=Path, required=True, help="New directory under temporary storage.")
    parser.add_argument("--rhinocode", type=Path, default=DEFAULT_RHINOCODE)
    parser.add_argument("--rhino-id")
    options = parser.parse_args()
    if options.candidate_bundle:
        wheels = _candidate_wheels(options.candidate_bundle)
    else:
        core, occ = options.wheels
        wheels = core, occ
    run(wheels, options.bundle, options.bundle_sha256, options.output, options.rhinocode, options.rhino_id)


if __name__ == "__main__":
    main()
