"""
Download the flags of Spain's autonomous communities and cities.

Uses the Wikimedia Commons API to resolve explicitly defined
SVG filenames and download the corresponding flag images.

Existing valid SVG files are skipped. Requests are throttled
and retried to respect Wikimedia's rate limits.

Outputs:
    public/data/countries/spain/flags/*.svg
    data/raw/countries/spain/flag-sources.json

Usage:
    python scripts/countries/europe/spain/download/flags.py
"""

from datetime import datetime, timezone
from pathlib import Path
import json
import time
import xml.etree.ElementTree as ET

import requests


ROOT = Path(__file__).resolve().parents[5]

OUTPUT_DIR = (
    ROOT / "public/data/countries/spain/flags"
)

SOURCES_PATH = (
    ROOT / "data/raw/countries/spain/flag-sources.json"
)

COMMONS_API_URL = (
    "https://commons.wikimedia.org/w/api.php"
)

REQUEST_DELAY_SECONDS = 5
MAX_ATTEMPTS = 5
REQUEST_TIMEOUT_SECONDS = 60

USER_AGENT = (
    "GeoPedia/1.0 spain-autonomous-community-flag-downloader"
)


# Explicit Wikimedia Commons filenames.
#
# Each entry contains:
#   - Normalized administrative division name.
#   - Local SVG filename.
#   - Wikimedia Commons filename.
FLAG_DEFINITIONS = [
    {
        "name": "Andalucía",
        "filename": "andalucia.svg",
        "commons_filename": "Flag of Andalucía.svg",
    },
    {
        "name": "Aragón",
        "filename": "aragon.svg",
        "commons_filename": "Flag of Aragon.svg",
    },
    {
        "name": "Asturias",
        "filename": "asturias.svg",
        "commons_filename": "Flag of Asturias.svg",
    },
    {
        "name": "Canarias",
        "filename": "canarias.svg",
        "commons_filename": "Flag of the Canary Islands.svg",
    },
    {
        "name": "Cantabria",
        "filename": "cantabria.svg",
        "commons_filename": "Flag of Cantabria.svg",
    },
    {
        "name": "Castilla-La Mancha",
        "filename": "castilla-la-mancha.svg",
        "commons_filename": "Flag of Castile-La Mancha.svg",
    },
    {
        "name": "Castilla y León",
        "filename": "castilla-y-leon.svg",
        "commons_filename": "Flag of Castile and León.svg",
    },
    {
        "name": "Cataluña / Catalunya",
        "filename": "cataluna.svg",
        "commons_filename": "Flag of Catalonia.svg",
    },
    {
        "name": "Ceuta",
        "filename": "ceuta.svg",
        "commons_filename": "Flag of Ceuta.svg",
    },
    {
        "name": "Comunitat Valenciana",
        "filename": "comunitat-valenciana.svg",
        "commons_filename": "Flag of the Valencian Community.svg",
    },
    {
        "name": "Extremadura",
        "filename": "extremadura.svg",
        "commons_filename": "Flag of Extremadura with COA.svg",
    },
    {
        "name": "Galicia",
        "filename": "galicia.svg",
        "commons_filename": "Flag of Galicia.svg",
    },
    {
        "name": "Illes Balears",
        "filename": "illes-balears.svg",
        "commons_filename": "Flag of the Balearic Islands.svg",
    },
    {
        "name": "La Rioja",
        "filename": "la-rioja.svg",
        "commons_filename": "Flag of La Rioja.svg",
    },
    {
        "name": "Madrid",
        "filename": "madrid.svg",
        "commons_filename": "Flag of the Community of Madrid.svg",
    },
    {
        "name": "Melilla",
        "filename": "melilla.svg",
        "commons_filename": "Flag of Melilla.svg",
    },
    {
        "name": "Murcia",
        "filename": "murcia.svg",
        "commons_filename": "Flag of the Region of Murcia.svg",
    },
    {
        "name": "Navarra",
        "filename": "navarra.svg",
        "commons_filename": "Flag of Navarre.svg",
    },
    {
        "name": "País Vasco / Euskadi",
        "filename": "pais-vasco.svg",
        "commons_filename": "Flag of the Basque Country.svg",
    },
]


