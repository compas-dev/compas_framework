"""Executable reference API for the proposed shared BRep interchange format."""

from copy import deepcopy
from itertools import groupby
from math import dist

from interchange_validation import SCHEMA
from interchange_validation import VERSION
from interchange_validation import validate
from planar_compound import compound_data
from planar_compound import solid_records

_PLANAR = "compas.brep.planar-prototype"
_NURBS = "compas.brep.nurbs-prototype"
_COMPOUND = "compas.brep.compound-prototype"
_ADAPTERS = {_PLANAR: "adapter", _NURBS: "nurbs", _COMPOUND: "compound"}
_TOLERANCE = 1e-7


def _require_units(units):
    if units != "mm":
        raise NotImplementedError("The reference adapters exchange millimetres.")


def _geometry_format(kind, surfaces):
    if surfaces == {"plane"}:
        return _PLANAR
    if kind == "face" and surfaces == {"nurbs"}:
        return _NURBS
    raise NotImplementedError("The reference adapters support planar solids and individual NURBS faces.")


def _separate_knots(full_knots):
    knots = []
    multiplicities = []
    for knot, equal_knots in groupby(full_knots):
        knots.append(knot)
        multiplicities.append(sum(1 for _ in equal_knots))
    return knots, multiplicities


def _expand_knots(knots, multiplicities):
    return [knot for knot, multiplicity in zip(knots, multiplicities) for _ in range(multiplicity)]


def _nurbs_curve_data(curve):
    knots, multiplicities = _separate_knots(curve["knots"])
    return {**curve, "knots": knots, "multiplicities": multiplicities, "is_periodic": False}


def _nurbs_surface_data(surface):
    (knots_u, mults_u), (knots_v, mults_v) = map(_separate_knots, surface["knots"])
    degree_u, degree_v = surface["degrees"]
    periodic_u, periodic_v = surface.get("periodic", [False, False])
    return {
        "control_points": surface["points"],
        "weights": surface["weights"],
        "knots_u": knots_u,
        "knots_v": knots_v,
        "mults_u": mults_u,
        "mults_v": mults_v,
        "degree_u": degree_u,
        "degree_v": degree_v,
        "is_periodic_u": periodic_u,
        "is_periodic_v": periodic_v,
    }


def _shared_component(record):
    planar = record["schema"] == _PLANAR
    kind = "solid" if record["solid"] else "face"
    component = {
        "kind": kind,
        "vertices": record["vertices"],
        "edges": record["edges"],
        "faces": record["faces"],
    }
    if kind == "solid":
        component["shells"] = record.get(
            "shells",
            [{"role": "outer", "faces": list(range(len(component["faces"])))}],
        )
    for edge in component["edges"]:
        if planar:
            edge["curve"] = {
                "type": "line",
                "data": dict(zip(("start", "end"), (list(component["vertices"][index]) for index in edge["vertices"]))),
            }
        else:
            edge["curve"] = {"type": "nurbs", "data": _nurbs_curve_data(edge["curve"])}
    for face in component["faces"]:
        face["uv_bounds"] = face.pop("domain")
        if planar:
            plane = face.pop("plane")
            frame = {"point": plane["origin"], "xaxis": plane["xaxis"], "yaxis": plane["yaxis"]}
            face["surface"] = {"type": "plane", "data": {"frame": frame, "xsize": 1, "ysize": 1}}
        else:
            face["surface"] = {"type": "nurbs", "data": _nurbs_surface_data(face["surface"])}
        for loop in face["loops"]:
            for trim in loop["trims"]:
                if planar:
                    trim["curve"] = {"type": "line", "points": trim.pop("uv")}
                else:
                    trim["curve"]["type"] = "nurbs"
    return component


def from_prototype_data(old, *, units="mm"):
    """Translate the executable fixture adapters' records into the shared schema."""
    _require_units(units)
    record = deepcopy(old)
    schema = record.get("schema")
    if schema == _COMPOUND:
        records = solid_records(record)
    elif schema in {_PLANAR, _NURBS}:
        records = [record]
    else:
        raise ValueError("Unsupported fixture adapter schema.")
    if any(item.get("version") != 1 or item.get("units") != units or item.get("tolerance") != _TOLERANCE for item in records):
        raise ValueError("Unexpected fixture adapter version, units or tolerance.")
    components = [_shared_component(item) for item in records]
    data = {
        "schema": SCHEMA,
        "version": VERSION,
        "units": units,
        "tolerances": {"model": _TOLERANCE, "uv": _TOLERANCE},
        "kind": "compound" if schema == _COMPOUND else components[0]["kind"],
        "components": components,
    }
    validate(data)
    return data


