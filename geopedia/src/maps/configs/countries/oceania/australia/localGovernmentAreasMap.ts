/**
 * Map configuration for Australia's local government areas.
 *
 * Includes local government areas and named unincorporated areas
 * across Australia's states and territories.
 */

import { createMapConfig } from "@/maps/configs/createMapConfig";

import { AUSTRALIA_INITIAL_VIEW } from "./constants";

export const australiaLocalGovernmentAreasMap = createMapConfig({
  id: "australia-local-government-areas",
  geojsonUrl:
    "/data/countries/australia/geojson/local-government-areas.geojson",

  featureProperty: "name",
  promoteId: "admin_id",

  initialView: AUSTRALIA_INITIAL_VIEW,

  answerLabels: {
    densityThreshold: 125,
    initialMaxLabels: 75,
    labelsPerZoom: 100,
  },

  hover: {
    labelProperty: "short_name",
  },
});
