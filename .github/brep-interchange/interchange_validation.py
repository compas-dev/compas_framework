"""Validate shared BRep JSON structure and indexed topology without a native kernel."""

from collections import defaultdict
from math import isclose
from math import isfinite

SCHEMA = "compas.brep.interchange"
VERSION = 1


def _require(condition, path, message):
    if not condition:
        raise ValueError(f"{path}: {message}")


def _record(value, path, fields=None):
    _require(isinstance(value, dict), path, "expected a JSON object")
    if fields is not None:
        _require(value.keys() == set(fields.split()), path, f"expected fields {fields}")
    return value


def _array(value, path, size=None):
    _require(isinstance(value, list), path, "expected a JSON array")
    if size is not None:
        _require(len(value) == size, path, f"expected {size} entries")
    return value


def _number(value, path):
    _require(
        type(value) is int or (type(value) is float and isfinite(value)),
        path,
        "expected a finite number",
    )
    return value


def _positive(value, path):
    _require(_number(value, path) > 0, path, "expected a positive number")


def _flag(value, path):
    _require(type(value) is bool, path, "expected a boolean")


def _reference(value, size, path):
    _require(type(value) is int and 0 <= value < size, path, "index out of range")
    return value


def _coordinates(value, dimension, path):
    for index, coordinate in enumerate(_array(value, path, dimension)):
        _number(coordinate, f"{path}[{index}]")


def _interval(value, path):
    _coordinates(value, 2, path)
    _require(value[0] < value[1], path, "expected an ascending interval")


def _knots(knots, degree, count, path):
    _require(
        type(degree) is int and 1 <= degree < count,
        path,
        "degree must be positive and less than the control point count",
    )
    values = _array(knots, path, count + degree + 1)
    for index, value in enumerate(values):
        _number(value, f"{path}[{index}]")
    _require(values == sorted(values), path, "knots must be nondecreasing")
    _require(values[degree] < values[count], path, "knot support must have positive length")
    return values[degree], values[count]


def _weights(value, count, path):
    for index, weight in enumerate(_array(value, path, count)):
        _positive(weight, f"{path}[{index}]")


def _curve(curve, dimension, domain, path):
    curve = _record(curve, path)
    kind = curve.get("type")
    if kind == "line":
        _record(curve, path, "type points")
        points = _array(curve["points"], f"{path}.points", 2)
    else:
        _require(kind == "nurbs", path, "expected a line or NURBS curve")
        _record(curve, path, "type degree knots points weights")
        points = _array(curve["points"], f"{path}.points")
        _weights(curve["weights"], len(points), f"{path}.weights")
        lower, upper = _knots(curve["knots"], curve["degree"], len(points), f"{path}.knots")
        _require(
            lower <= domain[0] < domain[1] <= upper,
            path,
            "effective domain falls outside the knot support",
        )
    for index, point in enumerate(points):
        _coordinates(point, dimension, f"{path}.points[{index}]")


def _surface(surface, path):
    surface = _record(surface, path)
    kind = surface.get("type")
    if kind == "plane":
        _record(surface, path, "type origin xaxis yaxis")
        for key in ("origin", "xaxis", "yaxis"):
            _coordinates(surface[key], 3, f"{path}.{key}")
        xaxis, yaxis = surface["xaxis"], surface["yaxis"]
        for key, axis in (("xaxis", xaxis), ("yaxis", yaxis)):
            _require(
                all(abs(value) <= 1.0 + 1e-9 for value in axis) and isclose(sum(value * value for value in axis), 1, rel_tol=0, abs_tol=1e-9),
                f"{path}.{key}",
                "expected a unit axis",
            )
        _require(
            abs(sum(x * y for x, y in zip(xaxis, yaxis))) <= 1e-9,
            path,
            "plane axes must be orthogonal",
        )
        return

    _require(kind == "nurbs", path, "expected a plane or NURBS surface")
    _record(surface, path, "type degrees knots points weights periodic")
    degrees = _array(surface["degrees"], f"{path}.degrees", 2)
    knots = _array(surface["knots"], f"{path}.knots", 2)
    points = _array(surface["points"], f"{path}.points")
    _require(points, f"{path}.points", "expected a control net")
    count_u = len(_array(points[0], f"{path}.points[0]"))
    weights = _array(surface["weights"], f"{path}.weights", len(points))
    for v, (row, weight_row) in enumerate(zip(points, weights)):
        for u, point in enumerate(_array(row, f"{path}.points[{v}]", count_u)):
            _coordinates(point, 3, f"{path}.points[{v}][{u}]")
        _weights(weight_row, count_u, f"{path}.weights[{v}]")
    periodic = _array(surface["periodic"], f"{path}.periodic", 2)
    for axis, count in enumerate((count_u, len(points))):
        degree, axis_knots = degrees[axis], knots[axis]
        knot_path = f"{path}.knots[{axis}]"
        lower, upper = _knots(axis_knots, degree, count, knot_path)
        _flag(periodic[axis], f"{path}.periodic[{axis}]")
        if periodic[axis]:
            shift = count - degree
            _require(
                all(isclose(end - start, upper - lower, rel_tol=1e-9) for start, end in zip(axis_knots, axis_knots[shift:])),
                knot_path,
                "periodic knots must repeat at the active period",
            )
            for key, net in (("points", points), ("weights", weights)):
                rows = net if axis == 0 else zip(*net)
                _require(
                    all(row[:degree] == row[-degree:] for row in rows),
                    f"{path}.{key}",
                    "periodic control rows must repeat the first degree-many entries",
                )


