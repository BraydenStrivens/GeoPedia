/**
 * Map configuration for the Local Electoral Areas of Ireland.
 */

import { createMapConfig } from "@/maps/configs/createMapConfig";

import { IRELAND_INITIAL_VIEW } from "./constants";

export const irelandLocalElectoralAreasMap = createMapConfig({
  id: "ireland-local-electoral-areas",
  geojsonUrl:
    "/data/countries/ireland/geojson/local-electoral-areas.geojson",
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
