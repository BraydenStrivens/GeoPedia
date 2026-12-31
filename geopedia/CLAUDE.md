@AGENTS.md

# GeoPedia quiz conventions

These describe how new country quizzes are built. Follow the newest European
countries (Germany, Iceland, Ireland, Denmark) as reference implementations.
Older Asia / North & South America quizzes may differ; don't copy their older
patterns unless there is a reason (see "Older patterns" below).

## Folder layout

For country `<country>` (kebab-case) in continent `<continent>` (`europe`, `asia`, ...):

| What | Where |
|---|---|
| Raw source data | `data/raw/countries/<country>/`, in one subfolder per source when there are several (`geoboundaries/`, `geonorge/`, `osm/`) |
| Intermediate files, PNG previews | `data/intermediate/countries/<country>/<topic>/` (e.g. `admin/previews/`) |
| Production GeoJSON | `public/data/countries/<country>/geojson/<dataset>.geojson` |
| Images (flags, etc.) | `public/data/countries/<country>/<kebab-topic>/<Name>.svg` |
| Scripts | `scripts/countries/<continent>/<country>/{download,inspect,process,generate,geoguessr-coverage}/` |
| Map configs | `src/maps/configs/countries/<continent>/<country>/` |
| Quiz configs | `src/quiz/quizzes/countries/<continent>/<country>/` |
| Generated question data | `src/quiz/quizzes/countries/<continent>/<country>/data/` |

- GeoJSON and Python files: kebab-case, plural (`regions.geojson`, `area-codes-2-digit.geojson`).
- TypeScript files: camelCase (`regionsMap.ts`, `regionsQuiz.ts`, `areaCodes2DigitQuiz.ts`).
- Data files are grouped by topic: `data/admin.ts`, `data/areaCodes.ts`, `data/postalCodes.ts`, `data/flags.ts`, `data/roads.ts`.

## Scripts (Python)

### Stages
1. `download/` (optional): fetch sources or images. For Wikimedia downloads, use a
   descriptive User-Agent, a delay between requests and retries, and write a
   `sources.json` to `data/intermediate/`.
2. `inspect/`: read-only exploration of raw data. Report:
   - a property summary (presence, types, unique values, examples)
   - a name summary (valid, unique, duplicates, the full sorted list)
   - a geometry summary (types, coordinates, invalid/empty/unsupported, bounds)
   - sample properties, then an `INSPECTION SUMMARY`

   Put extra checks in their own files (`admin-alignment.py`, `area-code-topology.py`, ...).
3. `process/`: raw data → production GeoJSON in `public/`. Split multi-step work into
   `extract-*`, `filter-*`, `generate-*`, `clean-*`, `repair-*-topology.py`, each
   writing to `data/intermediate/`.
4. `generate/`: production GeoJSON → TypeScript question data
   (`admin-quiz-data.py`, `area-code-quiz-data.py`, `postal-code-quiz-data.py`,
   `<thing>-image-quiz-data.py`).

### Structure
- Start with a module docstring describing the purpose. Admin scripts list the levels
  (`ADM1: Regions`, `ADM2: Municipalities`).
- `ROOT = Path(__file__).resolve().parents[5]`, with UPPER_CASE path constants built from it
  (`RAW_DIR`, `OUTPUT_DIR`, `PREVIEW_DIR`, `OUTPUT_PATH`).
- Put configuration at the top: `DATASETS = [{filename, constant, expected_count}]`,
  `*_COUNT`, `EXPECTED_*_COUNTS` dicts, `*_NAME_OVERRIDES` dicts.
- Use a `main()` with `if __name__ == "__main__":` and call `sys.stdout.reconfigure(encoding="utf-8")`.
- Console output: `"=" * 70` banners with section titles, and a final `PROCESSING SUMMARY`.

### Validation (fail loudly with `ValueError`, never just warn)
- Exact expected feature counts.
- Unique, non-empty names.
- `feature["id"] == properties[<answer property>]`.
- Geometry is Polygon/MultiPolygon, valid, non-empty, with area > 0.
- Every name override was actually applied.
- Parent alignment ≥ 99.99%, measured in a projected CRS (EPSG:3035 for Europe).
- Child count per parent matches `EXPECTED_*_COUNTS`.

### GeoJSON output
- Feature shape: `{"type": "Feature", "id": <answer value>, "properties": {...}, "geometry": ...}`.
- Answer property:
  - `name` for admin areas
  - `code` for area and postal codes
  - an array property (e.g. `road_prefixes`) for multiple-answer quizzes
