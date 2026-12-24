import type { FeatureQuiz } from "@/types/quiz";

import { KAZAKHSTAN_REGION_QUESTIONS } from "./data/admin";

const description =
  `Learn Kazakhstan's ${KAZAKHSTAN_REGION_QUESTIONS.length} first-level divisions: ` +
  `its 17 regions (облыстар) and the cities of republican significance, Almaty, Astana and Shymkent. ` +
  `Native names are in Kazakh, the language on most road signs alongside Russian. `;

export const kazakhstanRegionsQuiz: FeatureQuiz = {
  id: "kazakhstan-regions",
  name: "Облыстар - Regions",
  description,

  quizTopic: "Administrative Regions",
  kind: "feature",
  mapId: "kazakhstan-regions",

  answerProperty: "name",
  answerType: "single",

  baseMapLayers: {
    subdivisionLabels: false,
  },

  questions: KAZAKHSTAN_REGION_QUESTIONS,
};
