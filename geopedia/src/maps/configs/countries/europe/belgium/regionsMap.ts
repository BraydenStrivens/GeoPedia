/**
 * Map configuration for Belgium's administrative regions.
 */

import { createMapConfig } from "@/maps/configs/createMapConfig";

import { BELGIUM_INITIAL_VIEW } from "./constants";

export const belgiumRegionsMap = createMapConfig({
  id: "belgium-regions",
  geojsonUrl: "/data/countries/belgium/geojson/regions.geojson",
  featureProperty: "name",

  promoteId: "admin_id",

  initialView: BELGIUM_INITIAL_VIEW,

  hover: {
    labelProperty: "name",
  },
});
