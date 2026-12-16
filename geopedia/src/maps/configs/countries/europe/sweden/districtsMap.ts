/**
 * Map configuration for the districts (distrikt) of Sweden.
 */

import { createMapConfig } from "@/maps/configs/createMapConfig";

import { SWEDEN_INITIAL_VIEW } from "./constants";

export const swedenDistrictsMap = createMapConfig({
  id: "sweden-districts",
  geojsonUrl: "/data/countries/sweden/geojson/districts.geojson",

  featureProperty: "name",
  promoteId: "name",

  initialView: SWEDEN_INITIAL_VIEW,

  answerLabels: {
    densityThreshold: 150,
    initialMaxLabels: 75,
    labelsPerZoom: 100,
  },

  layers: {
    borders: {
      width: 0.5,
    },
  },

  hover: {
    labelProperty: "name",
  },
});
