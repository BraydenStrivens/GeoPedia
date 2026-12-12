import { createMapConfig } from "@/maps/configs/createMapConfig";

import { GERMANY_INITIAL_VIEW } from "./constants";

export const germanyPostalCodesMap = createMapConfig({
  id: "germany-postal-codes",
  geojsonUrl: "/data/countries/germany/geojson/postal-codes.geojson",

  featureProperty: "code",
  promoteId: "code",

  initialView: GERMANY_INITIAL_VIEW,

  answerLabels: {
    densityThreshold: 150,
    initialMaxLabels: 75,
    labelsPerZoom: 100,
  },

  hover: {
    labelProperty: "code",
  },
});
