"""Wire envelope and test dimensions for disjoint planar solids."""

from planar_cavity import POINTS as CAVITY_POINTS

SCHEMA = "compas.brep.compound-prototype"
SECOND_MIN = (12.0, 2.0, 1.0)
SECOND_MAX = (15.0, 6.0, 6.0)
SECOND_AREA = 94.0
SECOND_VOLUME = 60.0

POINTS = {
    "cavity_solid_material": CAVITY_POINTS["material"],
    "plain_solid_material": [(13.0, 3.0, 2.0), (14.5, 5.5, 5.5)],
    "cavity": CAVITY_POINTS["cavity"],
    "gap": [(10.0, 3.0, 3.0), (11.0, 5.0, 4.0)],
    "exterior": [(-1.0, 2.0, 2.0), (17.0, 3.0, 3.0)],
}


def compound_data(records):
    """Wrap solid records whose vertex, edge and face indices are local."""
    data = {
        "schema": SCHEMA,
        "version": 1,
        "units": "mm",
        "components": list(records),
    }
    solid_records(data)
    return data


def solid_records(data):
    """Read the direct solid records from a planar compound envelope."""
    if (data.get("schema"), data.get("version"), data.get("units")) != (
        SCHEMA,
        1,
        "mm",
    ):
        raise ValueError("Unsupported compound schema, version or units.")
    records = data.get("components")
    if not isinstance(records, list) or len(records) < 2:
        raise ValueError("A compound requires at least two planar solid components.")
    for record in records:
        if (
            not isinstance(record, dict)
            or record.get("schema") != "compas.brep.planar-prototype"
            or record.get("version") != 1
            or record.get("units") != data["units"]
            or record.get("solid") is not True
        ):
            raise ValueError("Each compound component must be a planar solid in the same units.")
    return records
