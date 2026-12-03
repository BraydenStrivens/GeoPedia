/**
 * Map configuration for Spain's provinces and autonomous cities.
 */

import { createMapConfig } from "@/maps/configs/createMapConfig";

import { SPAIN_INITIAL_VIEW } from "./constants";

export const spainProvincesMap = createMapConfig({
  id: "spain-provinces",
  geojsonUrl: "/data/countries/spain/geojson/provinces.geojson",
  featureProperty: "name",

  promoteId: "admin_id",

  initialView: SPAIN_INITIAL_VIEW,

  hover: {
    labelProperty: "name",
  },
});
