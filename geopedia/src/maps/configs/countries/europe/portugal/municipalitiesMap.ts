/**
 * Map configuration for Portugal's municipalities (municípios/concelhos).
 *
 * Includes municipalities in mainland Portugal, Madeira,
 * and the Azores.
 */

import { createMapConfig } from "@/maps/configs/createMapConfig";

import { PORTUGAL_INITIAL_VIEW } from "./constants";

export const portugalMunicipalitiesMap = createMapConfig({
  id: "portugal-municipalities",
  geojsonUrl:
    "/data/countries/portugal/geojson/municipalities.geojson",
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
