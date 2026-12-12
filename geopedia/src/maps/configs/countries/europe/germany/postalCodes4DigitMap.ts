import { createMapConfig } from "@/maps/configs/createMapConfig";

import { GERMANY_INITIAL_VIEW } from "./constants";

export const germanyPostalCodes4DigitMap = createMapConfig({
  id: "germany-postal-codes-4-digit",
  geojsonUrl:
    "/data/countries/germany/geojson/postal-codes-4-digit.geojson",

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
