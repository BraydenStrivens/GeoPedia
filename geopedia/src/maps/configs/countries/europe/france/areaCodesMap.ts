/**
 * Map configuration for France's detailed geographic telephone
 * area codes.
 *
 * Uses department, arrondissement, and commune boundaries
 * to approximate traditional telephone numbering regions.
 */

import { createMapConfig } from "@/maps/configs/createMapConfig";

import { FRANCE_INITIAL_VIEW } from "./constants";

export const franceAreaCodesMap = createMapConfig({
  id: "france-area-codes",
  geojsonUrl: "/data/countries/france/geojson/area-codes.geojson",
  featureProperty: "id",

  promoteId: "id",

  initialView: FRANCE_INITIAL_VIEW,

  hover: {
    labelProperty: "name",
  },
});
