"""Verify the BRep round-trip payloads, reports, and Rhino bundle evidence."""

import argparse
import json
from hashlib import sha256
from importlib.resources import files
from pathlib import Path
from zipfile import ZipFile

from element_fixture import ELEMENT_FIXTURES
from element_fixture import check_element_data
from interchange_validation import SCHEMA
from interchange_validation import VERSION
from interchange_validation import validate
from jsonschema import Draft202012Validator
from jsonschema.exceptions import ValidationError
from run_interchange import FIXTURE_NAMES
from run_interchange import INVALID_GEOMETRY_CASES

SCHEMA_PATH = Path(__file__).resolve().with_name("brep-interchange-v1.schema.json")


def _read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _check_bundle(archive: Path) -> dict:
    with ZipFile(archive) as bundle:
        manifest_bytes = bundle.read("manifest.json")
        manifest = json.loads(manifest_bytes)
        if (manifest["schema"], manifest["schema_version"]) != (SCHEMA, VERSION):
            raise ValueError("The bundle targets a different interchange schema.")
        expected_files = manifest["files"]
        if set(bundle.namelist()) != {"manifest.json", *expected_files}:
            raise ValueError("The bundle contains unexpected or missing files.")
        codec_files = {}
        for name, digest in expected_files.items():
            if sha256(bundle.read(name)).hexdigest() != digest:
                raise ValueError(f"Bundle manifest does not match {name}.")
            if name.startswith("brep_codec/"):
                codec_files[name] = digest
        if not codec_files:
            raise ValueError("The bundle does not declare any Rhino codec files.")
    return {"manifest_sha256": sha256(manifest_bytes).hexdigest(), "codec_files": codec_files}


def _verify_host(path: Path, bundle_evidence: dict) -> dict:
    host = _read_json(path)
    if "error" in host:
        raise ValueError(f"Rhino failed in {path.name}:\n{host['error']}")
    if not host.get("rhino", "").startswith("8."):
        raise ValueError(f"{path.name} did not run in Rhino 8.")
    if host.get("bundle") != bundle_evidence:
        raise ValueError(f"The codec files Rhino loaded do not match the bundle in {path.name}.")
    return host


def _validate_payload(path: Path, validator: Draft202012Validator, fixture: str, origin: str, metrics: dict) -> str:
    contents = path.read_bytes()
    data = json.loads(contents)
    try:
        validator.validate(data)
        validate(data)
        if fixture in ELEMENT_FIXTURES and check_element_data(fixture, data, origin) != metrics.get("element_metadata"):
            raise ValueError("The report differs from the geometry-matched element metadata.")
    except (ValidationError, ValueError) as error:
        raise ValueError(f"Invalid fixture {path}: {error}") from error
    return sha256(contents).hexdigest()


def verify_exchange(directory: Path, *, bundle: Path) -> None:
    """Require exact-file evidence for every stage of both native round trips."""
    core_schema = files("compas.geometry.brep").joinpath(SCHEMA_PATH.name)
    if core_schema.read_bytes() != SCHEMA_PATH.read_bytes():
        raise ValueError("The packaged Core schema differs from the approved schema.")
    schema = _read_json(SCHEMA_PATH)
    Draft202012Validator.check_schema(schema)
    validator = Draft202012Validator(schema)
    bundle_evidence = _check_bundle(bundle)
    host = _verify_host(directory / "rhino-interchange-host-report.json", bundle_evidence)
    returned_host = _verify_host(directory / "rhino-interchange-host-return-report.json", bundle_evidence)

    stages = (
        ("occ-interchange", None, None),
        ("rhino-interchange", None, host["export"]),
        ("occ-to-rhino", "occ-interchange", host["import"]),
        ("rhino-to-occ", "rhino-interchange", None),
        ("occ-to-rhino-to-occ", "occ-to-rhino", None),
        ("rhino-to-occ-to-rhino", "rhino-to-occ", returned_host["return"]),
    )
    digests: dict[str, str] = {}
    for stage, source, host_results in stages:
        origin = stage.split("-", maxsplit=1)[0]
        suffix = "-source" if source is None else ""
        report = _read_json(directory / f"{stage}{suffix}-report.json")
        if host_results is not None and host_results != report:
            raise ValueError(f"The standalone {stage} report disagrees with the Rhino host report.")
        if set(report) != set(FIXTURE_NAMES):
            raise ValueError(f"{stage} has missing or unexpected fixture results: {set(report)}")
        for fixture in FIXTURE_NAMES:
            metrics = report[fixture]
            if metrics.get("valid") is not True:
                raise ValueError(f"{stage} did not record a valid native {fixture}.")
            if source is not None:
                input_name = f"{source}-{fixture}.json"
                if (metrics.get("input_file"), metrics.get("input_sha256")) != (input_name, digests[input_name]):
                    raise ValueError(f"{stage} did not consume the preceding native export for {fixture}.")
            payload = f"{stage}-{fixture}.json"
            digest = _validate_payload(directory / payload, validator, fixture, origin, metrics)
            if metrics.get("output_sha256") != digest:
                raise ValueError(f"{stage} report does not identify its output file {payload}.")
            digests[payload] = digest

    for source, report in (("occ-interchange", host["import"]), ("rhino-to-occ", returned_host["return"])):
        data = _read_json(directory / f"{source}-compound.json")
        order = [len(component["shells"]) for component in data["components"]]
        compound = report["compound"]
        if compound.get("native_component_shell_counts") != order or compound.get("reversed_source_component_shell_counts") != order[::-1]:
            raise ValueError(f"Rhino did not preserve both compound orderings from {source}.")

    for stage in ("occ-to-rhino", "rhino-to-occ"):
        report = _read_json(directory / f"{stage}-report.json")
        for fixture in INVALID_GEOMETRY_CASES:
            if report[fixture].get("rejected_invalid_geometry") is not True:
                raise ValueError(f"{stage} did not verify malformed geometry for {fixture}.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--bundle", required=True, type=Path, help="The exact Rhino 8 codec ZIP used in both host phases.")
    args = parser.parse_args()
    verify_exchange(args.directory, bundle=args.bundle)
    print(f"Verified {2 * len(FIXTURE_NAMES)} native full round trips and {6 * len(FIXTURE_NAMES)} JSON files.")
