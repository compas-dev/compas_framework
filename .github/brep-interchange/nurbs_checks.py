"""Check the restricted NURBS fixture against analytic and native evaluations."""

from collections import Counter
from math import dist
from math import isclose

from nurbs_fixture import SCHEMA
from nurbs_fixture import TOLERANCE
from nurbs_fixture import curve_point
from nurbs_fixture import fixture_data
from nurbs_fixture import surface_point

TRIM_SAMPLES = tuple(i / 8 for i in range(9))


def _check(condition, message):
    if not condition:
        raise ValueError(message)


def _near(actual, expected, message):
    deviation = dist(actual, expected)
    _check(deviation <= TOLERANCE, f"{message} Deviation {deviation:.3g}.")
    return deviation


def _parameter(domain, fraction):
    return domain[0] + (domain[1] - domain[0]) * fraction


def _axis_samples(knots, fractions):
    unique = sorted(set(knots))
    samples = list(unique[1:-1])
    for index in range(len(unique) - 1):
        span = unique[index : index + 2]
        samples.extend(_parameter(span, fraction) for fraction in fractions)
    return sorted(samples)


def _check_curve(curve, reference):
    _check(curve["degree"] == reference["degree"], "Unexpected NURBS curve degree.")
    _check(
        len(curve["points"]) == len(curve["weights"]) == len(reference["points"]),
        "Unexpected curve control point or weight count.",
    )
    _check(all(weight > 0 for weight in curve["weights"]), "Nonpositive curve weight.")
    _near(curve["knots"], reference["knots"], "Curve knots changed.")


def _directed_vertices(edges, trim):
    if trim["edge"] is None:
        return trim["vertex"], trim["vertex"]
    start, end = edges[trim["edge"]]["vertices"]
    return (end, start) if trim["reversed"] else (start, end)


