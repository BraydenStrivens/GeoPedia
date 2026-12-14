/**
 * Map configuration for Norway's 1-digit telephone area code zones.
 */

import { createMapConfig } from "@/maps/configs/createMapConfig";

import { NORWAY_INITIAL_VIEW } from "./constants";

export const norwayAreaCodes1DigitMap = createMapConfig({
  id: "norway-area-codes-1-digit",
  geojsonUrl: "/data/countries/norway/geojson/area-codes-1-digit.geojson",

  featureProperty: "code",
  promoteId: "code",

  initialView: NORWAY_INITIAL_VIEW,

  hover: {
    labelProperty: "code",
  },
});
