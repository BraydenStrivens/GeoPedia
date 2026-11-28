/**
 * Map configuration for New Zealand's regions
 * and Chatham Islands Territory.
 */

import { createMapConfig } from "@/maps/configs/createMapConfig";

import { NEW_ZEALAND_INITIAL_VIEW } from "./constants";

export const newZealandRegionsMap = createMapConfig({
  id: "new-zealand-regions",
  geojsonUrl: "/data/countries/new-zealand/geojson/regions.geojson",
  featureProperty: "name",

  promoteId: "admin_id",

  initialView: NEW_ZEALAND_INITIAL_VIEW,

  hover: {
    labelProperty: "name",
  },
});
