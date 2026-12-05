/**
 * Map configuration for the Netherlands' provinces.
 */

import { createMapConfig } from "@/maps/configs/createMapConfig";

import { NETHERLANDS_INITIAL_VIEW } from "./constants";

export const netherlandsProvincesMap = createMapConfig({
  id: "netherlands-provinces",
  geojsonUrl: "/data/countries/netherlands/geojson/provinces.geojson",
  featureProperty: "name",

  promoteId: "admin_id",

  initialView: NETHERLANDS_INITIAL_VIEW,

  hover: {
    labelProperty: "name",
  },
});
