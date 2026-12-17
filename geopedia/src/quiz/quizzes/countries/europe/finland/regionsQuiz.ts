import type { FeatureQuiz } from "@/types/quiz";

import { FINLAND_REGION_QUESTIONS } from "./data/admin";

const description =
  `Learn Finland's ${FINLAND_REGION_QUESTIONS.length} regions (maakunnat), the country's regional level of administration. ` +
  `Regions are given by their Finnish name, except the autonomous, Swedish-speaking Åland, which uses its Swedish name.`;

export const finlandRegionsQuiz: FeatureQuiz = {
  id: "finland-regions",
  name: "Maakunnat - Regions",
  description,

  quizTopic: "Administrative Regions",
  kind: "feature",
  mapId: "finland-regions",

  answerProperty: "name",
  answerType: "single",

  baseMapLayers: {
    subdivisionLabels: false,
  },

  questions: FINLAND_REGION_QUESTIONS,
};
