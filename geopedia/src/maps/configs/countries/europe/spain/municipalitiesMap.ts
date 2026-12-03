/**
 * Map configuration for Spain's municipalities.
 *
 * Uses adaptive answer-label density to accommodate the large
 * number of geographic features.
 */

import { createMapConfig } from "@/maps/configs/createMapConfig";

import { SPAIN_INITIAL_VIEW } from "./constants";

export const spainMunicipalitiesMap = createMapConfig({
  id: "spain-municipalities",
  geojsonUrl: "/data/countries/spain/geojson/municipalities.geojson",
  featureProperty: "name",

  promoteId: "admin_id",

  initialView: SPAIN_INITIAL_VIEW,

  answerLabels: {
    densityThreshold: 125,
    initialMaxLabels: 75,
    labelsPerZoom: 100,
  },

  hover: {
    labelProperty: "name",
  },
});
