/**
 * Map configuration for the municipalities (kunnat) of Finland.
 */

import { createMapConfig } from "@/maps/configs/createMapConfig";

import { FINLAND_INITIAL_VIEW } from "./constants";

export const finlandMunicipalitiesMap = createMapConfig({
  id: "finland-municipalities",
  geojsonUrl:
    "/data/countries/finland/geojson/municipalities.geojson",

  featureProperty: "name",
  promoteId: "name",

  initialView: FINLAND_INITIAL_VIEW,

  answerLabels: {
    densityThreshold: 150,
    initialMaxLabels: 75,
    labelsPerZoom: 100,
  },

  hover: {
    labelProperty: "name",
  },
});
