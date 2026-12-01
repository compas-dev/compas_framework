"""Analytic fixture for the trimmed rational NURBS interchange probe."""

from bisect import bisect_right
from math import comb

SCHEMA = "compas.brep.nurbs-prototype"
TOLERANCE = 1e-7


def _homogeneous(point, weight):
    return [value * weight for value in point] + [weight]


def _euclidean(point):
    return [value / point[-1] for value in point[:-1]]


def _blend(points, parameters):
    for parameter in parameters:
        points = [
            [a + parameter * (b - a) for a, b in zip(first, second)]
            for first, second in zip(points, points[1:])  # noqa: RUF007 - Python 3.9.
        ]
    return points[0]


def _surface_net(surface):
    return [[_homogeneous(point, weight) for point, weight in zip(row, weights)] for row, weights in zip(surface["points"], surface["weights"])]


def _fraction(interval, value):
    return (value - interval[0]) / (interval[-1] - interval[0])


def _evaluate(points, degree, knots, parameter):
    if len(points) == degree + 1:
        return _blend(points, [_fraction(knots, parameter)] * degree)

    # De Boor evaluation operates on one knot span in homogeneous space.
    span = min(bisect_right(knots, parameter) - 1, len(points) - 1)
    start = span - degree
    values = points[start : span + 1]
    for level in range(1, degree + 1):
        for index in range(degree, level - 1, -1):
            knot_index = start + index
            lower = knots[knot_index]
            upper = knots[knot_index + degree - level + 1]
            weight = (parameter - lower) / (upper - lower)
            values[index] = [a + weight * (b - a) for a, b in zip(values[index - 1], values[index])]
    return values[-1]


def surface_point(surface, u, v):
    """Evaluate a rational tensor-product surface, wrapping periodic axes."""
    du, dv = surface["degrees"]
    knots_u, knots_v = surface["knots"]
    periodic_u, periodic_v = surface.get("periodic", (False, False))
    if periodic_u:
        u = _wrap(u, knots_u[du], knots_u[-du - 1])
    if periodic_v:
        v = _wrap(v, knots_v[dv], knots_v[-dv - 1])
    rows = [_evaluate(row, du, knots_u, u) for row in _surface_net(surface)]
    return _euclidean(_evaluate(rows, dv, knots_v, v))


def _wrap(parameter, lower, upper):
    if lower <= parameter <= upper:
        return parameter
    return lower + (parameter - lower) % (upper - lower)


def curve_point(curve, parameter):
    """Evaluate a clamped rational curve in its knot interval."""
    points = [_homogeneous(point, weight) for point, weight in zip(curve["points"], curve["weights"])]
    return _euclidean(_evaluate(points, curve["degree"], curve["knots"], parameter))


def _restrict(surface, start, end, domain):
    """Compose a rational Bézier surface with an affine UV line exactly."""
    du, dv = surface["degrees"]
    u0, v0 = [_fraction(knots, value) for knots, value in zip(surface["knots"], start)]
    u1, v1 = [_fraction(knots, value) for knots, value in zip(surface["knots"], end)]
    # Restrict each axis by evaluating the Bézier blossom at its new ends.
    restricted_u = [[_blend(row, [u0] * (du - i) + [u1] * i) for i in range(du + 1)] for row in _surface_net(surface)]
    restricted = [[_blend(column, [v0] * (dv - j) + [v1] * j) for j in range(dv + 1)] for column in zip(*restricted_u)]

    # On the diagonal, a product of Bernstein basis functions combines
    # into one Bernstein basis of degree du + dv.
    degree = du + dv
    poles = [[0.0] * 4 for _ in range(degree + 1)]
    for i, column in enumerate(restricted):
        for j, pole in enumerate(column):
            k = i + j
            factor = comb(du, i) * comb(dv, j) / comb(degree, k)
            for coordinate, value in enumerate(pole):
                poles[k][coordinate] += factor * value
    return {
        "degree": degree,
        "knots": [domain[0]] * (degree + 1) + [domain[1]] * (degree + 1),
        "points": [_euclidean(pole) for pole in poles],
        "weights": [pole[-1] for pole in poles],
    }


def fixture_data():
    """Define a curved patch with four oblique UV trims and exact 3D edges."""
    surface = {
        "degrees": [1, 2],
        "knots": [[2.0, 2.0, 5.0, 5.0], [-3.0, -3.0, -3.0, 1.0, 1.0, 1.0]],
        "points": [
            [[0.0, 0.0, 0.0], [4.0, 0.2, 0.6]],
            [[-0.4, 2.3, 1.9], [4.6, 2.0, 2.8]],
            [[0.5, 5.0, -0.4], [5.1, 4.8, 1.1]],
        ],
        "weights": [[1.0, 1.2], [0.78, 1.45], [1.1, 0.9]],
    }
    uv = [[2.4, -2.5], [4.6, -2.1], [4.2, 0.25], [2.55, 0.55]]
    domains = [[0.25, 2.5], [3.0, 7.0], [-4.0, -1.0], [0.5, 3.0]]
    vertices = [surface_point(surface, *point) for point in uv]
    edges, trims = [], []
    for index, domain in enumerate(domains):
        end_index = (index + 1) % len(uv)
        start, end = uv[index], uv[end_index]
        edges.append(
            {
                "vertices": [index, end_index],
                "curve": _restrict(surface, start, end, domain),
                "domain": domain,
            }
        )
        trims.append(
            {
                "edge": index,
                "reversed": False,
                "curve": {
                    "degree": 1,
                    "knots": [domain[0], domain[0], domain[1], domain[1]],
                    "points": [start, end],
                    "weights": [1.0, 1.0],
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
                "domain": [[min(axis), max(axis)] for axis in zip(*uv)],
                "reversed": True,
                "loops": [{"role": "outer", "trims": trims}],
            }
        ],
    }
