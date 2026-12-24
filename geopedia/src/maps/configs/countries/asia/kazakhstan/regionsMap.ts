/**
 * Map configuration for the regions (облыстар) of Kazakhstan.
 */

import { createMapConfig } from "@/maps/configs/createMapConfig";

import { KAZAKHSTAN_INITIAL_VIEW } from "./constants";

export const kazakhstanRegionsMap = createMapConfig({
  id: "kazakhstan-regions",
  geojsonUrl: "/data/countries/kazakhstan/geojson/regions.geojson",

  featureProperty: "name",
  promoteId: "name",

  initialView: KAZAKHSTAN_INITIAL_VIEW,

  hover: {
    labelProperty: "name",
  },
});
