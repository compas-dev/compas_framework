"""Open CASCADE adapter for the planar BRep interchange prototype."""

from OCC.Core import BRep
from OCC.Core import BRepBuilderAPI
from OCC.Core import BRepCheck
from OCC.Core import BRepClass3d
from OCC.Core import BRepGProp
from OCC.Core import BRepPrimAPI
from OCC.Core import GProp
from OCC.Core import TopAbs
from OCC.Core import TopExp
from OCC.Core import TopoDS
from OCC.Core import TopTools
from OCC.Core import gp

SCHEMA = "compas.brep.planar-prototype"
TOLERANCE = 1e-7


def _index(shape, shape_type):
    index = TopTools.TopTools_IndexedMapOfShape()
    TopExp.topexp.MapShapes(shape, shape_type, index)
    return index


def _coordinates(value):
    return list(value.Coord())


def _is_reversed(shape):
    orientation = shape.Orientation()
    if orientation not in (TopAbs.TopAbs_FORWARD, TopAbs.TopAbs_REVERSED):
        raise ValueError("Only forward and reversed topology are supported.")
    return orientation == TopAbs.TopAbs_REVERSED


def _solid_from_shells(builder, shells):
    solid = TopoDS.TopoDS_Solid()
    builder.MakeSolid(solid)
    for shell in shells:
        builder.Add(solid, shell)
    return solid


def _polygon_wire(points):
    polygon = BRepBuilderAPI.BRepBuilderAPI_MakePolygon()
    for x, y in points:
        polygon.Add(gp.gp_Pnt(x, y, 0.0))
    polygon.Close()
    return polygon.Wire()


def make_fixture(name: str) -> TopoDS.TopoDS_Shape:
    """Create one of the interchange fixtures using native OCC constructors."""
    if name == "box":
        return BRepPrimAPI.BRepPrimAPI_MakeBox(1.0, 2.0, 3.0).Solid()
    if name == "cavity":
        from planar_cavity import INNER_MAX
        from planar_cavity import INNER_MIN
        from planar_cavity import OUTER_MAX
        from planar_cavity import OUTER_MIN

        outer = BRepPrimAPI.BRepPrimAPI_MakeBox(gp.gp_Pnt(*OUTER_MIN), gp.gp_Pnt(*OUTER_MAX)).Solid()
        inner = BRepPrimAPI.BRepPrimAPI_MakeBox(gp.gp_Pnt(*INNER_MIN), gp.gp_Pnt(*INNER_MAX)).Solid()
        return _solid_from_shells(
            BRep.BRep_Builder(),
            [
                BRepClass3d.brepclass3d.OuterShell(outer),
                BRepClass3d.brepclass3d.OuterShell(inner).Reversed(),
            ],
        )
    if name == "face":
        outer = _polygon_wire([(1, 2), (8, 2), (8, 7), (1, 7)])
        hole = _polygon_wire([(2, 3), (2, 5), (4, 5), (4, 3)])
        face = BRepBuilderAPI.BRepBuilderAPI_MakeFace(gp.gp_Pln(gp.gp_Ax3()), outer, True)
        face.Add(hole)
        shape = face.Face()
        shape.Reverse()
        return shape
    raise ValueError(f"Unknown OCC fixture: {name}")


def measure(shape: TopoDS.TopoDS_Shape) -> dict[str, bool | float]:
    """Measure native validity, area and solid volume."""
    area = GProp.GProp_GProps()
    BRepGProp.brepgprop.SurfaceProperties(shape, area)
    volume = GProp.GProp_GProps()
    BRepGProp.brepgprop.VolumeProperties(shape, volume, True)
    return {
        "valid": BRepCheck.BRepCheck_Analyzer(shape).IsValid(),
        "area": area.Mass(),
        "volume": volume.Mass(),
    }


def native_shell_count(shape: TopoDS.TopoDS_Shape) -> int:
    """Count distinct native OCC shells."""
    return _index(shape, TopAbs.TopAbs_SHELL).Size()


def classify_points(shape: TopoDS.TopoDS_Shape, points) -> list[bool]:
    """Classify points strictly inside the native OCC solid material."""
    classifier = BRepClass3d.BRepClass3d_SolidClassifier(shape)
    inside = []
    for point in points:
        classifier.Perform(gp.gp_Pnt(*point), TOLERANCE)
        inside.append(classifier.State() == TopAbs.TopAbs_IN)
    return inside
