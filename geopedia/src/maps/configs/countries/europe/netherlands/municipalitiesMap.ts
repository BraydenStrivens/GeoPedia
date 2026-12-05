/**
 * Map configuration for the Netherlands' municipalities.
 */

import { createMapConfig } from "@/maps/configs/createMapConfig";

import { NETHERLANDS_INITIAL_VIEW } from "./constants";

export const netherlandsMunicipalitiesMap = createMapConfig({
  id: "netherlands-municipalities",
  geojsonUrl:
    "/data/countries/netherlands/geojson/municipalities.geojson",
  featureProperty: "name",

  promoteId: "admin_id",

  initialView: NETHERLANDS_INITIAL_VIEW,

  answerLabels: {
    densityThreshold: 125,
    initialMaxLabels: 75,
    labelsPerZoom: 100,
  },

  hover: {
    labelProperty: "name",
  },
});
