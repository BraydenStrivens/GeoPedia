/**
 * Map configuration for the local authority districts
 * of the United Kingdom.
 */

import { createMapConfig } from "@/maps/configs/createMapConfig";

import { UNITED_KINGDOM_INITIAL_VIEW } from "./constants";

export const unitedKingdomLocalAuthorityDistrictsMap =
  createMapConfig({
    id: "united-kingdom-local-authority-districts",
    geojsonUrl:
      "/data/countries/united-kingdom/geojson/local-authority-districts.geojson",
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
