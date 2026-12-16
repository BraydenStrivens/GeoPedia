/**
 * Map configuration for Sweden's 3-digit primary county road (primär länsväg) numbering zones.
 */

import { createMapConfig } from "@/maps/configs/createMapConfig";

import { SWEDEN_INITIAL_VIEW } from "./constants";

export const swedenRegionalRoadZonesMap = createMapConfig({
  id: "sweden-regional-road-zones",
  geojsonUrl:
    "/data/countries/sweden/geojson/regional-road-zones.geojson",

  featureProperty: "zone",
  promoteId: "zone",

  initialView: SWEDEN_INITIAL_VIEW,

  hover: {
    labelProperty: "zone",
  },
});
