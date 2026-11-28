/**
 * Map configuration for Australia's states and territories.
 *
 * Includes the six states, three internal territories,
 * and three external territories represented in the source dataset.
 */

import { createMapConfig } from "@/maps/configs/createMapConfig";

import { AUSTRALIA_INITIAL_VIEW } from "./constants";

export const australiaStatesTerritoriesMap = createMapConfig({
  id: "australia-states-territories",
  geojsonUrl:
    "/data/countries/australia/geojson/states-territories.geojson",

  featureProperty: "name",
  promoteId: "admin_id",

  initialView: AUSTRALIA_INITIAL_VIEW,

  hover: {
    labelProperty: "name",
  },
});
