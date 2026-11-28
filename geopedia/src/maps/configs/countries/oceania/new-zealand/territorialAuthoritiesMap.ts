/**
 * Map configuration for New Zealand's territorial authorities
 * and Auckland local board areas.
 */

import { createMapConfig } from "@/maps/configs/createMapConfig";

import { NEW_ZEALAND_INITIAL_VIEW } from "./constants";

export const newZealandTerritorialAuthoritiesMap = createMapConfig({
  id: "new-zealand-territorial-authorities",
  geojsonUrl:
    "/data/countries/new-zealand/geojson/territorial-authorities.geojson",
  featureProperty: "name",

  promoteId: "admin_id",

  initialView: NEW_ZEALAND_INITIAL_VIEW,

  hover: {
    labelProperty: "name",
  },
});
