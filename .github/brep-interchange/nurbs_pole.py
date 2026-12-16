"""Exact rational spherical patch with a singular UV trim at its north pole."""

from math import sqrt

from nurbs_fixture import SCHEMA
from nurbs_fixture import TOLERANCE


def _curve(points, weights):
    count = len(points)
    return {
        "degree": count - 1,
        "knots": [0.0] * count + [1.0] * count,
        "points": points,
        "weights": weights,
    }


def fixture_data():
    """Define one eighth of a radius-two sphere as a rational NURBS face."""
    radius = 2.0
    domain = [0.0, 1.0]
    angular_points = [(1.0, 0.0), (1.0, 1.0), (0.0, 1.0)]
    meridian_points = [(0.0, radius), (radius, radius), (radius, 0.0)]
    arc_weights = [1.0, sqrt(0.5), 1.0]
    points = [[[radial * x, radial * y, z] for x, y in angular_points] for radial, z in meridian_points]
    weights = [[v * u for u in arc_weights] for v in arc_weights]
    knots = [0.0, 0.0, 0.0, 1.0, 1.0, 1.0]
    surface = {
        "degrees": [2, 2],
        "knots": [knots, knots],
        "points": points,
        "weights": weights,
    }

    edges = [
        {
            "vertices": [0, 2],
            "curve": _curve([row[-1] for row in points], [row[-1] for row in weights]),
            "domain": domain,
        },
        {
            "vertices": [1, 2],
            "curve": _curve(points[-1], weights[-1]),
            "domain": domain,
        },
        {
            "vertices": [0, 1],
            "curve": _curve([row[0] for row in points], [row[0] for row in weights]),
            "domain": domain,
        },
    ]
    uv_corners = [[0.0, 0.0], [1.0, 0.0], [1.0, 1.0], [0.0, 1.0]]
    trim_uses = [
        {"edge": None, "vertex": 0},
        {"edge": 0, "reversed": False},
        {"edge": 1, "reversed": True},
        {"edge": 2, "reversed": True},
    ]
    trims = [
        {
            **use,
            "curve": _curve([start, end], [1.0, 1.0]),
            "domain": domain,
        }
        for use, start, end in zip(trim_uses, uv_corners, uv_corners[1:] + uv_corners[:1])
    ]
    return {
        "schema": SCHEMA,
        "version": 1,
        "units": "mm",
        "tolerance": TOLERANCE,
        "solid": False,
        "vertices": [points[0][0], points[-1][0], points[-1][-1]],
        "edges": edges,
        "faces": [
            {
                "surface": surface,
                "domain": [domain, domain],
                "reversed": True,
                "loops": [{"role": "outer", "trims": trims}],
            },
        ],
    }