- Grouping properties are parent names (`region`, `state`) or `prefix1`..`prefix4`.
  Codes are always strings, so leading zeros are kept.
- Sort features by `name.casefold()`.
- Write with `json.dumps(..., ensure_ascii=False, separators=(",", ":"), allow_nan=False)`
  and UTF-8. Print the feature count, coordinate count and size in MB.
- Keep original geometry unless a change is needed. If geometry is changed (simplified,
  set to a precision, repaired), state that in the summary.
- Build prefix-level datasets (1/2/3/4-digit) by dissolving the full-code geometry,
  so all levels share boundaries.
- Save PNG previews to `data/intermediate/.../previews/`, using a shuffled `turbo`
  palette. Label the upper levels only.

### Generated TypeScript
- Header: `/** Generated <topic> quiz data for <Country>. Do not edit manually. */`,
  naming the generator script path.
- Import: `import type { FeatureQuizQuestion } from "@/types/quiz";`
- Constants: `export const <COUNTRY>_<SINGULAR_THING>_QUESTIONS: FeatureQuizQuestion[]`
  (e.g. `DENMARK_MUNICIPALITY_QUESTIONS`, `GERMANY_AREA_CODE_2_DIGIT_QUESTIONS`).
- Entries: `{ answer }`, plus `display` when it differs (e.g. `{ answer: "0", display: "0----" }`).
  Add `nativeDisplay` only when a native-script name is wanted. Sort with `str.casefold`.
- Write strings with `json.dumps(ensure_ascii=False)` and end the file with a newline.

## Map configs

- `constants.ts`: `export const <COUNTRY>_INITIAL_VIEW: MapInitialView = { center, zoom };`
- Write one `<thing>Map.ts` per GeoJSON dataset, exporting `<country><Thing>Map`:

```ts
import { createMapConfig } from "@/maps/configs/createMapConfig";

import { DENMARK_INITIAL_VIEW } from "./constants";

export const denmarkMunicipalitiesMap = createMapConfig({
  id: "denmark-municipalities",
  geojsonUrl: "/data/countries/denmark/geojson/municipalities.geojson",

  featureProperty: "name",
  promoteId: "name",

  initialView: DENMARK_INITIAL_VIEW,

  hover: {
    labelProperty: "name",
  },
});
```

- Map id: `<country>-<kebab-thing>`.
- For single-answer maps, `featureProperty`, `promoteId` and `hover.labelProperty` are
  the same property.
- For maps with ~100+ features, add
  `answerLabels: { densityThreshold: 150, initialMaxLabels: 75, labelsPerZoom: 100 }`
  (125 is also used as the threshold).
- For very dense maps, add `layers: { borders: { width: 0.5 } }`. Otherwise rely on the defaults.
- `index.ts`: a `/** Map configuration exports for <Country>. */` header, then alphabetical re-exports.
- Register in `src/maps/configs/index.ts`:
  - an alphabetical `import * as <country>Maps from "./countries/<continent>/<country>";`
  - `<iso3>: Object.values(<country>Maps),` under the continent comment, appended in the order countries were added
- Image or variant quizzes reuse an existing map (e.g. state flags use `germany-states`).

## Quiz configs

Write one `<thing>Quiz.ts` per quiz, exporting `<country><Thing>Quiz: FeatureQuiz`. Field order:
`id, name, description` / `quizTopic, kind, mapId` / `answerProperty, answerType` /
`grouping` / `baseMapLayers` / `imageSizeMultiplier` / `questions`.

- `id`: the same as the map id. Variant quizzes get their own id, e.g. `germany-state-flags`.
- `name`: admin quizzes use `"<Native term> - <English term>"` (`Bundesländer - Federal States`,
  `Kommuner - Municipalities`).
  - All other quizzes (codes, roads, bus stops, flags, plates) use English only.
  - Code quizzes add a qualifier: `Postal Codes (2 Digits)` / `(Full)`.
  - English-speaking countries use English only.
- `description`: a `const description` of joined template strings.
  - Start with "Learn ..." and insert the count from `QUESTIONS.length` (use `.toLocaleString()` for thousands).
  - Give the native term in parentheses.
  - Explain the format for codes: leading zeros, the trunk `0`, mobile prefixes.
  - Often mention GeoGuessr usefulness.
