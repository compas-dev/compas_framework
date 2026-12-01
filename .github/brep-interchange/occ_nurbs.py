"""Open CASCADE adapter for the trimmed NURBS BRep prototype."""

from itertools import groupby

from OCC.Core import BRep
from OCC.Core import BRepAdaptor
from OCC.Core import BRepBuilderAPI
from OCC.Core import BRepCheck
from OCC.Core import BRepGProp
from OCC.Core import BRepTools
from OCC.Core import Geom
from OCC.Core import Geom2d
from OCC.Core import GProp
from OCC.Core import TColgp
from OCC.Core import TColStd
from OCC.Core import TopAbs
from OCC.Core import TopExp
from OCC.Core import TopoDS
from OCC.Core import gp
from occ_adapter import _coordinates
from occ_adapter import _index
from occ_adapter import _is_reversed

SCHEMA = "compas.brep.nurbs-prototype"
TOLERANCE = 1e-7


def _array(array_type, values):
    values = list(values)
    result = array_type(1, len(values))
    for index, value in enumerate(values, 1):
        result.SetValue(index, value)
    return result


def _knots(values):
    distinct = []
    multiplicities = []
    for knot, repeats in groupby(values):
        distinct.append(knot)
        multiplicities.append(len(list(repeats)))
    return (
        _array(TColStd.TColStd_Array1OfReal, distinct),
        _array(TColStd.TColStd_Array1OfInteger, multiplicities),
    )


def _full_knots(count, knot, multiplicity):
    return [knot(index) for index in range(1, count + 1) for _ in range(multiplicity(index))]


def _make_curve(record, dimension):
    if dimension == 2:
        curve_type, array_type, point_type = (
            Geom2d.Geom2d_BSplineCurve,
            TColgp.TColgp_Array1OfPnt2d,
            gp.gp_Pnt2d,
        )
    else:
        curve_type, array_type, point_type = (
            Geom.Geom_BSplineCurve,
            TColgp.TColgp_Array1OfPnt,
            gp.gp_Pnt,
        )
    poles = _array(array_type, (point_type(*point) for point in record["points"]))
    weights = _array(TColStd.TColStd_Array1OfReal, record["weights"])
    knots, multiplicities = _knots(record["knots"])
    return curve_type(poles, weights, knots, multiplicities, record["degree"], False)


def _make_surface(record):
    u_periodic, v_periodic = record.get("periodic", (False, False))
    if v_periodic:
        raise ValueError("This OCC NURBS probe supports periodicity in U only.")
    points = record["points"]
    u_count, v_count = len(points[0]), len(points)
    poles = TColgp.TColgp_Array2OfPnt(1, u_count, 1, v_count)
    weights = TColStd.TColStd_Array2OfReal(1, u_count, 1, v_count)
    for v_index, row in enumerate(points, 1):
        for u_index, point in enumerate(row, 1):
            poles.SetValue(u_index, v_index, gp.gp_Pnt(*point))
            weights.SetValue(u_index, v_index, record["weights"][v_index - 1][u_index - 1])
    u_knots, u_mults = _knots(record["knots"][0])
    v_knots, v_mults = _knots(record["knots"][1])
    surface = Geom.Geom_BSplineSurface(
        poles,
        weights,
        u_knots,
        v_knots,
        u_mults,
        v_mults,
        *record["degrees"],
        False,
        False,
    )
    if u_periodic:
        surface.SetUPeriodic()
        if _surface_record(surface) != record:
            raise ValueError("OCC could not restore periodicity with the original pole and knot data.")
    return surface


def _surface_record(surface):
    if surface.IsVPeriodic():
        raise ValueError("This OCC NURBS probe supports periodicity in U only.")
    u_periodic = surface.IsUPeriodic()
    if u_periodic:
        # Expand the cyclic OCC control net over one complete period for JSON.
        surface = Geom.Geom_BSplineSurface.DownCast(surface.Copy())
        surface.SetUNotPeriodic()
    u_indices = range(1, surface.NbUPoles() + 1)
    v_indices = range(1, surface.NbVPoles() + 1)
    record = {
        "degrees": [surface.UDegree(), surface.VDegree()],
        "knots": [
            _full_knots(surface.NbUKnots(), surface.UKnot, surface.UMultiplicity),
            _full_knots(surface.NbVKnots(), surface.VKnot, surface.VMultiplicity),
        ],
        "points": [[_coordinates(surface.Pole(u, v)) for u in u_indices] for v in v_indices],
        "weights": [[surface.Weight(u, v) for u in u_indices] for v in v_indices],
    }
    if u_periodic:
        record["periodic"] = [True, False]
    return record


