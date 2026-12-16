"""Exact multi-span rational NURBS fixture with a curved UV trim."""

from math import comb

from nurbs_fixture import SCHEMA
from nurbs_fixture import TOLERANCE
from nurbs_fixture import _blend
from nurbs_fixture import _euclidean
from nurbs_fixture import _fraction
from nurbs_fixture import _surface_net
from nurbs_fixture import surface_point


def _restrict_bezier(points, start, end):
    degree = len(points) - 1
    return [_blend(points, [start] * (degree - index) + [end] * index) for index in range(degree + 1)]


def _surface_spans(surface):
    u_min, u_knot, u_max = surface["knots"][0][2:5]
    fraction = _fraction((u_min, u_max), u_knot)
    first, second = [], []
    for row in _surface_net(surface):
        # Insert the simple interior knot once to obtain two Bézier rows.
        join = _blend(row[1:3], [fraction])
        first.append([*row[:2], join])
        second.append([join, *row[2:]])
    return (u_min, u_knot, u_max), (first, second)


def _span_edge(rows, u_domain, v_domain, uv):
    """Compose a quadratic-by-linear homogeneous Bézier patch with a UV curve."""
    start = _fraction(u_domain, uv[0][0])
    end = _fraction(u_domain, uv[-1][0])
    lower, upper = (_restrict_bezier(row, start, end) for row in rows)
    v_fractions = [_fraction(v_domain, point[1]) for point in uv]
    trim_degree = len(uv) - 1
    degree = 2 + trim_degree

    # U is affine along each trim. The affine V field multiplies each of
    # its quadratic U rows by the trim's degree-one or degree-two V polynomial.
    poles = [[0.0] * 4 for _ in range(degree + 1)]
    for i, (low, high) in enumerate(zip(lower, upper)):
        for j, v in enumerate(v_fractions):
            k = i + j
            factor = comb(2, i) * comb(trim_degree, j) / comb(degree, k)
            for coordinate, (low_value, high_value) in enumerate(zip(low, high)):
                poles[k][coordinate] += factor * ((1.0 - v) * low_value + v * high_value)
    return poles


def _edge_curve(surface, uv, domain):
    u_knots, rows = _surface_spans(surface)
    u_min, u_knot, u_max = u_knots
    u_start, u_end = uv[0][0], uv[-1][0]
    degree = 2 + len(uv) - 1
    fractions = [0.0, 1.0]
    if min(u_start, u_end) < u_knot < max(u_start, u_end):
        fractions.insert(1, _fraction((u_start, u_end), u_knot))

    poles = []
    knots = [domain[0]] * (degree + 1)
    for index in range(len(fractions) - 1):
        start, end = fractions[index : index + 2]
        restricted_uv = _restrict_bezier(uv, start, end)
        # Each restriction belongs to one U span. Its endpoint on the
        # interior knot is shared by the adjacent restrictions.
        midpoint = (restricted_uv[0][0] + restricted_uv[-1][0]) / 2
        if midpoint < u_knot:
            span_rows, span_domain = rows[0], (u_min, u_knot)
        else:
            span_rows, span_domain = rows[1], (u_knot, u_max)
        segment = _span_edge(span_rows, span_domain, surface["knots"][1], restricted_uv)
        if index:
            poles.extend(segment[1:])
            knots.extend([domain[0] + (domain[1] - domain[0]) * start] * degree)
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
    """Define a reversed face whose curved UV boundary crosses an interior U knot."""
    surface = {
        "degrees": [2, 1],
        "knots": [[2.0, 2.0, 2.0, 3.5, 5.0, 5.0, 5.0], [-3.0, -3.0, 1.0, 1.0]],
        "points": [
            [[0.0, 0.0, 0.0], [1.6, -0.15, 1.5], [3.0, 0.15, 0.9], [4.7, 0.45, 0.4]],
            [[0.2, 4.0, 0.7], [1.7, 4.6, 2.1], [3.5, 4.25, 1.2], [5.0, 4.9, 0.2]],
        ],
        "weights": [[1.0, 0.8, 1.3, 1.0], [1.15, 1.35, 0.95, 1.25]],
    }
    uv = [[2.5, -2.0], [4.5, -2.0], [4.5, 0.5], [2.5, 0.5]]
    bottom = [uv[0], [3.5, -2.75], uv[1]]
    trim_points = [bottom, [uv[1], uv[2]], [uv[2], uv[3]], [uv[3], uv[0]]]
    domains = [[0.25, 2.5], [3.0, 7.0], [-4.0, -1.0], [0.5, 3.0]]
    vertices = [surface_point(surface, *point) for point in uv]
    edges, trims = [], []
    for index, (points, domain) in enumerate(zip(trim_points, domains)):
        pole_count = len(points)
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
                    "degree": pole_count - 1,
                    "knots": [domain[0]] * pole_count + [domain[1]] * pole_count,
                    "points": points,
                    "weights": [1.0] * pole_count,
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
        "vertices": vertices,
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
