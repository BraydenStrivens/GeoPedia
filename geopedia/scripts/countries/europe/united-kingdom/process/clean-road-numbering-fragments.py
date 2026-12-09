"""Clean the 5 km Great Britain road numbering zone dataset.

Reuses inspect/road-numbering-fragments.py for geographic classification
and exact road support. Preserves main components and geographic islands.

Inputs: the same inputs as the inspection script.
Outputs (intermediate/countries/united-kingdom/roads):
    cleaned-road-numbering-zones.geojson
    cleaned-road-numbering-zones.png
    road-numbering-cleanup-report.txt

Usage:
    python scripts/countries/europe/united-kingdom/process/clean-road-numbering-fragments.py
"""
import importlib.util
import json
import time
from collections import Counter, defaultdict
from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.patches import Patch, PathPatch
from matplotlib.path import Path as PlotPath
import shapely
from shapely.geometry import mapping, shape
from shapely.geometry.polygon import orient
from shapely.ops import transform
from shapely.strtree import STRtree

INSPECT_PATH = Path(__file__).resolve().parents[1] / "inspect/road-numbering-fragments.py"
spec = importlib.util.spec_from_file_location("road_inspection", INSPECT_PATH)
inspection = importlib.util.module_from_spec(spec)
spec.loader.exec_module(inspection)

OUTPUT_PATH = inspection.ROADS_DIR / "cleaned-road-numbering-zones.geojson"
PREVIEW_PATH = inspection.ROADS_DIR / "cleaned-road-numbering-zones.png"
REPORT_PATH = inspection.ROADS_DIR / "road-numbering-cleanup-report.txt"
AREA_TOLERANCE_M2 = 10.0
COLORS = dict(zip(inspection.ZONES, ["#e41a1c", "#377eb8", "#4daf4a", "#984ea3", "#ff7f00", "#a65628", "#f781bf", "#00bfc4", "#808000"]))


def component_neighbors(components):
    """Measure contact with individual components of other zones."""
    polygons = [c["geometry"] for c in components]
    tree = STRtree(polygons)
    boundaries = [p.boundary for p in polygons]
    buffers = {}
    result = {}
    for i, c in enumerate(components):
        if c["category"] not in {"inland", "coastal"}:
            continue
        neighbors = {}
        for j in tree.query(polygons[i].buffer(inspection.BOUNDARY_TOLERANCE)):
            j = int(j)
            if components[j]["zone"] == c["zone"]:
                continue
            if j not in buffers:
                buffers[j] = boundaries[j].buffer(inspection.BOUNDARY_TOLERANCE)
            length = boundaries[i].intersection(buffers[j]).length
            if length >= inspection.MIN_SHARED_BOUNDARY:
                neighbors[j] = length
        result[i] = neighbors
    return result


def choose_transfers(components, neighbors):
    """Select candidates and rank destinations by zone support/contact."""
    choices, reasons = {}, {}
    for i, adjacent in neighbors.items():
        c = components[i]
        zone = c["zone"]
        support = c["non_principal_lengths"]
        zone_contact = defaultdict(float)
        for j, length in adjacent.items():
            zone_contact[components[j]["zone"]] += length
        preferred = None
        if c["category"] == "inland":
            reason = "inland"
        elif not sum(support.values()):
            reason = "no non-principal roads"
        else:
            stronger = [z for z in zone_contact if support[z] > support[zone]]
            refs = [r for r, length in c["road_refs"].get(zone, {}).items()
                    if r not in inspection.PRINCIPAL_REFS and length > 0]
            if stronger:
                preferred = max(stronger, key=lambda z: (support[z], zone_contact[z], z))
                reason = "stronger neighboring road support"
            elif len(refs) == 1:
                reason = "single own-zone non-principal reference"
            else:
                continue
        reasons[i] = reason
        choices[i] = sorted(adjacent, key=lambda j: (
            components[j]["zone"] == preferred,
            zone_contact[components[j]["zone"]], adjacent[j], -j), reverse=True)
    return choices, reasons


def resolve_transfers(choices):
    """Break cycles by redirecting a member or preserving one anchor."""
    edges = {i: targets[0] for i, targets in choices.items() if targets}
    notes = {}
    while True:
        cycle = None
        for start in sorted(edges):
            path, seen = [], {}
            node = start
            while node in edges:
                if node in seen:
                    cycle = path[seen[node]:]
                    break
                seen[node] = len(path)
                path.append(node)
                node = edges[node]
            if cycle:
                break
        if not cycle:
            break
        # Only redirect to a path that already terminates outside the cycle.
        redirected = False
        for i in sorted(cycle):
            for j in choices[i]:
                node, visited = j, set(cycle)
                while node in edges and node not in visited:
                    visited.add(node)
                    node = edges[node]
                if node not in visited:
                    edges[i] = j
                    notes[i] = "cycle redirected"
                    redirected = True
                    break
            if redirected:
                break
        if not redirected:
            anchor = min(cycle)
            del edges[anchor]
            notes[anchor] = "cycle anchor preserved"
    destinations = {}
    for i in choices:
        node = i
        while node in edges:
            node = edges[node]
        destinations[i] = node
    return destinations, notes


