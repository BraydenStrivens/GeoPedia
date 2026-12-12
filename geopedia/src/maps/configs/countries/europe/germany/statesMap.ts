/**
 * Map configuration for the federal states of Germany.
 */

import { createMapConfig } from "@/maps/configs/createMapConfig";

import { GERMANY_INITIAL_VIEW } from "./constants";

export const germanyStatesMap = createMapConfig({
  id: "germany-states",
  geojsonUrl: "/data/countries/germany/geojson/states.geojson",

  featureProperty: "name",
  promoteId: "name",

  initialView: GERMANY_INITIAL_VIEW,

  hover: {
    labelProperty: "name",
  },
});
