/**
 * Map configuration for Belgium's one-digit
 * geographic telephone area code prefixes.
 */

import { createMapConfig } from "@/maps/configs/createMapConfig";

import { BELGIUM_INITIAL_VIEW } from "./constants";

export const belgiumAreaCodePrefixesMap = createMapConfig({
  id: "belgium-area-code-prefixes",
  geojsonUrl:
    "/data/countries/belgium/geojson/area-code-prefixes.geojson",
  featureProperty: "area_code",

  promoteId: "area_code",

  initialView: BELGIUM_INITIAL_VIEW,

  hover: {
    labelProperty: "area_code",
  },
});
