/**
 * Map configuration for New Zealand's geographic phone codes.
 *
 * Phone code boundaries are approximated using regional
 * and territorial authority boundaries.
 */

import { createMapConfig } from "@/maps/configs/createMapConfig";

import { NEW_ZEALAND_INITIAL_VIEW } from "./constants";

export const newZealandAreaCodesMap = createMapConfig({
  id: "new-zealand-area-codes",
  geojsonUrl:
    "/data/countries/new-zealand/geojson/area-codes.geojson",
  featureProperty: "area_code",

  promoteId: "area_code",

  initialView: NEW_ZEALAND_INITIAL_VIEW,

  hover: {
    labelProperty: "area_code",
  },
});
