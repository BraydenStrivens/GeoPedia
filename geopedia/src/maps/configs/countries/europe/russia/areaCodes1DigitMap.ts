/**
 * Map configuration for Russia's 1-digit telephone area code prefixes.
 */

import { createMapConfig } from "@/maps/configs/createMapConfig";

import { RUSSIA_INITIAL_VIEW } from "./constants";

export const russiaAreaCodes1DigitMap = createMapConfig({
  id: "russia-area-codes-1-digit",
  geojsonUrl:
    "/data/countries/russia/geojson/area-codes-1-digit.geojson",

  featureProperty: "code",
  promoteId: "code",

  initialView: RUSSIA_INITIAL_VIEW,

  hover: {
    labelProperty: "code",
  },
});
