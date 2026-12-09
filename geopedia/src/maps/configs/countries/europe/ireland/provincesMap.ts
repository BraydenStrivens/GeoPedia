/**
 * Map configuration for the provinces of Ireland.
 */

import { createMapConfig } from "@/maps/configs/createMapConfig";

import { IRELAND_INITIAL_VIEW } from "./constants";

export const irelandProvincesMap = createMapConfig({
  id: "ireland-provinces",
  geojsonUrl: "/data/countries/ireland/geojson/provinces.geojson",
  featureProperty: "name",
  promoteId: "admin_id",
  initialView: IRELAND_INITIAL_VIEW,
  hover: {
    labelProperty: "name",
  },
});
