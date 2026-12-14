import { createMapConfig } from "@/maps/configs/createMapConfig";

import { NORWAY_INITIAL_VIEW } from "./constants";

export const norwayPostReformMunicipalitiesMap = createMapConfig({
  id: "norway-post-reform-municipalities",
  geojsonUrl:
    "/data/countries/norway/geojson/post-reform-municipalities.geojson",

  featureProperty: "name",
  promoteId: "name",

  initialView: NORWAY_INITIAL_VIEW,

  answerLabels: {
    densityThreshold: 150,
    initialMaxLabels: 75,
    labelsPerZoom: 100,
  },

  hover: {
    labelProperty: "name",
  },
});
