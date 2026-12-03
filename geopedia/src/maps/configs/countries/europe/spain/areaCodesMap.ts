/**
 * Map configuration for Spain's geographic telephone area codes.
 *
 * Includes two-digit and three-digit area codes, with provinces
 * and autonomous cities sharing an area code dissolved into
 * a single geographic feature.
 */

import { createMapConfig } from "@/maps/configs/createMapConfig";

import { SPAIN_INITIAL_VIEW } from "./constants";

export const spainAreaCodesMap = createMapConfig({
  id: "spain-area-codes",
  geojsonUrl: "/data/countries/spain/geojson/area-codes.geojson",
  featureProperty: "area_code",

  promoteId: "area_code",

  initialView: SPAIN_INITIAL_VIEW,

  hover: {
    labelProperty: "name",
  },
});