- Multilingual answer labels separate languages with `" / "`, never a dash
  (`København / Copenhagen`, `Kautokeino / Guovdageaidnu`). Put the national-language
  name first, using a `*_NAME_OVERRIDES` map in the process script. Build the labels
  from source language fields when the data has them.
- Duplicate names within a quiz are told apart the way the country itself does it
  (Norway: `Herøy i Nordland`). The quiz description must say so.
- Countries with a recent admin reform get both versions, as in Vietnam and Norway:
  - Every artifact carries a `pre-reform-` / `post-reform-` prefix: scripts
    (`process/pre-reform-admin.py`), GeoJSON (`pre-reform-counties.geojson`), previews,
    map and quiz ids (`norway-pre-reform-counties`), and TS files
    (`preReformCountiesQuiz.ts`, `data/preReformAdmin.ts`).
  - Constants also carry the prefix (`NORWAY_PRE_REFORM_COUNTY_QUESTIONS`).
  - Quiz names end with ` (Pre-Reform)` / ` (Post-Reform)`.
  - Descriptions state the years the boundaries apply to.
- `quizTopic`: `Administrative Regions` | `Area Codes` | `Postal Codes` | `Other`
  (flags, roads, poles, plates).
- `grouping`:
  - Lower admin levels group by their parent(s) (`state`, then `region`), with
    `valueType: "string"`.
  - Code quizzes group by the shorter `prefix1`.. levels, labelled `"1-Digit Prefix"`.
  - Use `valueType: "boolean"` for a single named filter (UK `city` → `"Cities Only"`);
    use `"string-array"` when a feature belongs to several groups.
  - Top-level and 1-digit quizzes have no grouping.
- `baseMapLayers: { subdivisionLabels: false }` on admin and flag quizzes, so the base map
  doesn't reveal answers. Not used on code quizzes.
- `index.ts`: a `/** Quiz exports for <Country>. */` header, then alphabetical re-exports.
- Register in `src/quiz/quizzes/index.ts`:
  - an alphabetical import
  - `<iso3>: Object.values(<country>Quizzes),` under the continent comment
- Quizzes are ordered automatically by question count. Difficulty tiers: ≤25 easy,
  ≤100 medium, ≤500 hard, otherwise extreme.

## The four feature quiz types

1. **Single** (`answerType: "single"`): each feature has one answer value (a string) in
   `answerProperty`, and each question answers one feature.
   - Answer, `id`, `promoteId` and `featureProperty` are usually the same property (`name` / `code`).
   - Example: `denmarkRegionsQuiz`.
2. **Multiple** (`answerType: "multiple"`): `answerProperty` is a **string array** on each
   feature. The map matches with `["in", answer, ["get", prop]]`.
   - A feature can hold several answers, and the same answer can appear on several
     features (Spain `road_prefixes: ["A"]` on many communities).
   - Questions are the unique values across all arrays.
   - `promoteId` must be a separate unique scalar property (`id`, `name`), never the array.
   - Hover shows a readable property such as `name`.
   - Examples: `franceAreaCodesQuiz` (`area_codes`), `spainAutonomousCommunityRoadPrefixesQuiz`.
3. **Single-image**: a single quiz whose questions add
   `prompt: { type: "image", imageUrl: "/data/countries/<country>/<topic>/<Name>.svg", alt }`.
   - It reuses the existing admin map and answer property.
   - Add `imageSizeMultiplier: 1.5` and `quizTopic: "Other"`.
   - The generator checks that every feature has a valid image.
   - Example: `germanyStateFlagsQuiz` (`data/flags.ts`, `generate/state-image-quiz-data.py`).
4. **Multi-image**: several images per feature.
   - Each image is its own question, with a unique answer id (`chubu_1`, `chubu_2`, ...).
   - The feature stores all of its image ids in an array property (`pole_meta_region_ids`).
   - `display` is the feature's readable name, and `answerType: "multiple"`.
   - Use `imageSizeMultiplier` (2 for photos). Images live in
     `public/data/countries/<country>/<kebab-topic>/<id>.webp`.
   - Example: `japanPolePlatesQuiz`.

## Area code and road numbering regions from OSM

