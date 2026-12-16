import type { FeatureQuiz } from "@/types/quiz";

import { SWEDEN_MUNICIPALITY_QUESTIONS } from "./data/admin";

const description =
  `Learn Sweden's ${SWEDEN_MUNICIPALITY_QUESTIONS.length} municipalities (kommuner), the country's local level of government, grouped by county. ` +
  `Most municipalities are named after their main town, making them useful for recognizing place names and road signs in GeoGuessr.`;

export const swedenMunicipalitiesQuiz: FeatureQuiz = {
  id: "sweden-municipalities",
  name: "Kommuner - Municipalities",
  description,

  quizTopic: "Administrative Regions",
  kind: "feature",
  mapId: "sweden-municipalities",

  answerProperty: "name",
  answerType: "single",

  grouping: {
    properties: [
      {
        property: "county",
        label: "County",
        valueType: "string",
      },
    ],
  },

  baseMapLayers: {
    subdivisionLabels: false,
  },

  questions: SWEDEN_MUNICIPALITY_QUESTIONS,
};
