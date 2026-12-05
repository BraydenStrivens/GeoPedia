/**
 * Map configuration for Belgium's administrative arrondissements.
 */

import { createMapConfig } from "@/maps/configs/createMapConfig";

import { BELGIUM_INITIAL_VIEW } from "./constants";

export const belgiumArrondissementsMap = createMapConfig({
  id: "belgium-arrondissements",
  geojsonUrl:
    "/data/countries/belgium/geojson/arrondissements.geojson",
  featureProperty: "name",

  promoteId: "admin_id",

  initialView: BELGIUM_INITIAL_VIEW,

  hover: {
    labelProperty: "name",
  },
});
