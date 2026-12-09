/**
 * Map configuration for the Electoral Divisions of Ireland.
 */

import { createMapConfig } from "@/maps/configs/createMapConfig";

import { IRELAND_INITIAL_VIEW } from "./constants";

export const irelandElectoralDivisionsMap = createMapConfig({
  id: "ireland-electoral-divisions",
  geojsonUrl:
    "/data/countries/ireland/geojson/electoral-divisions.geojson",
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