def validate(geometries, reference, label, write):
    """Check coverage and topology against a reference footprint."""
    if set(geometries) != set(inspection.ZONES):
        raise ValueError("Expected nine zones")
    for zone, geom in geometries.items():
        if geom.is_empty or not geom.is_valid or geom.geom_type not in {"Polygon", "MultiPolygon"}:
            raise ValueError(f"Invalid zone {zone}: {label}")
    combined = shapely.union_all(list(geometries.values()))
    missing = reference.difference(combined).area
    outside = combined.difference(reference).area
    overlap = max(0, sum(g.area for g in geometries.values()) - combined.area)
    write(f"\n{label}")
    for name, area in [("Missing", missing), ("Outside", outside), ("Overlap", overlap)]:
        write(f"{name}: {area / 1e6:.10f} km²")
        if area > AREA_TOLERANCE_M2:
            raise ValueError(f"{label}: {name} exceeds {AREA_TOLERANCE_M2} m²")


def preview(geometries):
    fig, ax = plt.subplots(figsize=(9, 15))
    for zone, geom in geometries.items():
        for polygon in inspection.iter_polygons(geom):
            polygon = orient(polygon, sign=1.0)
            vertices, codes = [], []
            for ring in [polygon.exterior, *polygon.interiors]:
                coords = list(ring.coords)
                vertices.extend(coords)
                codes.extend([PlotPath.MOVETO] + [PlotPath.LINETO] * (len(coords)-2) + [PlotPath.CLOSEPOLY])
            ax.add_patch(PathPatch(PlotPath(vertices, codes), facecolor=COLORS[zone], edgecolor="white", linewidth=0.15))
        main = max(inspection.iter_polygons(geom), key=lambda p: p.area)
        point = main.representative_point()
        ax.text(point.x, point.y, zone, ha="center", va="center", fontsize=16, weight="bold")
    ax.autoscale_view()
    ax.set_aspect("equal")
    ax.axis("off")
    ax.set_title("Great Britain - Cleaned Modern Road Numbering Zones\nGaussian smoothing: 5 km")
    ax.legend(handles=[Patch(facecolor=COLORS[z], label=f"Zone {z}") for z in inspection.ZONES], loc="upper left")
    fig.savefig(PREVIEW_PATH, dpi=180, bbox_inches="tight")
    plt.close(fig)


def main():
    start = time.perf_counter()
    boundary = inspection.load_boundary()
    original = inspection.load_zones()
    components = inspection.build_components(original, boundary)
    stats = inspection.inspect_roads(components, boundary)
    neighbors = component_neighbors(components)
    choices, reasons = choose_transfers(components, neighbors)
    destinations, notes = resolve_transfers(choices)
    groups = defaultdict(list)
    after = []
    transferred = []
    for i, c in enumerate(components):
        target = components[destinations.get(i, i)]["zone"]
        groups[target].append(c["geometry"])
        after.append({**c, "zone": target})
        if target != c["zone"]:
            transferred.append(i)
    cleaned = {z: shapely.union_all(groups[z]) for z in inspection.ZONES}
    with REPORT_PATH.open("w", encoding="utf-8") as report:
        def write(line=""):
            report.write(line + "\n")
            print(line)
        write("GREAT BRITAIN ROAD NUMBERING CLEANUP")
        write(f"Source: {inspection.ZONES_PATH.relative_to(inspection.ROOT)}")
        write("\nBEFORE CLEANUP")
        inspection.write_agreement_report(write, components, stats)
        write("\nTRANSFERS")
        for i in sorted(choices):
            c = components[i]
            target = after[i]["zone"]
            status = f"{c['zone']} -> {target}" if target != c["zone"] else "preserved"
            write(f"{c['id']}: {status}; {c['area_km2']:.4f} km²; {reasons[i]}; {notes.get(i, 'no neighbor' if not choices[i] else '')}")
        write(f"Transferred components: {len(transferred)}")
        write(f"Reassigned area: {sum(components[i]['area_km2'] for i in transferred):,.6f} km²")
        write("\nAFTER CLEANUP (exact original component road intersections, relabeled)")
        inspection.write_agreement_report(write, after, stats)
        write("\nCOMPONENT COUNTS")
        for z in inspection.ZONES:
            write(f"Zone {z}: {sum(c['zone']==z for c in components)} -> {sum(1 for _ in inspection.iter_polygons(cleaned[z]))}")
        for i, c in enumerate(components):
            if c['category'] in {'main', 'island'} and after[i]['zone'] != c['zone']:
                raise ValueError(f"Protected component reassigned: {c['id']}")
        validate(cleaned, shapely.union_all(list(original.values())), "Original footprint validation", write)
        validate(cleaned, boundary, "Great Britain boundary validation", write)
        # Preserve the source feature schema, IDs and other metadata.
        collection = json.loads(inspection.ZONES_PATH.read_text(encoding="utf-8"))
        for feature in collection['features']:
            zone = feature['properties']['zone']
            feature['geometry'] = mapping(transform(inspection.INVERSE_TRANSFORMER.transform, cleaned[zone]))
        # Check the serialized coordinate representation before publishing.
        serialized = json.dumps(collection, ensure_ascii=False, separators=(',', ':'), allow_nan=False)
        roundtrip = {f['properties']['zone']: inspection.project_geometry(shape(f['geometry'])) for f in json.loads(serialized)['features']}
        validate(roundtrip, boundary, "Export round-trip validation", write)
        OUTPUT_PATH.write_text(serialized, encoding='utf-8')
        preview(cleaned)
        write(f"\nGeoJSON size: {OUTPUT_PATH.stat().st_size / 1e6:.2f} MB")
        write(f"Elapsed time: {time.perf_counter()-start:.2f} seconds")
        for path in (OUTPUT_PATH, PREVIEW_PATH, REPORT_PATH):
            write(str(path.relative_to(inspection.ROOT)))


if __name__ == '__main__':
    main()
