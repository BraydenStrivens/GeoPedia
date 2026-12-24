"""
Convert Kazakhstan's town quiz images to WebP for the town image quizzes.

Pole paints: towns and regions with distinctive pole paint (Plonkit "useful"
and "less useful" pole paint maps, data/raw/countries/kazakhstan/
town-pole-paint-reference*.webp). Shymkent is left out: no painted pole
was found in 30 random locations.

Buses: cities with distinctive city buses (data/raw/countries/kazakhstan/
town-buses-reference.webp).

Images are Street View crops saved by hand as PNG. They are converted
unchanged in size (all are under 400 px) to WebP, keeping transparency.

Inputs:
    data/raw/countries/kazakhstan/pole-paints/<name>.png
    data/raw/countries/kazakhstan/buses/<name>.png

Outputs:
    public/data/countries/kazakhstan/pole-paints/<name>.webp
    public/data/countries/kazakhstan/buses/<name>.webp

Usage:
    python scripts/countries/asia/kazakhstan/process/town-images.py
"""

import sys

from pathlib import Path

from PIL import Image


ROOT = Path(__file__).resolve().parents[5]

RAW_DIR = ROOT / "data/raw/countries/kazakhstan"
OUTPUT_DIR = ROOT / "public/data/countries/kazakhstan"

DATASETS = [
    {
        "folder": "pole-paints",
        "names": [
            "akmola_region",
            "atyrau_region",
            "ekibastuz",
            "kentau",
            "kokshetau",
            "kostanay",
            "kyzylorda_lamp_posts",
            "kyzylorda_poles",
            "petropavl",
            "rudny",
            "shchuchinsk",
            "taraz",
            "west_kazakhstan_region",
        ],
    },
    {
        "folder": "buses",
        "names": [
            "aktobe",
            "almaty",
            "astana",
            "karaganda",
            "semey",
            "zhezqazghan",
        ],
    },
]

WEBP_QUALITY = 90


def convert(dataset):
    source_dir = RAW_DIR / dataset["folder"]
    output_dir = OUTPUT_DIR / dataset["folder"]

    found = sorted(path.stem for path in source_dir.glob("*.png"))

    if found != sorted(dataset["names"]):
        raise ValueError(
            f"{dataset['folder']}: expected {sorted(dataset['names'])}, found {found}."
        )

    output_dir.mkdir(parents=True, exist_ok=True)

    for name in dataset["names"]:
        with Image.open(source_dir / f"{name}.png") as image:
            output = output_dir / f"{name}.webp"
            image.save(output, "WEBP", quality=WEBP_QUALITY, method=6)

            print(
                f"  {dataset['folder']}/{name}.webp: {image.size[0]}x{image.size[1]}, "
                f"{output.stat().st_size / 1024:.0f} KB"
            )

    return len(dataset["names"])


def main():
    sys.stdout.reconfigure(encoding="utf-8")

    print("=" * 70)
    print("KAZAKHSTAN TOWN QUIZ IMAGES")
    print("=" * 70)

    counts = {dataset["folder"]: convert(dataset) for dataset in DATASETS}

    print("\n" + "=" * 70)
    print("PROCESSING SUMMARY")
    print("=" * 70)

    for folder, count in counts.items():
        print(f"{folder}: {count} images")


if __name__ == "__main__":
    main()
