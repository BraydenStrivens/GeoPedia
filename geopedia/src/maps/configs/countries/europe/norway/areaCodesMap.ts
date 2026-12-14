/**
 * Map configuration for Norway's telephone area codes.
 */

import { createMapConfig } from "@/maps/configs/createMapConfig";

import { NORWAY_INITIAL_VIEW } from "./constants";

export const norwayAreaCodesMap = createMapConfig({
  id: "norway-area-codes",
  geojsonUrl: "/data/countries/norway/geojson/area-codes.geojson",

  featureProperty: "code",
  promoteId: "code",

  initialView: NORWAY_INITIAL_VIEW,

  hover: {
    labelProperty: "code",
  },
});
