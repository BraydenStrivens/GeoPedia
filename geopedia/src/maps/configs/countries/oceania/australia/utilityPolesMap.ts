/**
 * Map configuration for Australia's utility pole regions.
 *
 * Features use admin_id as their stable map identity.
 * Each feature contains a utility_pole_ids array associating
 * it with multiple image-based quiz questions.
 *
 * New South Wales and the Australian Capital Territory
 * are excluded from this map.
 */

import { createMapConfig } from "@/maps/configs/createMapConfig";

import { AUSTRALIA_INITIAL_VIEW } from "./constants";

export const australiaUtilityPolesMap = createMapConfig({
  id: "australia-utility-poles",
  geojsonUrl:
    "/data/countries/australia/geojson/utility-poles.geojson",

  featureProperty: "admin_id",
  promoteId: "admin_id",

  initialView: AUSTRALIA_INITIAL_VIEW,

  hover: {
    labelProperty: "name",
  },
});
