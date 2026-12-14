import { createMapConfig } from "@/maps/configs/createMapConfig";

import { NORWAY_INITIAL_VIEW } from "./constants";

export const norwayPreReformCountiesMap = createMapConfig({
  id: "norway-pre-reform-counties",
  geojsonUrl:
    "/data/countries/norway/geojson/pre-reform-counties.geojson",

  featureProperty: "name",
  promoteId: "name",

  initialView: NORWAY_INITIAL_VIEW,

  hover: {
    labelProperty: "name",
  },
});
