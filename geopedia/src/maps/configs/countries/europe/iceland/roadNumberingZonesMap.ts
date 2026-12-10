/**
 * Map configuration for Iceland's road numbering zones.
 */

import { createMapConfig } from "@/maps/configs/createMapConfig";

import { ICELAND_INITIAL_VIEW } from "./constants";

export const icelandRoadNumberingZonesMap = createMapConfig({
  id: "iceland-road-numbering-zones",
  geojsonUrl:
    "/data/countries/iceland/geojson/road-numbering-zones.geojson",
  featureProperty: "zone",

  promoteId: "zone",

  initialView: ICELAND_INITIAL_VIEW,

  hover: {
    labelProperty: "zone",
  },
});
