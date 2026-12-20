/**
 * Map configuration for Russia's licence plate region codes, by federal
 * subject.
 */

import { createMapConfig } from "@/maps/configs/createMapConfig";

import { RUSSIA_INITIAL_VIEW } from "./constants";

export const russiaPlateCodesMap = createMapConfig({
  id: "russia-plate-codes",
  geojsonUrl: "/data/countries/russia/geojson/plate-codes.geojson",

  featureProperty: "name",
  promoteId: "name",

  initialView: RUSSIA_INITIAL_VIEW,

  hover: {
    labelProperty: "name",
  },
});
