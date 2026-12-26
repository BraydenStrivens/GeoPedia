/**
 * Map configuration for the provinces (аймгууд) of Mongolia.
 */

import { createMapConfig } from "@/maps/configs/createMapConfig";

import { MONGOLIA_INITIAL_VIEW } from "./constants";

export const mongoliaProvincesMap = createMapConfig({
  id: "mongolia-provinces",
  geojsonUrl: "/data/countries/mongolia/geojson/provinces.geojson",

  featureProperty: "name",
  promoteId: "name",

  initialView: MONGOLIA_INITIAL_VIEW,

  hover: {
    labelProperty: "name",
  },
});
