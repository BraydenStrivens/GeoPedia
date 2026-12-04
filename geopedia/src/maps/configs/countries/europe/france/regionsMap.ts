/**
 * Map configuration for France's regions.
 */

import { createMapConfig } from "@/maps/configs/createMapConfig";

import { FRANCE_INITIAL_VIEW } from "./constants";

export const franceRegionsMap = createMapConfig({
  id: "france-regions",
  geojsonUrl: "/data/countries/france/geojson/regions.geojson",
  featureProperty: "name",

  promoteId: "admin_id",

  initialView: FRANCE_INITIAL_VIEW,

  hover: {
    labelProperty: "name",
  },
});
