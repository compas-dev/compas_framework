"""RhinoCommon adapter for the trimmed rational NURBS interchange probe."""

from collections import defaultdict

import Rhino.Geometry as rg

SCHEMA = "compas.brep.nurbs-prototype"
TOLERANCE = 1e-7
_WIRE_U_START = "compas.nurbs-prototype.wire-u-start"


def _xyz(value):
    return [value.X, value.Y, value.Z]


def _interval(domain):
    return [domain.T0, domain.T1]


def _single_face(brep):
    if brep.IsSolid or brep.Faces.Count != 1:
        raise ValueError("The Rhino NURBS prototype expects one open face.")
    face = brep.Faces[0]
    if face.Loops.Count != 1 or face.Loops[0].LoopType != rg.BrepLoopType.Outer:
        raise ValueError("The Rhino NURBS prototype expects one outer loop.")
    return face


def _singular_vertex(trim):
    """Return the common native vertex of a singular trim."""
    start, end = trim.StartVertex, trim.EndVertex
    if trim.TrimType != rg.BrepTrimType.Singular or trim.Edge is not None or start is None or end is None or start.VertexIndex != end.VertexIndex:
        raise ValueError("Expected a native Rhino singular trim with one pole vertex.")
    return start


def measure(brep):
    properties = rg.AreaMassProperties.Compute(brep, True, False, False, False, 1e-10, 1e-10)
    if properties is None:
        raise ValueError("Rhino could not measure the area of the NURBS face.")
    try:
        return {"valid": brep.IsValid, "area": properties.Area, "volume": 0.0}
    finally:
        properties.Dispose()


def sample_surface(brep, u, v):
    surface = brep.Faces[0].UnderlyingSurface()
    if surface.IsPeriodic(0):
        start, end = _interval(surface.Domain(0))
        if not start <= u <= end:
            u = start + (u - start) % (end - start)
    return _xyz(surface.PointAt(u, v))


def native_u_domain(brep):
    """Return the original Rhino support U interval before sampling wrap."""
    return _interval(brep.Faces[0].UnderlyingSurface().Domain(0))


def native_seam_edges(brep):
    """Count shared edges with two oppositely directed native seam trims."""
    edge_uses = defaultdict(list)
    for trim in _single_face(brep).Loops[0].Trims:
        if trim.Edge is None:
            _singular_vertex(trim)
            continue
        edge_uses[trim.Edge.EdgeIndex].append(trim)
    count = 0
    for trims in edge_uses.values():
        if len(trims) == 1 and trims[0].TrimType == rg.BrepTrimType.Boundary:
            continue
        if (
            len(trims) != 2
            or any(trim.TrimType != rg.BrepTrimType.Seam for trim in trims)
            or trims[0].IsReversed() == trims[1].IsReversed()
            or {trim.IsoStatus for trim in trims} != {rg.IsoStatus.East, rg.IsoStatus.West}
        ):
            raise ValueError("Expected two opposing native Rhino seam trims on opposite U boundaries.")
        count += 1
    return count


def native_singular_trims(brep):
    """Count native singular trims with a common vertex and no 3D edge."""
    count = 0
    for trim in _single_face(brep).Loops[0].Trims:
        if trim.Edge is None or trim.TrimType == rg.BrepTrimType.Singular:
            _singular_vertex(trim)
            count += 1
    return count


def sample_trim(brep, loop_index, trim_index, fraction):
    trim = brep.Faces[0].Loops[loop_index].Trims[trim_index]
    uv = trim.PointAt(trim.Domain.ParameterAt(fraction))
    edge = trim.Edge
    if edge is None:
        return [uv.X, uv.Y], _xyz(_singular_vertex(trim).Location)
    edge_fraction = 1.0 - fraction if trim.IsReversed() else fraction
    xyz = edge.PointAt(edge.Domain.ParameterAt(edge_fraction))
    return [uv.X, uv.Y], _xyz(xyz)
