/**
 * Map configuration for Finland's telephone area codes.
 */

import { createMapConfig } from "@/maps/configs/createMapConfig";

import { FINLAND_INITIAL_VIEW } from "./constants";

export const finlandAreaCodesMap = createMapConfig({
  id: "finland-area-codes",
  geojsonUrl: "/data/countries/finland/geojson/area-codes.geojson",

  featureProperty: "code",
  promoteId: "code",

  initialView: FINLAND_INITIAL_VIEW,

  hover: {
    labelProperty: "code",
  },
});
