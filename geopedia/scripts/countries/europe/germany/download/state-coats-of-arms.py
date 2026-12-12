"""
Download the coats of arms of Germany's 16
federal states from Wikimedia Commons.
"""

import importlib.util
import sys

from pathlib import Path


ROOT = Path(__file__).resolve().parents[5]

OUTPUT_DIR = (
    ROOT
    / "public/data/countries/germany/coats-of-arms"
)

METADATA_PATH = (
    ROOT
    / "data/intermediate/countries/germany"
    / "coats-of-arms/sources.json"
)

DOWNLOADER_PATH = (
    Path(__file__).resolve().parent
    / "state-flags.py"
)

COATS_OF_ARMS = {
    "bw": (
        "Baden-Württemberg",
        "Coat of arms of Baden-Württemberg (lesser).svg",
    ),
    "by": (
        "Bayern",
        "Coat of arms of Bavaria.svg",
    ),
    "be": (
        "Berlin",
        "Coat of arms of Berlin.svg",
    ),
    "bb": (
        "Brandenburg",
        "DEU Brandenburg COA.svg",
    ),
    "hb": (
        "Bremen",
        "Bremen Wappen(Mittel).svg",
    ),
    "hh": (
        "Hamburg",
        "Coat of arms of Hamburg.svg",
    ),
    "he": (
        "Hessen",
        "Coat of arms of Hesse.svg",
    ),
    "mv": (
        "Mecklenburg-Vorpommern",
        "Coat of arms of Mecklenburg-Vorpommern (small).svg",
    ),
    "ni": (
        "Niedersachsen",
        "Coat of arms of Lower Saxony.svg",
    ),
    "nw": (
        "Nordrhein-Westfalen",
        "Coat of arms of North Rhine-Westphalia.svg",
    ),
    "rp": (
        "Rheinland-Pfalz",
        "Coat of arms of Rhineland-Palatinate.svg",
    ),
    "sl": (
        "Saarland",
        "Wappen des Saarlands.svg",
    ),
    "sn": (
        "Sachsen",
        "Coat of arms of Saxony.svg",
    ),
    "st": (
        "Sachsen-Anhalt",
        "Wappen Sachsen-Anhalt.svg",
    ),
    "sh": (
        "Schleswig-Holstein",
        "Coat of arms of Schleswig-Holstein.svg",
    ),
    "th": (
        "Thüringen",
        "Coat of arms of Thuringia.svg",
    ),
}


def load_downloader():
    spec = importlib.util.spec_from_file_location(
        "germany_asset_downloader",
        DOWNLOADER_PATH,
    )

    if spec is None or spec.loader is None:
        raise RuntimeError(
            "Unable to load asset downloader."
        )

    module = importlib.util.module_from_spec(spec)

    spec.loader.exec_module(module)

    return module


def main():
    sys.stdout.reconfigure(encoding="utf-8")

    print("Downloading Germany state coats of arms...")

    downloader = load_downloader()

    downloader.download_assets(
        COATS_OF_ARMS,
        OUTPUT_DIR,
        METADATA_PATH,
    )


if __name__ == "__main__":
    main()