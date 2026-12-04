/**
 * Map configuration for France's five geographic telephone zones.
 */

import { createMapConfig } from "@/maps/configs/createMapConfig";

import { FRANCE_INITIAL_VIEW } from "./constants";

export const franceAreaCodePrefixesMap = createMapConfig({
  id: "france-area-code-prefixes",
  geojsonUrl:
    "/data/countries/france/geojson/area-code-prefixes.geojson",
  featureProperty: "area_code",

  promoteId: "area_code",

  initialView: FRANCE_INITIAL_VIEW,

  hover: {
    labelProperty: "area_code",
  },
});
