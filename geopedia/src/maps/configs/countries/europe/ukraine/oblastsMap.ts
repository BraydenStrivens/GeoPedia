/**
 * Map configuration for the oblasts (області) of Ukraine.
 */

import { createMapConfig } from "@/maps/configs/createMapConfig";

import { UKRAINE_INITIAL_VIEW } from "./constants";

export const ukraineOblastsMap = createMapConfig({
  id: "ukraine-oblasts",
  geojsonUrl: "/data/countries/ukraine/geojson/oblasts.geojson",

  featureProperty: "name",
  promoteId: "name",

  initialView: UKRAINE_INITIAL_VIEW,

  hover: {
    labelProperty: "name",
  },
});
