/**
 * Map configuration for the sub-regions (seutukunnat) of Finland.
 */

import { createMapConfig } from "@/maps/configs/createMapConfig";

import { FINLAND_INITIAL_VIEW } from "./constants";

export const finlandSubRegionsMap = createMapConfig({
  id: "finland-sub-regions",
  geojsonUrl: "/data/countries/finland/geojson/sub-regions.geojson",

  featureProperty: "name",
  promoteId: "name",

  initialView: FINLAND_INITIAL_VIEW,

  hover: {
    labelProperty: "name",
  },
});
