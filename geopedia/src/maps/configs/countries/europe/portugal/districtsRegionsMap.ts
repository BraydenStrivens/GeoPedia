/**
 * Map configuration for Portugal's districts and autonomous regions.
 *
 * Includes the 18 mainland districts and the autonomous
 * regions of Madeira and the Azores.
 */

import { createMapConfig } from "@/maps/configs/createMapConfig";

import { PORTUGAL_INITIAL_VIEW } from "./constants";

export const portugalDistrictsRegionsMap = createMapConfig({
  id: "portugal-districts-regions",
  geojsonUrl:
    "/data/countries/portugal/geojson/districts-regions.geojson",
  featureProperty: "name",

  promoteId: "admin_id",

  initialView: PORTUGAL_INITIAL_VIEW,

  hover: {
    labelProperty: "name",
  },
});
