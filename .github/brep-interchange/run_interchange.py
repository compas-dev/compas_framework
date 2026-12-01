"""Run the native phases of the BRep JSON round-trip matrix."""

from __future__ import annotations

import argparse
import importlib
import json
from copy import deepcopy
from hashlib import sha256
from math import isfinite
from math import pi
from pathlib import Path
from typing import Literal

from analytic_fixture import ANALYTIC_FIXTURES
from analytic_fixture import measure as measure_analytic
from analytic_fixture import signature as analytic_signature
from element_fixture import ELEMENT_FIXTURES
from element_fixture import check_element_data
from element_fixture import seed_element_data
from interchange import from_prototype_data
from interchange import to_prototype_data
from interchange_validation import validate
from nurbs_checks import area_difference
from nurbs_checks import check_nurbs
from run_probe import FIXTURES
from run_probe import NURBS_FIXTURES
from run_probe import _compound_signature
from run_probe import _measure
from run_probe import _measure_compound
from run_probe import _save
from run_probe import _signature

FIXTURE_NAMES = (*FIXTURES, "compound", *NURBS_FIXTURES, *ANALYTIC_FIXTURES)
INVALID_GEOMETRY_CASES = ("face", "cavity")
Backend = Literal["occ", "rhino"]
Phase = Literal["export", "import", "return"]


def _fixture_adapter(backend, name):
    if name == "compound":
        return importlib.import_module(f"{backend}_compound")
    if name in NURBS_FIXTURES:
        return importlib.import_module(f"{backend}_nurbs")
    return importlib.import_module(f"{backend}_adapter")


def _fixture_signature(name, data):
    if name in ANALYTIC_FIXTURES:
        return analytic_signature(name, data)
    # Reuse the existing independent fixture assertions against the
    # relevant topology and geometry after converting its record layout.
    record = to_prototype_data(data)
    if name == "compound":
        return _compound_signature(record)
    if name in NURBS_FIXTURES:
        check_nurbs(record, reference=NURBS_FIXTURES[name]())
        return None
    if name == "face" and not record["faces"][0]["reversed"]:
        raise ValueError("The planar face must retain its reversed orientation.")
    return _signature(name, record)


def _measure_fixture(backend, adapter, name, native, data):
    if name in ANALYTIC_FIXTURES:
        return measure_analytic(name, adapter, native, data)
    if name == "compound":
        planar_adapter = importlib.import_module(f"{backend}_adapter")
        return _measure_compound(adapter, native, planar_adapter)
    if name not in NURBS_FIXTURES:
        return _measure(adapter, name, native)

    report = adapter.measure(native)
    if not report["valid"] or not isfinite(report["area"]) or report["area"] <= 0:
        raise ValueError(f"Invalid native NURBS fixture {name}.")
    if report["volume"] != 0.0:
        raise ValueError(f"Expected an open NURBS face for {name}.")
    report.update(check_nurbs(to_prototype_data(data), adapter, native, reference=NURBS_FIXTURES[name]()))
    if name == "nurbs_pole":
        report["analytic_area_error_mm2"] = area_difference(2 * pi, report["area"])
    return report


def _codec(backend):
    if backend == "rhino":
        from brep_codec import read_brep
        from brep_codec import write_brep

        return read_brep, write_brep

    from compas.geometry import Brep
    from compas.geometry import brep_json_context

    def read_brep(data):
        envelope = {"dtype": "compas.geometry/Brep", "data": data}
        with brep_json_context(backend="occ"):
            return Brep.from_jsonstring(json.dumps(envelope, allow_nan=False)).native_brep

    def write_brep(native, *, units):
        brep = Brep(native_brep=native, units=units)
        data = json.loads(brep.to_jsonstring(minimal=True))["data"]
        return data

    return read_brep, write_brep


def _check_invalid_geometry(backend, name, data, read_brep):
    bad = deepcopy(data)
    component = bad["components"][0]
    if name == "face":
        outer, inner = component["faces"][0]["loops"]
        outer["role"], inner["role"] = inner["role"], outer["role"]
    else:
        # Move the entire inward shell, including its support surfaces and
        # edges, outside the exterior. The wire references remain valid.
        inner = next(shell for shell in component["shells"] if shell["role"] == "inner")
        faces = [component["faces"][index] for index in inner["faces"]]
        edges = {trim["edge"] for face in faces for loop in face["loops"] for trim in loop["trims"]}
        vertices = {vertex for index in edges for vertex in component["edges"][index]["vertices"]}
        for face in faces:
            face["surface"]["data"]["frame"]["point"][0] += 20.0
        for index in vertices:
            component["vertices"][index][0] += 20.0
        for index in edges:
            line = component["edges"][index]["curve"]["data"]
            line["start"][0] += 20.0
            line["end"][0] += 20.0

    expected_errors = (ValueError,)
    if backend == "occ":
        from compas.geometry.brep.errors import BrepInvalidError

        expected_errors += (BrepInvalidError,)
    validate(bad)
    try:
        read_brep(bad)
    except expected_errors:
        return
    raise ValueError(f"{backend} accepted invalid loop or shell geometry for {name}.")


