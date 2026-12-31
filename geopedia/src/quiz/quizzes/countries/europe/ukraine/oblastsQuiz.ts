import type { FeatureQuiz } from "@/types/quiz";

import { UKRAINE_OBLAST_QUESTIONS } from "./data/admin";

const description =
  `Learn Ukraine's ${UKRAINE_OBLAST_QUESTIONS.length} first-level divisions: ` +
  `its 24 oblasts (області), the Autonomous Republic of Crimea, and the cities of Kyiv and Sevastopol. `;

export const ukraineOblastsQuiz: FeatureQuiz = {
  id: "ukraine-oblasts",
  name: "Області - Oblasts",
  description,

  quizTopic: "Administrative Regions",
  kind: "feature",
  mapId: "ukraine-oblasts",

  answerProperty: "name",
  answerType: "single",

  baseMapLayers: {
    subdivisionLabels: false,
  },

  questions: UKRAINE_OBLAST_QUESTIONS,
};
