/**
 * Map configuration for Australia's six states and two major territories.
 *
 * Excludes external territories and incorporates Jervis Bay Territory
 * into New South Wales for quiz purposes.
 */

import { createMapConfig } from "@/maps/configs/createMapConfig";

import { AUSTRALIA_INITIAL_VIEW } from "./constants";

export const australiaStatesMap = createMapConfig({
  id: "australia-states",
  geojsonUrl: "/data/countries/australia/geojson/states.geojson",

  featureProperty: "name",
  promoteId: "admin_id",

  initialView: AUSTRALIA_INITIAL_VIEW,

  hover: {
    labelProperty: "name",
  },
});
