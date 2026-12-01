#! python 3
# ruff: noqa: EXE001
"""Run from a directory containing the staged Rhino probe scripts and OCC fixtures."""

import json
import sys
import traceback
from contextlib import contextmanager
from hashlib import sha256
from importlib import import_module
from pathlib import Path

import Rhino


def _codec_modules():
    return tuple(name for name in sys.modules if name == "brep_codec" or name.startswith("brep_codec."))


def _bundle_evidence(directory, manifest):
    paths = sorted(Path(sys.modules[name].__file__).resolve() for name in _codec_modules())
    return {
        "manifest_sha256": sha256(manifest.read_bytes()).hexdigest(),
        "codec_files": {path.relative_to(directory).as_posix(): sha256(path.read_bytes()).hexdigest() for path in paths},
    }


@contextmanager
def _staged_modules(directory):
    """Use this run's sources even if Rhino is holding a previous probe in memory."""
    names = (
        "run_probe",
        "run_interchange",
        "analytic_fixture",
        "element_fixture",
        "interchange",
        "interchange_validation",
        "rhino_adapter",
        "rhino_compound",
        "rhino_nurbs",
        "nurbs_checks",
        "nurbs_fixture",
        "nurbs_multispan",
        "nurbs_periodic",
        "nurbs_seam",
        "nurbs_pole",
        "planar_cavity",
        "planar_compound",
    )
    previous = {name: sys.modules.pop(name) for name in (*names, *_codec_modules()) if name in sys.modules}
    write_bytecode = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(directory))
    try:
        yield
    finally:
        sys.path.remove(str(directory))
        sys.dont_write_bytecode = write_bytecode
        for name in (*names, *_codec_modules()):
            sys.modules.pop(name, None)
        sys.modules.update(previous)


def main(phases, report_name):
    directory = Path(__file__).resolve().parent
    report = {"rhino": str(Rhino.RhinoApp.Version), "python": sys.version.split()[0]}
    with _staged_modules(directory):
        try:
            run = import_module("run_interchange").run
            for phase in phases:
                report[phase] = run("rhino", phase, directory, source="occ" if phase == "import" else None)
            report["bundle"] = _bundle_evidence(directory, directory / "manifest.json")
        except Exception:  # noqa: BLE001 - Store the host traceback for external verification.
            report["error"] = traceback.format_exc()
    contents = json.dumps(report, indent=2, allow_nan=False) + "\n"
    report_path = directory / report_name
    temporary = report_path.with_suffix(".tmp")
    temporary.write_text(contents, encoding="utf-8")
    temporary.replace(report_path)
    print(contents)
    if "error" in report:
        raise RuntimeError(report["error"])
