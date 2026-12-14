import type { FeatureQuiz } from "@/types/quiz";

import { DENMARK_MUNICIPALITY_QUESTIONS } from "./data/admin";

const description =
  `Learn Denmark's ${DENMARK_MUNICIPALITY_QUESTIONS.length} municipalities (kommuner), which form the country's local administrative divisions. ` +
  `Many municipalities are named after their principal towns, making them useful for recognizing place names and municipal signs in GeoGuessr. `;

export const denmarkMunicipalitiesQuiz: FeatureQuiz = {
  id: "denmark-municipalities",
  name: "Kommuner - Municipalities",
  description,

  quizTopic: "Administrative Regions",
  kind: "feature",
  mapId: "denmark-municipalities",

  answerProperty: "name",
  answerType: "single",

  grouping: {
    properties: [
      {
        property: "region",
        label: "Region",
        valueType: "string",
      },
    ],
  },

  baseMapLayers: {
    subdivisionLabels: false,
  },

  questions: DENMARK_MUNICIPALITY_QUESTIONS,
};
