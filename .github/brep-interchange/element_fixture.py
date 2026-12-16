"""Locate BRep element metadata fixtures by their geometry."""

from __future__ import annotations

import json
from collections import Counter
from collections.abc import Iterable
from math import dist
from typing import TYPE_CHECKING
from typing import Literal
from uuid import NAMESPACE_URL
from uuid import uuid5

from nurbs_seam import fixture_data as seam_fixture_data

if TYPE_CHECKING:
    from compas.geometry.brep.interchange import BrepInterchangeData
    from compas.geometry.brep.interchange import _ComponentData
    from compas.geometry.brep.interchange import _ElementData
    from compas.geometry.brep.interchange import _ElementTables

_ElementKind = Literal["vertices", "edges", "faces"]

ELEMENT_FIXTURES: dict[str, dict[str, tuple[_ElementKind, dict[str, object]]]] = {
    "box": {
        "origin": ("vertices", {}),
        "x_endpoint": ("vertices", {"label": "edge endpoint", "flags": {"fixed": True, "value": 0}}),
        "bottom_x_edge": (
            "edges",
            {"marks": ["start", {"nested": [True, None, 1.25, "μ"]}]},
        ),
        "x_min_face": (
            "faces",
            {"label": "inlet", "marker": {"dtype": "compas.geometry/Point", "data": [1, 2, 3]}},
        ),
        "x_max_face": ("faces", {"label": "outlet", "selected": False}),
    },
    "nurbs_seam": {
        "periodic_seam": ("edges", {"label": "shared seam", "uv_uses": [0, 1]}),
    },
}


def _one_index(indices: Iterable[int], label: str) -> int:
    matches = list(indices)
    if len(matches) != 1:
        raise ValueError(f"Fixture geometry does not uniquely identify {label}.")
    return matches[0]


def _vertex_index(component: _ComponentData, point: Iterable[float]) -> int:
    xyz = tuple(point)
    return _one_index((index for index, vertex in enumerate(component["vertices"]) if dist(vertex, xyz) < 1e-7), f"vertex {xyz}")


def _box_indices(component: _ComponentData) -> dict[str, int]:
    origin = _vertex_index(component, (0, 0, 0))
    end = _vertex_index(component, (1, 0, 0))
    edges = component["edges"]
    edge = _one_index((index for index, item in enumerate(edges) if set(item["vertices"]) == {origin, end}), "bottom X edge")

    planes: dict[float, list[int]] = {0: [], 1: []}
    for index, face in enumerate(component["faces"]):
        vertices = {vertex for loop in face["loops"] for trim in loop["trims"] if trim["edge"] is not None for vertex in edges[trim["edge"]]["vertices"]}
        for x in planes:
            if vertices and all(abs(component["vertices"][vertex][0] - x) < 1e-7 for vertex in vertices):
                planes[x].append(index)
    return {
        "origin": origin,
        "x_endpoint": end,
        "bottom_x_edge": edge,
        "x_min_face": _one_index(planes[0], "face at X=0"),
        "x_max_face": _one_index(planes[1], "face at X=1"),
    }


def _target_indices(name: str, component: _ComponentData) -> dict[str, int]:
    if name == "box":
        return _box_indices(component)

    reference_vertices = seam_fixture_data()["vertices"]
    ends = {_vertex_index(component, point) for point in reference_vertices}
    (face,) = component["faces"]
    uses = Counter(trim["edge"] for loop in face["loops"] for trim in loop["trims"] if trim["edge"] is not None)
    seam = _one_index((index for index, edge in enumerate(component["edges"]) if set(edge["vertices"]) == ends and uses[index] == 2), "periodic seam edge")
    return {"periodic_seam": seam}


def _identifier(origin: str, name: str, label: str) -> str:
    return str(uuid5(NAMESPACE_URL, f"https://compas.dev/brep-fixtures/{origin}/{name}/{label}"))


def seed_element_data(name: str, data: BrepInterchangeData, origin: str) -> None:
    """Attach fixture UUIDs and JSON attributes to a native export before reconstruction."""
    (component,) = data["components"]
    indices = _target_indices(name, component)
    tables: _ElementTables = {}
    for label, (kind, attributes) in ELEMENT_FIXTURES[name].items():
        entry: _ElementData = {"index": indices[label], "id": _identifier(origin, name, label)}
        if attributes:
            entry["attributes_json"] = json.dumps(attributes, ensure_ascii=False, allow_nan=False)
        tables.setdefault(kind, []).append(entry)
    component["element_data"] = tables


def check_element_data(name: str, data: BrepInterchangeData, origin: str) -> dict[str, dict[str, object]]:
    """Verify full attributes and UUIDs at the expected geometric targets."""
    (component,) = data["components"]
    indices = _target_indices(name, component)
    tables = component.get("element_data", {})
    actual = {(kind, entry["index"]): (entry["id"], json.loads(entry.get("attributes_json", "{}"))) for kind, table in tables.items() for entry in table}
    report = {}
    for label, (kind, attributes) in ELEMENT_FIXTURES[name].items():
        identifier = _identifier(origin, name, label)
        if actual.pop((kind, indices[label]), None) != (identifier, attributes):
            raise ValueError(f"{name} lost or moved the metadata for {label}.")
        report[label] = {"id": identifier, "attributes": attributes}
    if actual:
        raise ValueError(f"{name} contains unexpected element metadata.")
    return report
