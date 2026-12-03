/**
 * Map configuration for Spain's provincial road prefixes.
 *
 * Includes provinces and individual island groups with associated
 * road prefixes. Island provinces are divided into separate geographic
 * features to support island-specific road prefixes.
 */

import { createMapConfig } from "@/maps/configs/createMapConfig";

import { SPAIN_INITIAL_VIEW } from "./constants";

export const spainProvincialRoadPrefixesMap = createMapConfig({
  id: "spain-provincial-road-prefixes",
  geojsonUrl:
    "/data/countries/spain/geojson/provincial-road-prefixes.geojson",
  featureProperty: "name",

  promoteId: "id",

  initialView: SPAIN_INITIAL_VIEW,

  hover: {
    labelProperty: "name",
  },
});
