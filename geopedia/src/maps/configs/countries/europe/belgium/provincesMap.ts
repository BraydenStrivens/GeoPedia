/**
 * Map configuration for Belgium's provinces and
 * the Brussels-Capital Region.
 */

import { createMapConfig } from "@/maps/configs/createMapConfig";

import { BELGIUM_INITIAL_VIEW } from "./constants";

export const belgiumProvincesMap = createMapConfig({
  id: "belgium-provinces",
  geojsonUrl: "/data/countries/belgium/geojson/provinces.geojson",
  featureProperty: "name",

  promoteId: "admin_id",

  initialView: BELGIUM_INITIAL_VIEW,

  hover: {
    labelProperty: "name",
  },
});
