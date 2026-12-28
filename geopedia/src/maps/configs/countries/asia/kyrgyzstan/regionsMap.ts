/**
 * Map configuration for the regions (облустар) of Kyrgyzstan.
 */

import { createMapConfig } from "@/maps/configs/createMapConfig";

import { KYRGYZSTAN_INITIAL_VIEW } from "./constants";

export const kyrgyzstanRegionsMap = createMapConfig({
  id: "kyrgyzstan-regions",
  geojsonUrl: "/data/countries/kyrgyzstan/geojson/regions.geojson",

  featureProperty: "name",
  promoteId: "name",

  initialView: KYRGYZSTAN_INITIAL_VIEW,

  hover: {
    labelProperty: "name",
  },
});
