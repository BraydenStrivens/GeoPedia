/**
 * Map configuration for Ukraine's regional internet domains.
 */

import { createMapConfig } from "@/maps/configs/createMapConfig";

import { UKRAINE_INITIAL_VIEW } from "./constants";

export const ukraineDomainsMap = createMapConfig({
  id: "ukraine-domains",
  geojsonUrl: "/data/countries/ukraine/geojson/domains.geojson",

  featureProperty: "domain",
  promoteId: "domain",

  initialView: UKRAINE_INITIAL_VIEW,

  hover: {
    labelProperty: "domain",
  },
});
