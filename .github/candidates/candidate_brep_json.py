"""Public BRep JSON contracts for installed Core and OCC candidate wheels."""

import json
from math import pi
from pathlib import Path
from uuid import UUID

import compas
import pytest
from compas.geometry import Box
from compas.geometry import Brep
from compas.geometry import Point
from compas.geometry import Sphere
from compas.geometry import brep_json_context

_LEGACY_ARCHIVE = Path(__file__).with_name("brep_legacy_occ_v1.json")
_LEGACY_GUID = UUID("2aeeb908-a305-4faf-8db5-821bc5c78ded")


def _box_brep() -> Brep:
    brep = Brep.from_box(Box.from_width_height_depth(1.0, 2.0, 3.0))
    brep.name = "Candidate asymmetric box"
    brep.units = "mm"
    return brep


def _assert_box(brep: Brep, *, name: str, guid: UUID, units: str | None) -> None:
    assert type(brep) is Brep
    assert (brep.name, brep.guid, brep.units) == (name, guid, units)
    assert brep.is_valid
    assert brep.is_solid
    assert len(brep.vertices) == 8
    assert len(brep.edges) == 12
    assert len(brep.faces) == 6
    assert brep.area == pytest.approx(22.0)
    assert brep.volume == pytest.approx(6.0)


def test_candidate_brep_standalone_json_roundtrip(tmp_path: Path) -> None:
    source = _box_brep()
    archive = tmp_path / "box.json"

    source.to_json(archive)
    envelope = json.loads(archive.read_text(encoding="utf-8"))
    assert envelope["dtype"] == "compas.geometry/Brep"
    assert envelope["data"]["schema"] == "compas.brep.interchange"
    assert envelope["data"]["version"] == 1
    assert envelope["data"]["units"] == "mm"
    assert "native" not in envelope["data"]

    with brep_json_context(backend="occ"):
        restored = Brep.from_json(archive)

    _assert_box(restored, name=source.name, guid=source.guid, units="mm")


def test_candidate_brep_nested_json_roundtrip(tmp_path: Path) -> None:
    source = _box_brep()
    point = Point(2.0, 3.0, 4.0)
    archive = tmp_path / "document.json"

    compas.json_dump({"objects": [{"geometry": source, "label": "solid"}, point]}, archive)
    encoded_objects = json.loads(archive.read_text(encoding="utf-8"))["objects"]
    assert encoded_objects[0]["geometry"]["data"]["schema"] == "compas.brep.interchange"
    assert encoded_objects[1]["dtype"] == "compas.geometry/Point"

    with brep_json_context(backend="occ"):
        restored = compas.json_load(archive)["objects"]

    _assert_box(restored[0]["geometry"], name=source.name, guid=source.guid, units="mm")
    assert restored[0]["label"] == "solid"
    assert isinstance(restored[1], Point)
    assert restored[1] == point


def test_candidate_brep_reads_historical_occ_json() -> None:
    envelope = json.loads(_LEGACY_ARCHIVE.read_text(encoding="utf-8"))
    assert envelope["dtype"] == "compas.geometry/Brep"
    assert envelope["data"]["schema"] == "compas.brep"
    assert envelope["data"]["version"] == 1
    assert envelope["data"]["native"]["backend"] == "occ"

    restored = Brep.from_json(_LEGACY_ARCHIVE)

    _assert_box(restored, name="Legacy asymmetric box", guid=_LEGACY_GUID, units=None)


def _legacy_roundtrip(source: Brep, archive: Path) -> Brep:
    source.to_json(archive)
    envelope = json.loads(archive.read_text(encoding="utf-8"))
    assert envelope["dtype"] == "compas.geometry/Brep"
    assert envelope["data"]["schema"] == "compas.brep"
    assert envelope["data"]["version"] == 1
    assert envelope["data"]["units"] == source.units
    assert envelope["data"]["native"]["backend"] == "occ"
    return Brep.from_json(archive)


def test_candidate_brep_legacy_fallback_remains_readable(tmp_path: Path) -> None:
    box = _box_brep()
    box.units = None
    restored_box = _legacy_roundtrip(box, tmp_path / "unitless-box.json")
    _assert_box(restored_box, name=box.name, guid=box.guid, units=None)

    sphere = Brep.from_sphere(Sphere(2.0))
    sphere.name = "Candidate analytic sphere"
    sphere.units = "mm"
    restored_sphere = _legacy_roundtrip(sphere, tmp_path / "sphere.json")
    assert type(restored_sphere) is Brep
    assert (restored_sphere.name, restored_sphere.guid, restored_sphere.units) == (sphere.name, sphere.guid, "mm")
    assert restored_sphere.is_valid
    assert restored_sphere.is_solid
    assert restored_sphere.volume == pytest.approx(32.0 * pi / 3.0)