def _edge(edge, vertex_count, path):
    edge = _record(edge, path, "vertices domain curve")
    endpoints = _array(edge["vertices"], f"{path}.vertices", 2)
    for index, vertex in enumerate(endpoints):
        _reference(vertex, vertex_count, f"{path}.vertices[{index}]")
    _interval(edge["domain"], f"{path}.domain")
    _curve(edge["curve"], 3, edge["domain"], f"{path}.curve")
    return endpoints


def _trim(trim, edges, vertex_count, path):
    trim = _record(trim, path)
    if trim.get("edge") is None:
        _record(trim, path, "edge vertex domain curve")
        pole = _reference(trim["vertex"], vertex_count, f"{path}.vertex")
        endpoints = (pole, pole)
    else:
        _record(trim, path, "edge reversed domain curve")
        edge = _reference(trim["edge"], len(edges), f"{path}.edge")
        _flag(trim["reversed"], f"{path}.reversed")
        endpoints = edges[edge][::-1] if trim["reversed"] else edges[edge]
    _interval(trim["domain"], f"{path}.domain")
    _curve(trim["curve"], 2, trim["domain"], f"{path}.curve")
    return endpoints


def _face(face, edges, vertex_count, path):
    face = _record(face, path, "surface uv_bounds reversed loops")
    _surface(face["surface"], f"{path}.surface")
    for axis, bounds in enumerate(_array(face["uv_bounds"], f"{path}.uv_bounds", 2)):
        _interval(bounds, f"{path}.uv_bounds[{axis}]")
    _flag(face["reversed"], f"{path}.reversed")
    roles = []
    uses = defaultdict(list)
    for loop_index, loop in enumerate(_array(face["loops"], f"{path}.loops")):
        loop_path = f"{path}.loops[{loop_index}]"
        loop = _record(loop, loop_path, "role trims")
        _require(
            loop["role"] in ("outer", "inner"),
            loop_path,
            "expected an outer or inner loop",
        )
        roles.append(loop["role"])
        trims = _array(loop["trims"], f"{loop_path}.trims")
        _require(trims, loop_path, "a loop requires at least one trim")
        endpoints = []
        for index, trim in enumerate(trims):
            endpoints.append(_trim(trim, edges, vertex_count, f"{loop_path}.trims[{index}]"))
            if trim["edge"] is not None:
                uses[trim["edge"]].append(trim["reversed"] != face["reversed"])
        for index, (_, end) in enumerate(endpoints):
            _require(
                end == endpoints[(index + 1) % len(endpoints)][0],
                loop_path,
                "trim endpoints must form a continuous closed loop",
            )
    _require(roles.count("outer") == 1, path, "a face requires exactly one outer loop")
    for orientations in uses.values():
        _require(len(orientations) <= 2, path, "an edge has more than two uses on a face")
        if len(orientations) == 2:
            _require(
                orientations[0] != orientations[1],
                path,
                "paired seam trims must use opposite orientations",
            )
    return uses


