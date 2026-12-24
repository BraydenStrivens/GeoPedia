/**
 * Map configuration for Kazakhstan's street sign region letters.
 */

import { createMapConfig } from "@/maps/configs/createMapConfig";

import { KAZAKHSTAN_INITIAL_VIEW } from "./constants";

export const kazakhstanStreetSignCodesMap = createMapConfig({
  id: "kazakhstan-street-sign-codes",
  geojsonUrl:
    "/data/countries/kazakhstan/geojson/street-sign-codes.geojson",

  featureProperty: "code",
  promoteId: "code",

  initialView: KAZAKHSTAN_INITIAL_VIEW,

  hover: {
    labelProperty: "code",
  },
});
