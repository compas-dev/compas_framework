"""Write and verify the planar and NURBS BRep fixtures in either native host."""

import json
from collections import defaultdict
from math import dist
from math import isclose

from nurbs_fixture import fixture_data as single_span_data
from nurbs_multispan import fixture_data as multi_span_data
from nurbs_periodic import fixture_data as periodic_data
from nurbs_pole import fixture_data as pole_data
from nurbs_seam import fixture_data as seam_data
from planar_cavity import AREA as CAVITY_AREA
from planar_cavity import POINTS as CAVITY_PROBE_POINTS
from planar_cavity import SHELL_VOLUMES as CAVITY_SHELL_VOLUMES
from planar_cavity import VOLUME as CAVITY_VOLUME
from planar_compound import POINTS as COMPOUND_PROBE_POINTS
from planar_compound import SECOND_AREA
from planar_compound import SECOND_VOLUME
from planar_compound import solid_records

SCHEMA = "compas.brep.planar-prototype"
FIXTURES = {
    "box": {
        "solid": True,
        "vertices": 8,
        "edges": 12,
        "faces": 6,
        "holes": 0,
        "area": 22.0,
        "volume": 6.0,
    },
    "face": {
        "solid": False,
        "vertices": 8,
        "edges": 8,
        "faces": 1,
        "holes": 1,
        "area": 31.0,
        "volume": 0.0,
    },
    "cavity": {
        "solid": True,
        "vertices": 16,
        "edges": 24,
        "faces": 12,
        "holes": 0,
        "area": CAVITY_AREA,
        "volume": CAVITY_VOLUME,
        "shell_volumes": CAVITY_SHELL_VOLUMES,
    },
}
NURBS_FIXTURES = {
    "nurbs": single_span_data,
    "nurbs_multispan": multi_span_data,
    "nurbs_periodic": periodic_data,
    "nurbs_seam": seam_data,
    "nurbs_pole": pole_data,
}


def _check(condition, message):
    if not condition:
        raise ValueError(message)


def _cycle(items):
    return min(items[offset:] + items[:offset] for offset in range(len(items)))


def _shell_signature(shells, face_signatures, face_volumes, edge_uses, expected_volumes):
    _check(
        sorted(shell["role"] for shell in shells) == sorted(expected_volumes),
        "A cavity solid must have one outer and one inner shell.",
    )
    _check(
        sorted(index for shell in shells for index in shell["faces"]) == list(range(len(face_signatures))),
        "Each face must belong to exactly one shell.",
    )
    neighbors = defaultdict(set)
    for incidents in edge_uses.values():
        (a, _), (b, _) = incidents
        neighbors[a].add(b)
        neighbors[b].add(a)
    result = []
    for shell in shells:
        role = shell["role"]
        faces = shell["faces"]
        _check(len(faces) == 6, f"Unexpected {role} shell face count.")
        visited = set()
        pending = [faces[0]]
        while pending:
            face = pending.pop()
            if face not in visited:
                visited.add(face)
                pending.extend(neighbors[face] - visited)
        _check(
            visited == set(faces),
            f"The {role} shell must be one closed face component.",
        )
        volume = sum(face_volumes[index] for index in faces)
        _check(
            isclose(volume, expected_volumes[role], abs_tol=1e-7),
            f"The {role} shell has an unexpected signed volume {volume}.",
        )
        result.append((role, sorted(face_signatures[index] for index in faces)))
    return sorted(result)


