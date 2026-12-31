/**
 * Map configuration for the hromadas (територіальні громади) of Ukraine.
 */

import { createMapConfig } from "@/maps/configs/createMapConfig";

import { UKRAINE_INITIAL_VIEW } from "./constants";

export const ukraineHromadasMap = createMapConfig({
  id: "ukraine-hromadas",
  geojsonUrl: "/data/countries/ukraine/geojson/hromadas.geojson",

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
