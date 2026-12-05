"""
Inspect the Netherlands' telephone area code KML dataset.

Reports:
    - Document metadata
    - Placemark names and descriptions
    - Extended data properties
    - Geometry types
    - Coordinate counts
    - Geometry validity
    - Geographic bounds
    - Duplicate placemark names

Input:
    data/raw/countries/netherlands/netnummers.kml

Usage:
    python scripts/countries/europe/netherlands/inspect/area-codes.py
"""

from collections import Counter, defaultdict
from pathlib import Path
import xml.etree.ElementTree as ET
import re

from shapely.geometry import Polygon
from shapely.validation import explain_validity


ROOT = Path(__file__).resolve().parents[5]

INPUT_PATH = (
    ROOT / "data/raw/countries/netherlands/netnummers.kml"
)


def local_name(tag):
    """Remove the XML namespace from a tag."""

    return tag.rsplit("}", 1)[-1]


def children(element, name):
    """Find direct children by local tag name."""

    return [
        child
        for child in element
        if local_name(child.tag) == name
    ]


def descendants(element, name):
    """Find descendants by local tag name."""

    return [
        child
        for child in element.iter()
        if local_name(child.tag) == name
    ]


def child_text(element, name):
    """Return the text of a direct child."""

    matches = children(element, name)

    if not matches:
        return ""

    return (matches[0].text or "").strip()


def parse_coordinates(text):
    """Parse KML coordinates into longitude/latitude pairs."""

    coordinates = []

    for token in (text or "").split():
        values = token.split(",")

        if len(values) < 2:
            raise ValueError(
                f"Invalid coordinate: {token}"
            )

        coordinates.append((
            float(values[0]),
            float(values[1]),
        ))

    return coordinates


def parse_ring(boundary):
    """Extract coordinates from a polygon boundary."""

    coordinate_elements = descendants(
        boundary,
        "coordinates",
    )

    if not coordinate_elements:
        return []

    return parse_coordinates(
        coordinate_elements[0].text
    )


def parse_polygon(element):
    """Convert a KML Polygon element into a Shapely polygon."""

    outer_boundaries = children(
        element,
        "outerBoundaryIs",
    )

    if len(outer_boundaries) != 1:
        raise ValueError(
            "Expected exactly one outer boundary"
        )

    exterior = parse_ring(
        outer_boundaries[0]
    )

    interiors = [
        parse_ring(boundary)
        for boundary in children(
            element,
            "innerBoundaryIs",
        )
    ]

    return Polygon(
        exterior,
        interiors,
    )


def get_extended_data(placemark):
    """Extract KML Data and SimpleData properties."""

    properties = {}

    for element in descendants(
        placemark,
        "Data",
    ):
        name = element.get("name")

        if name:
            properties[name] = child_text(
                element,
                "value",
            )

    for element in descendants(
        placemark,
        "SimpleData",
    ):
        name = element.get("name")

        if name:
            properties[name] = (
                element.text or ""
            ).strip()

    return properties


