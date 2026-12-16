/**
 * Map configuration for Sweden's telephone area codes (riktnummer).
 */

import { createMapConfig } from "@/maps/configs/createMapConfig";

import { SWEDEN_INITIAL_VIEW } from "./constants";

export const swedenAreaCodesMap = createMapConfig({
  id: "sweden-area-codes",
  geojsonUrl: "/data/countries/sweden/geojson/area-codes.geojson",

  featureProperty: "code",
  promoteId: "code",

  initialView: SWEDEN_INITIAL_VIEW,

  answerLabels: {
    densityThreshold: 150,
    initialMaxLabels: 75,
    labelsPerZoom: 100,
  },

  hover: {
    labelProperty: "code",
  },
});
