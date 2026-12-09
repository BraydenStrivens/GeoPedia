/**
 * Map configuration for the counties and unitary authorities
 * of the United Kingdom.
 */

import { createMapConfig } from "@/maps/configs/createMapConfig";

import { UNITED_KINGDOM_INITIAL_VIEW } from "./constants";

export const unitedKingdomCountiesUnitaryAuthoritiesMap =
  createMapConfig({
    id: "united-kingdom-counties-unitary-authorities",
    geojsonUrl:
      "/data/countries/united-kingdom/geojson/counties-unitary-authorities.geojson",
    featureProperty: "name",

    promoteId: "admin_id",

    initialView: UNITED_KINGDOM_INITIAL_VIEW,

    answerLabels: {
      densityThreshold: 125,
      initialMaxLabels: 75,
      labelsPerZoom: 100,
    },

    hover: {
      labelProperty: "name",
    },
  });
