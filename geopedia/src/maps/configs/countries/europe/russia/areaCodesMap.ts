/**
 * Map configuration for Russia's full telephone area codes (Moscow's zone accepts 495, 498 and 499).
 */

import { createMapConfig } from "@/maps/configs/createMapConfig";

import { RUSSIA_INITIAL_VIEW } from "./constants";

export const russiaAreaCodesMap = createMapConfig({
  id: "russia-area-codes",
  geojsonUrl: "/data/countries/russia/geojson/area-codes.geojson",

  featureProperty: "id",
  promoteId: "id",

  initialView: RUSSIA_INITIAL_VIEW,

  hover: {
    labelProperty: "name",
  },
});
