/**
 * Map configuration for the raions (райони) of Ukraine before the 2020 reform.
 */

import { createMapConfig } from "@/maps/configs/createMapConfig";

import { UKRAINE_INITIAL_VIEW } from "./constants";

export const ukrainePreReformRaionsMap = createMapConfig({
  id: "ukraine-pre-reform-raions",
  geojsonUrl:
    "/data/countries/ukraine/geojson/pre-reform-raions.geojson",

  featureProperty: "name",
  promoteId: "name",

  initialView: UKRAINE_INITIAL_VIEW,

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