Only dissolve admin polygons into area-code or road zones when the zones are known to
match an admin level exactly. Matching external area-code→admin tables has repeatedly
failed: the ids differ, the names don't match, the counts differ. Don't go back to that
approach, and don't use third-party quiz GeoJSONs (e.g. Helloquiz) for new countries.
Generate the zones from OpenStreetMap instead.
Reference implementations:
- Area codes: Ireland, UK
- Roads: Ireland, Iceland, UK

### Inputs
- A Geofabrik extract in `data/raw/countries/<country>/` (`<country>-YYMMDD.osm.pbf`).
- An optional reference image of the real zones (e.g. `*-road-numbering-map.webp`,
  `*_phonecodes.webp`), used only for visual comparison.
- The country's processed admin GeoJSON, used as the national clipping boundary.

### Area code pipeline (`process/`, with intermediates in `data/intermediate/.../area-codes/`)
1. `extract-phone-observations.py`: use `osmium.SimpleHandler` to read the
   `phone`, `contact:phone`, `fax` and `contact:fax` tags on nodes and ways, and write
   `raw-phone-observations.csv` (osm_type, osm_id, longitude, latitude, tag, value).
   Don't validate at this stage.
2. `filter-phone-observations.py`: normalise numbers and validate them against the
   known area codes and subscriber lengths. Drop numbers spread over a large distance
   (e.g. > 50 km). Compare nearest-neighbour filter candidates (F1..Fn) and write
   CSVs plus a comparison PNG.
3. `generate-area-code-regions.py`: build Voronoi cells from the selected filter, dissolve
   them by code, and clip them to the national boundary in a metric CRS. Also derive the
   prefix levels. Write `initial-*.geojson`, a component inspection CSV and a PNG.
4. `clean-area-code-regions.py`: keep the largest component of each code, islands, and
   components touching the boundary. Reassign other inland fragments to the neighbour
   with the longest shared border. Check that ≥ 99.5% of observations still agree, and
   pin the expected number of reassignments.
5. Copy the final result to `public/` (with prefix datasets) and generate with
   `generate/area-code-quiz-data.py`.

### Road numbering pipeline (`.../road-numbering/`)
1. Extract roads from the PBF (`extract-osm-roads.py`). Parse `ref` with a regex,
   restricted to allowed `highway` types.
2. Inspect the distribution, and filter out outliers (`inspect/road-numbers.py`,
   `road-distribution.py`).
3. `generate-road-numbering-candidates.py`: sample roads along their length, then
   compute length-weighted Gaussian density on a grid (~500 m). Compare several sigma
   candidates (S1..Sn) and save them to `.npz` plus a PNG.
4. `generate-road-numbering-regions.py` / `vectorize-road-numbering-zones.py`: vectorise
   the chosen candidate, clip it to the boundary, and check coverage. Write a component
   report.
5. `clean-road-numbering-regions.py`: reassign fragments, keeping an explicit
   `PRESERVED_COMPONENTS` set and a pinned expected reassignment count.

Area code notes (from Norway):
- Dissolve the Voronoi cells by code (`coverage_union_all`) *before* clipping to the
  coastline. That means one clip per code instead of one per cell, which matters with
  a detailed coast.
- Reassign fragments in one pass. Each fragment points to the neighbouring *component*
  it shares the longest border with. Follow fragment→fragment chains to a kept
  component, breaking cycles at the largest member. Then apply all merges and repeat
  until nothing moves. Moving one fragment per pass is far too slow (Norway: 21 min
  vs 1 min).
- Measure observation agreement only on observations inside the coastline. Points on
  quays and small islets can't fall in any region. Set the threshold per country and
  document it: Norway uses 97.5% because of many scattered stray numbers.
- Where a series isn't split geographically (Oslo's 21-24 all mix across the city),
  make it one zone ("2") and say so in the description.

Road numbering notes (from Norway):
- Before choosing which roads build the zones, compare each number length's first-digit
  distribution with the reference image. Different road classes can follow different schemes:
  Norway's 4-digit county roads (2020 renumbering) don't match the classic 1-9 scheme
  that the 3-digit roads follow. Don't mix classes that conflict.
- For full-coverage zones (no unassigned land), fill the grid cells outside the country
  from the nearest zone, vectorise, `segmentize` to the grid size (raster polygons share
  edges but not vertices), smooth with `coverage_simplify(..., simplify_boundary=False)`,
  then clip to the admin coastline.
- libosmium can't open non-ASCII absolute paths on Windows (the repo is under `俺の`):
  pass `os.path.relpath(INPUT_PATH)` to `apply_file`.
