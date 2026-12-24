/**
 * Map configuration for the districts (аудандар) of Kazakhstan.
 */

import { createMapConfig } from "@/maps/configs/createMapConfig";

import { KAZAKHSTAN_INITIAL_VIEW } from "./constants";

export const kazakhstanDistrictsMap = createMapConfig({
  id: "kazakhstan-districts",
  geojsonUrl: "/data/countries/kazakhstan/geojson/districts.geojson",

  featureProperty: "name",
  promoteId: "name",

  initialView: KAZAKHSTAN_INITIAL_VIEW,

  answerLabels: {
    densityThreshold: 150,
    initialMaxLabels: 75,
    labelsPerZoom: 100,
  },

  hover: {
    labelProperty: "name",
  },
});