def main():
    print("NETHERLANDS AREA CODE KML INSPECTION")
    print("=" * 65)

    tree = ET.parse(INPUT_PATH)

    root = tree.getroot()

    placemarks = descendants(
        root,
        "Placemark",
    )

    print(f"File: {INPUT_PATH.name}")

    print(
        f"Size: "
        f"{INPUT_PATH.stat().st_size / 1_000_000:.2f} MB"
    )

    print(f"Root tag: {root.tag}")
    print(f"Placemarks: {len(placemarks):,}")

    print("\nDOCUMENT METADATA")
    print("-" * 65)

    for document in descendants(
        root,
        "Document",
    ):
        print(
            f"  Name: "
            f"{child_text(document, 'name')!r}"
        )

        print(
            f"  Description: "
            f"{child_text(document, 'description')[:1000]!r}"
        )

    print("\nFOLDERS")
    print("-" * 65)

    for folder in descendants(
        root,
        "Folder",
    ):
        print(
            f"  {child_text(folder, 'name')!r}: "
            f"{len(descendants(folder, 'Placemark'))} placemarks"
        )

    geometry_types = Counter()

    names = Counter()

    property_counts = Counter()

    property_values = defaultdict(Counter)

    polygon_count = 0

    coordinate_count = 0

    invalid_polygons = []

    empty_polygons = []

    parsing_errors = []

    bounds = []

    detected_codes = set()

    placemarks_without_polygons = []

    print("\nPLACEMARKS")
    print("-" * 65)

    for index, placemark in enumerate(
        placemarks,
        start=1,
    ):
        name = child_text(
            placemark,
            "name",
        )

        description = child_text(
            placemark,
            "description",
        )

        properties = get_extended_data(
            placemark
        )

        names[name] += 1

        for key, value in properties.items():
            property_counts[key] += 1
            property_values[key][value] += 1

        polygons = descendants(
            placemark,
            "Polygon",
        )

        for element in placemark.iter():
            tag = local_name(element.tag)

            if tag in {
                "Point",
                "LineString",
                "Polygon",
                "MultiGeometry",
                "Model",
                "Track",
                "MultiTrack",
            }:
                geometry_types[tag] += 1

        if not polygons:
            placemarks_without_polygons.append(name)

        print(
            f"  {index:3} | "
            f"{name!r} | "
            f"polygons={len(polygons)} | "
            f"properties={properties}"
        )

        if index <= 3 and description:
            print(
                f"        Description: "
                f"{description[:1000]!r}"
            )

        searchable_values = [
            name,
            *properties.values(),
        ]

        for value in searchable_values:
            detected_codes.update(
                re.findall(
                    r"(?<!\d)0[1-9]\d{1,2}(?!\d)",
                    value,
                )
            )

        for polygon_element in polygons:
            polygon_count += 1

            try:
                polygon = parse_polygon(
                    polygon_element
                )
            except Exception as error:
                parsing_errors.append((
                    name,
                    str(error),
                ))

                continue

            if polygon.is_empty:
                empty_polygons.append(name)
                continue

            coordinate_count += len(
                polygon.exterior.coords
            )

            coordinate_count += sum(
                len(ring.coords)
                for ring in polygon.interiors
            )

            bounds.append(
                polygon.bounds
            )

            if not polygon.is_valid:
                invalid_polygons.append((
                    name,
                    explain_validity(polygon),
                ))

    print("\nGEOMETRY SUMMARY")
    print("-" * 65)

    print(
        f"  Geometry types: "
        f"{dict(geometry_types)}"
    )

    print(f"  Polygons: {polygon_count:,}")

    print(f"  Coordinates: {coordinate_count:,}")

    print(
        f"  Invalid polygons: "
        f"{len(invalid_polygons)}"
    )

    print(
        f"  Empty polygons: "
        f"{len(empty_polygons)}"
    )

    print(
        f"  Parsing errors: "
        f"{len(parsing_errors)}"
    )

    print(
        f"  Placemarks without polygons: "
        f"{len(placemarks_without_polygons)}"
    )

    if bounds:
        print(
            "  Bounds: "
            f"({min(b[0] for b in bounds):.5f}, "
            f"{min(b[1] for b in bounds):.5f}, "
            f"{max(b[2] for b in bounds):.5f}, "
            f"{max(b[3] for b in bounds):.5f})"
        )

    print("\nEXTENDED DATA PROPERTIES")
    print("-" * 65)

    for key in sorted(property_counts):
        print(
            f"  {key}: "
            f"{len(property_values[key])} distinct, "
            f"{len(placemarks) - property_counts[key]} missing"
        )

        if len(property_values[key]) <= 20:
            for value, count in sorted(
                property_values[key].items()
            ):
                print(
                    f"    {value!r}: {count}"
                )

    print("\nDUPLICATE PLACEMARK NAMES")
    print("-" * 65)

    duplicates = {
        name: count
        for name, count in names.items()
        if count > 1
    }

    print(f"  Duplicate groups: {len(duplicates)}")

    for name, count in sorted(
        duplicates.items()
    ):
        print(f"    {name!r}: {count}")

    print("\nDETECTED AREA CODE CANDIDATES")
    print("-" * 65)

    codes = sorted(detected_codes)

    print(f"  Unique candidates: {len(codes)}")

    print(
        f"  Format 0XX: "
        f"{sum(len(code) == 3 for code in codes)}"
    )

    print(
        f"  Format 0XXX: "
        f"{sum(len(code) == 4 for code in codes)}"
    )

    print(f"  Codes: {', '.join(codes)}")

    print("\nAREA CODE CANDIDATES BY 1-DIGIT PREFIX")
    print("-" * 65)

    prefix_groups = defaultdict(list)

    for code in codes:
        prefix_groups[code[:2]].append(code)

    for prefix, group in sorted(
        prefix_groups.items()
    ):
        print(
            f"  {prefix}: "
            f"{len(group)} codes | "
            f"{', '.join(group)}"
        )

    print("\nGEOMETRY ISSUES")
    print("-" * 65)

    if not (
        invalid_polygons
        or empty_polygons
        or parsing_errors
        or placemarks_without_polygons
    ):
        print("  None")

    for name, reason in invalid_polygons:
        print(f"  Invalid: {name!r} | {reason}")

    for name in empty_polygons:
        print(f"  Empty: {name!r}")

    for name, reason in parsing_errors:
        print(f"  Parsing error: {name!r} | {reason}")

    for name in placemarks_without_polygons:
        print(f"  No polygon: {name!r}")

    print("\nInspection complete.")


if __name__ == "__main__":
    main()