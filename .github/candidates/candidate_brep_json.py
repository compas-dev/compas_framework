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
from compas.geometry import SphericalSurface
from compas.geometry import brep_json_context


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
    assert envelope["data"] == source.__data__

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


def test_candidate_brep_requires_units(tmp_path: Path) -> None:
    box = _box_brep()
    box.units = None
    with pytest.raises(ValueError, match="unit"):
        box.to_json(tmp_path / "unitless-box.json")


def test_candidate_brep_analytic_json_roundtrip(tmp_path: Path) -> None:
    sphere = Brep.from_sphere(Sphere(2.0))
    sphere.name = "Candidate analytic sphere"
    sphere.units = "mm"
    archive = tmp_path / "sphere.json"

    sphere.to_json(archive)
    data = json.loads(archive.read_text(encoding="utf-8"))["data"]
    (face,) = data["components"][0]["faces"]
    assert face["surface"]["type"] == "sphere"
    surface = SphericalSurface.__from_data__(face["surface"]["data"])
    assert surface.radius == pytest.approx(2.0)
    component = data["components"][0]
    assert len([trim for trim in face["loops"][0]["trims"] if trim["edge"] is None]) == 2
    for trim in face["loops"][0]["trims"]:
        if trim["edge"] is None:
            vertices = [trim["vertex"]] * 2
        else:
            vertices = component["edges"][trim["edge"]]["vertices"]
            if trim["reversed"]:
                vertices = vertices[::-1]
        for uv, index in zip(trim["curve"]["points"], vertices):
            assert list(surface.point_at(*uv)) == pytest.approx(component["vertices"][index])
    with brep_json_context(backend="occ"):
        restored_sphere = Brep.from_json(archive)

    assert type(restored_sphere) is Brep
    assert (restored_sphere.name, restored_sphere.guid, restored_sphere.units) == (sphere.name, sphere.guid, "mm")
    assert restored_sphere.is_valid
    assert restored_sphere.is_solid
    assert restored_sphere.volume == pytest.approx(32.0 * pi / 3.0)
