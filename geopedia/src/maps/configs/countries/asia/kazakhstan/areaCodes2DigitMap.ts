/**
 * Map configuration for Kazakhstan's 2-digit area code prefixes (Ulytau accepts 71 and 72).
 */

import { createMapConfig } from "@/maps/configs/createMapConfig";

import { KAZAKHSTAN_INITIAL_VIEW } from "./constants";

export const kazakhstanAreaCodes2DigitMap = createMapConfig({
  id: "kazakhstan-area-codes-2-digit",
  geojsonUrl:
    "/data/countries/kazakhstan/geojson/area-codes-2-digit.geojson",

  featureProperty: "id",
  promoteId: "id",

  initialView: KAZAKHSTAN_INITIAL_VIEW,

  hover: {
    labelProperty: "name",
  },
});
