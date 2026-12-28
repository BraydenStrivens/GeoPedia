/**
 * Map configuration for the districts (райондор) of Kyrgyzstan.
 */

import { createMapConfig } from "@/maps/configs/createMapConfig";

import { KYRGYZSTAN_INITIAL_VIEW } from "./constants";

export const kyrgyzstanDistrictsMap = createMapConfig({
  id: "kyrgyzstan-districts",
  geojsonUrl: "/data/countries/kyrgyzstan/geojson/districts.geojson",

  featureProperty: "name",
  promoteId: "name",

  initialView: KYRGYZSTAN_INITIAL_VIEW,

  hover: {
    labelProperty: "name",
  },
});
