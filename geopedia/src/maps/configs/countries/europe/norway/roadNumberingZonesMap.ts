/**
 * Map configuration for Norway's road numbering zones.
 */

import { createMapConfig } from "@/maps/configs/createMapConfig";

import { NORWAY_INITIAL_VIEW } from "./constants";

export const norwayRoadNumberingZonesMap = createMapConfig({
  id: "norway-road-numbering-zones",
  geojsonUrl: "/data/countries/norway/geojson/road-numbering-zones.geojson",

  featureProperty: "zone",
  promoteId: "zone",

  initialView: NORWAY_INITIAL_VIEW,

  hover: {
    labelProperty: "zone",
  },
});