def _shells(shells, face_count, uses, path):
    face_owners = {}
    members = []
    roles = []
    for index, shell in enumerate(_array(shells, path)):
        shell_path = f"{path}[{index}]"
        shell = _record(shell, shell_path, "role faces")
        _require(
            shell["role"] in ("outer", "inner"),
            shell_path,
            "expected an outer or inner shell",
        )
        roles.append(shell["role"])
        faces = _array(shell["faces"], f"{shell_path}.faces")
        _require(faces, shell_path, "a shell requires at least one face")
        for face in faces:
            _reference(face, face_count, f"{shell_path}.faces")
            _require(
                face not in face_owners,
                shell_path,
                "a face belongs to more than one shell",
            )
            face_owners[face] = index
        members.append(set(faces))
    _require(roles.count("outer") == 1, path, "a solid requires exactly one outer shell")
    _require(len(face_owners) == face_count, path, "shells must partition all solid faces")

    adjacent = defaultdict(set)
    for incidences in uses.values():
        _require(len(incidences) == 2, path, "a shell edge requires two incidences")
        (first, forward), (second, backward) = incidences
        _require(
            face_owners[first] == face_owners[second],
            path,
            "an edge joins different shells",
        )
        _require(
            forward != backward,
            path,
            "shell edge incidences must have opposite orientations",
        )
        adjacent[first].add(second)
        adjacent[second].add(first)
    for index, faces in enumerate(members):
        pending = [min(faces)]
        visited = set()
        while pending:
            face = pending.pop()
            if face not in visited:
                visited.add(face)
                pending.extend(adjacent[face] - visited)
        _require(visited == faces, f"{path}[{index}]", "shell faces must be connected")


def _component(component, kind, path):
    fields = "kind vertices edges faces shells" if kind == "solid" else "kind vertices edges faces"
    component = _record(component, path, fields)
    _require(component["kind"] == kind, path, f"expected a {kind} component")
    vertices = _array(component["vertices"], f"{path}.vertices")
    _require(vertices, path, "a component requires at least one vertex")
    for index, vertex in enumerate(vertices):
        _coordinates(vertex, 3, f"{path}.vertices[{index}]")
    edges = [_edge(edge, len(vertices), f"{path}.edges[{index}]") for index, edge in enumerate(_array(component["edges"], f"{path}.edges"))]
    faces = _array(component["faces"], f"{path}.faces")
    if kind == "face":
        _require(len(faces) == 1, path, "a face component contains exactly one face")
    uses = defaultdict(list)
    for face_index, face in enumerate(faces):
        for edge, orientations in _face(face, edges, len(vertices), f"{path}.faces[{face_index}]").items():
            uses[edge].extend((face_index, orientation) for orientation in orientations)
    _require(len(uses) == len(edges), path, "every edge must have a trim")
    referenced_vertices = {vertex for edge in edges for vertex in edge}
    referenced_vertices.update(trim["vertex"] for face in faces for loop in face["loops"] for trim in loop["trims"] if trim["edge"] is None)
    _require(
        len(referenced_vertices) == len(vertices),
        f"{path}.vertices",
        "each vertex must be referenced by an edge or singular trim",
    )
    if kind == "solid":
        _shells(component["shells"], len(faces), uses, f"{path}.shells")


def validate(data):
    """Raise ValueError for malformed structure or invalid indexed topology."""
    data = _record(data, "$", "schema version units tolerances kind components")
    _require(data["schema"] == SCHEMA, "$.schema", "unsupported BRep interchange schema")
    _require(
        type(data["version"]) is int and data["version"] == VERSION,
        "$.version",
        "unsupported BRep interchange version",
    )
    units = data["units"]
    _require(isinstance(units, str) and bool(units), "$.units", "expected a unit name")
    tolerances = _record(data["tolerances"], "$.tolerances", "model uv")
    for key in ("model", "uv"):
        _positive(tolerances[key], f"$.tolerances.{key}")
    kind = data["kind"]
    _require(
        kind in ("face", "solid", "compound"),
        "$.kind",
        "expected a face, solid or compound",
    )
    components = _array(data["components"], "$.components")
    if kind == "compound":
        _require(
            len(components) >= 2,
            "$.components",
            "a compound requires at least two solids",
        )
        kind = "solid"
    else:
        _require(len(components) == 1, "$.components", "expected exactly one component")
    for index, component in enumerate(components):
        _component(component, kind, f"$.components[{index}]")
