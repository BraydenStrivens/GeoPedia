import { createMapConfig } from "@/maps/configs/createMapConfig";

import { DENMARK_INITIAL_VIEW } from "./constants";

export const denmarkMunicipalitiesMap = createMapConfig({
  id: "denmark-municipalities",
  geojsonUrl:
    "/data/countries/denmark/geojson/municipalities.geojson",

  featureProperty: "name",
  promoteId: "name",

  initialView: DENMARK_INITIAL_VIEW,

  hover: {
    labelProperty: "name",
  },
});
