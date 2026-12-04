/**
 * Map configuration for France's departments.
 *
 * Uses department numbers as stable administrative identifiers.
 */

import { createMapConfig } from "@/maps/configs/createMapConfig";

import { FRANCE_INITIAL_VIEW } from "./constants";

export const franceDepartmentsMap = createMapConfig({
  id: "france-departments",
  geojsonUrl: "/data/countries/france/geojson/departments.geojson",
  featureProperty: "name",

  promoteId: "admin_id",

  initialView: FRANCE_INITIAL_VIEW,

  hover: {
    labelProperty: "name",
  },
});
