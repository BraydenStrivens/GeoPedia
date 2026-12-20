/**
 * Map configuration for the districts (районы и округа) of Russia.
 */

import { createMapConfig } from "@/maps/configs/createMapConfig";

import { RUSSIA_INITIAL_VIEW } from "./constants";

export const russiaDistrictsMap = createMapConfig({
  id: "russia-districts",
  geojsonUrl: "/data/countries/russia/geojson/districts.geojson",

  featureProperty: "name",
  promoteId: "name",

  initialView: RUSSIA_INITIAL_VIEW,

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
