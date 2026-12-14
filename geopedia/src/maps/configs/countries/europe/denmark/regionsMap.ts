import { createMapConfig } from "@/maps/configs/createMapConfig";

import { DENMARK_INITIAL_VIEW } from "./constants";

export const denmarkRegionsMap = createMapConfig({
  id: "denmark-regions",
  geojsonUrl: "/data/countries/denmark/geojson/regions.geojson",

  featureProperty: "name",
  promoteId: "name",

  initialView: DENMARK_INITIAL_VIEW,

  hover: {
    labelProperty: "name",
  },
});
