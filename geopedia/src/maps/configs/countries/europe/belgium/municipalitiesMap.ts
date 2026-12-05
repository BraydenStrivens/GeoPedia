/**
 * Map configuration for Belgium's municipalities.
 */

import { createMapConfig } from "@/maps/configs/createMapConfig";

import { BELGIUM_INITIAL_VIEW } from "./constants";

export const belgiumMunicipalitiesMap = createMapConfig({
  id: "belgium-municipalities",
  geojsonUrl:
    "/data/countries/belgium/geojson/municipalities.geojson",
  featureProperty: "name",

  promoteId: "admin_id",

  initialView: BELGIUM_INITIAL_VIEW,

  answerLabels: {
    densityThreshold: 125,
    initialMaxLabels: 75,
    labelsPerZoom: 100,
  },

  hover: {
    labelProperty: "name",
  },
});
