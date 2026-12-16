import type { FeatureQuiz } from "@/types/quiz";

import { SWEDEN_DISTRICT_QUESTIONS } from "./data/admin";

const description =
  `Learn Sweden's ${SWEDEN_DISTRICT_QUESTIONS.length.toLocaleString()} districts (distrikt), the smallest administrative division, grouped by county and municipality. ` +
  `Districts sharing a name are distinguished by adding their municipality in parentheses, e.g. Ekeby (Bjuv) and Ekeby (Kumla).`;

export const swedenDistrictsQuiz: FeatureQuiz = {
  id: "sweden-districts",
  name: "Distrikt - Districts",
  description,

  quizTopic: "Administrative Regions",
  kind: "feature",
  mapId: "sweden-districts",

  answerProperty: "name",
  answerType: "single",

  grouping: {
    properties: [
      {
        property: "county",
        label: "County",
        valueType: "string",
      },
      {
        property: "municipality",
        label: "Municipality",
        valueType: "string",
      },
    ],
  },

  baseMapLayers: {
    subdivisionLabels: false,
  },

  questions: SWEDEN_DISTRICT_QUESTIONS,
};