def _compound_order(adapter, native, source, exported):
    from rhino_adapter import native_shell_count

    actual = [native_shell_count(solid) for solid in adapter.components(native)]
    expected = [len(component["shells"]) for component in source["components"]]
    if actual != expected or actual != [len(component["shells"]) for component in exported["components"]]:
        raise ValueError("Rhino changed the compound's solid order.")
    return actual


def _stage(backend: Backend, phase: Phase, source: Backend | None) -> tuple[str, str | None, Backend]:
    if phase == "export":
        return f"{backend}-interchange", None, backend
    other: Backend = "rhino" if backend == "occ" else "occ"
    if phase == "import" and source == other:
        return f"{other}-to-{backend}", f"{other}-interchange", other
    if phase == "return" and source is None:
        return f"{backend}-to-{other}-to-{backend}", f"{backend}-to-{other}", backend
    raise ValueError(f"Invalid {backend} stage {phase!r} with source {source!r}.")


def run(backend: Backend, phase: Phase, directory: Path, source: Backend | None = None) -> dict:
    """Export, reconstruct, or return the native fixture matrix."""
    directory.mkdir(parents=True, exist_ok=True)
    read_brep, write_brep = _codec(backend)
    output_prefix, input_prefix, origin = _stage(backend, phase, source)
    baseline_prefix = f"{origin}-interchange"
    baseline_report = None
    if input_prefix is not None:
        baseline_report = json.loads((directory / f"{baseline_prefix}-source-report.json").read_text(encoding="utf-8"))

    report = {}
    for name in FIXTURE_NAMES:
        adapter = _fixture_adapter(backend, name)
        if input_prefix is None:
            if backend == "rhino" and name in NURBS_FIXTURES:
                native = read_brep(from_prototype_data(NURBS_FIXTURES[name]()))
            elif name == "compound":
                native = adapter.make_fixture()
            else:
                native = adapter.make_fixture(name)
            data = write_brep(native, units="mm")
            if name in ELEMENT_FIXTURES:
                seed_element_data(name, data, origin)
                native = read_brep(data)
                data = write_brep(native, units=data["units"])
            _fixture_signature(name, data)
        else:
            input_path = directory / f"{input_prefix}-{name}.json"
            contents = input_path.read_bytes()
            received = json.loads(contents)
            expected = _fixture_signature(name, received)
            if phase == "return":
                baseline = json.loads((directory / f"{baseline_prefix}-{name}.json").read_text(encoding="utf-8"))
                if _fixture_signature(name, baseline) != expected:
                    raise ValueError(f"{name} changed before the return to {backend}.")
            native = read_brep(received)
            data = write_brep(native, units=received["units"])
            if _fixture_signature(name, data) != expected:
                raise ValueError(f"{backend} re-export changed topology for {name}.")

        properties = _measure_fixture(backend, adapter, name, native, data)
        if name in ELEMENT_FIXTURES:
            properties["element_metadata"] = check_element_data(name, data, origin)
        if input_prefix is not None:
            properties["input_file"] = input_path.name
            properties["input_sha256"] = sha256(contents).hexdigest()
            if name in NURBS_FIXTURES:
                assert baseline_report is not None
                properties["area_difference_mm2"] = area_difference(baseline_report[name]["area"], properties["area"])
            if name in INVALID_GEOMETRY_CASES and phase == "import":
                _check_invalid_geometry(backend, name, received, read_brep)
                properties["rejected_invalid_geometry"] = True
            if backend == "rhino" and name == "compound":
                properties["native_component_shell_counts"] = _compound_order(adapter, native, received, data)
                reversed_source = {**received, "components": received["components"][::-1]}
                reversed_native = read_brep(reversed_source)
                reversed_export = write_brep(reversed_native, units=received["units"])
                if _fixture_signature(name, reversed_export) != expected:
                    raise ValueError("Reversing the component order changed the compound topology.")
                properties["reversed_source_component_shell_counts"] = _compound_order(adapter, reversed_native, reversed_source, reversed_export)
        output_path = directory / f"{output_prefix}-{name}.json"
        _save(output_path, data)
        properties["output_sha256"] = sha256(output_path.read_bytes()).hexdigest()
        report[name] = properties

    report_name = f"{output_prefix}{'-source' if phase == 'export' else ''}-report.json"
    _save(directory / report_name, report)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("backend", choices=("occ",))
    parser.add_argument("phase", choices=("export", "import", "return"))
    parser.add_argument("directory", type=Path)
    parser.add_argument("--source", choices=("rhino",))
    args = parser.parse_args()
    if (args.phase == "import") != (args.source is not None):
        parser.error("only import requires --source rhino")
    report = run(args.backend, args.phase, args.directory, args.source)
    print(f"{args.backend} {args.phase} verified {len(report)} native fixtures.", flush=True)
