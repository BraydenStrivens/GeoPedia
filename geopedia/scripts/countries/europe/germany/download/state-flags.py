"""
Download the flags of Germany's 16 federal states
from Wikimedia Commons.
"""

import json
import sys
import time
import xml.etree.ElementTree as ET

from pathlib import Path

import requests


ROOT = Path(__file__).resolve().parents[5]

OUTPUT_DIR = (
    ROOT
    / "public/data/countries/germany/flags"
)

METADATA_PATH = (
    ROOT
    / "data/intermediate/countries/germany"
    / "flags/sources.json"
)

API_URL = "https://commons.wikimedia.org/w/api.php"

REQUEST_DELAY = 5.0
MAX_RETRIES = 4
TIMEOUT = 60

HEADERS = {
    "User-Agent": (
        "GeoPedia/1.0 "
        "(Educational geography quiz asset downloader)"
    ),
}

FLAGS = {
    "bw": (
        "Baden-Württemberg",
        "Flag of Baden-Württemberg.svg",
    ),
    "by": (
        "Bayern",
        "Flag of Bavaria (lozengy).svg",
    ),
    "be": (
        "Berlin",
        "Flag of Berlin.svg",
    ),
    "bb": (
        "Brandenburg",
        "Flag of Brandenburg.svg",
    ),
    "hb": (
        "Bremen",
        "Flag of Bremen.svg",
    ),
    "hh": (
        "Hamburg",
        "Flag of Hamburg.svg",
    ),
    "he": (
        "Hessen",
        "Flag of Hesse.svg",
    ),
    "mv": (
        "Mecklenburg-Vorpommern",
        "Flag of Mecklenburg-Western Pomerania.svg",
    ),
    "ni": (
        "Niedersachsen",
        "Flag of Lower Saxony.svg",
    ),
    "nw": (
        "Nordrhein-Westfalen",
        "Flag of North Rhine-Westphalia.svg",
    ),
    "rp": (
        "Rheinland-Pfalz",
        "Flag of Rhineland-Palatinate.svg",
    ),
    "sl": (
        "Saarland",
        "Flag of Saarland.svg",
    ),
    "sn": (
        "Sachsen",
        "Flag of Saxony.svg",
    ),
    "st": (
        "Sachsen-Anhalt",
        "Flag of Saxony-Anhalt.svg",
    ),
    "sh": (
        "Schleswig-Holstein",
        "Flag of Schleswig-Holstein.svg",
    ),
    "th": (
        "Thüringen",
        "Flag of Thuringia.svg",
    ),
}


def request(session, url, **kwargs):
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            response = session.get(
                url,
                timeout=TIMEOUT,
                **kwargs,
            )

            response.raise_for_status()

            return response

        except requests.RequestException as error:
            if attempt == MAX_RETRIES:
                raise

            response = error.response

            if (
                response is not None
                and response.status_code == 429
            ):
                retry_after = response.headers.get(
                    "Retry-After"
                )

                delay = 60 * attempt

                if retry_after:
                    try:
                        delay = max(
                            delay,
                            int(retry_after),
                        )
                    except ValueError:
                        pass

                print(
                    f"  Rate limited by Wikimedia."
                )

            else:
                delay = 5 * attempt

                print(
                    f"  Request failed: {error}"
                )

            print(
                f"  Retrying in {delay}s..."
            )

            time.sleep(delay)


def is_valid_svg(content):
    try:
        root = ET.fromstring(content)

        return root.tag in (
            "svg",
            "{http://www.w3.org/2000/svg}svg",
        )

    except ET.ParseError:
        return False


def get_image_info(session, filename):
    response = request(
        session,
        API_URL,
        params={
            "action": "query",
            "format": "json",
            "formatversion": 2,
            "redirects": 1,
            "titles": f"File:{filename}",
            "prop": "imageinfo",
            "iiprop": (
                "url|mime|size|extmetadata"
            ),
        },
    )

    data = response.json()

    if "error" in data:
        raise RuntimeError(data["error"])

    pages = data.get("query", {}).get(
        "pages",
        [],
    )

    if not pages:
        raise RuntimeError(
            "No Wikimedia page returned."
        )

    page = pages[0]

    if page.get("missing"):
        raise RuntimeError(
            f"Wikimedia file not found: {filename}"
        )

    image_info = page.get("imageinfo", [])

    if not image_info:
        raise RuntimeError(
            f"No image information: {filename}"
        )

    info = image_info[0]

    if info.get("mime") != "image/svg+xml":
        raise RuntimeError(
            f"Unexpected MIME type: "
            f"{info.get('mime')}"
        )

    return page["title"], info


def get_metadata_value(metadata, key):
    return metadata.get(key, {}).get(
        "value"
    )


