/**
 * Map configuration for Portugal's civil parishes (freguesias).
 *
 * Uses density-based answer label rendering to accommodate
 * the large number of civil parishes.
 */

import { createMapConfig } from "@/maps/configs/createMapConfig";

import { PORTUGAL_INITIAL_VIEW } from "./constants";

export const portugalCivilParishesMap = createMapConfig({
  id: "portugal-civil-parishes",
  geojsonUrl:
    "/data/countries/portugal/geojson/civil-parishes.geojson",
  featureProperty: "name",

  promoteId: "admin_id",

  initialView: PORTUGAL_INITIAL_VIEW,

  answerLabels: {
    densityThreshold: 125,
    initialMaxLabels: 75,
    labelsPerZoom: 100,
  },

  hover: {
    labelProperty: "name",
  },
});
