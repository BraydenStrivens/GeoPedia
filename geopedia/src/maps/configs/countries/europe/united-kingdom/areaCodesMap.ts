/**
 * Map configuration for geographic area codes
 * in the United Kingdom.
 */

import { createMapConfig } from "@/maps/configs/createMapConfig";

import { UNITED_KINGDOM_INITIAL_VIEW } from "./constants";

export const unitedKingdomAreaCodesMap = createMapConfig({
  id: "united-kingdom-area-codes",
  geojsonUrl:
    "/data/countries/united-kingdom/geojson/area-codes.geojson",
  featureProperty: "area_code",

  promoteId: "area_code",

  initialView: UNITED_KINGDOM_INITIAL_VIEW,

  answerLabels: {
    densityThreshold: 125,
    initialMaxLabels: 75,
    labelsPerZoom: 100,
  },

  hover: {
    labelProperty: "area_code",
  },
});
