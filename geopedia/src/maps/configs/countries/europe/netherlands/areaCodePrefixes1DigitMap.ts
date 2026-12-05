/**
 * Map configuration for the Netherlands' one-digit
 * geographic area code prefixes.
 */

import { createMapConfig } from "@/maps/configs/createMapConfig";

import { NETHERLANDS_INITIAL_VIEW } from "./constants";

export const netherlandsAreaCodePrefixes1DigitMap = createMapConfig({
  id: "netherlands-area-code-prefixes-1-digit",
  geojsonUrl:
    "/data/countries/netherlands/geojson/area-code-prefixes-1-digit.geojson",
  featureProperty: "area_code",

  promoteId: "area_code",

  initialView: NETHERLANDS_INITIAL_VIEW,

  hover: {
    labelProperty: "area_code",
  },
});
