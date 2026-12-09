/**
 * Map configuration for Ireland's geographic telephone area codes.
 */

import { createMapConfig } from "@/maps/configs/createMapConfig";

import { IRELAND_INITIAL_VIEW } from "./constants";

export const irelandAreaCodesMap = createMapConfig({
  id: "ireland-area-codes",
  geojsonUrl: "/data/countries/ireland/geojson/area-codes.geojson",
  featureProperty: "area_code",

  promoteId: "area_code",

  initialView: IRELAND_INITIAL_VIEW,

  hover: {
    labelProperty: "area_code",
  },
});
