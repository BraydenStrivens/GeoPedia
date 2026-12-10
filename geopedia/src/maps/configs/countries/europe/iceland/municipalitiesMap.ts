/**
 * Map configuration for Iceland's municipalities.
 */

import { createMapConfig } from "@/maps/configs/createMapConfig";

import { ICELAND_INITIAL_VIEW } from "./constants";

export const icelandMunicipalitiesMap = createMapConfig({
  id: "iceland-municipalities",
  geojsonUrl:
    "/data/countries/iceland/geojson/municipalities.geojson",
  featureProperty: "name",

  promoteId: "admin_id",

  initialView: ICELAND_INITIAL_VIEW,

  hover: {
    labelProperty: "name",
  },
});
