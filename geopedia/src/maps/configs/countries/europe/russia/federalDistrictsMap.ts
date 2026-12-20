/**
 * Map configuration for the federal districts (федеральные округа) of Russia.
 */

import { createMapConfig } from "@/maps/configs/createMapConfig";

import { RUSSIA_INITIAL_VIEW } from "./constants";

export const russiaFederalDistrictsMap = createMapConfig({
  id: "russia-federal-districts",
  geojsonUrl:
    "/data/countries/russia/geojson/federal-districts.geojson",

  featureProperty: "name",
  promoteId: "name",

  initialView: RUSSIA_INITIAL_VIEW,

  hover: {
    labelProperty: "name",
  },
});
