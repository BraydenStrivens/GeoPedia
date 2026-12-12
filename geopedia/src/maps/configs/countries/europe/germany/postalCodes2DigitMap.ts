import { createMapConfig } from "@/maps/configs/createMapConfig";

import { GERMANY_INITIAL_VIEW } from "./constants";

export const germanyPostalCodes2DigitMap = createMapConfig({
  id: "germany-postal-codes-2-digit",
  geojsonUrl:
    "/data/countries/germany/geojson/postal-codes-2-digit.geojson",

  featureProperty: "code",
  promoteId: "code",

  initialView: GERMANY_INITIAL_VIEW,

  hover: {
    labelProperty: "code",
  },
});