def _signature(name, data):
    """Check connectivity and UV geometry, independent of table and loop start order."""
    fixture = FIXTURES[name]
    _check(
        (data["schema"], data["version"], data["units"]) == (SCHEMA, 1, "mm"),
        "Unexpected schema, version or units.",
    )
    _check(data["solid"] is fixture["solid"], "Unexpected solid classification.")
    tolerance = data["tolerance"]
    _check(tolerance == 1e-7, "Unexpected model tolerance.")
    vertices, edges, faces = (data[key] for key in ("vertices", "edges", "faces"))
    for key, values in zip(("vertices", "edges", "faces"), (vertices, edges, faces)):
        _check(len(values) == fixture[key], f"Unexpected {key} count.")
    points = [tuple(round(coordinate, 8) for coordinate in vertex) for vertex in vertices]
    _check(len(set(points)) == len(points), "Duplicate vertex positions.")
    face_signatures = []
    face_volumes = []
    uses = defaultdict(list)
    holes = 0
    for face_index, face in enumerate(faces):
        plane = face["plane"]
        origin, xaxis, yaxis = (plane[key] for key in ("origin", "xaxis", "yaxis"))
        loop_signatures = []
        face_area = 0.0
        uv_points = []
        _check(
            sum(loop["role"] == "outer" for loop in face["loops"]) == 1,
            "Expected one outer loop per face.",
        )
        for loop in face["loops"]:
            role = loop["role"]
            _check(role in {"outer", "inner"}, "Unexpected loop role.")
            holes += role == "inner"
            directed_edges = []
            signed_area_twice = 0.0
            for trim in loop["trims"]:
                index = trim["edge"]
                _check(0 <= index < len(edges), "Invalid trim edge reference.")
                edge = edges[index]
                uses[index].append((face_index, trim["reversed"] != face["reversed"]))
                start, end = edge["vertices"]
                _check(
                    0 <= start < len(vertices) and 0 <= end < len(vertices),
                    "Invalid edge vertex reference.",
                )
                if trim["reversed"]:
                    start, end = end, start
                directed_edges.append((points[start], points[end]))
                length = dist(vertices[start], vertices[end])
                _check(length > tolerance, "Degenerate edge.")
                for interval in (edge["domain"], trim["domain"]):
                    _check(
                        len(interval) == 2 and interval[0] == 0.0 and isclose(interval[1], length, abs_tol=tolerance),
                        "Unexpected line parameter domain.",
                    )
                uv = trim["uv"]
                uv_points.extend(uv)
                signed_area_twice += uv[0][0] * uv[1][1] - uv[1][0] * uv[0][1]
                for (u, v), vertex in zip(uv, (vertices[start], vertices[end])):
                    lifted = [origin[i] + u * xaxis[i] + v * yaxis[i] for i in range(3)]
                    _check(
                        dist(lifted, vertex) <= tolerance,
                        "UV endpoint does not map to its directed 3D vertex.",
                    )
            _check(len(directed_edges) >= 3, "Expected a polygonal loop.")
            _check(
                all(edge[1] == next_edge[0] for edge, next_edge in zip(directed_edges, directed_edges[1:] + directed_edges[:1])),
                "The loop is disconnected.",
            )
            _check(
                signed_area_twice > 0 if role == "outer" else signed_area_twice < 0,
                "Unexpected UV winding.",
            )
            face_area += signed_area_twice / 2.0
            loop_signatures.append((role, _cycle(directed_edges)))
        for interval, coordinates in zip(face["domain"], zip(*uv_points)):
            _check(
                dist(interval, [min(coordinates), max(coordinates)]) <= tolerance,
                "Face UV bounds differ from its trims.",
            )
        parameterization = tuple(round(value, 8) for vector in (origin, xaxis, yaxis) for value in vector)
        face_signatures.append((face["reversed"], parameterization, tuple(sorted(loop_signatures))))
        if "shell_volumes" in fixture:
            # The signed divergence integral of a planar face is its area
            # times its oriented normal projection, divided by three.
            normal = [xaxis[a] * yaxis[b] - xaxis[b] * yaxis[a] for a, b in ((1, 2), (2, 0), (0, 1))]
            direction = -1 if face["reversed"] else 1
            face_volumes.append(direction * face_area * sum(a * b for a, b in zip(origin, normal)) / 3.0)
    _check(holes == fixture["holes"], "Unexpected hole count.")
    _check(len(uses) == len(edges), "An edge has no incident face.")
    for incidents in uses.values():
        if fixture["solid"]:
            _check(len(incidents) == 2, "A solid edge requires two incident faces.")
            first, second = incidents
            _check(
                first[0] != second[0] and first[1] != second[1],
                "A solid edge must be used in opposite directions by distinct faces.",
            )
        else:
            _check(
                len(incidents) == 1,
                "A planar boundary edge requires one incident face.",
            )
    if "shell_volumes" in fixture:
        _check("shells" in data, "The cavity solid requires explicit shell membership.")
        return _shell_signature(
            data["shells"],
            face_signatures,
            face_volumes,
            uses,
            fixture["shell_volumes"],
        )
    return sorted(face_signatures)


