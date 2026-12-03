/**
 * Map configuration for Spain's INE comarcas.
 */

import { createMapConfig } from "@/maps/configs/createMapConfig";

import { SPAIN_INITIAL_VIEW } from "./constants";

export const spainComarcasMap = createMapConfig({
  id: "spain-comarcas",
  geojsonUrl: "/data/countries/spain/geojson/comarcas.geojson",
  featureProperty: "name",

  promoteId: "admin_id",

  initialView: SPAIN_INITIAL_VIEW,

  answerLabels: {
    densityThreshold: 125,
    initialMaxLabels: 75,
    labelsPerZoom: 100,
  },

  hover: {
    labelProperty: "name",
  },
});
