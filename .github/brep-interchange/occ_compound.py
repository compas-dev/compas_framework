"""Open CASCADE adapter for the planar compound interchange prototype."""

from collections.abc import Iterable

import occ_adapter
from OCC.Core import BRep
from OCC.Core import BRepCheck
from OCC.Core import BRepPrimAPI
from OCC.Core import TopAbs
from OCC.Core import TopoDS
from OCC.Core import gp
from planar_compound import SECOND_MAX
from planar_compound import SECOND_MIN


def components(shape: TopoDS.TopoDS_Shape) -> list[TopoDS.TopoDS_Solid]:
    """Return the direct solid children of a valid native compound."""
    if shape.IsNull() or shape.ShapeType() != TopAbs.TopAbs_COMPOUND:
        raise ValueError("Expected a native OCC compound.")

    children = TopoDS.TopoDS_Iterator(shape)
    solids = []
    while children.More():
        child = children.Value()
        if child.ShapeType() != TopAbs.TopAbs_SOLID:
            raise ValueError("Each direct child of the OCC compound must be a solid.")
        solids.append(TopoDS.topods.Solid(child))
        children.Next()
    if not solids or not BRepCheck.BRepCheck_Analyzer(shape).IsValid():
        raise ValueError("The OCC compound must contain valid solids.")
    return solids


def _make_compound(solids: Iterable[TopoDS.TopoDS_Shape]) -> TopoDS.TopoDS_Compound:
    builder = BRep.BRep_Builder()
    compound = TopoDS.TopoDS_Compound()
    builder.MakeCompound(compound)
    for solid in solids:
        builder.Add(compound, solid)
    components(compound)
    return compound


def make_fixture() -> TopoDS.TopoDS_Compound:
    """Build a cavity solid and a separate box as two native compound children."""
    cavity = occ_adapter.make_fixture("cavity")
    box = BRepPrimAPI.BRepPrimAPI_MakeBox(gp.gp_Pnt(*SECOND_MIN), gp.gp_Pnt(*SECOND_MAX)).Solid()
    return _make_compound((cavity, box))
