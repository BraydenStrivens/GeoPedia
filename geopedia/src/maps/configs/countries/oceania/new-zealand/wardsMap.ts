/**
 * Map configuration for New Zealand's electoral wards.
 *
 * Answer label density is limited at lower zoom levels
 * to reduce clutter when displaying all 232 wards.
 */

import { createMapConfig } from "@/maps/configs/createMapConfig";

import { NEW_ZEALAND_INITIAL_VIEW } from "./constants";

export const newZealandWardsMap = createMapConfig({
  id: "new-zealand-wards",
  geojsonUrl: "/data/countries/new-zealand/geojson/wards.geojson",
  featureProperty: "name",

  promoteId: "admin_id",

  initialView: NEW_ZEALAND_INITIAL_VIEW,

  answerLabels: {
    densityThreshold: 125,
    initialMaxLabels: 75,
    labelsPerZoom: 100,
  },

  hover: {
    labelProperty: "name",
  },
});
