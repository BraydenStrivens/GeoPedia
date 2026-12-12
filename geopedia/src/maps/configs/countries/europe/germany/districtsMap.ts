/**
 * Map configuration for the districts of Germany.
 */

import { createMapConfig } from "@/maps/configs/createMapConfig";

import { GERMANY_INITIAL_VIEW } from "./constants";

export const germanyDistrictsMap = createMapConfig({
  id: "germany-districts",
  geojsonUrl: "/data/countries/germany/geojson/districts.geojson",

  featureProperty: "name",
  promoteId: "name",

  initialView: GERMANY_INITIAL_VIEW,

  answerLabels: {
    densityThreshold: 150,
    initialMaxLabels: 75,
    labelsPerZoom: 100,
  },

  hover: {
    labelProperty: "name",
  },
});