- Run scripts that import `osmium` without `-I`: the package is in the user site-packages.

In both pipelines, the user picks between candidates by viewing the PNGs. Pin the chosen
candidate as a constant (`SELECTED_FILTER = "F5"`, `SELECTED_CANDIDATE = "S2"`) and make
later scripts depend on it.

## GeoGuessr coverage (`geoguessr` property)

Every country gets GeoGuessr Only filters on its quizzes and its default town quiz,
built after the GeoJSONs by three scripts in
`scripts/countries/<continent>/<country>/geoguessr-coverage/` (reference: Ukraine; copy
and change the path constants, `LAYERS` and the outline file). Intermediates, the cache,
results CSVs and previews go to `data/intermediate/countries/<country>/geoguessr/`.

1. `extract-road-points.py` (no `-I`): drivable roads from the country's `.osm.pbf`,
   thinned to points ~250 m apart with their road class → `road-points.npz`. Only re-run
   when the extract changes.
2. `geojson-coverage.py`: for every GeoJSON in `LAYERS` (smallest features first; it fails
   if a GeoJSON in the folder isn't listed), asks the Street View metadata endpoint (key
   `STREET_VIEW_STATIC_KEY` in `.env.local`) about up to 30 road points per feature,
   major roads first, and stops at the first panorama inside the feature. Any GeoJSON
   with a boolean `geoguessr` property gets the GeoGuessr Only toggle; no quiz or UI
   config is needed.
3. `town-coverage.py`: adds `geoguessr` to each town in
   `public/data/global/towns/countries/<iso3>.json`, which shows a GeoGuessr Only checkbox
   in the town Filter panel (applied before Top N / ranges). A town is covered when an
   official panorama lies within a population-scaled radius (500 m / 1 km / 2 km) of its
   point. Lookups at the point alone fail in cities (user photospheres shadow everything:
   Kyiv came out uncovered), so it looks from road points too. It prints borderline towns
   (nearest panorama beyond 60% of the radius) for checking by hand. Configured town
   quizzes (images on chosen towns) need no check: their towns all have coverage.

- Only panoramas credited to Google count. The endpoint returns just the nearest
  panorama, often a user photosphere (Kyiv's Khreshchatyk), so those are misses.
- Panoramas within 100 m of the country's outer boundary are ignored: a Russian road
  pano 16 m inside the OSM border made Luhansk Oblast "covered". Towns also require the
  panorama to be inside the country, since their radius can cross the border.
- Both checks share `metadata-cache.jsonl`, and every official panorama found settles any
  feature or town it falls in, so larger layers are nearly free and re-runs cost nothing.
- Check the uncovered features with a deeper probe (~150 road points each). If it finds
  coverage the 30-point sample missed, raise `SAMPLE_SIZE` for that country. In
  countries with sparse coverage on dirt roads, also add `"track"` to `ROAD_CLASSES`
  (Mongolia: 150 samples plus tracks).
- If uncovered towns in a densely covered country have plenty of official panoramas just
  outside the radius, the town points are off (Finland's are rounded to whole
  arc-minutes). Widen `TOWN_RADII_M` for that country only (Finland: 1.5 km under 100k).
  Keep the small radii in sparse countries, where a highway passing 1-2 km away isn't
  the town.
- Towns the user checks by hand go in `TOWN_OVERRIDES` (`{name: True/False}`) in that
  country's `town-coverage.py`. Unmatched entries raise an error. Copy Kazakhstan's
  version, which has it (Dossor: coverage only on the highway through town).
- Very wide countries (Russia) use a border filter that projects around each panorama,
  since one projection distorts distances far from the centre. Copy Russia's
  `BorderFilter` for the USA, Canada, etc. For very large extracts, set `SPACING_M = 500`.
- A layer (or town list) where everything is covered gets no property, so the filter
  stays hidden.
- Processing scripts and `town-quiz-data.ts` rewrite their files without the property:
  re-run the coverage scripts afterwards (cached, so fast).
- The user checks the results against map-making.app.

## Older patterns (Asia etc.); don't copy by default

- Stable ids as answers (`admin_id`, `prefecture_id`) with `display` and `nativeDisplay`
  (Bhutan, Japan). This is acceptable when names are duplicated or a native script is wanted.
- camelCase question constants, an UPPER `DESCRIPTION` const, and `"Native (English)"` names.
- Questions defined inline in the quiz file instead of `data/`.