def _require_linear_domain(domain, points):
    if domain[0] != 0 or abs(domain[1] - dist(*points)) > _TOLERANCE:
        raise NotImplementedError("Reference planar curves require length parameters beginning at zero.")


def _require_complete_curve(domain, curve):
    degree = curve["degree"]
    knots = curve["knots"]
    if domain != [knots[degree], knots[-degree - 1]]:
        raise NotImplementedError("Reference NURBS curves require their complete knot interval.")


def _check_uv_bounds(bounds, measured):
    if any(abs(expected - actual) > _TOLERANCE for interval, extent in zip(bounds, measured) for expected, actual in zip(interval, extent)):
        raise ValueError("Face uv_bounds do not match the trim extents.")


def _prototype_component(component):
    kind = component["kind"]
    vertices, edges, faces = (component[key] for key in ("vertices", "edges", "faces"))
    schema = _geometry_format(kind, {face["surface"]["type"] for face in faces})
    planar = schema == _PLANAR
    curve_type = "line" if planar else "nurbs"
    for edge in edges:
        record = edge["curve"]
        if record["type"] != curve_type:
            raise NotImplementedError("Reference edge geometry must match the planar or NURBS adapter.")
        curve = record["data"]
        if planar:
            points = [vertices[index] for index in edge["vertices"]]
            if [curve["start"], curve["end"]] != points:
                raise NotImplementedError("Reference planar edge endpoints must match the vertices exactly.")
            _require_linear_domain(edge["domain"], points)
            del edge["curve"]
        else:
            if curve.pop("is_periodic"):
                raise NotImplementedError("Reference NURBS fixtures use nonperiodic edges.")
            curve["knots"] = _expand_knots(curve["knots"], curve.pop("multiplicities"))
            edge["curve"] = curve
            _require_complete_curve(edge["domain"], curve)
    for face in faces:
        face["domain"] = face.pop("uv_bounds")
        surface = face["surface"]["data"]
        if planar:
            if surface["xsize"] != 1 or surface["ysize"] != 1:
                raise NotImplementedError("Reference planar fixtures use model length parameters.")
            frame = surface["frame"]
            face["plane"] = {"origin": frame["point"], "xaxis": frame["xaxis"], "yaxis": frame["yaxis"]}
            del face["surface"]
        else:
            face["surface"] = {
                "points": surface["control_points"],
                "weights": surface["weights"],
                "degrees": [surface["degree_u"], surface["degree_v"]],
                "knots": [_expand_knots(surface["knots_u"], surface["mults_u"]), _expand_knots(surface["knots_v"], surface["mults_v"])],
            }
            if surface["is_periodic_v"]:
                raise NotImplementedError("The reference NURBS adapters support periodicity in U only.")
            if surface["is_periodic_u"]:
                face["surface"]["periodic"] = [True, False]
        for loop in face["loops"]:
            for trim in loop["trims"]:
                curve = trim["curve"]
                if curve.pop("type") != curve_type:
                    raise NotImplementedError("Reference UV geometry must match the planar or NURBS adapter.")
                if planar:
                    if trim["edge"] is None:
                        raise NotImplementedError("The reference planar adapter does not support singular trims.")
                    _require_linear_domain(trim["domain"], curve["points"])
                    trim["uv"] = trim.pop("curve")["points"]
                else:
                    _require_complete_curve(trim["domain"], curve)
                if trim["edge"] is not None and trim["domain"] != edges[trim["edge"]]["domain"]:
                    raise NotImplementedError("Reference adapters require matching 3D-edge and UV-trim intervals.")
        if planar:
            endpoints = (point for loop in face["loops"] for trim in loop["trims"] for point in trim["uv"])
            _check_uv_bounds(face["domain"], [(min(axis), max(axis)) for axis in zip(*endpoints)])
    result = {
        "schema": schema,
        "version": 1,
        "units": "mm",
        "tolerance": _TOLERANCE,
        "solid": kind == "solid",
        "vertices": vertices,
        "edges": edges,
        "faces": faces,
    }
    if len(component.get("shells", ())) > 1:
        result["shells"] = component["shells"]
    return result


def to_prototype_data(data):
    """Validate shared data and translate it into a supported fixture adapter record."""
    validate(data)
    _require_units(data["units"])
    if data["tolerances"] != {"model": _TOLERANCE, "uv": _TOLERANCE}:
        raise NotImplementedError("Reference adapters use model and UV tolerances of 1e-7.")
    components = [_prototype_component(component) for component in deepcopy(data["components"])]
    if data["kind"] == "compound":
        if any(component["schema"] != _PLANAR or not component["solid"] for component in components):
            raise NotImplementedError("The reference compound adapters require planar solid components.")
        return compound_data(components)
    return components[0]
