/**
 * Map configuration for Ireland's regional road numbering zones.
 */

import { createMapConfig } from "@/maps/configs/createMapConfig";

import { IRELAND_INITIAL_VIEW } from "./constants";

export const irelandRoadNumberingZonesMap = createMapConfig({
  id: "ireland-road-numbering-zones",
  geojsonUrl:
    "/data/countries/ireland/geojson/road-numbering-zones.geojson",
  featureProperty: "zone",

  promoteId: "zone",

  initialView: IRELAND_INITIAL_VIEW,

  hover: {
    labelProperty: "zone",
  },
});
