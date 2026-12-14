import type { FeatureQuiz } from "@/types/quiz";

import { DENMARK_REGION_QUESTIONS } from "./data/admin";

const description = `Learn Denmark's ${DENMARK_REGION_QUESTIONS.length} administrative regions (regioner).`;

export const denmarkRegionsQuiz: FeatureQuiz = {
  id: "denmark-regions",
  name: "Regioner - Regions",
  description,

  quizTopic: "Administrative Regions",
  kind: "feature",
  mapId: "denmark-regions",

  answerProperty: "name",
  answerType: "single",

  baseMapLayers: {
    subdivisionLabels: false,
  },

  questions: DENMARK_REGION_QUESTIONS,
};
