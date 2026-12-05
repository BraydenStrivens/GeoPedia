/**
 * Map configuration for the Netherlands' two-digit
 * geographic area codes and prefixes.
 */

import { createMapConfig } from "@/maps/configs/createMapConfig";

import { NETHERLANDS_INITIAL_VIEW } from "./constants";

export const netherlandsAreaCodePrefixes2DigitMap = createMapConfig({
  id: "netherlands-area-code-prefixes-2-digit",
  geojsonUrl:
    "/data/countries/netherlands/geojson/area-code-prefixes-2-digit.geojson",
  featureProperty: "area_code",

  promoteId: "area_code",

  initialView: NETHERLANDS_INITIAL_VIEW,

  hover: {
    labelProperty: "area_code",
  },
});