def create_session():
    """Create a Wikimedia HTTP session."""

    session = requests.Session()

    session.headers.update({
        "User-Agent": USER_AGENT,
    })

    return session


def make_request(session, url, params=None):
    """Perform a throttled HTTP request with retry handling."""

    for attempt in range(1, MAX_ATTEMPTS + 1):
        time.sleep(REQUEST_DELAY_SECONDS)

        try:
            response = session.get(
                url,
                params=params,
                timeout=REQUEST_TIMEOUT_SECONDS,
            )

        except requests.RequestException as error:
            if attempt == MAX_ATTEMPTS:
                raise

            delay = REQUEST_DELAY_SECONDS * attempt

            print(
                f"    Request failed: {error}. "
                f"Retrying in {delay} seconds..."
            )

            time.sleep(delay)
            continue

        if response.status_code == 429:
            if attempt == MAX_ATTEMPTS:
                response.raise_for_status()

            retry_after = response.headers.get("Retry-After")

            try:
                delay = max(
                    REQUEST_DELAY_SECONDS,
                    int(retry_after),
                )
            except (TypeError, ValueError):
                delay = REQUEST_DELAY_SECONDS * (attempt + 1)

            print(
                f"    Rate limited. Retrying in "
                f"{delay} seconds..."
            )

            time.sleep(delay)
            continue

        if response.status_code >= 500:
            if attempt == MAX_ATTEMPTS:
                response.raise_for_status()

            delay = REQUEST_DELAY_SECONDS * attempt

            print(
                f"    HTTP {response.status_code}. "
                f"Retrying in {delay} seconds..."
            )

            time.sleep(delay)
            continue

        response.raise_for_status()

        return response

    raise RuntimeError("Maximum request attempts exceeded")


def is_valid_svg(content):
    """Check whether content contains a valid SVG document."""

    if not content:
        return False

    try:
        root = ET.fromstring(content)
    except ET.ParseError:
        return False

    return root.tag in (
        "svg",
        "{http://www.w3.org/2000/svg}svg",
    )


def is_valid_svg_file(path):
    """Validate an existing local SVG file."""

    if not path.is_file():
        return False

    return is_valid_svg(path.read_bytes())


def resolve_commons_file(session, commons_filename):
    """Resolve a Commons filename to its SVG URL and metadata."""

    response = make_request(
        session,
        COMMONS_API_URL,
        params={
            "action": "query",
            "format": "json",
            "formatversion": "2",
            "titles": f"File:{commons_filename}",
            "redirects": "1",
            "prop": "imageinfo",
            "iiprop": "url|mime|extmetadata",
        },
    )

    data = response.json()

    if "error" in data:
        raise RuntimeError(
            data["error"].get("info", "Wikimedia API error")
        )

    pages = data.get("query", {}).get("pages", [])

    if not pages:
        raise ValueError("No Wikimedia file results")

    page = pages[0]

    if page.get("missing"):
        raise FileNotFoundError(
            f"Wikimedia file not found: {commons_filename}"
        )

    image_info = page.get("imageinfo", [])

    if not image_info:
        raise ValueError(
            f"No image information for {commons_filename}"
        )

    info = image_info[0]

    if info.get("mime") != "image/svg+xml":
        raise ValueError(
            f"Unexpected image type: {info.get('mime')}"
        )

    metadata = info.get("extmetadata", {})

    def get_metadata(key):
        return metadata.get(key, {}).get("value")

    return {
        "commons_title": page["title"],
        "download_url": info["url"],
        "source_url": info.get("descriptionurl"),
        "artist": get_metadata("Artist"),
        "credit": get_metadata("Credit"),
        "license": get_metadata("LicenseShortName"),
        "license_url": get_metadata("LicenseUrl"),
        "usage_terms": get_metadata("UsageTerms"),
        "attribution_required": get_metadata(
            "AttributionRequired"
        ),
    }


