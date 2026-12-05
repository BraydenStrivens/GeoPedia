/**
 * Map configuration for Belgium's full geographic
 * telephone area codes.
 */

import { createMapConfig } from "@/maps/configs/createMapConfig";

import { BELGIUM_INITIAL_VIEW } from "./constants";

export const belgiumAreaCodesMap = createMapConfig({
  id: "belgium-area-codes",
  geojsonUrl: "/data/countries/belgium/geojson/area-codes.geojson",
  featureProperty: "area_code",

  promoteId: "area_code",

  initialView: BELGIUM_INITIAL_VIEW,

  hover: {
    labelProperty: "area_code",
  },
});
