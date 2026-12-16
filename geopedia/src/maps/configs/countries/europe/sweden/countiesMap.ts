/**
 * Map configuration for the counties (län) of Sweden.
 */

import { createMapConfig } from "@/maps/configs/createMapConfig";

import { SWEDEN_INITIAL_VIEW } from "./constants";

export const swedenCountiesMap = createMapConfig({
  id: "sweden-counties",
  geojsonUrl: "/data/countries/sweden/geojson/counties.geojson",

  featureProperty: "name",
  promoteId: "name",

  initialView: SWEDEN_INITIAL_VIEW,

  hover: {
    labelProperty: "name",
  },
});
