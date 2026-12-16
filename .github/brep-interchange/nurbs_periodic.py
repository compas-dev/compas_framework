"""Exact rational NURBS fixture with a trim that crosses a periodic seam."""

from math import floor

from nurbs_fixture import SCHEMA
from nurbs_fixture import TOLERANCE
from nurbs_fixture import _blend
from nurbs_fixture import _euclidean
from nurbs_fixture import _fraction
from nurbs_fixture import _surface_net
from nurbs_fixture import surface_point
from nurbs_multispan import _restrict_bezier
from nurbs_multispan import _span_edge

U_PERIOD = 8


def _span_rows(net, span):
    """Return the two quadratic Bézier rows for one uniform periodic span."""
    rows = []
    for row in net:
        first, middle, end = [row[index % U_PERIOD] for index in range(span, span + 3)]
        rows.append([_blend([first, middle], [0.5]), middle, _blend([middle, end], [0.5])])
    return rows


def _edge_curve(surface, uv, domain):
    """Compose the support and trim exactly, splitting at the U seam."""
    net = _surface_net(surface)
    u_start, u_end = uv[0][0], uv[-1][0]
    degree = len(uv) + 1
    limits = [0.0, 1.0]
    if min(u_start, u_end) < U_PERIOD < max(u_start, u_end):
        limits.insert(1, _fraction((u_start, u_end), U_PERIOD))

    poles = []
    knots = [domain[0]] * (degree + 1)
    for index in range(len(limits) - 1):
        start, end = limits[index : index + 2]
        segment_uv = _restrict_bezier(uv, start, end)
        span = floor((segment_uv[0][0] + segment_uv[-1][0]) / 2)
        segment = _span_edge(_span_rows(net, span), (span, span + 1), surface["knots"][1], segment_uv)
        if index:
            join = domain[0] + (domain[1] - domain[0]) * start
            knots.extend([join] * degree)
            poles.extend(segment[1:])
        else:
            poles.extend(segment)
    knots.extend([domain[1]] * (degree + 1))
    return {
        "degree": degree,
        "knots": knots,
        "points": [_euclidean(pole) for pole in poles],
        "weights": [pole[-1] for pole in poles],
    }


def fixture_data():
    """Define a reversed periodic face with a quadratic trim crossing U = 8."""
    ring = [
        [2.0, 0.0],
        [1.5, 1.5],
        [0.0, 2.0],
        [-1.5, 1.5],
        [-2.0, 0.0],
        [-1.5, -1.5],
        [0.0, -2.0],
        [1.5, -1.5],
    ]
    weights = [1.0, 0.875, 1.125, 0.9375, 1.0625, 0.8125, 1.1875, 0.96875]
    surface = {
        "degrees": [2, 1],
        "periodic": [True, False],
        "knots": [list(range(-2, U_PERIOD + 3)), [0.0, 0.0, 2.0, 2.0]],
        "points": [[[x, y, z] for x, y in ring + ring[:2]] for z in (0.0, 2.0)],
        "weights": [weights + weights[:2], weights + weights[:2]],
    }

    uv = [[7.5, 0.5], [8.5, 0.5], [8.5, 1.5], [7.5, 1.5]]
    bottom = [uv[0], [8.0, 0.1], uv[1]]
    trim_points = [bottom, [uv[1], uv[2]], [uv[2], uv[3]], [uv[3], uv[0]]]
    ranges = [[0.25, 2.5], [3.0, 7.0], [-4.0, -1.0], [0.5, 3.0]]
    edges, trims = [], []
    for index, (points, domain) in enumerate(zip(trim_points, ranges)):
        count = len(points)
        edges.append(
            {
                "vertices": [index, (index + 1) % len(uv)],
                "curve": _edge_curve(surface, points, domain),
                "domain": domain,
            }
        )
        trims.append(
            {
                "edge": index,
                "reversed": False,
                "curve": {
                    "degree": count - 1,
                    "knots": [domain[0]] * count + [domain[1]] * count,
                    "points": points,
                    "weights": [1.0] * count,
                },
                "domain": domain,
            }
        )
    return {
        "schema": SCHEMA,
        "version": 1,
        "units": "mm",
        "tolerance": TOLERANCE,
        "solid": False,
        "vertices": [surface_point(surface, *point) for point in uv],
        "edges": edges,
        "faces": [
            {
                "surface": surface,
                "domain": [
                    [uv[0][0], uv[1][0]],
                    [_blend(bottom, [0.5, 0.5])[1], uv[2][1]],
                ],
                "reversed": True,
                "loops": [{"role": "outer", "trims": trims}],
            },
        ],
    }
