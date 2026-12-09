/**
 * Map configuration for the Eircode routing key areas of Ireland.
 */

import { createMapConfig } from "@/maps/configs/createMapConfig";

import { IRELAND_INITIAL_VIEW } from "./constants";

export const irelandEircodeRoutingKeysMap = createMapConfig({
  id: "ireland-eircode-routing-keys",
  geojsonUrl:
    "/data/countries/ireland/geojson/eircode-routing-keys.geojson",
  featureProperty: "routing_key",

  promoteId: "routing_key",

  initialView: IRELAND_INITIAL_VIEW,

  hover: {
    labelProperty: "label",
  },
});
