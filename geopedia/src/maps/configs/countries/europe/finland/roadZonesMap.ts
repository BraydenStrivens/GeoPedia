/**
 * Map configuration for Finland's regional and connecting road numbering zones.
 */

import { createMapConfig } from "@/maps/configs/createMapConfig";

import { FINLAND_INITIAL_VIEW } from "./constants";

export const finlandRoadZonesMap = createMapConfig({
  id: "finland-road-zones",
  geojsonUrl: "/data/countries/finland/geojson/road-zones.geojson",

  featureProperty: "zone",
  promoteId: "zone",

  initialView: FINLAND_INITIAL_VIEW,

  hover: {
    labelProperty: "zone",
  },
});
