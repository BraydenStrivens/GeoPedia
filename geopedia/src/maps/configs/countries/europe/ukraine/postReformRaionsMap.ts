/**
 * Map configuration for the raions (райони) of Ukraine since the 2020 reform.
 */

import { createMapConfig } from "@/maps/configs/createMapConfig";

import { UKRAINE_INITIAL_VIEW } from "./constants";

export const ukrainePostReformRaionsMap = createMapConfig({
  id: "ukraine-post-reform-raions",
  geojsonUrl:
    "/data/countries/ukraine/geojson/post-reform-raions.geojson",

  featureProperty: "name",
  promoteId: "name",

  initialView: UKRAINE_INITIAL_VIEW,

  answerLabels: {
    densityThreshold: 150,
    initialMaxLabels: 75,
    labelsPerZoom: 100,
  },

  hover: {
    labelProperty: "name",
  },
});
