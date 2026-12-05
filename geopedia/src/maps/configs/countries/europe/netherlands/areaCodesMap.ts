/**
 * Map configuration for the Netherlands' complete
 * geographic telephone area codes.
 */

import { createMapConfig } from "@/maps/configs/createMapConfig";

import { NETHERLANDS_INITIAL_VIEW } from "./constants";

export const netherlandsAreaCodesMap = createMapConfig({
  id: "netherlands-area-codes",
  geojsonUrl:
    "/data/countries/netherlands/geojson/area-codes.geojson",
  featureProperty: "area_code",

  promoteId: "area_code",

  initialView: NETHERLANDS_INITIAL_VIEW,

  answerLabels: {
    densityThreshold: 125,
    initialMaxLabels: 75,
    labelsPerZoom: 100,
  },

  hover: {
    labelProperty: "area_code",
  },
});
