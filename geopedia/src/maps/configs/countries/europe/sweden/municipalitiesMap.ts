/**
 * Map configuration for the municipalities (kommuner) of Sweden.
 */

import { createMapConfig } from "@/maps/configs/createMapConfig";

import { SWEDEN_INITIAL_VIEW } from "./constants";

export const swedenMunicipalitiesMap = createMapConfig({
  id: "sweden-municipalities",
  geojsonUrl: "/data/countries/sweden/geojson/municipalities.geojson",

  featureProperty: "name",
  promoteId: "name",

  initialView: SWEDEN_INITIAL_VIEW,

  answerLabels: {
    densityThreshold: 150,
    initialMaxLabels: 75,
    labelsPerZoom: 100,
  },

  hover: {
    labelProperty: "name",
  },
});
