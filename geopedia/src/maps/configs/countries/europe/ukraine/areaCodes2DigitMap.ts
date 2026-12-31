/**
 * Map configuration for Ukraine's 2-digit telephone area codes.
 */

import { createMapConfig } from "@/maps/configs/createMapConfig";

import { UKRAINE_INITIAL_VIEW } from "./constants";

export const ukraineAreaCodes2DigitMap = createMapConfig({
  id: "ukraine-area-codes-2-digit",
  geojsonUrl:
    "/data/countries/ukraine/geojson/area-codes-2-digit.geojson",

  featureProperty: "code",
  promoteId: "code",

  initialView: UKRAINE_INITIAL_VIEW,

  hover: {
    labelProperty: "code",
  },
});