def check_nurbs(data, adapter=None, shape=None, *, reference=None):
    """Validate the fixture payload and optionally sample its native geometry."""
    if reference is None:
        reference = fixture_data()
    _check(
        (
            data["schema"],
            data["version"],
            data["units"],
            data["tolerance"],
            data["solid"],
        )
        == (SCHEMA, 1, "mm", TOLERANCE, False),
        "Unexpected NURBS schema, units, tolerance or solid flag.",
    )
    vertices, edges, faces = (data[key] for key in ("vertices", "edges", "faces"))
    _check(
        len(vertices) == len(reference["vertices"]) and len(edges) == len(reference["edges"]) and len(faces) == 1,
        "NURBS vertex, edge or face count changed.",
    )
    reference_face = reference["faces"][0]
    reference_trims = reference_face["loops"][0]["trims"]
    reference_uses = Counter(trim["edge"] for trim in reference_trims if trim["edge"] is not None)
    seam_pairs = sum(count == 2 for count in reference_uses.values())
    singular_trims = len(reference_trims) - sum(reference_uses.values())
    face = faces[0]
    _check(face["reversed"] is True, "Expected reversed face orientation.")
    (loop,) = face["loops"]
    trims = loop["trims"]
    _check(
        loop["role"] == "outer" and len(trims) == len(reference_trims),
        "Outer loop trim count changed.",
    )
    regular_trims = [trim for trim in trims if trim["edge"] is not None]
    edge_uses = Counter(trim["edge"] for trim in regular_trims)
    _check(
        sorted(edge_uses) == list(range(len(edges))) and sorted(edge_uses.values()) == sorted(reference_uses.values()),
        "Edge use counts changed.",
    )
    _check(
        len({(trim["edge"], trim["reversed"]) for trim in regular_trims}) == len(regular_trims),
        "Two seam trims must traverse their shared edge in opposite directions.",
    )
    _check(
        len(trims) - len(regular_trims) == singular_trims,
        "Singular trim count changed.",
    )
    u_bounds, v_bounds = face["domain"]
    _near(u_bounds, reference_face["domain"][0], "Trimmed U bounds changed.")
    _near(v_bounds, reference_face["domain"][1], "Trimmed V bounds changed.")

    surface = face["surface"]
    reference_surface = reference_face["surface"]
    _check(surface["degrees"] == reference_surface["degrees"], "Support degrees changed.")
    periodic = surface.get("periodic", [False, False])
    _check(
        periodic == reference_surface.get("periodic", [False, False]),
        "Native support periodicity changed.",
    )
    knots_u, knots_v = surface["knots"]
    _near(knots_u, reference_surface["knots"][0], "Support U knots changed.")
    _near(knots_v, reference_surface["knots"][1], "Support V knots changed.")
    _check(
        [len(row) for row in surface["points"]] == [len(row) for row in reference_surface["points"]],
        "Expected points[v][u].",
    )
    _check(
        [len(row) for row in surface["weights"]] == [len(row) for row in reference_surface["weights"]],
        "Expected weights[v][u].",
    )
    weight_scale = surface["weights"][0][0]
    _check(weight_scale > 0, "Nonpositive surface weight.")
    for row, ref_row, weights, ref_weights in zip(
        surface["points"],
        reference_surface["points"],
        surface["weights"],
        reference_surface["weights"],
    ):
        for point, ref_point in zip(row, ref_row):
            _near(point, ref_point, "Support control point changed.")
        _near(
            [weight / weight_scale for weight in weights],
            [weight / reference_surface["weights"][0][0] for weight in ref_weights],
            "Support weights changed.",
        )

    degree_u, degree_v = surface["degrees"]
    u_knots = knots_u[degree_u:-degree_u]
    v_knots = knots_v[degree_v:-degree_v]
    u_samples = _axis_samples(u_knots, (0.17, 0.5, 0.86))
    v_samples = _axis_samples(v_knots, (0.19, 0.48, 0.82))
    if periodic[0]:
        seam = u_knots[-1]
        if seam_pairs:
            _near(u_bounds, [u_knots[0], seam], "Shared seam must span one U period.")
            u_samples.extend([u_knots[0], seam])
        else:
            _check(u_bounds[0] < seam < u_bounds[1], "The trim must straddle the U seam.")
            u_samples.extend(
                [
                    u_bounds[0],
                    (u_bounds[0] + seam) / 2,
                    seam,
                    (seam + u_bounds[1]) / 2,
                    u_bounds[1],
                ]
            )
    surface_error = 0.0
    for u in u_samples:
        for v in v_samples:
            expected = surface_point(reference_surface, u, v)
            _near(
                surface_point(surface, u, v),
                expected,
                "Serialized surface sample changed.",
            )
            if adapter is not None:
                error = _near(
                    adapter.sample_surface(shape, u, v),
                    expected,
                    "Native surface sample changed.",
                )
                surface_error = max(surface_error, error)

    sequence = []
    trim_error = 0.0
    seam_crossings = 0
    edge_correspondence = {}
    reference_starts = [curve_point(trim["curve"], trim["domain"][0]) for trim in reference_trims]
    for trim_index, trim in enumerate(trims):
        start, end = _directed_vertices(edges, trim)
        _check(
            0 <= start < len(vertices) and 0 <= end < len(vertices),
            "Edge vertex index out of range.",
        )
        # In UV, both sides of the seam have distinct start points even
        # when they meet the same topological vertex in 3D.
        uv_start = curve_point(trim["curve"], trim["domain"][0])
        ref_index = min(
            range(len(reference_trims)),
            key=lambda index: dist(reference_starts[index], uv_start),
        )
        ref_trim = reference_trims[ref_index]
        ref_edge_id = ref_trim["edge"]
        edge_id = trim["edge"]
        _check(
            (edge_id is None) == (ref_edge_id is None),
            "Trim singularity changed.",
        )
        edge = None
        if edge_id is not None:
            _check(
                edge_correspondence.setdefault(edge_id, ref_edge_id) == ref_edge_id,
                "Trims were assigned to the wrong shared edge.",
            )
            edge = edges[edge_id]
            ref_edge = reference["edges"][ref_edge_id]
            _near(edge["domain"], ref_edge["domain"], "3D edge domain changed.")
            _check_curve(edge["curve"], ref_edge["curve"])
        else:
            _check("reversed" not in trim, "Singular trim must reference its pole alone.")
        ref_start, ref_end = _directed_vertices(reference["edges"], ref_trim)
        _near(
            vertices[start],
            reference["vertices"][ref_start],
            "Trim start vertex changed.",
        )
        _near(
            vertices[end],
            reference["vertices"][ref_end],
            "Trim end vertex changed.",
        )
        sequence.append((start, end, ref_index))
        _near(trim["domain"], ref_trim["domain"], "UV trim domain changed.")
        _check_curve(trim["curve"], ref_trim["curve"])
        if periodic[0]:
            ends_u = [curve_point(trim["curve"], parameter)[0] for parameter in trim["domain"]]
            seam_crossings += min(ends_u) < seam < max(ends_u)
        for fraction in TRIM_SAMPLES:
            uv = curve_point(ref_trim["curve"], _parameter(ref_trim["domain"], fraction))
            xyz = surface_point(reference_surface, *uv)
            _near(
                curve_point(trim["curve"], _parameter(trim["domain"], fraction)),
                uv,
                "Serialized UV trim sample changed.",
            )
            if edge is None:
                _near(vertices[start], xyz, "Singular UV trim must collapse to its pole.")
            else:
                edge_fraction = 1.0 - fraction if trim["reversed"] else fraction
                edge_point = curve_point(edge["curve"], _parameter(edge["domain"], edge_fraction))
                _near(edge_point, xyz, "Serialized edge disagrees with its UV trim.")
            if adapter is not None:
                native_uv, native_xyz = adapter.sample_trim(shape, 0, trim_index, fraction)
                _near(native_uv, uv, "Native UV trim sample changed.")
                trim_error = max(
                    trim_error,
                    _near(native_xyz, xyz, "Native 3D boundary sample changed."),
                )
                native_surface = adapter.sample_surface(shape, *native_uv)
                trim_error = max(
                    trim_error,
                    _near(
                        native_xyz,
                        native_surface,
                        "Native 3D boundary disagrees with its UV trim.",
                    ),
                )
    _check(
        len(set(edge_correspondence.values())) == len(edges)
        and all(first[1] == second[0] and (first[2] + 1) % len(reference_trims) == second[2] for first, second in zip(sequence, sequence[1:] + sequence[:1])),
        "Expected the original edge identities and cyclic trim order.",
    )
    result = {"max_surface_error_mm": surface_error, "max_trim_error_mm": trim_error}
    if periodic[0]:
        _check(
            seam_crossings == (0 if seam_pairs else 2),
            "The trims must retain their relationship to the reference U seam.",
        )
        if adapter is not None:
            native_domain = adapter.native_u_domain(shape)
            _near(
                [native_domain[1] - native_domain[0]],
                [u_knots[-1] - u_knots[0]],
                "Native support period changed.",
            )
            result.update(
                canonical_seam_u=seam,
                crossing_trims=seam_crossings,
                native_u_domain=native_domain,
            )
            if seam_pairs:
                native_seams = adapter.native_seam_edges(shape)
                _check(native_seams == seam_pairs, "Native paired seam edge count changed.")
                result["native_seam_edges"] = native_seams
    if singular_trims and adapter is not None:
        native_singular = adapter.native_singular_trims(shape)
        _check(native_singular == singular_trims, "Native singular trim count changed.")
        result["native_singular_trims"] = native_singular
    return result


def area_difference(source, target):
    """Check independent native integrations of the same trimmed patch."""
    _check(
        isclose(source, target, rel_tol=1e-7, abs_tol=1e-7),
        "Native NURBS areas differ.",
    )
    return abs(source - target)
