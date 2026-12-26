/**
 * Map configuration for the districts (sums) of Mongolia.
 */

import { createMapConfig } from "@/maps/configs/createMapConfig";

import { MONGOLIA_INITIAL_VIEW } from "./constants";

export const mongoliaDistrictsMap = createMapConfig({
  id: "mongolia-districts",
  geojsonUrl: "/data/countries/mongolia/geojson/districts.geojson",

  featureProperty: "name",
  promoteId: "name",

  initialView: MONGOLIA_INITIAL_VIEW,

  answerLabels: {
    densityThreshold: 150,
    initialMaxLabels: 75,
    labelsPerZoom: 100,
  },

  hover: {
    labelProperty: "name",
  },
});