def _natural_face(shape):
    return TopoDS.topods.Face(shape.Oriented(TopAbs.TopAbs_FORWARD))


def _wire_edges(face, wire):
    explorer = BRepTools.BRepTools_WireExplorer(wire, face)
    edges = []
    while explorer.More():
        edges.append(explorer.Current())
        explorer.Next()
    if len(edges) != wire.NbChildren():
        raise ValueError("Could not traverse all native edge uses in the loop.")
    return edges


def _validate(shape):
    analyzer = BRepCheck.BRepCheck_Analyzer(shape, True, False, True)
    if not analyzer.IsValid():
        raise ValueError("The OCC NURBS face is invalid.")


def _pole_vertex(edge):
    first = TopExp.topexp.FirstVertex(edge)
    last = TopExp.topexp.LastVertex(edge)
    if first.IsNull() or not first.IsSame(last) or BRep.BRep_Tool.Curve(edge)[0] is not None:
        raise ValueError("An OCC degenerated trim must collapse to one vertex with no 3D curve.")
    return first


def _make_singular_edge(builder, face, surface, vertex, pcurve, start, end, tolerance):
    point = BRep.BRep_Tool.Pnt(vertex)
    for step in range(9):
        parameter = start + (end - start) * (step / 8)
        u, v = _coordinates(pcurve.Value(parameter))
        if surface.Value(u, v).Distance(point) > tolerance:
            raise ValueError("The UV curve does not collapse to its pole vertex.")

    edge = TopoDS.TopoDS_Edge()
    builder.MakeEdge(edge)
    builder.Add(edge, vertex.Oriented(TopAbs.TopAbs_FORWARD))
    builder.Add(edge, vertex.Oriented(TopAbs.TopAbs_REVERSED))
    builder.UpdateEdge(edge, pcurve, face, tolerance)
    builder.Range(edge, face, start, end)
    builder.Degenerated(edge, True)
    builder.SameRange(edge, True)
    builder.SameParameter(edge, True)
    return edge


def read_brep(data):
    """Construct an OCC BRep from explicit curves, with no sewing or repair."""
    if (data["schema"], data["version"], data["solid"]) != (SCHEMA, 1, False):
        raise ValueError("Unsupported OCC NURBS probe payload.")
    (face_record,) = data["faces"]
    (loop_record,) = face_record["loops"]
    if loop_record["role"] != "outer":
        raise ValueError("This NURBS probe expects one outer loop.")
    tolerance = data["tolerance"]
    builder = BRep.BRep_Builder()
    vertices = []
    for coordinates in data["vertices"]:
        vertex = TopoDS.TopoDS_Vertex()
        builder.MakeVertex(vertex, gp.gp_Pnt(*coordinates), tolerance)
        vertices.append(vertex)
    edges = []
    curves = []
    for edge_record in data["edges"]:
        curve = _make_curve(edge_record["curve"], 3)
        start, end = edge_record["vertices"]
        edge = BRepBuilderAPI.BRepBuilderAPI_MakeEdge(curve, vertices[start], vertices[end], *edge_record["domain"]).Edge()
        builder.UpdateEdge(edge, tolerance)
        edges.append(edge)
        curves.append(curve)

    surface = _make_surface(face_record["surface"])
    face = TopoDS.TopoDS_Face()
    builder.MakeFace(face, surface, tolerance)
    pcurves = [{} for edge in edges]
    wire_edges = []
    for trim in loop_record["trims"]:
        index = trim["edge"]
        pcurve = _make_curve(trim["curve"], 2)
        start, end = trim["domain"]
        if index is None:
            vertex = vertices[trim["vertex"]]
            edge = _make_singular_edge(builder, face, surface, vertex, pcurve, start, end, tolerance)
            wire_edges.append(edge)
            continue
        edge_curve = curves[index]
        reversed_trim = trim["reversed"]
        if reversed_trim:
            start, end = pcurve.ReversedParameter(end), pcurve.ReversedParameter(start)
            pcurve.Reverse()
        if [start, end] != data["edges"][index]["domain"]:
            raise ValueError("The OCC NURBS probe requires matching edge and pcurve ranges.")
        for step in range(9):
            parameter = start + (end - start) * (step / 8)
            u, v = _coordinates(pcurve.Value(parameter))
            if surface.Value(u, v).Distance(edge_curve.Value(parameter)) > tolerance:
                raise ValueError("The UV curve and 3D edge have different parameterizations.")
        uses = pcurves[index]
        if reversed_trim in uses:
            raise ValueError("Two uses of a seam edge must have opposite directions.")
        uses[reversed_trim] = pcurve
        edge = edges[index]
        wire_edges.append(edge.Reversed() if reversed_trim else edge)

    for edge, uses, edge_record in zip(edges, pcurves, data["edges"]):
        if len(uses) == 2:
            # OCC selects the first pcurve for a forward edge use on a
            # forward face and the second for the reversed use.
            builder.UpdateEdge(edge, uses[False], uses[True], face, tolerance)
        elif uses:
            builder.UpdateEdge(edge, next(iter(uses.values())), face, tolerance)
        else:
            raise ValueError("Every OCC edge must be used by a trim.")
        start, end = edge_record["domain"]
        builder.Range(edge, face, start, end)
        builder.SameRange(edge, True)
        builder.SameParameter(edge, True)

    wire = TopoDS.TopoDS_Wire()
    builder.MakeWire(wire)
    for edge in wire_edges:
        builder.Add(wire, edge)
    wire.Closed(True)
    builder.Add(face, wire)
    if face_record["reversed"]:
        face.Reverse()
    _validate(face)
    return face