def load_sources():
    """Load previously recorded flag source metadata."""

    if not SOURCES_PATH.exists():
        return {}

    with SOURCES_PATH.open("r", encoding="utf-8") as file:
        return json.load(file)


def save_sources(sources):
    """Save flag source and licensing metadata."""

    SOURCES_PATH.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    SOURCES_PATH.write_text(
        json.dumps(
            sources,
            ensure_ascii=False,
            indent=2,
        ) + "\n",
        encoding="utf-8",
    )


def download_flag(session, definition, sources):
    """Download and validate one autonomous division flag."""

    name = definition["name"]
    filename = definition["filename"]
    commons_filename = definition["commons_filename"]

    output_path = OUTPUT_DIR / filename

    if is_valid_svg_file(output_path):
        print(f"  Skipped: {name} ({filename})")

        if filename not in sources:
            print("    Warning: source metadata is missing.")

        return "skipped"

    print(f"  Downloading: {name}")
    print(f"    Source: {commons_filename}")

    source = resolve_commons_file(
        session,
        commons_filename,
    )

    response = make_request(
        session,
        source["download_url"],
    )

    content = response.content

    if not is_valid_svg(content):
        raise ValueError(
            "Downloaded content is not a valid SVG"
        )

    temporary_path = output_path.with_suffix(".svg.tmp")

    temporary_path.write_bytes(content)
    temporary_path.replace(output_path)

    sources[filename] = {
        "name": name,
        "filename": filename,
        **source,
        "downloaded_at": datetime.now(
            timezone.utc
        ).isoformat(),
    }

    save_sources(sources)

    print(
        f"    Saved: {filename} "
        f"({len(content) / 1000:.1f} KB)"
    )

    return "downloaded"


def validate_definitions():
    """Validate flag names and local filenames."""

    names = [
        definition["name"]
        for definition in FLAG_DEFINITIONS
    ]

    filenames = [
        definition["filename"]
        for definition in FLAG_DEFINITIONS
    ]

    if len(FLAG_DEFINITIONS) != 19:
        raise ValueError("Expected 19 flag definitions")

    if len(set(names)) != len(names):
        raise ValueError("Duplicate division names")

    if len(set(filenames)) != len(filenames):
        raise ValueError("Duplicate flag filenames")


def main():
    print("Downloading Spain's autonomous division flags...")

    validate_definitions()

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    sources = load_sources()

    downloaded = 0
    skipped = 0
    failed = []

    with create_session() as session:
        for definition in FLAG_DEFINITIONS:
            try:
                result = download_flag(
                    session,
                    definition,
                    sources,
                )

                if result == "downloaded":
                    downloaded += 1
                else:
                    skipped += 1

            except Exception as error:
                name = definition["name"]

                failed.append(name)

                print(f"  Failed: {name}")
                print(f"    {error}")

    valid_files = [
        definition["filename"]
        for definition in FLAG_DEFINITIONS
        if is_valid_svg_file(
            OUTPUT_DIR / definition["filename"]
        )
    ]

    missing_metadata = [
        filename
        for filename in valid_files
        if filename not in sources
    ]

    print("\nDownload summary")
    print("-" * 60)

    print(f"  Downloaded: {downloaded}")
    print(f"  Skipped: {skipped}")
    print(f"  Failed: {len(failed)}")
    print(f"  Valid SVG files: {len(valid_files)} / 19")

    if failed:
        print("\n  Failed divisions:")

        for name in failed:
            print(f"    {name}")

    if missing_metadata:
        print("\n  Files missing source metadata:")

        for filename in missing_metadata:
            print(f"    {filename}")

    print(f"\n  Output: {OUTPUT_DIR.relative_to(ROOT)}")
    print(f"  Sources: {SOURCES_PATH.relative_to(ROOT)}")

    if len(valid_files) != 19:
        print("\nDownload incomplete.")
        raise SystemExit(1)

    print("\nAll 19 flag files are present and valid.")


if __name__ == "__main__":
    main()