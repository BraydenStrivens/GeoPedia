/**
 * Map configuration for the federal subjects (субъекты) of Russia.
 */

import { createMapConfig } from "@/maps/configs/createMapConfig";

import { RUSSIA_INITIAL_VIEW } from "./constants";

export const russiaSubjectsMap = createMapConfig({
  id: "russia-subjects",
  geojsonUrl: "/data/countries/russia/geojson/subjects.geojson",

  featureProperty: "name",
  promoteId: "name",

  initialView: RUSSIA_INITIAL_VIEW,

  hover: {
    labelProperty: "name",
  },
});