def build_source_metadata(
    code,
    state,
    title,
    info,
    output_path,
):
    metadata = info.get("extmetadata", {})

    return {
        "code": code,
        "state": state,
        "filename": output_path.name,
        "wikimedia_title": title,
        "source_url": info.get("descriptionurl"),
        "download_url": info.get("url"),
        "license": get_metadata_value(
            metadata,
            "LicenseShortName",
        ),
        "license_url": get_metadata_value(
            metadata,
            "LicenseUrl",
        ),
        "usage_terms": get_metadata_value(
            metadata,
            "UsageTerms",
        ),
        "artist": get_metadata_value(
            metadata,
            "Artist",
        ),
        "credit": get_metadata_value(
            metadata,
            "Credit",
        ),
        "attribution_required": get_metadata_value(
            metadata,
            "AttributionRequired",
        ),
        "width": info.get("width"),
        "height": info.get("height"),
        "size_bytes": output_path.stat().st_size,
    }


def download_assets(assets, output_dir, metadata_path):
    output_dir.mkdir(
        parents=True,
        exist_ok=True,
    )

    metadata_path.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    downloaded = 0
    skipped = 0
    failed = []

    sources = []
    
    existing_sources = {}

    if metadata_path.exists():
        existing_metadata = json.loads(
            metadata_path.read_text(
                encoding="utf-8"
            )
        )

        existing_sources = {
            source["code"]: source
            for source in existing_metadata.get(
                "sources",
                [],
            )
        }

    with requests.Session() as session:
        session.headers.update(HEADERS)

        for index, (
            code,
            (state, filename),
        ) in enumerate(assets.items(), start=1):
            print(
                f"\n[{index}/{len(assets)}] "
                f"{state} ({code.upper()})"
            )

            print(f"  Source: {filename}")

            output_path = output_dir / f"{state}.svg"
            
            existing_source = existing_sources.get(code)

            if (
                existing_source is not None
                and output_path.exists()
                and is_valid_svg(output_path.read_bytes())
                and existing_source.get("filename")
                == output_path.name
                and existing_source.get(
                    "requested_filename",
                    existing_source.get("wikimedia_title", "").removeprefix("File:"),
                ) == filename
                and existing_source.get("size_bytes")
                == output_path.stat().st_size
            ):
                sources.append(existing_source)

                skipped += 1

                print(
                    f"  Existing valid SVG and metadata: "
                    f"{output_path.name}"
                )

                continue

            try:
                title, info = get_image_info(
                    session,
                    filename,
                )

                time.sleep(REQUEST_DELAY)

                if (
                    output_path.exists()
                    and is_valid_svg(
                        output_path.read_bytes()
                    )
                ):
                    print(
                        f"  Existing valid SVG: "
                        f"{output_path.name}"
                    )

                    skipped += 1

                else:
                    response = request(
                        session,
                        info["url"],
                    )

                    content = response.content

                    if not is_valid_svg(content):
                        raise RuntimeError(
                            "Downloaded content "
                            "is not valid SVG XML."
                        )

                    output_path.write_bytes(content)

                    downloaded += 1

                    print(
                        f"  Downloaded: "
                        f"{output_path.name}"
                    )

                    time.sleep(REQUEST_DELAY)

                source = build_source_metadata(
                    code,
                    state,
                    title,
                    info,
                    output_path,
                )
                
                source["requested_filename"] = filename

                sources.append(source)

                print(
                    f"  Resolved file: {title}"
                )

                print(
                    f"  Dimensions: "
                    f"{source['width']} x "
                    f"{source['height']}"
                )

                print(
                    f"  Size: "
                    f"{source['size_bytes']:,} bytes"
                )

                print(
                    f"  License: "
                    f"{source['license']}"
                )

            except Exception as error:
                failed.append({
                    "code": code,
                    "state": state,
                    "filename": filename,
                    "error": str(error),
                })

                print(f"  FAILED: {error}")

    metadata_path.write_text(
        json.dumps(
            {
                "sources": sources,
                "failed": failed,
            },
            ensure_ascii=False,
            indent=2,
        ) + "\n",
        encoding="utf-8",
    )

    total_size = sum(
        source["size_bytes"]
        for source in sources
    )

    print("\n" + "=" * 70)
    print("DOWNLOAD SUMMARY")
    print("=" * 70)

    print(f"Expected images: {len(assets)}")
    print(f"Downloaded: {downloaded}")
    print(f"Skipped: {skipped}")
    print(f"Failed: {len(failed)}")
    print(f"Available images: {len(sources)}")
    print(f"Total size: {total_size / 1_000_000:.4f} MB")

    print(f"\nOutput: {output_dir}")
    print(f"Metadata: {metadata_path}")

    if failed:
        print("\nFailed downloads:")

        for item in failed:
            print(
                f"  {item['state']}: "
                f"{item['error']}"
            )

        raise SystemExit(1)

    print("\nDownload complete.")


def main():
    sys.stdout.reconfigure(encoding="utf-8")

    print("Downloading Germany state flags...")

    download_assets(
        FLAGS,
        OUTPUT_DIR,
        METADATA_PATH,
    )


if __name__ == "__main__":
    main()