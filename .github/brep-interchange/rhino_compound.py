"""Keep compound members as separate native Rhino BRep solids."""

import Rhino.Geometry as rg
import rhino_adapter as planar
from planar_compound import SECOND_MAX
from planar_compound import SECOND_MIN


def components(compound):
    """Return the ordered native solids in a Rhino compound."""
    if not isinstance(compound, tuple) or not compound:
        raise ValueError("Expected a nonempty tuple of native Rhino BRep solids.")
    for brep in compound:
        if not isinstance(brep, rg.Brep) or not brep.IsSolid or not brep.IsValid:
            raise ValueError("Every Rhino compound member must be a valid BRep solid.")
    return compound


def make_fixture():
    """Build a cavity solid and a disjoint box in the Rhino kernel."""
    cavity = planar.make_fixture("cavity")
    box = rg.BoundingBox(rg.Point3d(*SECOND_MIN), rg.Point3d(*SECOND_MAX)).ToBrep()
    return components((cavity, box))
