/**
 * Map configuration for Sweden's 3-digit telephone area code prefixes.
 */

import { createMapConfig } from "@/maps/configs/createMapConfig";

import { SWEDEN_INITIAL_VIEW } from "./constants";

export const swedenAreaCodes3DigitMap = createMapConfig({
  id: "sweden-area-codes-3-digit",
  geojsonUrl:
    "/data/countries/sweden/geojson/area-codes-3-digit.geojson",

  featureProperty: "code",
  promoteId: "code",

  initialView: SWEDEN_INITIAL_VIEW,

  hover: {
    labelProperty: "code",
  },
});
