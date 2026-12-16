from importlib.metadata import version
from itertools import pairwise
from math import dist
from math import isclose
from math import isfinite

from compas.geometry import Box
from compas.geometry import Brep
from compas.geometry import trimesh_massmatrix
from compas.geometry import trimesh_slice

import compas_framework


if __name__ == "__main__":
    assert compas_framework.__version__ == version("compas-framework")
    brep = Brep.from_box(Box(1.0))
    assert type(brep.native_brep).__module__.startswith("compas_occt.")
    assert isclose(brep.volume, 1.0)
    tessellation = brep.to_tessellation()
    assert tessellation.number_of_triangles > 0
    mesh = tessellation.vertices, tessellation.triangles

    sections = trimesh_slice(mesh, [([0.0, 0.0, 0.0], [0.0, 0.0, 1.0])])
    assert len(sections) > 0
    assert all(isclose(point[2], 0.0, abs_tol=1e-9) for section in sections for point in section)
    assert isclose(sum(dist(a, b) for section in sections for a, b in pairwise(section)), 4.0)

    masses = trimesh_massmatrix(mesh)
    assert len(masses) == tessellation.number_of_vertices
    assert all(isfinite(mass) and mass > 0 for mass in masses)
    assert isclose(sum(masses), 6.0)
