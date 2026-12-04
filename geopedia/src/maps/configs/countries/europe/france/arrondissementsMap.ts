/**
 * Map configuration for France's arrondissements.
 *
 * Uses density-aware answer labels to reduce visual clutter.
 */

import { createMapConfig } from "@/maps/configs/createMapConfig";

import { FRANCE_INITIAL_VIEW } from "./constants";

export const franceArrondissementsMap = createMapConfig({
  id: "france-arrondissements",
  geojsonUrl:
    "/data/countries/france/geojson/arrondissements.geojson",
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
