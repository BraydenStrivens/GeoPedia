/**
 * Map configuration for Spain's autonomous communities and cities.
 */

import { createMapConfig } from "@/maps/configs/createMapConfig";

import { SPAIN_INITIAL_VIEW } from "./constants";

export const spainAutonomousCommunitiesMap = createMapConfig({
  id: "spain-autonomous-communities",
  geojsonUrl:
    "/data/countries/spain/geojson/autonomous-communities.geojson",
  featureProperty: "name",

  promoteId: "admin_id",

  initialView: SPAIN_INITIAL_VIEW,

  hover: {
    labelProperty: "name",
  },
});
