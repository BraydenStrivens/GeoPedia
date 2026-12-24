/**
 * Map configuration for Kazakhstan's full telephone area codes (Ulytau accepts 710 and 721).
 */

import { createMapConfig } from "@/maps/configs/createMapConfig";

import { KAZAKHSTAN_INITIAL_VIEW } from "./constants";

export const kazakhstanAreaCodesMap = createMapConfig({
  id: "kazakhstan-area-codes",
  geojsonUrl: "/data/countries/kazakhstan/geojson/area-codes.geojson",

  featureProperty: "id",
  promoteId: "id",

  initialView: KAZAKHSTAN_INITIAL_VIEW,

  hover: {
    labelProperty: "name",
  },
});
