import type { FeatureQuiz } from "@/types/quiz";

import { KAZAKHSTAN_DISTRICT_QUESTIONS } from "./data/admin";

const description =
  `Learn Kazakhstan's ${KAZAKHSTAN_DISTRICT_QUESTIONS.length} districts (аудандар): ` +
  `the rural districts and cities of regional significance of the 17 regions, ` +
  `plus the city districts of Almaty, Astana and Shymkent. `;

export const kazakhstanDistrictsQuiz: FeatureQuiz = {
  id: "kazakhstan-districts",
  name: "Аудандар - Districts",
  description,

  quizTopic: "Administrative Regions",
  kind: "feature",
  mapId: "kazakhstan-districts",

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

  questions: KAZAKHSTAN_DISTRICT_QUESTIONS,
};
