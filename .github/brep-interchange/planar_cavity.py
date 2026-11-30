"""Dimensions and test points for the enclosed box cavity fixture."""

OUTER_MIN = (0.0, 0.0, 0.0)
OUTER_MAX = (8.0, 7.0, 6.0)
INNER_MIN = (2.0, 1.0, 2.0)
INNER_MAX = (5.0, 4.0, 4.0)

SHELL_VOLUMES = {"outer": 336.0, "inner": -18.0}
AREA = 334.0
VOLUME = 318.0

POINTS = {
    "material": [(1.0, 1.0, 1.0), (6.0, 3.0, 3.0), (3.0, 5.0, 3.0)],
    "cavity": [(3.5, 2.5, 3.0), (2.5, 1.5, 2.5)],
    "exterior": [(-1.0, 2.0, 2.0), (9.0, 8.0, 7.0)],
}
