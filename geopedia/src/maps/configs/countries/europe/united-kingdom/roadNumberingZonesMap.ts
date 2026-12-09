/**
 * Map configuration for the geographic road numbering
 * zones of Great Britain.
 */

import { createMapConfig } from "@/maps/configs/createMapConfig";

import { UNITED_KINGDOM_INITIAL_VIEW } from "./constants";

export const unitedKingdomRoadNumberingZonesMap = createMapConfig({
  id: "united-kingdom-road-numbering-zones",
  geojsonUrl:
    "/data/countries/united-kingdom/geojson/road-numbering-zones.geojson",
  featureProperty: "zone",

  promoteId: "zone",

  initialView: UNITED_KINGDOM_INITIAL_VIEW,

  hover: {
    labelProperty: "zone",
  },
});
