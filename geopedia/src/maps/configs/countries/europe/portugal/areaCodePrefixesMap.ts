/**
 * Map configuration for Portugal's two-digit phone code prefixes.
 */

import { createMapConfig } from "@/maps/configs/createMapConfig";

import { PORTUGAL_INITIAL_VIEW } from "./constants";

export const portugalAreaCodePrefixesMap = createMapConfig({
  id: "portugal-area-code-prefixes",
  geojsonUrl:
    "/data/countries/portugal/geojson/area-code-prefixes.geojson",
  featureProperty: "area_code",

  promoteId: "area_code",

  initialView: PORTUGAL_INITIAL_VIEW,

  hover: {
    labelProperty: "area_code",
  },
});
