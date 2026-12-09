/**
 * Map configuration for the local authority areas of Ireland.
 */

import { createMapConfig } from "@/maps/configs/createMapConfig";

import { IRELAND_INITIAL_VIEW } from "./constants";

export const irelandLocalAuthoritiesMap = createMapConfig({
  id: "ireland-local-authorities",
  geojsonUrl:
    "/data/countries/ireland/geojson/local-authorities.geojson",
  featureProperty: "name",
  promoteId: "admin_id",
  initialView: IRELAND_INITIAL_VIEW,
  hover: {
    labelProperty: "name",
  },
});
