/**
 * Map configuration for Ukraine's 1-digit telephone area code prefixes.
 */

import { createMapConfig } from "@/maps/configs/createMapConfig";

import { UKRAINE_INITIAL_VIEW } from "./constants";

export const ukraineAreaCodes1DigitMap = createMapConfig({
  id: "ukraine-area-codes-1-digit",
  geojsonUrl:
    "/data/countries/ukraine/geojson/area-codes-1-digit.geojson",

  featureProperty: "code",
  promoteId: "code",

  initialView: UKRAINE_INITIAL_VIEW,

  hover: {
    labelProperty: "code",
  },
});