def _measure(adapter, name, shape):
    properties = adapter.measure(shape)
    _check(properties["valid"], f"{name} is invalid.")
    for key in ("area", "volume"):
        _check(
            isclose(properties[key], FIXTURES[name][key], abs_tol=1e-7),
            f"Unexpected {name} {key}: {properties[key]}.",
        )
    if name == "cavity":
        count = adapter.native_shell_count(shape)
        _check(count == 2, f"The native cavity solid has {count} shells.")
        classifications = {}
        for region, points in CAVITY_PROBE_POINTS.items():
            results = adapter.classify_points(shape, points)
            expected = [region == "material"] * len(points)
            _check(
                results == expected,
                f"Wrong native classification for {region} points: {results}.",
            )
            classifications[region] = results
        properties.update(native_shell_count=count, point_classification=classifications)
    return properties


def _compound_signature(data):
    records = solid_records(data)
    cavities = [record for record in records if "shells" in record]
    boxes = [record for record in records if "shells" not in record]
    _check(
        len(cavities) == len(boxes) == 1,
        "The fixture requires one cavity solid and one plain solid.",
    )
    (cavity,), (box,) = cavities, boxes
    signatures = (_signature("cavity", cavity), _signature("box", box))
    _check(
        max(vertex[0] for vertex in cavity["vertices"]) < min(vertex[0] for vertex in box["vertices"]),
        "The compound solids must have a gap between them.",
    )
    return signatures


def _measure_compound(adapter, shape, planar_adapter):
    components = adapter.components(shape)
    _check(len(components) == 2, "The compound must have two native solids.")
    solids = {}
    for component in components:
        count = planar_adapter.native_shell_count(component)
        _check(count in (1, 2), f"Unexpected component shell count {count}.")
        name = "cavity_solid" if count == 2 else "plain_solid"
        _check(name not in solids, f"The compound has a duplicate {name}.")
        area, volume = (CAVITY_AREA, CAVITY_VOLUME) if count == 2 else (SECOND_AREA, SECOND_VOLUME)
        properties = planar_adapter.measure(component)
        _check(properties["valid"], f"The native {name} is invalid.")
        _check(isclose(properties["area"], area, abs_tol=1e-7), f"The {name} area changed.")
        _check(
            isclose(properties["volume"], volume, abs_tol=1e-7),
            f"The {name} material volume changed.",
        )
        classifications = {}
        for region, points in COMPOUND_PROBE_POINTS.items():
            inside = planar_adapter.classify_points(component, points)
            expected = [region == f"{name}_material"] * len(points)
            _check(inside == expected, f"Wrong native {name} classification for {region}.")
            classifications[region] = inside
        properties.update(native_shell_count=count, point_classification=classifications)
        solids[name] = properties
    return {
        "valid": True,
        "native_solid_count": len(components),
        "area": sum(solid["area"] for solid in solids.values()),
        "volume": sum(solid["volume"] for solid in solids.values()),
        "solids": solids,
        "point_classification": {
            region: [any(inside) for inside in zip(*(solid["point_classification"][region] for solid in solids.values()))] for region in COMPOUND_PROBE_POINTS
        },
    }


def _save(path, value):
    path.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n", encoding="utf-8")
