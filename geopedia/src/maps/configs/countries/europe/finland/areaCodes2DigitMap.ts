/**
 * Map configuration for Finland's 2-digit telephone area code prefixes.
 */

import { createMapConfig } from "@/maps/configs/createMapConfig";

import { FINLAND_INITIAL_VIEW } from "./constants";

export const finlandAreaCodes2DigitMap = createMapConfig({
  id: "finland-area-codes-2-digit",
  geojsonUrl:
    "/data/countries/finland/geojson/area-codes-2-digit.geojson",

  featureProperty: "code",
  promoteId: "code",

  initialView: FINLAND_INITIAL_VIEW,

  hover: {
    labelProperty: "code",
  },
});
