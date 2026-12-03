/**
 * Map configuration for Spain's two-digit area code prefixes.
 *
 * Provincial geometries are dissolved by their corresponding
 * two-digit geographic telephone area code prefix.
 */

import { createMapConfig } from "@/maps/configs/createMapConfig";

import { SPAIN_INITIAL_VIEW } from "./constants";

export const spainAreaCodePrefixesMap = createMapConfig({
  id: "spain-area-code-prefixes",
  geojsonUrl:
    "/data/countries/spain/geojson/area-code-prefixes.geojson",
  featureProperty: "area_code",

  promoteId: "area_code",

  initialView: SPAIN_INITIAL_VIEW,

  hover: {
    labelProperty: "area_code",
  },
});
