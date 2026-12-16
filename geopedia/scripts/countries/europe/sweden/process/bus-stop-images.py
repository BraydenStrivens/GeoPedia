"""
Process Sweden bus stop sign images and link them to the counties.

Each county (län) has its own bus stop sign design, and some have several.
Raw images are named after their county, optionally with a number:

    Skåne_1.png, Skåne_2.png, Dalarnas.png, Västra Götalands.png

County names may be written with or without "län" and with or without
Swedish characters ("Skane_1.png" matches Skåne län). A file without a
number counts as number 1.

Steps:
    1. Match every raw image to a county and give it a stable ASCII id
       (skane_1, vastra-gotalands_1). Every county needs at least one image.
    2. Convert the images to WebP at their original size (they are small
       crops, so they are not upscaled). Old WebP files that no longer have
       a raw image are removed.
    3. Write each county's image ids to the "bus_stop_ids" property in
       counties.geojson, which the multi-image quiz uses as its answers.
       Geometry and other properties are left unchanged. Re-run this script
       after process/admin.py, which rewrites counties.geojson without it.

To add a new design later, save it in the raw folder with the next number for
its county and re-run this script and generate/bus-stop-quiz-data.py.

Inputs:
    data/raw/countries/sweden/bus-stops/*.{png,jpg,jpeg,webp}
    public/data/countries/sweden/geojson/counties.geojson

Outputs:
    public/data/countries/sweden/bus-stops/<id>.webp
    public/data/countries/sweden/geojson/counties.geojson (bus_stop_ids)

Usage:
    python scripts/countries/europe/sweden/process/bus-stop-images.py
"""

import json
import re
import sys
import unicodedata
from collections import defaultdict
from pathlib import Path

from PIL import Image, ImageOps


ROOT = Path(__file__).resolve().parents[5]

RAW_DIR = ROOT / "data/raw/countries/sweden/bus-stops"
OUTPUT_DIR = ROOT / "public/data/countries/sweden/bus-stops"
COUNTIES_PATH = ROOT / "public/data/countries/sweden/geojson/counties.geojson"

COUNTY_COUNT = 21

ANSWER_PROPERTY = "bus_stop_ids"

SUPPORTED_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp"}

WEBP_QUALITY = 90

FILENAME_PATTERN = re.compile(r"^(?P<county>.+?)(?:_(?P<number>[0-9]+))?$")


def print_heading(title):
    print()
    print("=" * 70)
    print(title)
    print("=" * 70)


def fold(text):
    """Lowercase ASCII form: "Västra Götalands län" -> "vastra gotalands"."""
    text = unicodedata.normalize("NFKD", text)
    text = "".join(character for character in text if not unicodedata.combining(character))
    text = text.casefold().strip()

    return re.sub(r"\s+län$|\s+lan$", "", text)


def county_slug(name):
    return re.sub(r"[^a-z0-9]+", "-", fold(name)).strip("-")


def load_counties():
    data = json.loads(COUNTIES_PATH.read_text(encoding="utf-8"))

    names = [feature["properties"]["name"] for feature in data["features"]]

    if len(names) != COUNTY_COUNT:
        raise ValueError(f"Expected {COUNTY_COUNT} counties, found {len(names)}.")

    print(f"Counties: {len(names)}")

    return data, names


def match_images(names):
    print_heading("MATCHING IMAGES")

    by_key = {fold(name): name for name in names}

    if len(by_key) != len(names):
        raise ValueError("County names are not unique after folding.")

    files = sorted(
        path
        for path in RAW_DIR.iterdir()
        if path.is_file() and path.suffix.lower() in SUPPORTED_EXTENSIONS
    )

    ignored = sorted(
        path.name
        for path in RAW_DIR.iterdir()
        if path.is_file() and path.suffix.lower() not in SUPPORTED_EXTENSIONS
    )

    if ignored:
        print(f"Ignored (unsupported type): {', '.join(ignored)}")

    images = defaultdict(dict)

    for path in files:
        match = FILENAME_PATTERN.match(unicodedata.normalize("NFC", path.stem))
        county = by_key.get(fold(match["county"]))

        if county is None:
            raise ValueError(f"{path.name}: No county matches '{match['county']}'.")

        number = int(match["number"] or 1)

        if number in images[county]:
            raise ValueError(
                f"{path.name}: {county} already has image {number} "
                f"({images[county][number].name})."
            )

        images[county][number] = path

    missing = [name for name in names if not images[name]]

    for name in names:
        numbers = sorted(images[name])
        print(f"{name:<24} {len(numbers)} image(s)")

    if missing:
        raise ValueError(f"Counties without an image: {', '.join(missing)}")

    return images


def assign_ids(names, images):
    """Number each county's images 1..n in file-number order."""
    records = []

    for name in names:
        for index, number in enumerate(sorted(images[name]), start=1):
            records.append({
                "county": name,
                "id": f"{county_slug(name)}_{index}",
                "source": images[name][number],
            })

    ids = [record["id"] for record in records]

    if len(set(ids)) != len(ids):
        raise ValueError("Image ids are not unique.")

    return records


def convert_image(source, output):
    with Image.open(source) as image:
        image = ImageOps.exif_transpose(image)

        if image.mode not in ("RGB", "RGBA"):
            image = image.convert("RGBA")

        # Drop an alpha channel that is fully opaque.
        if image.mode == "RGBA" and image.getchannel("A").getextrema() == (255, 255):
            image = image.convert("RGB")

        image.save(output, format="WEBP", quality=WEBP_QUALITY, method=6)

        return image.size


def convert_images(records):
    print_heading("CONVERTING IMAGES")

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    written = set()

    for record in records:
        output = OUTPUT_DIR / f"{record['id']}.webp"
        width, height = convert_image(record["source"], output)
        written.add(output.name)

        print(f"{record['source'].name:<28} -> {output.name:<26} {width}x{height}")

    stale = sorted(path for path in OUTPUT_DIR.glob("*.webp") if path.name not in written)

    for path in stale:
        path.unlink()
        print(f"Removed stale image: {path.name}")

    return len(stale)


def write_counties(data, records):
    print_heading("UPDATING COUNTIES")

    ids_by_county = defaultdict(list)

    for record in records:
        ids_by_county[record["county"]].append(record["id"])

    for feature in data["features"]:
        name = feature["properties"]["name"]
        ids = ids_by_county[name]

        if not ids:
            raise ValueError(f"{name}: No bus stop ids.")

        feature["properties"][ANSWER_PROPERTY] = ids

        if feature["id"] != name:
            raise ValueError(f"{name}: Feature ID does not match name.")

    COUNTIES_PATH.write_text(
        json.dumps(data, ensure_ascii=False, separators=(",", ":"), allow_nan=False),
        encoding="utf-8",
    )

    size_mb = COUNTIES_PATH.stat().st_size / (1024 * 1024)
    print(f"Wrote {ANSWER_PROPERTY} to {COUNTIES_PATH.relative_to(ROOT)} ({size_mb:.2f} MB)")


def main():
    sys.stdout.reconfigure(encoding="utf-8")

    print_heading("SWEDEN BUS STOP IMAGES")

    data, names = load_counties()
    images = match_images(names)
    records = assign_ids(names, images)
    stale = convert_images(records)
    write_counties(data, records)

    print_heading("PROCESSING SUMMARY")
    print(f"Counties: {len(names)}")
    print(f"Images: {len(records)}")
    print(f"Counties with several designs: {sum(len(images[name]) > 1 for name in names)}")
    print(f"Stale images removed: {stale}")
    print("Images converted to WebP at original size; counties geometry unchanged")


if __name__ == "__main__":
    main()
