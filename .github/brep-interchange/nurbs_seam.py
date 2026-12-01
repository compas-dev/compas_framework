"""Exact periodic face with two UV trims on one shared 3D seam edge."""

from nurbs_fixture import SCHEMA
from nurbs_fixture import TOLERANCE
from nurbs_fixture import _blend
from nurbs_fixture import _euclidean
from nurbs_fixture import _fraction
from nurbs_fixture import _surface_net
from nurbs_fixture import surface_point
from nurbs_periodic import U_PERIOD
from nurbs_periodic import _span_rows
from nurbs_periodic import fixture_data as periodic_data


def _closed_iso_curve(surface, v):
    """Build a clamped rational isocurve over one full period."""
    net = _surface_net(surface)
    fraction = _fraction(surface["knots"][1], v)
    poles = []
    for span in range(U_PERIOD):
        lower, upper = _span_rows(net, span)
        segment = [_blend([start, end], [fraction]) for start, end in zip(lower, upper)]
        # Consecutive Bézier spans share the knot vertex in homogeneous space.
        poles.extend(segment[1:] if poles else segment)
    return {
        "degree": 2,
        "knots": [0] + [knot for knot in range(U_PERIOD + 1) for _ in range(2)] + [U_PERIOD],
        "points": [_euclidean(pole) for pole in poles],
        "weights": [pole[-1] for pole in poles],
    }


def _line_curve(start, end, domain):
    return {
        "degree": 1,
        "knots": [domain[0], domain[0], domain[1], domain[1]],
        "points": [start, end],
        "weights": [1.0, 1.0],
    }


def fixture_data():
    """Define a full-period side face with distinct trims on both sides of its seam."""
    surface = periodic_data()["faces"][0]["surface"]
    v_lower, v_upper = 0.25, 1.5
    u_domain, v_domain = [0.0, float(U_PERIOD)], [v_lower, v_upper]
    lower = surface_point(surface, 0.0, v_lower)
    upper = surface_point(surface, 0.0, v_upper)
    edges = [
        {
            "vertices": [0, 0],
            "curve": _closed_iso_curve(surface, v_lower),
            "domain": u_domain,
        },
        {
            "vertices": [0, 1],
            "curve": _line_curve(lower, upper, v_domain),
            "domain": v_domain,
        },
        {
            "vertices": [1, 1],
            "curve": _closed_iso_curve(surface, v_upper),
            "domain": u_domain,
        },
    ]
    uv_corners = [
        [0.0, v_lower],
        [U_PERIOD, v_lower],
        [U_PERIOD, v_upper],
        [0.0, v_upper],
    ]
    trims = []
    for index, (edge, reversed_trim) in enumerate(((0, False), (1, False), (2, True), (1, True))):
        domain = edges[edge]["domain"]
        trims.append(
            {
                "edge": edge,
                "reversed": reversed_trim,
                "curve": _line_curve(uv_corners[index], uv_corners[(index + 1) % 4], domain),
                "domain": domain,
            }
        )
    return {
        "schema": SCHEMA,
        "version": 1,
        "units": "mm",
        "tolerance": TOLERANCE,
        "solid": False,
        "vertices": [lower, upper],
        "edges": edges,
        "faces": [
            {
                "surface": surface,
                "domain": [u_domain, v_domain],
                "reversed": True,
                "loops": [{"role": "outer", "trims": trims}],
            }
        ],
    }
