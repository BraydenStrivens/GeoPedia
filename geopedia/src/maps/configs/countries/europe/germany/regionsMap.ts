/**
 * Map configuration for the administrative regions of Germany.
 */

import { createMapConfig } from "@/maps/configs/createMapConfig";

import { GERMANY_INITIAL_VIEW } from "./constants";

export const germanyRegionsMap = createMapConfig({
  id: "germany-regions",
  geojsonUrl: "/data/countries/germany/geojson/regions.geojson",

  featureProperty: "name",
  promoteId: "name",

  initialView: GERMANY_INITIAL_VIEW,

  hover: {
    labelProperty: "name",
  },
});
