/**
 * Map configuration for Iceland's statistical regions.
 */

import { createMapConfig } from "@/maps/configs/createMapConfig";

import { ICELAND_INITIAL_VIEW } from "./constants";

export const icelandRegionsMap = createMapConfig({
  id: "iceland-regions",
  geojsonUrl: "/data/countries/iceland/geojson/regions.geojson",
  featureProperty: "name",

  promoteId: "admin_id",

  initialView: ICELAND_INITIAL_VIEW,

  hover: {
    labelProperty: "name",
  },
});
