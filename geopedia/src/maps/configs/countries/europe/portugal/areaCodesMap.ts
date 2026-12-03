/**
 * Map configuration for Portugal's detailed phone code regions.
 *
 * Supports regions associated with multiple phone codes.
 */

import { createMapConfig } from "@/maps/configs/createMapConfig";

import { PORTUGAL_INITIAL_VIEW } from "./constants";

export const portugalAreaCodesMap = createMapConfig({
  id: "portugal-area-codes",
  geojsonUrl: "/data/countries/portugal/geojson/area-codes.geojson",
  featureProperty: "id",

  promoteId: "id",

  initialView: PORTUGAL_INITIAL_VIEW,

  hover: {
    labelProperty: "name",
  },
});
