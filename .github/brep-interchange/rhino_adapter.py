"""Planar BRep interchange probe for Rhino 8 and its embedded Python."""

import Rhino.Geometry as rg
from System import Array

SCHEMA = "compas.brep.planar-prototype"
TOLERANCE = 1e-7


def _face_components(brep):
    remaining = set(range(brep.Faces.Count))
    components = []
    while remaining:
        first = min(remaining)
        remaining.remove(first)
        pending = [first]
        component = []
        while pending:
            index = pending.pop()
            component.append(index)
            neighbors = remaining.intersection(brep.Faces[index].AdjacentFaces())
            remaining.difference_update(neighbors)
            pending.extend(neighbors)
        components.append(sorted(component))
    return components


def _polygon(points):
    result = rg.PolyCurve()
    for start, end in zip(points, points[1:] + points[:1]):
        result.Append(rg.LineCurve(rg.Point3d(*start, 0.0), rg.Point3d(*end, 0.0)))
    return result


def make_fixture(name):
    if name == "box":
        return rg.BoundingBox(rg.Point3d(0, 0, 0), rg.Point3d(1, 2, 3)).ToBrep()
    if name == "cavity":
        from planar_cavity import INNER_MAX
        from planar_cavity import INNER_MIN
        from planar_cavity import OUTER_MAX
        from planar_cavity import OUTER_MIN

        outer = rg.BoundingBox(rg.Point3d(*OUTER_MIN), rg.Point3d(*OUTER_MAX)).ToBrep()
        inner = rg.BoundingBox(rg.Point3d(*INNER_MIN), rg.Point3d(*INNER_MAX)).ToBrep()
        inner.Flip()
        outer.Append(inner)
        return outer
    if name == "face":
        outer = _polygon([(1, 2), (8, 2), (8, 7), (1, 7)])
        hole = _polygon([(2, 3), (2, 5), (4, 5), (4, 3)])
        breps = rg.Brep.CreatePlanarBreps(Array[rg.Curve]([outer, hole]), TOLERANCE)
        if breps is None or len(breps) != 1:
            raise ValueError("Rhino did not construct one planar face from the two fixture loops.")
        brep = breps[0]
        for index in range(brep.Edges.Count):
            if not brep.Edges[index].IsLinear(TOLERANCE) and not brep.Edges.SplitKinkyEdge(index, 0.01):
                raise ValueError("Rhino could not split a polygonal fixture edge.")
        brep.Compact()
        if not brep.Faces[0].OrientationIsReversed:
            brep.Flip()
        return brep
    raise ValueError("Unknown fixture: " + name)


def measure(brep):
    return {
        "valid": brep.IsValid,
        "area": brep.GetArea(),
        "volume": brep.GetVolume() if brep.IsSolid else 0.0,
    }


def native_shell_count(brep):
    """Count connected face components of the native closed manifold BRep."""
    if not brep.IsSolid or not brep.IsManifold:
        raise ValueError("Native shell count requires a closed manifold Rhino BRep.")
    return len(_face_components(brep))


def classify_points(brep, points):
    """Classify points against the oriented native solid boundary."""
    if not brep.IsSolid or not brep.IsManifold:
        raise ValueError("Point classification requires a closed manifold Rhino BRep.")
    return [brep.IsPointInside(rg.Point3d(*point), TOLERANCE, True) for point in points]
