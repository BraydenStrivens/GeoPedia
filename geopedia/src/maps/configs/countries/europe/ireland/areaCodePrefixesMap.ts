/**
 * Map configuration for Ireland's telephone area code prefix regions.
 */

import { createMapConfig } from "@/maps/configs/createMapConfig";

import { IRELAND_INITIAL_VIEW } from "./constants";

export const irelandAreaCodePrefixesMap = createMapConfig({
  id: "ireland-area-code-prefixes",
  geojsonUrl:
    "/data/countries/ireland/geojson/area-code-prefixes.geojson",
  featureProperty: "prefix",

  promoteId: "prefix",

  initialView: IRELAND_INITIAL_VIEW,

  hover: {
    labelProperty: "prefix",
  },
});
