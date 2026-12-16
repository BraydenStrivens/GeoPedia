/**
 * Map configuration for Sweden's 2-digit national road (riksväg) numbering zones.
 */

import { createMapConfig } from "@/maps/configs/createMapConfig";

import { SWEDEN_INITIAL_VIEW } from "./constants";

export const swedenNationalRoadZonesMap = createMapConfig({
  id: "sweden-national-road-zones",
  geojsonUrl:
    "/data/countries/sweden/geojson/national-road-zones.geojson",

  featureProperty: "zone",
  promoteId: "zone",

  initialView: SWEDEN_INITIAL_VIEW,

  hover: {
    labelProperty: "zone",
  },
});
