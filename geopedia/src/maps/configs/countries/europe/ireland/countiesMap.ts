/**
 * Map configuration for the traditional counties of Ireland.
 */

import { createMapConfig } from "@/maps/configs/createMapConfig";

import { IRELAND_INITIAL_VIEW } from "./constants";

export const irelandCountiesMap = createMapConfig({
  id: "ireland-counties",
  geojsonUrl: "/data/countries/ireland/geojson/counties.geojson",
  featureProperty: "name",
  promoteId: "admin_id",
  initialView: IRELAND_INITIAL_VIEW,
  hover: {
    labelProperty: "name",
  },
});
