/**
 * Map configuration for the municipal districts and equivalent
 * administrative areas of Ireland.
 */

import { createMapConfig } from "@/maps/configs/createMapConfig";

import { IRELAND_INITIAL_VIEW } from "./constants";

export const irelandMunicipalDistrictsMap = createMapConfig({
  id: "ireland-municipal-districts",
  geojsonUrl:
    "/data/countries/ireland/geojson/municipal-districts.geojson",
  featureProperty: "name",
  promoteId: "admin_id",
  initialView: IRELAND_INITIAL_VIEW,
  answerLabels: {
    densityThreshold: 125,
    initialMaxLabels: 75,
    labelsPerZoom: 100,
  },
  hover: {
    labelProperty: "name",
  },
});
