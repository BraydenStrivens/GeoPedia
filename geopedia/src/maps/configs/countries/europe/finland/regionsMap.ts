/**
 * Map configuration for the regions (maakunnat) of Finland.
 */

import { createMapConfig } from "@/maps/configs/createMapConfig";

import { FINLAND_INITIAL_VIEW } from "./constants";

export const finlandRegionsMap = createMapConfig({
  id: "finland-regions",
  geojsonUrl: "/data/countries/finland/geojson/regions.geojson",

  featureProperty: "name",
  promoteId: "name",

  initialView: FINLAND_INITIAL_VIEW,

  hover: {
    labelProperty: "name",
  },
});
