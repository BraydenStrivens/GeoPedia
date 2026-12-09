/**
 * Map configuration for the constituent countries
 * of the United Kingdom.
 */

import { createMapConfig } from "@/maps/configs/createMapConfig";

import { UNITED_KINGDOM_INITIAL_VIEW } from "./constants";

export const unitedKingdomConstituentCountriesMap = createMapConfig({
  id: "united-kingdom-constituent-countries",
  geojsonUrl:
    "/data/countries/united-kingdom/geojson/constituent-countries.geojson",
  featureProperty: "name",

  promoteId: "admin_id",

  initialView: UNITED_KINGDOM_INITIAL_VIEW,

  hover: {
    labelProperty: "name",
  },
});
