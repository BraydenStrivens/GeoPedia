/**
 * Map configuration for Spain's autonomous community road prefixes.
 *
 * Includes only autonomous communities with associated road prefixes.
 */

import { createMapConfig } from "@/maps/configs/createMapConfig";

import { SPAIN_INITIAL_VIEW } from "./constants";

export const spainAutonomousCommunityRoadPrefixesMap =
  createMapConfig({
    id: "spain-autonomous-community-road-prefixes",
    geojsonUrl:
      "/data/countries/spain/geojson/autonomous-community-road-prefixes.geojson",
    featureProperty: "name",

    promoteId: "id",

    initialView: SPAIN_INITIAL_VIEW,

    hover: {
      labelProperty: "name",
    },
  });
