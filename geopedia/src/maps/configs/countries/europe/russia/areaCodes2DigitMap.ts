/**
 * Map configuration for Russia's 2-digit telephone area code prefixes.
 */

import { createMapConfig } from "@/maps/configs/createMapConfig";

import { RUSSIA_INITIAL_VIEW } from "./constants";

export const russiaAreaCodes2DigitMap = createMapConfig({
  id: "russia-area-codes-2-digit",
  geojsonUrl:
    "/data/countries/russia/geojson/area-codes-2-digit.geojson",

  featureProperty: "code",
  promoteId: "code",

  initialView: RUSSIA_INITIAL_VIEW,

  hover: {
    labelProperty: "code",
  },
});
