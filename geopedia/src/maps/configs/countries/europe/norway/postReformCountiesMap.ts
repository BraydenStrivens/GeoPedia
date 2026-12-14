import { createMapConfig } from "@/maps/configs/createMapConfig";

import { NORWAY_INITIAL_VIEW } from "./constants";

export const norwayPostReformCountiesMap = createMapConfig({
  id: "norway-post-reform-counties",
  geojsonUrl:
    "/data/countries/norway/geojson/post-reform-counties.geojson",

  featureProperty: "name",
  promoteId: "name",

  initialView: NORWAY_INITIAL_VIEW,

  hover: {
    labelProperty: "name",
  },
});
