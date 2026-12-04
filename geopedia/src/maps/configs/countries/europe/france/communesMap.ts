/**
 * Map configuration for France's communes.
 *
 * Uses density-aware answer labels to manage the large
 * number of administrative features.
 */

import { createMapConfig } from "@/maps/configs/createMapConfig";

import { FRANCE_INITIAL_VIEW } from "./constants";

export const franceCommunesMap = createMapConfig({
  id: "france-communes",
  geojsonUrl: "/data/countries/france/geojson/communes.geojson",
  featureProperty: "name",

  promoteId: "admin_id",

  initialView: FRANCE_INITIAL_VIEW,

  answerLabels: {
    densityThreshold: 125,
    initialMaxLabels: 75,
    labelsPerZoom: 100,
  },

  hover: {
    labelProperty: "name",
  },
});