def make_fixture(name):
    """Build the common fixture definition with native OCC constructors."""
    if name == "nurbs":
        from nurbs_fixture import fixture_data
    elif name == "nurbs_multispan":
        from nurbs_multispan import fixture_data
    elif name == "nurbs_periodic":
        from nurbs_periodic import fixture_data
    elif name == "nurbs_seam":
        from nurbs_seam import fixture_data
    elif name == "nurbs_pole":
        from nurbs_pole import fixture_data
    else:
        raise ValueError(f"Unknown OCC NURBS fixture: {name}")
    return read_brep(fixture_data())


def measure(shape):
    """Return the native surface area and validity."""
    _validate(shape)
    properties = GProp.GProp_GProps()
    BRepGProp.brepgprop.SurfaceProperties(shape, properties, 1e-10)
    return {"valid": True, "area": properties.Mass(), "volume": 0.0}


def native_u_domain(shape):
    """Return the untrimmed OCC support surface's native U interval."""
    surface = BRepAdaptor.BRepAdaptor_Surface(_natural_face(shape)).BSpline()
    u_start, u_end, _, _ = surface.Bounds()
    return [u_start, u_end]


def native_seam_edges(shape):
    """Count native edges with two pcurves on this face."""
    face = _natural_face(shape)
    edges = _index(face, TopAbs.TopAbs_EDGE)
    return sum(BRep.BRep_Tool.IsClosed(TopoDS.topods.Edge(edges.FindKey(index)), face) for index in range(1, edges.Size() + 1))


def native_singular_trims(shape):
    """Count native degenerated edge uses with a single pole and no 3D curve."""
    face = _natural_face(shape)
    wire = BRepTools.breptools.OuterWire(face)
    count = 0
    for edge in _wire_edges(face, wire):
        if BRep.BRep_Tool.Degenerated(edge):
            _pole_vertex(edge)
            count += 1
    return count


def sample_surface(shape, u, v):
    """Evaluate the native supporting surface at its original UV parameters."""
    return _coordinates(BRepAdaptor.BRepAdaptor_Surface(_natural_face(shape)).Value(u, v))


def sample_trim(shape, loop_index, trim_index, fraction):
    """Evaluate the native UV curve and 3D edge along the directed trim."""
    if loop_index != 0:
        raise IndexError(loop_index)
    face = _natural_face(shape)
    wire = BRepTools.breptools.OuterWire(face)
    edge = _wire_edges(face, wire)[trim_index]
    if _is_reversed(edge):
        fraction = 1.0 - fraction
    pcurve = BRepAdaptor.BRepAdaptor_Curve2d(edge, face)
    if BRep.BRep_Tool.Degenerated(edge):
        parameter = pcurve.FirstParameter() + (pcurve.LastParameter() - pcurve.FirstParameter()) * fraction
        return _coordinates(pcurve.Value(parameter)), _coordinates(BRep.BRep_Tool.Pnt(_pole_vertex(edge)))
    curve = BRepAdaptor.BRepAdaptor_Curve(edge)
    return tuple(_coordinates(adaptor.Value(adaptor.FirstParameter() + (adaptor.LastParameter() - adaptor.FirstParameter()) * fraction)) for adaptor in (pcurve, curve))
